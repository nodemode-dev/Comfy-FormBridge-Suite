import mimetypes
import os
import tempfile
import zipfile

from .common import BridgeError
from .jobs import file_path, get_job
from .safety import check_served

TYPES = {".exr": "image/x-exr", ".png": "image/png", ".mp4": "video/mp4", ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg", ".webp": "image/webp"}


def content_type(path):
    ext = os.path.splitext(path)[1].lower()
    return TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"


def resolve_file(file_id):
    return check_served(file_path(file_id))


def build_archive(job_id, output=None):
    job = get_job(job_id)
    outs = job.get("outputs", [])
    if output is not None:
        outs = [o for o in outs if o.get("name") == output]
        if not outs:
            raise BridgeError("not_found", "The job has no output with that name.")
    tmp = tempfile.TemporaryFile()
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for o in outs:
            for f in o.get("files", []):
                path = check_served(f["_path"])
                zf.write(path, arcname="%s/%s" % (o.get("name") or "output", f["name"]))
    size = tmp.tell()
    tmp.seek(0)
    return tmp, size
