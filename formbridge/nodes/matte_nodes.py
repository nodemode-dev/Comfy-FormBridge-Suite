from comfy_api.latest import io

from ..lib import matte as lib


class MatteComposite(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_MatteComposite",
            display_name="FormBridge MatteComposite",
            category="FormBridge",
            description="Puts the shot over the plate through the matte. Where the matte is 0 the plate pixel is kept exactly.",
            inputs=[
                io.Image.Input("plate"),
                io.Image.Input("shot"),
                io.Mask.Input("matte"),
                io.Boolean.Input("keep_untouched", default=True),
            ],
            outputs=[
                io.Image.Output("composite"),
                io.Image.Output("layer"),
            ],
        )

    @classmethod
    def execute(cls, plate, shot, matte, keep_untouched=True) -> io.NodeOutput:
        comp, layer = lib.composite(plate, shot, matte, keep_untouched)
        return io.NodeOutput(comp, layer)


class FitFeather(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_FitFeather",
            display_name="FormBridge FitFeather",
            category="FormBridge",
            description="Fits a generated shot to the plate: small shift removal, seam colour match, grain match, and a grown, feathered, steadied matte.",
            inputs=[
                io.Image.Input("plate"),
                io.Image.Input("shot"),
                io.Mask.Input("matte"),
                io.Int.Input("grow", default=8, min=0, max=256),
                io.Int.Input("feather", default=12, min=0, max=256),
                io.Int.Input("steady", default=2, min=0, max=12),
                io.Boolean.Input("align", default=True),
                io.Boolean.Input("grain", default=True),
            ],
            outputs=[
                io.Image.Output("shot"),
                io.Mask.Output("matte"),
            ],
        )

    @classmethod
    def execute(cls, plate, shot, matte, grow=8, feather=12, steady=2, align=True, grain=True) -> io.NodeOutput:
        out, m = lib.fit(plate, shot, matte, grow, feather, steady, align, grain)
        return io.NodeOutput(out, m)


class MatteFollow(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="FormBridge_MatteFollow",
            display_name="FormBridge MatteFollow",
            category="FormBridge",
            description="Turns per-frame tracker masks into a steady matte that bridges short gaps and ends when the object leaves the frame.",
            inputs=[
                io.Mask.Input("masks"),
                io.Mask.Input("edit_mask", optional=True),
                io.Int.Input("patience", default=2, min=0, max=64),
                io.Int.Input("grow", default=0, min=0, max=256),
            ],
            outputs=[io.Mask.Output("matte")],
        )

    @classmethod
    def execute(cls, masks, edit_mask=None, patience=2, grow=0) -> io.NodeOutput:
        return io.NodeOutput(lib.follow(masks, edit_mask, patience, grow))


NODES = [MatteComposite, FitFeather, MatteFollow]
