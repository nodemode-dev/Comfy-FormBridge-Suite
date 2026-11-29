import numpy as np
import torch
from comfy_api.latest import io

from ..lib import colour
from ..types import PLATE


class ColourConvert(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_ColourConvert",
            display_name="FormBridge ColourConvert",
            category="FormBridge",
            description="Converts between the file colour space and the sRGB space models expect, tone-mapping values above 1 by the batch peak and restoring them on the way back.",
            inputs=[
                io.Image.Input("images"),
                io.Combo.Input("mode", options=["to_model", "from_model"], default="to_model"),
                io.String.Input("colour_space", default="auto"),
                io.String.Input("config", default="builtin"),
                PLATE.Input("plate", optional=True),
                io.Float.Input("peak", optional=True, force_input=True),
            ],
            outputs=[
                io.Image.Output(display_name="images"),
                io.Float.Output(display_name="peak"),
            ],
        )

    @classmethod
    def execute(cls, images, mode="to_model", colour_space="auto", config="builtin", plate=None, peak=None):
        arr = images.detach().cpu().float().numpy()
        guess = plate.get("colour_space") if plate else None
        if mode == "from_model":
            out, used = colour.from_model(arr, config, colour_space, guess, peak if peak else 1.0)
        else:
            out, used = colour.to_model(arr, config, colour_space, guess)
        return io.NodeOutput(torch.from_numpy(np.ascontiguousarray(out, dtype=np.float32)), float(used))


class HDRLevelMatch(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_HDRLevelMatch",
            display_name="FormBridge HDRLevelMatch",
            category="FormBridge",
            description="Scales an HDR shot by one gain so its mid-tones match the linearised reference.",
            inputs=[io.Image.Input("hdr"), io.Image.Input("reference")],
            outputs=[io.Image.Output(display_name="images")],
        )

    @classmethod
    def execute(cls, hdr, reference):
        h = hdr.detach().cpu().float().numpy()
        r = reference.detach().cpu().float().numpy()
        out, _gain, _n = colour.level_match(h, r)
        return io.NodeOutput(torch.from_numpy(np.ascontiguousarray(out, dtype=np.float32)))


NODES = [ColourConvert, HDRLevelMatch]
