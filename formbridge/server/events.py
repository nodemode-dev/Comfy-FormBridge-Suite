import base64
import io
import threading
import time

_state = {"jobs_by_prompt": {}, "installed": None, "last_preview": {}}
_lock = threading.Lock()
PREVIEW_INTERVAL = 0.25


def track(prompt_id, job_id, client_id):
    with _lock:
        _state["jobs_by_prompt"][prompt_id] = (job_id, client_id)


def untrack(prompt_id):
    with _lock:
        entry = _state["jobs_by_prompt"].pop(prompt_id, None)
        if entry is not None:
            _state["last_preview"].pop(entry[0], None)


def send(event, data, client_id):
    try:
        from server import PromptServer
        PromptServer.instance.send_sync(event, data, client_id or None)
    except Exception:
        pass


def _encode(preview):
    try:
        img = preview[1] if isinstance(preview, (tuple, list)) else preview
        if not hasattr(img, "resize"):
            return None
        img = img.convert("RGB")
        w, h = img.size
        scale = min(1.0, 512.0 / max(w, h))
        if scale < 1.0:
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return img.size, base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None


def _current_prompt_id(prompt_id):
    if prompt_id is not None:
        return prompt_id
    try:
        from comfy_execution.utils import get_executing_context
        ctx = get_executing_context()
        if ctx is not None:
            return ctx.prompt_id
    except Exception:
        pass
    try:
        from server import PromptServer
        return PromptServer.instance.last_prompt_id
    except Exception:
        return None


def _node_id(node_id):
    if node_id is not None:
        return node_id
    try:
        from comfy_execution.utils import get_executing_context
        ctx = get_executing_context()
        if ctx is not None:
            return ctx.node_id
    except Exception:
        pass
    return None


def _make_hook(inner):
    def hook(value, total, preview_image, prompt_id=None, node_id=None):
        try:
            pid = _current_prompt_id(prompt_id)
            with _lock:
                entry = _state["jobs_by_prompt"].get(pid)
            if entry is not None:
                job_id, client_id = entry
                node = _node_id(node_id)
                on_progress(job_id, value, total, node)
                send("formbridge.progress", {"job": job_id, "value": value, "max": total, "node": node}, client_id)
                if preview_image is not None:
                    now = time.monotonic()
                    if now - _state["last_preview"].get(job_id, 0.0) >= PREVIEW_INTERVAL:
                        enc = _encode(preview_image)
                        if enc is not None:
                            _state["last_preview"][job_id] = now
                            (w, h), data = enc
                            send("formbridge.preview", {"job": job_id, "step": value, "steps": total, "mime": "image/jpeg", "width": w, "height": h, "image": data}, client_id)
        except Exception:
            pass
        if inner is not None:
            return inner(value, total, preview_image, prompt_id=prompt_id, node_id=node_id)
    hook._formbridge = True
    return hook


def on_progress(job_id, value, total, node):
    pass


def ensure_hook():
    try:
        import comfy.utils
    except Exception:
        return False
    current = comfy.utils.PROGRESS_BAR_HOOK
    if current is not None and getattr(current, "_formbridge", False):
        return True
    comfy.utils.set_progress_bar_global_hook(_make_hook(current))
    return True
