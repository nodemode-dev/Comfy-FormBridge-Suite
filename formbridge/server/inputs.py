import asyncio
import hashlib
import json
import os
import re
import secrets
import shutil

from ..lib.plateio import sequence_numbers
from .common import LIMITS, BridgeError, now_iso
from .safety import INPUT_ID_RE, MOVIE_EXT, STILL_EXT, bridge_input_root, clean_name, inside, no_symlinks, safe_join

KINDS = ("still", "sequence", "movie")
CHUNK = 1024 * 1024
FIELD_MAX = 64 * 1024


def _input_dir(input_id):
    if not isinstance(input_id, str) or not INPUT_ID_RE.match(input_id):
        raise ValueError("unknown input id")
    root = bridge_input_root()
    path = os.path.join(root, input_id)
    if not os.path.isdir(path) or not inside(root, path) or not no_symlinks(root, path):
        raise ValueError("unknown input id")
    return path


def read_meta(input_id):
    path = _input_dir(input_id)
    meta_path = os.path.join(path, "meta.json")
    if not os.path.isfile(meta_path) or os.path.islink(meta_path):
        raise ValueError("unknown input id")
    with open(meta_path, "r", encoding="utf-8") as fh:
        return json.load(fh), path


def resolve_input(input_id):
    meta, path = read_meta(input_id)
    return {
        "kind": meta["kind"],
        "paths": [os.path.join(path, n) for n in meta["files"]],
        "fps": meta.get("fps"),
        "first_frame": int(meta.get("first_frame") or 0),
        "width": meta.get("width"),
        "height": meta.get("height"),
        "frames": meta.get("frames"),
    }


def public_meta(meta):
    keys = ("id", "kind", "files", "frames", "width", "height", "fps", "first_frame", "bytes", "sha256", "created")
    return {k: meta.get(k) for k in keys}


