import glob
import json
import os

from .common import BridgeError, log

WORKFLOW_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "workflows")

_cache = {"sig": None, "items": {}}

PUBLIC_SLOT_KEYS = ("name", "type", "required", "default", "min", "max", "step", "choices", "description")


def _signature():
    files = sorted(glob.glob(os.path.join(WORKFLOW_DIR, "*.json")))
    return tuple((f, os.path.getmtime(f)) for f in files)


def load_all():
    sig = _signature()
    if sig != _cache["sig"]:
        items = {}
        for path, _ in sig:
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    wf = json.load(fh)
                items[wf["id"]] = wf
            except Exception as exc:
                log.error("FormBridge: workflow %s failed to load: %s", os.path.basename(path), exc)
        _cache["items"] = items
        _cache["sig"] = sig
    return _cache["items"]


def get(workflow_id):
    wf = load_all().get(workflow_id)
    if wf is None:
        raise BridgeError("not_found", "There is no workflow with that id.")
    return wf


def resolve_default(default, profile):
    if isinstance(default, dict) and set(default.keys()) <= {"small", "medium", "large"} and default:
        if profile in default:
            return default[profile]
        for key in ("small", "medium", "large"):
            if key in default:
                return default[key]
    return default


def public(wf, profile="small"):
    slots = []
    for slot in wf.get("slots", []):
        entry = {k: slot.get(k) for k in PUBLIC_SLOT_KEYS if k in slot}
        entry.setdefault("required", False)
        entry["default"] = resolve_default(slot.get("default"), profile)
        slots.append(entry)
    needs = wf.get("needs", {}) or {}
    return {
        "id": wf.get("id"),
        "version": wf.get("version", 1),
        "title": wf.get("title", ""),
        "task": wf.get("task", ""),
        "description": wf.get("description", ""),
        "media": wf.get("media", ""),
        "slots": slots,
        "outputs": [{"name": o.get("name"), "kind": o.get("kind"), "description": o.get("description", "")} for o in wf.get("outputs", [])],
        "needs": {
            "nodes": list(needs.get("nodes", [])),
            "packs": list(needs.get("packs", [])),
            "models": [dict(m) for m in needs.get("models", [])],
        },
    }
