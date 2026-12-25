import os
import re

import numpy as np
import torch
from comfy_api.latest import io

from ..lib import colour, plateio
from ..types import PLATE

DEFAULT_SUBFOLDER = "formbridge/manual"
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _clean_name(name, fallback):
    n = _SAFE.sub("_", (name or "").strip()).strip("._")
    return n or fallback


def _out_dir(subfolder, output_name):
    import folder_paths
    root = os.path.realpath(folder_paths.get_output_directory())
    sub = (subfolder or DEFAULT_SUBFOLDER).replace("\\", "/").strip("/")
    parts = [p for p in sub.split("/") if p not in ("", ".")]
    if not parts or parts[0] != "formbridge" or ".." in parts:
        raise ValueError("The subfolder must stay inside formbridge/ in the output folder.")
    target = os.path.join(root, *parts, output_name)
    probe = root
    for p in parts + [output_name]:
        probe = os.path.join(probe, p)
        if os.path.islink(probe):
            raise ValueError("The output path holds a link, which is refused.")
    if os.path.commonpath([root, os.path.realpath(target)]) != root:
        raise ValueError("The output path leaves the output folder.")
    os.makedirs(target, exist_ok=True)
    return root, target


def _rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _np(t):
    return t.detach().cpu().float().numpy()


def _numbers(n, plate, first_frame):
    if plate and plate.get("numbers") and not first_frame:
        nums = list(plate["numbers"])
        step = nums[1] - nums[0] if len(nums) > 1 else 1
        while len(nums) < n:
            nums.append(nums[-1] + max(step, 1))
        return nums[:n]
    return [int(first_frame) + i for i in range(n)]


def _fbo(entry):
    return {"formbridge_outputs": [entry]}


def _out_inputs():
    return [
        io.String.Input("output_name", default="out"),
        io.String.Input("subfolder", default=DEFAULT_SUBFOLDER),
    ]


class PlateIn(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_PlateIn",
            display_name="FormBridge PlateIn",
            category="FormBridge",
            description="Reads an uploaded still, frame sequence or movie as an image batch, keeping float values.",
            inputs=[
                io.String.Input("input_id", default=""),
                io.Int.Input("max_frames", default=0, min=0, max=100000),
                io.Int.Input("start_frame", default=0, min=0, max=100000),
                io.Boolean.Input("pad_8n1", default=False),
            ],
            outputs=[
                io.Image.Output(display_name="images"),
                PLATE.Output(display_name="plate"),
                io.Int.Output(display_name="frames"),
                io.Float.Output(display_name="fps"),
                io.Int.Output(display_name="width"),
                io.Int.Output(display_name="height"),
            ],
        )

    @classmethod
    def execute(cls, input_id, max_frames=0, start_frame=0, pad_8n1=False):
        from ..server.inputs import resolve_input
        info = resolve_input(input_id)
        arr, spec = plateio.load_plate(info, start_frame, max_frames, pad_8n1)
        spec["input_id"] = input_id
        images = torch.from_numpy(arr)
        return io.NodeOutput(images, spec, spec["frames"], float(spec["fps"] or 24.0),
                             spec["width"], spec["height"])


class MaskIn(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_MaskIn",
            display_name="FormBridge MaskIn",
            category="FormBridge",
            description="Reads an uploaded mask as luminance from 0 to 1.",
            inputs=[io.String.Input("input_id", default="")],
            outputs=[io.Mask.Output(display_name="mask")],
        )

    @classmethod
    def execute(cls, input_id):
        from ..server.inputs import resolve_input
        info = resolve_input(input_id)
        arr, _ = plateio.load_plate(info)
        m = np.clip(arr[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32), 0.0, 1.0)
        return io.NodeOutput(torch.from_numpy(np.ascontiguousarray(m, dtype=np.float32)))


