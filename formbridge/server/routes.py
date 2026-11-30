import asyncio
import functools
import json

from aiohttp import web

from . import catalog, files, housekeeping, inputs, jobs
from .common import BridgeError, check_contract, log
from .handshake import current_profile, handshake, supported
from .readiness import check_models, check_workflow

PREFIX = "/formbridge/v1"


def _json(obj, status=200):
    return web.json_response(obj, status=status)


def guarded(fn):
    @functools.wraps(fn)
    async def wrapper(request):
        try:
            check_contract(request.headers)
            client = request.headers.get("X-FormBridge-Client")
            if client:
                log.debug("FormBridge request from %s: %s %s", client[:80], request.method, request.path)
            return await fn(request)
        except BridgeError as exc:
            return _json(exc.body(), exc.status)
        except web.HTTPException:
            raise
        except Exception as exc:
            log.exception("FormBridge: internal error on %s", request.path)
            return _json(BridgeError("internal", "The pack hit an internal error.", {"type": type(exc).__name__}).body(), 500)
    return wrapper


async def _body(request):
    if not request.can_read_body:
        return {}
    try:
        return await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        raise BridgeError("bad_request", "The body is not valid JSON.")


def _job_guard():
    if not supported():
        raise BridgeError("comfyui_too_old", "This ComfyUI server is older than the pack supports.")


@guarded
async def get_handshake(request):
    return _json(handshake())


@guarded
async def get_workflows(request):
    profile = current_profile()
    return _json({"workflows": [catalog.public(w, profile) for _, w in sorted(catalog.load_all().items())]})


@guarded
async def get_workflow(request):
    return _json(catalog.public(catalog.get(request.match_info["id"]), current_profile()))


@guarded
async def get_readiness(request):
    return _json(check_workflow(catalog.get(request.match_info["id"])))


@guarded
async def post_models_check(request):
    body = await _body(request)
    if isinstance(body, dict) and isinstance(body.get("workflow"), str):
        return _json(check_workflow(catalog.get(body["workflow"])))
    if isinstance(body, dict) and isinstance(body.get("models"), list):
        models = check_models(body["models"])
        return _json({"ready": all(m["present"] for m in models), "nodes": [], "packs": [], "models": models})
    raise BridgeError("bad_request", "Send a workflow id or a list of models.")


@guarded
async def post_input(request):
    if not (request.content_type or "").startswith("multipart/"):
        raise BridgeError("bad_request", "Inputs are sent as multipart form data.")
    meta = await inputs.receive_upload(request)
    return _json({"input": inputs.public_meta(meta)}, 201)


@guarded
async def delete_input(request):
    inputs.delete_input(request.match_info["id"])
    return _json({"removed": True})


@guarded
async def post_job(request):
    _job_guard()
    body = await _body(request)
    job, _cached = await jobs.submit(body)
    return _json({"job": job}, 201)


@guarded
async def get_job(request):
    _job_guard()
    return _json({"job": jobs.public_job(jobs.get_job(request.match_info["id"]))})


@guarded
async def list_jobs(request):
    _job_guard()
    client_id = request.query.get("client_id")
    return _json({"jobs": [jobs.public_job(j) for j in jobs.list_jobs(client_id)]})


@guarded
async def cancel_job(request):
    _job_guard()
    return _json({"job": jobs.public_job(jobs.cancel(request.match_info["id"]))})


@guarded
async def get_file(request):
    path = files.resolve_file(request.match_info["id"])
    return web.FileResponse(path, headers={"Content-Type": files.content_type(path)})


@guarded
async def get_archive(request):
    _job_guard()
    job_id = request.match_info["id"]
    tmp, size = await asyncio.get_running_loop().run_in_executor(None, files.build_archive, job_id, request.query.get("output"))
    try:
        resp = web.StreamResponse(headers={"Content-Type": "application/zip", "Content-Disposition": 'attachment; filename="%s.zip"' % job_id, "Content-Length": str(size)})
        await resp.prepare(request)
        while True:
            chunk = tmp.read(1024 * 1024)
            if not chunk:
                break
            await resp.write(chunk)
        await resp.write_eof()
        return resp
    finally:
        tmp.close()


@guarded
async def get_cache(request):
    return _json(housekeeping.report())


@guarded
async def post_cleanup(request):
    return _json(housekeeping.cleanup(await _body(request)))


def add_routes(routes):
    routes.get(PREFIX + "/handshake")(get_handshake)
    routes.get(PREFIX + "/workflows")(get_workflows)
    routes.get(PREFIX + "/workflows/{id}")(get_workflow)
    routes.get(PREFIX + "/workflows/{id}/readiness")(get_readiness)
    routes.post(PREFIX + "/models/check")(post_models_check)
    routes.post(PREFIX + "/inputs")(post_input)
    routes.delete(PREFIX + "/inputs/{id}")(delete_input)
    routes.post(PREFIX + "/jobs")(post_job)
    routes.get(PREFIX + "/jobs")(list_jobs)
    routes.get(PREFIX + "/jobs/{id}")(get_job)
    routes.post(PREFIX + "/jobs/{id}/cancel")(cancel_job)
    routes.get(PREFIX + "/jobs/{id}/archive")(get_archive)
    routes.get(PREFIX + "/files/{id}")(get_file)
    routes.get(PREFIX + "/cache")(get_cache)
    routes.post(PREFIX + "/cleanup")(post_cleanup)