def _natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def _probe_still(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".exr":
        try:
            import OpenEXR
            with OpenEXR.File(path, header_only=True) as f:
                (x0, y0), (x1, y1) = f.header()["dataWindow"]
                return int(x1 - x0 + 1), int(y1 - y0 + 1)
        except Exception:
            pass
        try:
            import OpenEXR
            dw = OpenEXR.InputFile(path).header()["dataWindow"]
            return int(dw.max.x - dw.min.x + 1), int(dw.max.y - dw.min.y + 1)
        except Exception:
            return None, None
    try:
        from PIL import Image
        with Image.open(path) as im:
            if im.getexif().get(0x0112) in (5, 6, 7, 8):
                return int(im.height), int(im.width)
            return int(im.width), int(im.height)
    except Exception:
        return None, None


def _probe_movie(path):
    try:
        import av
        with av.open(path) as c:
            s = c.streams.video[0]
            fps = float(s.average_rate) if s.average_rate else None
            frames = int(s.frames or 0)
            if not frames and c.duration and fps:
                frames = int(round(c.duration / 1000000.0 * fps))
            return int(s.codec_context.width), int(s.codec_context.height), frames or None, fps
    except Exception:
        return None, None, None, None


def _first_number(names):
    n = sequence_numbers(names)[0]
    return n if n is not None else 0


async def receive_upload(request):
    limit = LIMITS["max_upload_mb"] * 1024 * 1024
    root = bridge_input_root()
    os.makedirs(root, exist_ok=True)
    input_id = "in_" + secrets.token_hex(12)
    tmp = safe_join(root, ".tmp_" + input_id)
    os.makedirs(tmp)
    total = 0
    files = []
    fields = {}
    try:
        reader = await request.multipart()
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name in ("files", "file") and part.filename is not None:
                if len(files) >= LIMITS["max_files_per_input"]:
                    raise BridgeError("too_large", "Too many files for one input.")
                name = clean_name(part.filename)
                ext = os.path.splitext(name)[1].lower()
                if ext not in STILL_EXT and ext not in MOVIE_EXT:
                    raise BridgeError("bad_input", "That file type is not accepted.", {"file": name})
                stem, n = name, 1
                while name in [f for f, _ in files]:
                    name = "%s_%d%s" % (os.path.splitext(stem)[0], n, ext)
                    n += 1
                dest = safe_join(tmp, name)
                with open(dest, "xb") as fh:
                    while True:
                        chunk = await part.read_chunk(CHUNK)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > limit:
                            raise BridgeError("too_large", "The upload is over the size limit.")
                        fh.write(chunk)
                files.append((name, part.filename))
            elif part.name:
                buf = bytearray()
                while True:
                    chunk = await part.read_chunk(8192)
                    if not chunk:
                        break
                    buf += chunk
                    if len(buf) > FIELD_MAX:
                        raise BridgeError("bad_input", "A form field is over 64 KiB.", {"field": part.name[:64]})
                fields[part.name] = buf.decode("utf-8", errors="replace")
        loop = asyncio.get_running_loop()
        meta = await loop.run_in_executor(None, _finish, input_id, tmp, files, fields, total)
        final = safe_join(root, input_id)
        os.rename(tmp, final)
        return meta
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _finish(input_id, tmp, files, fields, total):
    kind = fields.get("kind", "").strip()
    if kind not in KINDS:
        raise BridgeError("bad_input", "The kind must be still, sequence or movie.")
    if not files:
        raise BridgeError("bad_input", "No files were sent.")
    names = [f for f, _ in files]
    exts = {os.path.splitext(n)[1].lower() for n in names}
    if kind == "movie":
        if len(names) != 1 or not exts <= MOVIE_EXT:
            raise BridgeError("bad_input", "A movie input takes one MP4, MOV, MKV or WebM file.")
    elif not exts <= STILL_EXT:
        raise BridgeError("bad_input", "Stills and sequences take PNG, JPEG, WebP, TIFF or EXR files.")
    if kind == "still" and len(names) != 1:
        raise BridgeError("bad_input", "A still input takes one file.")
    order = names
    if kind == "sequence":
        order = sorted(names, key=_natural_key)
        raw = fields.get("order")
        if raw:
            try:
                wanted = json.loads(raw)
            except ValueError:
                wanted = [s.strip() for s in raw.split(",") if s.strip()]
            by_orig = {}
            for clean, orig in files:
                by_orig[orig] = clean
                by_orig[clean] = clean
            mapped = [by_orig.get(str(w)) for w in wanted]
            if None in mapped or sorted(mapped) != sorted(names):
                raise BridgeError("bad_input", "The order field must list every file once.")
            order = mapped
        if len(order) > LIMITS["max_frames"]:
            raise BridgeError("too_large", "Too many frames for one input.")
    sha = hashlib.sha256()
    for n in order:
        with open(os.path.join(tmp, n), "rb") as fh:
            for chunk in iter(lambda: fh.read(CHUNK), b""):
                sha.update(chunk)
    fps = None
    if fields.get("fps"):
        try:
            fps = float(fields["fps"])
        except ValueError:
            raise BridgeError("bad_input", "fps must be a number.")
    first_frame = 0
    if fields.get("first_frame"):
        try:
            first_frame = int(fields["first_frame"])
        except ValueError:
            raise BridgeError("bad_input", "first_frame must be an integer.")
    elif kind == "sequence":
        first_frame = _first_number(order)
    if kind == "movie":
        width, height, frames, mfps = _probe_movie(os.path.join(tmp, order[0]))
        if width is None:
            raise BridgeError("bad_input", "The movie could not be read.")
        if frames and frames > LIMITS["max_frames"]:
            raise BridgeError("too_large", "Too many frames for one input.")
        fps = fps or mfps
    else:
        width, height = _probe_still(os.path.join(tmp, order[0]))
        if width is None:
            raise BridgeError("bad_input", "The image could not be read.")
        frames = len(order)
    meta = {
        "id": input_id, "kind": kind, "files": order, "frames": frames,
        "width": width, "height": height, "fps": fps, "first_frame": first_frame,
        "bytes": total, "sha256": sha.hexdigest(), "created": now_iso(),
    }
    with open(os.path.join(tmp, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    return meta


def delete_input(input_id):
    try:
        path = _input_dir(input_id)
    except ValueError:
        raise BridgeError("not_found", "There is no input with that id.")
    from .jobs import inputs_in_use
    if input_id in inputs_in_use():
        raise BridgeError("busy", "A queued or running job uses this input.", status=409)
    shutil.rmtree(path)
    return True