class FramesOut(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_FramesOut",
            display_name="FormBridge FramesOut",
            category="FormBridge",
            description="Writes numbered frames as 8-bit PNG, 16-bit PNG or half-float EXR. auto follows the plate's source.",
            is_output_node=True,
            inputs=[io.Image.Input("images")] + _out_inputs() + [
                io.Combo.Input("format", options=["png", "png16", "exr", "auto", "auto16"], default="png"),
                PLATE.Input("plate", optional=True),
                io.Int.Input("first_frame", default=0, min=0, max=10000000),
            ],
            outputs=[],
        )

    @classmethod
    def execute(cls, images, output_name, subfolder, format="png", plate=None, first_frame=0):
        name = _clean_name(output_name, "out")
        root, target = _out_dir(subfolder, name)
        arr = _np(images)
        n, h, w = arr.shape[:3]
        if plate and plate.get("frames") and n > plate["frames"] and plate.get("kind") != "still":
            n = plate["frames"]
        nums = _numbers(n, plate, first_frame)
        if format in ("auto", "auto16"):
            if plate and plate.get("ext") == ".exr":
                format = "exr"
            elif format == "auto16" or (plate and plate.get("bits", 8) > 8):
                format = "png16"
            else:
                format = "png"
        ext = ".exr" if format == "exr" else ".png"
        fps = plate.get("fps") if plate else None
        chroma = plate.get("chromaticities") if plate else None
        files = []
        for i in range(n):
            path = os.path.join(target, "%s.%04d%s" % (name, nums[i], ext))
            if format == "exr":
                plateio.write_exr(path, arr[i], fps, chroma)
            else:
                plateio.write_png(path, arr[i], 16 if format == "png16" else 8)
            files.append(_rel(root, path))
        entry = {"name": name, "kind": "image" if n == 1 else "frames", "files": files,
                 "width": int(w), "height": int(h), "frames": n, "fps": fps,
                 "numbers": nums}
        return io.NodeOutput(ui=_fbo(entry))


class MaskOut(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_MaskOut",
            display_name="FormBridge MaskOut",
            category="FormBridge",
            description="Writes a mask batch as 16-bit grey PNG frames.",
            is_output_node=True,
            inputs=[io.Mask.Input("mask")] + _out_inputs(),
            outputs=[],
        )

    @classmethod
    def execute(cls, mask, output_name, subfolder):
        name = _clean_name(output_name, "matte")
        root, target = _out_dir(subfolder, name)
        m = _np(mask)
        if m.ndim == 2:
            m = m[None]
        files = []
        for i in range(m.shape[0]):
            path = os.path.join(target, "%s.%04d.png" % (name, i))
            plateio.write_grey16(path, m[i])
            files.append(_rel(root, path))
        entry = {"name": name, "kind": "matte", "files": files, "width": int(m.shape[2]),
                 "height": int(m.shape[1]), "frames": int(m.shape[0]), "fps": None}
        return io.NodeOutput(ui=_fbo(entry))


class MovieOut(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_MovieOut",
            display_name="FormBridge MovieOut",
            category="FormBridge",
            description="Writes an H.264 MP4 movie.",
            is_output_node=True,
            inputs=[io.Image.Input("images")] + _out_inputs() + [
                io.Float.Input("fps", default=24.0, min=1.0, max=240.0, step=0.001),
                io.Int.Input("crf", default=18, min=0, max=51),
                PLATE.Input("plate", optional=True),
            ],
            outputs=[],
        )

    @classmethod
    def execute(cls, images, output_name, subfolder, fps=24.0, crf=18, plate=None):
        name = _clean_name(output_name, "movie")
        root, target = _out_dir(subfolder, name)
        arr = _np(images)
        if plate and plate.get("kind") != "still":
            if plate.get("frames") and arr.shape[0] > plate["frames"]:
                arr = arr[:plate["frames"]]
            if plate.get("fps"):
                fps = float(plate["fps"])
        if plate and str(plate.get("colour_space", "")).startswith("linear"):
            arr = colour.to_display(arr, plate["colour_space"])
        path = os.path.join(target, name + ".mp4")
        w, h = plateio.write_mp4(path, arr, fps, crf)
        entry = {"name": name, "kind": "movie", "files": [_rel(root, path)], "width": w,
                 "height": h, "frames": int(arr.shape[0]), "fps": float(fps)}
        return io.NodeOutput(ui=_fbo(entry))


class TextOut(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_TextOut",
            display_name="FormBridge TextOut",
            category="FormBridge",
            description="Writes text to a file and returns it.",
            is_output_node=True,
            inputs=[io.String.Input("text", force_input=True)] + _out_inputs(),
            outputs=[],
        )

    @classmethod
    def execute(cls, text, output_name, subfolder):
        name = _clean_name(output_name, "text")
        root, target = _out_dir(subfolder, name)
        path = os.path.join(target, name + ".txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text or "")
        entry = {"name": name, "kind": "text", "files": [_rel(root, path)], "width": 0,
                 "height": 0, "frames": 0, "fps": None, "text": text or ""}
        return io.NodeOutput(ui=_fbo(entry))


NODES = [PlateIn, MaskIn, FramesOut, MaskOut, MovieOut, TextOut]
