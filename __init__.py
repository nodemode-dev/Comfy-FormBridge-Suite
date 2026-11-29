import logging

from comfy_api.latest import ComfyExtension, io

from .formbridge import VERSION
from .formbridge.nodes import ALL_NODES

try:
    from .formbridge.server import register as _register_server
    _register_server()
except Exception as exc:
    logging.exception("FormBridge: routes failed to register: %s", exc)


class FormBridgeExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return list(ALL_NODES)


async def comfy_entrypoint() -> FormBridgeExtension:
    return FormBridgeExtension()


__all__ = ["comfy_entrypoint", "VERSION"]
