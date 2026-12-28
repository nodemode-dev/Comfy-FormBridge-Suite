import os
from functools import lru_cache

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
PEAK_EPS = 1.0001
DEFAULT_BUILTIN = "studio-config-latest"

MODEL_NAMES = ("sRGB Encoded Rec.709 (sRGB)", "srgb_tx", "srgb_texture", "sRGB - Texture",
               "Utility - sRGB - Texture", "Input - Generic - sRGB - Texture")
LINEAR_NAMES = ("Linear Rec.709 (sRGB)", "lin_rec709", "lin_srgb", "Utility - Linear - sRGB")

FAMILIAR = {
    "srgb": MODEL_NAMES,
    "linear": LINEAR_NAMES,
    "linear acescg": ("ACEScg", "lin_ap1"),
    "linear aces2065-1": ("ACES2065-1", "lin_ap0"),
    "linear rec.2020": ("Linear Rec.2020", "lin_rec2020"),
    "linear p3-d65": ("Linear P3-D65", "lin_p3d65"),
    "hdr acescct": ("ACEScct", "acescct_ap1"),
    "hdr logc3": ("ARRI LogC3 (EI800)", "arri_logc3_ei800"),
    "hdr pq": ("Rec.2100-PQ - Display", "rec2100_pq_display"),
    "hdr": ("Rec.2100-HLG - Display", "rec2100_hlg_display"),
}


def builtin_names():
    import PyOpenColorIO as ocio
    names = [n for n, *_ in ocio.BuiltinConfigRegistry().getBuiltinConfigs()]
    return ["studio-config-latest", "cg-config-latest"] + names


def config_uri(name):
    name = (name or "builtin").strip()
    if name in ("", "builtin"):
        return "ocio://" + DEFAULT_BUILTIN
    if name == "$OCIO":
        path = os.environ.get("OCIO")
        if not path:
            raise ValueError("The OCIO environment variable is not set.")
        return path
    if name.startswith("ocio://"):
        name = name[len("ocio://"):]
    if name not in builtin_names():
        raise ValueError("Unknown colour config %r; use builtin, $OCIO or a built-in config name." % name)
    return "ocio://" + name


@lru_cache(maxsize=8)
def _config(uri):
    import PyOpenColorIO as ocio
    return ocio.Config.CreateFromFile(uri)


def get_config(name):
    return _config(config_uri(name))


def find_space(cfg, candidates):
    for c in candidates:
        cs = cfg.getColorSpace(c)
        if cs is not None:
            return cs.getName()
    return None


def model_space(cfg):
    name = find_space(cfg, MODEL_NAMES)
    if name is None:
        for role in ("texture_paint", "color_picking"):
            if cfg.hasRole(role):
                return cfg.getRoleColorSpace(role)
        raise ValueError("The colour config has no sRGB-encoded Rec.709 space.")
    return name


def linear_space(cfg):
    return find_space(cfg, LINEAR_NAMES)


def resolve_space(cfg, name, guess=None):
    name = (name or "auto").strip()
    if name.lower() == "auto":
        name = guess or "sRGB"
    fam = FAMILIAR.get(name.lower())
    if fam:
        hit = find_space(cfg, fam)
        if hit:
            return hit
        if name.lower().startswith("linear") and cfg.hasRole("scene_linear"):
            return cfg.getRoleColorSpace("scene_linear")
    cs = cfg.getColorSpace(name)
    if cs is not None:
        return cs.getName()
    if cfg.hasRole(name):
        return cfg.getRoleColorSpace(name)
    raise ValueError("Unknown colour space %r in this config." % name)


@lru_cache(maxsize=64)
def _cpu(uri, src, dst):
    cfg = _config(uri)
    return cfg.getProcessor(src, dst).getDefaultCPUProcessor()


def ocio_apply(frames, uri, src, dst):
    if src == dst:
        return frames
    import PyOpenColorIO as ocio
    cpu = _cpu(uri, src, dst)
    out = np.ascontiguousarray(frames[..., :3], dtype=np.float32).copy()
    for i in range(out.shape[0]):
        f = out[i]
        cpu.apply(ocio.PackedImageDesc(f, f.shape[1], f.shape[0], 3))
    return out


def srgb_encode(x):
    a = np.abs(x)
    y = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1.0 / 2.4) - 0.055)
    return np.sign(x) * y


def srgb_decode(x):
    a = np.abs(x)
    y = np.where(a <= 0.04045, a / 12.92, np.power((a + 0.055) / 1.055, 2.4))
    return np.sign(x) * y


def luminance(rgb):
    return rgb[..., :3] @ LUMA


def batch_peak(lin):
    m = float(np.nanmax(luminance(lin))) if lin.size else 1.0
    return max(1.0, m if np.isfinite(m) else 1.0)


