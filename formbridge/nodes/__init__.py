import importlib
import logging

_MODULES = ("io_nodes", "colour_nodes", "matte_nodes", "guide_nodes")


def _load(name):
    try:
        module = importlib.import_module("." + name, __name__)
    except Exception as exc:
        logging.error("FormBridge: node module %s failed to load: %s", name, exc)
        return []
    return list(getattr(module, "NODES", []))


ALL_NODES = []
for _name in _MODULES:
    ALL_NODES += _load(_name)
