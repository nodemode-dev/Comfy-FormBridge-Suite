import datetime
import json
import logging

from .. import CONTRACT

LIMITS = {
    "max_upload_mb": 4096,
    "max_frames": 2000,
    "max_files_per_input": 2000,
    "max_jobs_kept": 500,
}

STATUS = {
    "bad_request": 400, "bad_slot": 400, "bad_input": 400,
    "path_refused": 403, "not_found": 404,
    "unsupported_contract": 409, "not_ready": 409, "comfyui_too_old": 409,
    "too_large": 413, "queue_refused": 422, "internal": 500, "busy": 503,
}

log = logging.getLogger("formbridge")


class BridgeError(Exception):
    def __init__(self, code, message, detail=None, status=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail
        self._status = status

    @property
    def status(self):
        return self._status or STATUS.get(self.code, 500)

    def body(self):
        err = {"code": self.code, "message": self.message}
        if self.detail is not None:
            err["detail"] = self.detail
        return {"error": err}


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def check_contract(headers):
    raw = headers.get("X-FormBridge-Contract")
    if raw is None or raw.strip() == "":
        return
    try:
        wanted = int(raw.strip())
    except ValueError:
        wanted = None
    if wanted != CONTRACT:
        raise BridgeError("unsupported_contract", "This pack serves contract version %d only." % CONTRACT, {"served": [CONTRACT]})


def version_tuple(text):
    out = []
    for part in str(text).split("."):
        digits = ""
        for ch in part:
            if ch.isdigit():
                digits += ch
            else:
                break
        out.append(int(digits) if digits else 0)
    while len(out) < 3:
        out.append(0)
    return tuple(out[:3])


def comfyui_version():
    try:
        import comfyui_version
        return comfyui_version.__version__
    except Exception:
        return "0.0.0"


def dumps(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