def tonemap(lin, peak):
    if peak <= PEAK_EPS:
        return lin
    L = luminance(lin)[..., None]
    Ls = np.maximum(L, 1e-8)
    Ld = Ls * (1.0 + Ls / (peak * peak)) / (1.0 + Ls)
    return np.where(L > 0, lin * (Ld / Ls), lin)


def untonemap(lin, peak):
    if peak <= PEAK_EPS:
        return lin
    Ld = np.clip(luminance(lin), 0.0, 1.0)[..., None]
    p2 = peak * peak
    L = 0.5 * p2 * ((Ld - 1.0) + np.sqrt((1.0 - Ld) ** 2 + 4.0 * Ld / p2))
    Lds = np.maximum(Ld, 1e-8)
    return np.where(Ld > 0, lin * (L / Lds), lin)


def gamut_compress(lin):
    L = luminance(lin)[..., None]
    lo = np.min(lin, axis=-1, keepdims=True)
    hi = np.max(lin, axis=-1, keepdims=True)
    s = np.ones_like(L)
    neg = lo < 0
    s = np.where(neg, np.clip(L / np.maximum(L - lo, 1e-8), 0.0, 1.0), s)
    over = hi > 1
    s = np.where(over, np.minimum(s, np.clip((1.0 - L) / np.maximum(hi - L, 1e-8), 0.0, 1.0)), s)
    out = L + (lin - L) * s
    return np.clip(out, 0.0, 1.0)


def to_model(frames, config="builtin", space="auto", guess=None):
    uri = config_uri(config)
    cfg = _config(uri)
    src = resolve_space(cfg, space, guess)
    model = model_space(cfg)
    lin_name = linear_space(cfg)
    if src == model:
        lin = srgb_decode(frames[..., :3].astype(np.float32))
    elif lin_name:
        lin = ocio_apply(frames, uri, src, lin_name)
    else:
        lin = srgb_decode(ocio_apply(frames, uri, src, model))
    peak = batch_peak(lin)
    out = srgb_encode(gamut_compress(tonemap(lin, peak)))
    return np.clip(out, 0.0, 1.0).astype(np.float32), peak


def from_model(frames, config="builtin", space="auto", guess=None, peak=1.0):
    uri = config_uri(config)
    cfg = _config(uri)
    dst = resolve_space(cfg, space, guess)
    model = model_space(cfg)
    lin_name = linear_space(cfg)
    peak = float(peak or 1.0)
    lin = srgb_decode(frames[..., :3].astype(np.float32))
    lin = untonemap(lin, peak)
    if dst == model:
        out = srgb_encode(lin)
    elif lin_name:
        out = ocio_apply(lin, uri, lin_name, dst)
    else:
        out = ocio_apply(srgb_encode(lin), uri, model, dst)
    return np.asarray(out, dtype=np.float32), peak


def to_display(frames, space):
    uri = config_uri("builtin")
    cfg = _config(uri)
    src = resolve_space(cfg, space)
    lin = ocio_apply(frames, uri, src, linear_space(cfg))
    return np.clip(srgb_encode(lin[..., :3]), 0.0, 1.0).astype(np.float32)


def level_match(hdr, reference, low=2.0 ** -6, high=2.0 ** -0.5, stride=8, min_samples=2048):
    ref_lin = srgb_decode(np.clip(reference[..., :3].astype(np.float32), 0.0, 1.0))
    n = min(hdr.shape[0], ref_lin.shape[0])
    if n * hdr.shape[1] * hdr.shape[2] < min_samples * stride * stride:
        stride = 1
    ratios = []
    for i in range(n):
        h = hdr[i, ..., :3].astype(np.float32)
        r = ref_lin[i]
        hh, hw = h.shape[:2]
        ys = np.arange(0, hh, stride)
        xs = np.arange(0, hw, stride)
        ry = np.minimum((ys * r.shape[0]) // hh, r.shape[0] - 1)
        rx = np.minimum((xs * r.shape[1]) // hw, r.shape[1] - 1)
        hl = luminance(h[np.ix_(ys, xs)])
        rl = luminance(r[np.ix_(ry, rx)])
        ok = np.isfinite(hl) & (hl > 6.1e-5) & (rl >= low) & (rl <= high)
        if ok.any():
            ratios.append(np.log2(rl[ok] / hl[ok]))
    if not ratios:
        return hdr, 1.0, 0
    allr = np.concatenate(ratios)
    if allr.size < min_samples:
        return hdr, 1.0, int(allr.size)
    gain = float(2.0 ** np.median(allr))
    out = hdr.astype(np.float32).copy()
    out[..., :3] = np.where(np.isfinite(out[..., :3]) & (out[..., :3] > 0), out[..., :3] * gain, 0.0)
    return out, gain, int(allr.size)
