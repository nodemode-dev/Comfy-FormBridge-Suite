import asyncio
import copy
import json
import os
import re
import secrets
import time
import uuid

from ..lib.plateio import sequence_numbers
from . import catalog, events, index
from .common import LIMITS, BridgeError, log, now_iso
from .handshake import current_profile, supported
from .inputs import read_meta
from .readiness import check_workflow, node_classes
from .safety import FILE_ID_RE, JOB_ID_RE, bridge_output_root, comfy_output_dir, inside
from .slots import SlotError, fill, prune

TERMINAL = ("done", "failed", "cancelled")
OOM_WAIT = 3.0
POLL = 0.5

_jobs = {}
_files = {}
_runtime = {"loaded": False, "task": None}


def _server():
    from server import PromptServer
    return PromptServer.instance


def _load():
    if _runtime["loaded"]:
        return
    _runtime["loaded"] = True
    try:
        _jobs.update(index.load_jobs())
    except Exception as exc:
        log.error("FormBridge: job index failed to load: %s", exc)
    for job in _jobs.values():
        _register_files(job)
        if job.get("state") not in TERMINAL:
            job["state"] = "failed"
            job["error"] = {"code": "execution_failed", "message": "The server restarted while the job was open."}
            job["finished"] = job.get("finished") or now_iso()
            index.save_job(job)


def _register_files(job):
    for out in job.get("outputs", []):
        for f in out.get("files", []):
            _files[f["file_id"]] = (job["id"], f.get("_path"))


def public_job(job):
    out = {k: v for k, v in job.items() if not k.startswith("_")}
    out["outputs"] = [
        dict({k: v for k, v in o.items() if k != "files"}, files=[{k: v for k, v in f.items() if not k.startswith("_")} for f in o.get("files", [])])
        for o in job.get("outputs", [])
    ]
    return out


def is_output_class(class_type):
    cls = node_classes().get(class_type)
    if cls is not None and getattr(cls, "OUTPUT_NODE", False):
        return True
    return class_type.startswith("FormBridge_") and class_type.endswith("Out")


def _resolver(input_id):
    meta, _ = read_meta(input_id)
    identity = meta.get("sha256")
    if identity and meta["kind"] != "still":
        numbers = sequence_numbers(meta.get("files") or []) if meta["kind"] == "sequence" else []
        identity = json.dumps([identity, meta.get("fps"), meta.get("first_frame"), numbers])
    return {"kind": meta["kind"], "sha256": identity}


def _job_files_exist(job):
    for out in job.get("outputs", []):
        for f in out.get("files", []):
            p = f.get("_path")
            if not p or not os.path.isfile(p):
                return False
    return True


def get_job(job_id):
    _load()
    if not isinstance(job_id, str) or not JOB_ID_RE.match(job_id) or job_id not in _jobs:
        raise BridgeError("not_found", "There is no job with that id.")
    return _jobs[job_id]


def list_jobs(client_id=None):
    _load()
    items = [j for j in _jobs.values() if client_id is None or j.get("client_id") == client_id]
    items.sort(key=lambda j: j.get("created", ""), reverse=True)
    return items[:50]


_INPUT_REF_RE = re.compile(r"in_[0-9a-f]{24}")


def inputs_in_use():
    _load()
    used = set()
    for job in _jobs.values():
        if job.get("state") not in TERMINAL:
            used.update(_INPUT_REF_RE.findall(json.dumps(job.get("_graph") or {})))
    return used


def file_path(file_id):
    _load()
    if not isinstance(file_id, str) or not FILE_ID_RE.match(file_id) or file_id not in _files:
        raise BridgeError("not_found", "There is no file with that id.")
    return _files[file_id][1]


def all_jobs():
    _load()
    return _jobs


def forget_job(job_id):
    job = _jobs.pop(job_id, None)
    if job is None:
        return
    for out in job.get("outputs", []):
        for f in out.get("files", []):
            _files.pop(f["file_id"], None)
    if job.get("_key"):
        if index.get_key(job["_key"]) == job_id:
            index.drop_key(job["_key"])
    index.remove_job(job_id)


def _trim():
    done = [j for j in _jobs.values() if j.get("state") in TERMINAL]
    extra = len(_jobs) - LIMITS["max_jobs_kept"]
    if extra <= 0:
        return
    done.sort(key=lambda j: j.get("created", ""))
    for j in done[:extra]:
        forget_job(j["id"])


def _set_subfolders(graph, job_id):
    for node in graph.values():
        ct = node.get("class_type", "")
        if ct.startswith("FormBridge_") and is_output_class(ct):
            node.setdefault("inputs", {})["subfolder"] = "formbridge/jobs/" + job_id


