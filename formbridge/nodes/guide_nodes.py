import json
import os

import numpy as np
import torch
from comfy_api.latest import io

from ..lib import colour, plateio
from ..lib import matte as lib


def _parse_keys(text):
    data = json.loads(text) if text and text.strip() else []
    if not isinstance(data, list):
        raise ValueError("keyframes must be a JSON list")
    keys = []
    for item in data:
        if not isinstance(item, dict) or "frame" not in item:
            raise ValueError("each keyframe needs frame and input_id")
        iid = item.get("input_id", item.get("input"))
        if not isinstance(iid, str) or not iid:
            raise ValueError("each keyframe needs frame and input_id")
        keys.append((int(item["frame"]), iid))
    return keys


def _key_path(input_id):
    from ..server.inputs import resolve_input
    info = resolve_input(input_id)
    paths = info.get("paths") or []
    if not paths:
        raise ValueError("keyframe input has no file: " + input_id)
    return paths[0]


def _load_rgb(path):
    arr, spec = plateio.load_plate({"kind": "still", "paths": [path]})
    out, _peak = colour.to_model(arr, "builtin", "auto", spec["colour_space"])
    return torch.from_numpy(np.ascontiguousarray(out[0], dtype=np.float32))


class KeyframeGuide(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_KeyframeGuide",
            display_name="FormBridge KeyframeGuide",
            category="FormBridge",
            description="Builds a guide clip: black frames with each painted keyframe placed at its frame, plus a mask marking the keyframe frames.",
            inputs=[
                io.Int.Input("frames", default=121, min=1, max=4096),
                io.Int.Input("width", default=960, min=64, max=8192, step=8),
                io.Int.Input("height", default=512, min=64, max=8192, step=8),
                io.String.Input("keyframes", default="[]", multiline=True),
            ],
            outputs=[
                io.Image.Output("guide"),
                io.Mask.Output("keyframe_mask"),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, frames, width, height, keyframes):
        stamp = [frames, width, height, keyframes]
        try:
            for _, iid in _parse_keys(keyframes):
                p = _key_path(iid)
                stamp.append((p, os.path.getmtime(p)))
        except Exception as e:
            stamp.append(str(e))
        return json.dumps(stamp, default=str)

    @classmethod
    def execute(cls, frames, width, height, keyframes) -> io.NodeOutput:
        keys = [(f, _load_rgb(_key_path(iid))) for f, iid in _parse_keys(keyframes)]
        guide, km = lib.keyframe_guide(frames, width, height, keys)
        return io.NodeOutput(guide, km)


NODES = [KeyframeGuide]
