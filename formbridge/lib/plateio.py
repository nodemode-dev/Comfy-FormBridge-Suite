import os
import re
from fractions import Fraction

import numpy as np

STILL_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".exr"}
MOVIE_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
SWS_MATRIX = {1: 1, 4: 4, 5: 5, 6: 5, 7: 7, 9: 9, 10: 9}

CHROMATICITIES = {
    "AP0": (0.7347, 0.2653, 0.0, 1.0, 0.0001, -0.077, 0.32168, 0.33767),
    "AP1": (0.713, 0.293, 0.165, 0.83, 0.128, 0.044, 0.32168, 0.33767),
    "Rec.2020": (0.708, 0.292, 0.17, 0.797, 0.131, 0.046, 0.3127, 0.329),
    "P3-D65": (0.68, 0.32, 0.265, 0.69, 0.15, 0.06, 0.3127, 0.329),
    "Rec.709": (0.64, 0.33, 0.3, 0.6, 0.15, 0.06, 0.3127, 0.329),
}

CHROMA_GUESS = {
    "AP0": "linear ACES2065-1",
    "AP1": "linear ACEScg",
    "Rec.2020": "linear Rec.2020",
    "P3-D65": "linear P3-D65",
    "Rec.709": "linear",
}

_DIGITS = re.compile(r"(\d+)(?!.*\d)")


def frame_number(name):
    m = _DIGITS.search(os.path.splitext(os.path.basename(name))[0])
    return int(m.group(1)) if m else None


def sequence_numbers(names):
    groups = [re.findall(r"\d+", os.path.splitext(os.path.basename(n))[0]) for n in names]
    last = [int(g[-1]) if g else None for g in groups]
    present = [n for n in last if n is not None]
    if len(set(present)) == len(present):
        return last
    for k in range(2, min(len(g) for g in groups) + 1):
        column = [int(g[-k]) for g in groups]
        if len(set(column)) == len(column):
            return column
    return [None] * len(names)


def source_bits(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".png", ".tif", ".tiff"):
        return 8
    try:
        import av
        with av.open(path) as c:
            fmt = c.streams.video[0].codec_context.pix_fmt or ""
    except Exception:
        return 8
    return 16 if any(t in fmt for t in ("16", "32", "48", "64")) else 8