async def _queue(job):
    srv = _server()
    prompt = copy.deepcopy(job["_graph"])
    try:
        prompt = srv.trigger_on_prompt({"prompt": prompt, "client_id": job.get("client_id")}).get("prompt", prompt)
    except Exception as exc:
        log.warning("FormBridge: on-prompt handlers failed for %s: %s", job["id"], exc)
    try:
        srv.node_replace_manager.apply_replacements(prompt)
    except Exception as exc:
        log.warning("FormBridge: node replacements failed for %s: %s", job["id"], exc)
    import execution
    prompt_id = str(uuid.uuid4())
    valid = await execution.validate_prompt(prompt_id, prompt, None)
    if not valid[0]:
        raise BridgeError("queue_refused", "ComfyUI refused the graph.", {"error": valid[1], "node_errors": valid[3]})
    number = srv.number
    srv.number += 1
    extra = {"create_time": int(time.time() * 1000)}
    if job.get("client_id"):
        extra["client_id"] = job["client_id"]
    events.track(prompt_id, job["id"], job.get("client_id"))
    srv.prompt_queue.put((number, prompt_id, prompt, extra, valid[2], {}))
    job["prompt_id"] = prompt_id
    job["state"] = "queued"
    ensure_monitor()


def _on_progress(job_id, value, total, node):
    job = _jobs.get(job_id)
    if job is not None and job.get("state") not in TERMINAL:
        job["progress"] = {"value": value, "max": total, "node": node}
        if job.get("state") == "queued":
            job["state"] = "running"


events.on_progress = _on_progress


async def submit(body):
    _load()
    if not supported():
        raise BridgeError("comfyui_too_old", "This ComfyUI server is older than the pack supports.")
    if not isinstance(body, dict) or not isinstance(body.get("workflow"), str):
        raise BridgeError("bad_request", "The body needs a workflow id.")
    slots_in = body.get("slots") or {}
    if not isinstance(slots_in, dict):
        raise BridgeError("bad_request", "slots must be an object.")
    wf = catalog.get(body["workflow"])
    try:
        graph, emptied, key_values, seed_used = fill(wf, slots_in, _resolver, current_profile())
    except SlotError as exc:
        raise BridgeError(exc.code, exc.message, {"slot": exc.slot})
    graph = prune(graph, emptied, is_output_class)
    ready = check_workflow(wf, graph)
    if not ready["ready"]:
        raise BridgeError("not_ready", "The workflow is missing nodes, packs or models.", ready)
    models = (wf.get("needs") or {}).get("models", [])
    key = index.reuse_key(wf, key_values, models)
    if body.get("reuse", True):
        prior = index.get_key(key)
        job = _jobs.get(prior) if prior else None
        if job is not None and job.get("state") == "done" and _job_files_exist(job):
            out = public_job(job)
            out["cached"] = True
            return out, True
    job_id = "job_" + secrets.token_hex(12)
    _set_subfolders(graph, job_id)
    job = {
        "id": job_id, "workflow": wf["id"], "client_id": body.get("client_id"),
        "prompt_id": None, "state": "queued", "queue_position": None, "progress": None,
        "seed_used": seed_used, "cached": False, "retried": False, "outputs": [],
        "error": None, "created": now_iso(), "finished": None,
        "_key": key, "_graph": graph, "_cancel": False,
    }
    await _queue(job)
    _jobs[job_id] = job
    index.save_job(job)
    _trim()
    _notify(job)
    return public_job(job), False


def _notify(job):
    events.send("formbridge.state", {"job": job["id"], "state": job["state"]}, job.get("client_id"))


def cancel(job_id):
    job = get_job(job_id)
    if job["state"] in TERMINAL:
        return job
    job["_cancel"] = True
    srv = _server()
    removed = srv.prompt_queue.delete_queue_item(lambda a: a[1] == job["prompt_id"])
    if removed:
        _finish(job, "cancelled", {"code": "cancelled", "message": "The job was cancelled."})
        return job
    running, _ = srv.prompt_queue.get_current_queue()
    if any(item[1] == job["prompt_id"] for item in running):
        import comfy.model_management
        comfy.model_management.interrupt_current_processing(True)
    return job


def _finish(job, state, error=None):
    job["state"] = state
    job["error"] = error
    job["progress"] = None
    job["queue_position"] = None
    job["finished"] = now_iso()
    events.untrack(job.get("prompt_id"))
    if state == "done":
        index.set_key(job["_key"], job["id"])
    index.save_job(job)
    _notify(job)


_FRAME_RE = re.compile(r"(\d+)(?=\.[^.]+$)")


