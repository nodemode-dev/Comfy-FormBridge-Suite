import os
import re

from .common import BridgeError

_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
INPUT_ID_RE = re.compile(r"^in_[0-9a-f]{24}$")
JOB_ID_RE = re.compile(r"^job_[0-9a-f]{24}$")
FILE_ID_RE = re.compile(r"^f_[0-9a-f]{32}$")

STILL_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".exr"}
MOVIE_EXT = {".mp4", ".mov", ".mkv", ".webm"}


def clean_name(name):
    base = os.path.basename(str(name or "").replace("\\", "/"))
    base = _NAME_RE.sub("_", base).strip("._")
    if not base:
        base = "file"
    return base[:120]


def comfy_input_dir():
    import folder_paths
    return os.path.realpath(folder_paths.get_input_directory())


def comfy_output_dir():
    import folder_paths
    return os.path.realpath(folder_paths.get_output_directory())


def bridge_input_root():
    return os.path.join(comfy_input_dir(), "formbridge")


def bridge_output_root():
    return os.path.join(comfy_output_dir(), "formbridge")


def inside(root, path):
    root = os.path.realpath(root)
    real = os.path.realpath(path)
    return real == root or real.startswith(root + os.sep)


def no_symlinks(root, path):
    root = os.path.realpath(root)
    cur = os.path.abspath(path)
    while True:
        if os.path.islink(cur):
            return False
        if os.path.realpath(cur) == root or cur == os.path.dirname(cur):
            return True
        cur = os.path.dirname(cur)


def safe_join(root, *parts):
    path = os.path.abspath(os.path.join(root, *parts))
    if not inside(root, path) or not no_symlinks(root, path):
        raise BridgeError("path_refused", "That path is outside the pack's folders.")
    return path


def check_served(path):
    root = bridge_output_root()
    if not os.path.isfile(path) or not inside(root, path) or not no_symlinks(root, path):
        raise BridgeError("path_refused", "That file is outside the pack's output folder.")
    return path
