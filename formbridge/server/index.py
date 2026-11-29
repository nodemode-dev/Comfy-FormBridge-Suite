import hashlib
import json
import os

from .. import VERSION
from .common import comfyui_version, dumps
from .readiness import model_identity
from .safety import JOB_ID_RE, bridge_output_root


def index_root():
    return os.path.join(bridge_output_root(), "index")


def reuse_key(workflow, key_values, models, comfy_version=None, pack_version=None):
    payload = {
        "workflow": workflow.get("id"),
        "version": workflow.get("version", 1),
        "slots": key_values,
        "comfyui": comfy_version if comfy_version is not None else comfyui_version(),
        "pack": pack_version if pack_version is not None else VERSION,
        "models": sorted(model_identity(m["folder"], m["file"]) for m in models) if models and not isinstance(models[0], list) else sorted(models or []),
    }
    return hashlib.sha256(dumps(payload).encode("utf-8")).hexdigest()


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    os.replace(tmp, path)


def save_job(job):
    _write(os.path.join(index_root(), "jobs", job["id"] + ".json"), job)


def remove_job(job_id):
    for p in (os.path.join(index_root(), "jobs", job_id + ".json"),):
        if os.path.isfile(p):
            os.remove(p)


def load_jobs():
    out = {}
    folder = os.path.join(index_root(), "jobs")
    if not os.path.isdir(folder):
        return out
    for name in os.listdir(folder):
        if name.endswith(".json") and JOB_ID_RE.match(name[:-5]):
            try:
                with open(os.path.join(folder, name), "r", encoding="utf-8") as fh:
                    job = json.load(fh)
                out[job["id"]] = job
            except Exception:
                continue
    return out


def set_key(key, job_id):
    _write(os.path.join(index_root(), "keys", key + ".json"), {"job": job_id})


def get_key(key):
    path = os.path.join(index_root(), "keys", key + ".json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh).get("job")
    except Exception:
        return None


def drop_key(key):
    path = os.path.join(index_root(), "keys", key + ".json")
    if os.path.isfile(path):
        os.remove(path)
