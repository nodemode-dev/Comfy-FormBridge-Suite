from .. import CONTRACT, MIN_COMFYUI, PACK_NAME, VERSION
from .common import LIMITS, comfyui_version, now_iso, version_tuple
from .readiness import node_classes, pack_present

COMPANION_PACKS = ("ltxvideo",)
MB = 1024 * 1024


def supported():
    return version_tuple(comfyui_version()) >= version_tuple(MIN_COMFYUI)


def device_info():
    name, vram, ram = "cpu", 0, 0
    try:
        import psutil
        ram = int(psutil.virtual_memory().total // MB)
    except Exception:
        pass
    try:
        import comfy.model_management as mm
        dev = mm.get_torch_device()
        name = mm.get_torch_device_name(dev)
        limit = getattr(mm, "cgroup_ram_limit", None)
        if limit:
            ram = min(ram or int(limit // MB), int(limit // MB))
        if getattr(dev, "type", "cpu") != "cpu":
            vram = int(mm.get_total_memory(dev) // MB)
    except Exception:
        pass
    return {"name": name, "vram_mb": vram, "ram_mb": ram}


def memory_profile(vram_mb):
    gb = vram_mb / 1024.0
    if gb >= 60:
        return "large"
    if gb >= 24:
        return "medium"
    return "small"


_profile = {"value": None}


def current_profile():
    if _profile["value"] is None:
        _profile["value"] = memory_profile(device_info()["vram_mb"])
    return _profile["value"]


def handshake():
    dev = device_info()
    ids = sorted(k for k in node_classes() if k.startswith("FormBridge_"))
    version = comfyui_version()
    return {
        "pack": {"name": PACK_NAME, "version": VERSION},
        "contract": [CONTRACT],
        "comfyui": {"version": version, "minimum": MIN_COMFYUI, "supported": supported()},
        "nodes": {"formbridge": ids, "packs": [{"name": p, "present": pack_present(p)} for p in COMPANION_PACKS]},
        "device": dev,
        "memory_profile": memory_profile(dev["vram_mb"]),
        "limits": dict(LIMITS),
        "time": now_iso(),
    }
