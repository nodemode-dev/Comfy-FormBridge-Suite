from .inputs import resolve_input

_done = {"value": False}


def register():
    if _done["value"]:
        return
    from server import PromptServer
    from . import events, jobs
    from .routes import add_routes
    add_routes(PromptServer.instance.routes)
    events.ensure_hook()
    jobs.ensure_monitor()
    _done["value"] = True


__all__ = ["register", "resolve_input"]