def _collect(job, outputs):
    out_dir = comfy_output_dir()
    root = bridge_output_root()
    result = []
    for node_out in outputs.values():
        for entry in (node_out or {}).get("formbridge_outputs", []) or []:
            files = []
            numbers = entry.get("numbers") or []
            for i, rel in enumerate(entry.get("files", []) or []):
                path = os.path.realpath(os.path.join(out_dir, rel))
                if not inside(root, path) or not os.path.isfile(path):
                    continue
                m = _FRAME_RE.search(os.path.basename(path))
                frame = None
                if i < len(numbers) and isinstance(numbers[i], int):
                    frame = numbers[i]
                elif m and entry.get("kind") in ("frames", "mask", "matte"):
                    frame = int(m.group(1))
                fid = "f_" + secrets.token_hex(16)
                files.append({"file_id": fid, "name": os.path.basename(path), "bytes": os.path.getsize(path),
                              "frame": frame,
                              "_path": path})
            rec = {"name": entry.get("name"), "kind": entry.get("kind"), "width": entry.get("width"),
                   "height": entry.get("height"), "frames": entry.get("frames"), "fps": entry.get("fps"), "files": files}
            if entry.get("kind") == "text":
                rec["text"] = entry.get("text")
            result.append(rec)
    job["outputs"] = result
    _register_files(job)


def _is_oom(messages):
    for event, data in messages or []:
        if event == "execution_error" and isinstance(data, dict):
            text = (str(data.get("exception_type", "")) + " " + str(data.get("exception_message", ""))).lower()
            if "outofmemory" in text.replace(" ", "") or "out of memory" in text:
                return True
    return False


def _error_text(messages):
    for event, data in messages or []:
        if event == "execution_error" and isinstance(data, dict):
            return str(data.get("exception_message", "")).strip().splitlines()[0][:300] if data.get("exception_message") else "The graph failed to run."
    return "The graph failed to run."


def _free_for_retry(job):
    srv = _server()
    srv.prompt_queue.set_flag("unload_models", True)
    srv.prompt_queue.set_flag("free_memory", True)
    events.untrack(job.get("prompt_id"))
    job["retried"] = True
    job["_retry_at"] = time.monotonic() + OOM_WAIT


async def _requeue(job):
    job.pop("_retry_at", None)
    try:
        await _queue(job)
    except BridgeError as exc:
        _finish(job, "failed", {"code": "execution_failed", "message": exc.message})
        return
    index.save_job(job)


async def _tick():
    srv = _server()
    events.ensure_hook()
    active = [j for j in list(_jobs.values()) if j.get("state") not in TERMINAL and j.get("prompt_id")]
    if not active:
        return
    running, queued = srv.prompt_queue.get_current_queue_volatile()
    running_ids = {item[1] for item in running}
    order = sorted(queued, key=lambda a: a[0])
    positions = {item[1]: i for i, item in enumerate(order)}
    for job in active:
        if "_retry_at" in job:
            if job.get("_cancel"):
                job.pop("_retry_at", None)
                _finish(job, "cancelled", {"code": "cancelled", "message": "The job was cancelled."})
            elif time.monotonic() >= job["_retry_at"]:
                await _requeue(job)
            continue
        pid = job["prompt_id"]
        hist = srv.prompt_queue.get_history(prompt_id=pid).get(pid)
        missed = job.pop("_missed", 0)
        if hist is not None:
            status = hist.get("status") or {}
            messages = status.get("messages", [])
            if status.get("status_str") == "success" or (status.get("completed") and status.get("status_str") != "error"):
                _collect(job, hist.get("outputs", {}))
                _finish(job, "done")
            elif job.get("_cancel") or any(e == "execution_interrupted" for e, _ in messages):
                _finish(job, "cancelled", {"code": "cancelled", "message": "The job was cancelled."})
            elif _is_oom(messages) and not job.get("retried"):
                _free_for_retry(job)
            elif _is_oom(messages):
                _finish(job, "failed", {"code": "out_of_memory", "message": "ComfyUI ran out of memory twice."})
            else:
                _finish(job, "failed", {"code": "execution_failed", "message": _error_text(messages)})
        elif pid in running_ids:
            if job["state"] != "running":
                job["state"] = "running"
                job["queue_position"] = None
                _notify(job)
        elif pid in positions:
            job["queue_position"] = positions[pid]
        elif job.get("_cancel"):
            _finish(job, "cancelled", {"code": "cancelled", "message": "The job was cancelled."})
        elif missed:
            _finish(job, "cancelled", {"code": "cancelled", "message": "The job was removed in ComfyUI."})
        else:
            job["_missed"] = 1


async def _monitor():
    while True:
        try:
            await _tick()
        except Exception as exc:
            log.error("FormBridge: job monitor error: %s", exc)
        await asyncio.sleep(POLL)


def ensure_monitor():
    task = _runtime["task"]
    if task is None or task.done():
        try:
            loop = _server().loop
            _runtime["task"] = loop.create_task(_monitor())
        except Exception as exc:
            log.error("FormBridge: job monitor could not start: %s", exc)