def pad_8n1(n):
    if n <= 1:
        return 1
    return ((n - 1 + 7) // 8) * 8 + 1


def match_chromaticities(chroma, tol=0.002):
    if not chroma or len(chroma) != 8:
        return None
    for name, ref in CHROMATICITIES.items():
        if (abs(chroma[0] - ref[0]) <= tol and abs(chroma[1] - ref[1]) <= tol
                and abs(chroma[6] - ref[6]) <= tol and abs(chroma[7] - ref[7]) <= tol):
            return name
    return None


def exr_header(path):
    import OpenEXR
    with OpenEXR.File(path) as f:
        h = f.header()
        fps = h.get("framesPerSecond")
        chroma = h.get("chromaticities")
    return {
        "fps": float(fps) if fps is not None else None,
        "chromaticities": tuple(float(v) for v in chroma) if chroma is not None else None,
    }


def _read_exr(path):
    import OpenEXR
    with OpenEXR.File(path) as f:
        ch = f.channels()
        if "RGB" in ch:
            px = ch["RGB"].pixels
        elif "RGBA" in ch:
            px = ch["RGBA"].pixels[..., :3]
        else:
            keys = [k for k in ("R", "G", "B") if k in ch]
            if not keys:
                keys = [next(iter(ch))]
            planes = [ch[k].pixels for k in keys]
            while len(planes) < 3:
                planes.append(planes[-1])
            px = np.stack(planes[:3], axis=-1)
        if px.ndim == 2:
            px = np.repeat(px[..., None], 3, axis=-1)
        if px.shape[-1] == 1:
            px = np.repeat(px, 3, axis=-1)
        return np.ascontiguousarray(px.astype(np.float32))


def _pil_to_float(img):
    from PIL import ImageOps
    img = ImageOps.exif_transpose(img)
    mode = img.mode
    if mode in ("I;16", "I;16B", "I;16L", "I"):
        a = np.asarray(img, dtype=np.float32)
        scale = 65535.0 if mode.startswith("I;16") or a.max() > 255 else 255.0
        a = a / scale
        return np.repeat(a[..., None], 3, axis=-1)
    if mode == "F":
        a = np.asarray(img, dtype=np.float32)
        return np.repeat(a[..., None], 3, axis=-1)
    return np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0


def _read_rgb48(path):
    import av
    with av.open(path) as c:
        for fr in c.decode(video=0):
            if fr.format.name in ("rgb48be", "rgb48le", "rgba64be", "rgba64le", "gray16be", "gray16le"):
                a = fr.to_ndarray(format="rgb48le")
                return a.astype(np.float32) / 65535.0
            return None
    return None


def read_still(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".exr":
        return _read_exr(path)
    from PIL import Image
    with Image.open(path) as img:
        return _pil_to_float(img)


def read_still_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".png", ".tif", ".tiff"):
        try:
            import av
            with av.open(path) as c:
                stream = c.streams.video[0]
                fmt = stream.codec_context.pix_fmt or ""
            if "48" in fmt or "64" in fmt:
                a = _read_rgb48(path)
                if a is not None:
                    return a
        except Exception:
            pass
    return read_still(path)


def probe_movie(path):
    import av
    with av.open(path) as c:
        s = c.streams.video[0]
        rate = s.average_rate or s.guessed_rate or Fraction(24)
        frames = s.frames or 0
        if not frames and s.duration and s.time_base:
            frames = int(round(float(s.duration * s.time_base) * float(rate)))
        return {"fps": float(rate), "width": s.codec_context.width,
                "height": s.codec_context.height, "frames": int(frames),
                "bits": 16 if s.codec_context.format and s.codec_context.format.components[0].bits > 8 else 8,
                "transfer": int(getattr(s.codec_context, "color_trc", 2) or 2)}


def read_movie(path, start=0, count=0):
    import av
    out = []
    with av.open(path) as c:
        s = c.streams.video[0]
        s.thread_type = "AUTO"
        for i, fr in enumerate(c.decode(s)):
            if i < start:
                continue
            matrix = {}
            if not fr.format.is_rgb:
                matrix["src_colorspace"] = SWS_MATRIX.get(int(fr.colorspace), 1 if fr.height >= 720 else 5)
                matrix["dst_colorspace"] = 5
            if fr.format.components[0].bits > 8:
                out.append(fr.to_ndarray(format="rgb48le", **matrix).astype(np.float32) / 65535.0)
            else:
                out.append(fr.to_ndarray(format="rgb24", **matrix).astype(np.float32) / 255.0)
            if count and len(out) >= count:
                break
    return out


def colour_guess(kind, ext, chroma=None, transfer=None):
    if ext == ".exr":
        m = match_chromaticities(chroma)
        return CHROMA_GUESS.get(m, "linear")
    if kind == "movie" and transfer is not None:
        if transfer == 16:
            return "HDR PQ"
        if transfer == 18:
            return "HDR"
        if transfer == 8:
            return "linear"
    return "sRGB"


def load_plate(info, start=0, max_frames=0, pad=False):
    kind = info["kind"]
    paths = list(info["paths"])
    first = int(info.get("first_frame") or 0)
    fps = info.get("fps")
    chroma = None
    transfer = None
    ext = os.path.splitext(paths[0])[1].lower() if paths else ""
    if kind == "movie":
        meta = probe_movie(paths[0])
        transfer = meta["transfer"]
        bits = meta["bits"]
        if not fps:
            fps = meta["fps"]
        frames = read_movie(paths[0], start, max_frames)
        numbers = [first + start + i for i in range(len(frames))]
    else:
        if kind == "still":
            paths = paths[:1]
            start = 0
        sel = paths[start:]
        if max_frames:
            sel = sel[:max_frames]
        if not sel:
            raise ValueError("The start frame is past the end of the input.")
        frames = [read_still_any(p) for p in sel]
        if ext == ".exr":
            hd = exr_header(sel[0])
            chroma = hd["chromaticities"]
            if not fps and hd["fps"]:
                fps = hd["fps"]
        bits = source_bits(sel[0])
        named = sequence_numbers(info["paths"])[start:] if kind == "sequence" else []
        numbers = []
        for i in range(len(sel)):
            n = named[i] if named else None
            numbers.append(n if n is not None else first + start + i)
    if not frames:
        raise ValueError("The input holds no frames.")
    h, w = frames[0].shape[:2]
    for i, f in enumerate(frames):
        if f.shape[:2] != (h, w):
            raise ValueError("Frame %d has a different size from the first frame." % numbers[i])
    real = len(frames)
    if pad:
        target = pad_8n1(real)
        frames = frames + [frames[-1]] * (target - real)
    arr = np.stack(frames, axis=0)
    spec = {
        "kind": kind,
        "ext": ext,
        "bits": bits,
        "width": int(w),
        "height": int(h),
        "frames": real,
        "fps": float(fps) if fps else None,
        "first_frame": numbers[0],
        "numbers": numbers,
        "chromaticities": list(chroma) if chroma else None,
        "colour_space": colour_guess(kind, ext, chroma, transfer),
    }
    return arr, spec


def to_uint8(a):
    return (np.clip(a, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def to_uint16(a):
    return (np.clip(a, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16)


def write_png(path, rgb, bits=8):
    import av
    h, w = rgb.shape[:2]
    if bits == 16:
        data = to_uint16(rgb).astype("<u2")
        fmt = "rgb48le"
        pix = "rgb48be"
    else:
        data = to_uint8(rgb)
        fmt = "rgb24"
        pix = "rgb24"
    fr = av.VideoFrame.from_ndarray(np.ascontiguousarray(data), format=fmt)
    ctx = av.CodecContext.create("png", "w")
    ctx.width = w
    ctx.height = h
    ctx.pix_fmt = pix
    ctx.options = {"compression_level": "1"}
    if fr.format.name != pix:
        fr = fr.reformat(format=pix)
    packets = list(ctx.encode(fr)) + list(ctx.encode(None))
    with open(path, "wb") as fh:
        for p in packets:
            fh.write(bytes(p))


def write_grey16(path, mask):
    from PIL import Image
    data = to_uint16(mask)
    Image.fromarray(data).save(path, compress_level=1)


def write_exr(path, rgb, fps=None, chromaticities=None):
    import OpenEXR
    a = np.nan_to_num(rgb.astype(np.float32), nan=0.0, posinf=65504.0, neginf=-65504.0)
    a = np.clip(a, -65504.0, 65504.0).astype(np.float16)
    header = {"compression": OpenEXR.PIZ_COMPRESSION, "type": OpenEXR.scanlineimage}
    if fps:
        header["framesPerSecond"] = Fraction(fps).limit_denominator(1001)
    if chromaticities and len(chromaticities) == 8:
        header["chromaticities"] = tuple(float(v) for v in chromaticities)
    with OpenEXR.File(header, {"RGB": np.ascontiguousarray(a)}) as f:
        f.write(path)


def write_mp4(path, frames, fps=24.0, crf=18):
    import av
    n, h, w = frames.shape[:3]
    eh, ew = h + (h % 2), w + (w % 2)
    rate = Fraction(fps).limit_denominator(1001)
    with av.open(path, "w") as c:
        s = c.add_stream("libx264", rate=rate)
        s.width = ew
        s.height = eh
        s.pix_fmt = "yuv420p"
        s.options = {"crf": str(int(crf)),
                     "x264-params": "colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off"}
        cc = s.codec_context
        cc.colorspace = 1
        cc.color_primaries = 1
        cc.color_trc = 1
        cc.color_range = 1
        for i in range(n):
            f8 = to_uint8(frames[i])
            if (eh, ew) != (h, w):
                f8 = np.pad(f8, ((0, eh - h), (0, ew - w), (0, 0)), mode="edge")
            fr = av.VideoFrame.from_ndarray(np.ascontiguousarray(f8), format="rgb24")
            fr = fr.reformat(format="yuv420p", dst_colorspace=1)
            for p in s.encode(fr):
                c.mux(p)
        for p in s.encode(None):
            c.mux(p)
    return ew, eh
