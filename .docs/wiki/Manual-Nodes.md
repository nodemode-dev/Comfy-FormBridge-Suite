# Manual: Nodes

FormBridge adds twelve nodes, all under the **FormBridge** category of ComfyUI's node menu, each named "FormBridge" and the node's name. The bundled workflows use them; you can also use them in your own graphs.

## Input nodes

**FormBridge PlateIn** reads an uploaded still, frame sequence or movie as an image batch, keeping float values (EXR stays above 1.0).

| Input | Meaning |
|---|---|
| input_id | The id an app got from the upload (`in_...`) |
| max_frames | How many frames to read; 0 reads all |
| start_frame | The first frame to read |
| pad_8n1 | Repeats the last frame until the count is a multiple of 8 plus 1 (9, 17, 25 and so on), as LTX video models need |

Outputs: images, plate (the source's description, for the output nodes), frames, fps, width, height.

**FormBridge MaskIn** reads an uploaded mask as luminance from 0 to 1 (white keeps, black is left alone). Input: input_id. Output: mask.

## Output nodes

Each has **output_name** (default `out`) and **subfolder** (default formbridge/manual, in ComfyUI's output folder); files go only inside `formbridge/` in ComfyUI's output folder, and links or `..` are refused.

| Node | Writes | Settings |
|---|---|---|
| FormBridge FramesOut | Numbered frames | format: `png` (8-bit, the default), `png16` (16-bit), `exr` (half float), `auto` (EXR for an EXR plate, 16-bit PNG for a plate with more than 8 bits, else 8-bit PNG) or `auto16` (EXR for an EXR plate, else 16-bit PNG); plate (optional, keeps the source's frame numbers); first_frame |
| FormBridge MaskOut | A mask batch as 16-bit grey PNG frames, numbered from 0 when no plate is given | |
| FormBridge MovieOut | An H.264 MP4, BT.709 limited range | fps (1 to 240, default 24; the fps of a connected sequence or movie plate), crf (0 to 51, default 18; lower is better quality); plate (optional; a linear plate's colours are converted to sRGB) |
| FormBridge TextOut | Text to a file, and returns it | text |

## Colour nodes

**FormBridge ColourConvert** converts between the file's colour space and the sRGB space models expect. Mode `to_model` tone-maps values above 1 by the batch peak and outputs that peak; `from_model` restores them, given the same peak. colour_space `auto` takes the plate's colour space when a plate is connected (optional plate input); config `builtin` uses OpenColorIO's built-in studio config (a registry name or the `OCIO` environment variable also work; file paths are refused). Outputs: images, peak.

**FormBridge HDRLevelMatch** scales an HDR shot by one gain so its mid-tones match a linearised reference. Inputs: hdr, reference. Output: images.

## Matte nodes

**FormBridge MatteComposite** puts the shot over the plate through the matte. With keep_untouched on (the default), every pixel where the matte is 0 is the plate pixel exactly. Outputs: composite, and layer (the shot inside the matte, so plate x (1 - matte) + layer x matte rebuilds the composite).

**FormBridge FitFeather** fits a generated shot to the plate: removes a small shift (align), matches the seam colour, matches grain (grain), and grows (grow, default 8 px), feathers (feather, default 12 px) and steadies (steady, default 2 frames) the matte. Outputs: shot, matte.

**FormBridge MatteFollow** turns per-frame tracker masks into a steady matte that bridges short gaps (patience, default 2 frames) and ends when the object leaves the frame; grow widens it; an optional edit_mask picks, on the first frame, the object near the area you marked (or uses the edit mask itself when nothing is near). Output: matte.

## Guide node

**FormBridge KeyframeGuide** builds a guide clip: black frames with each painted keyframe placed at its frame, and a mask marking the keyframe frames. Inputs: frames (default 121), width and height (multiples of 8), keyframes as a JSON list such as `[{"frame": 0, "input_id": "in_..."}, {"frame": 40, "input_id": "in_..."}]` (each keyframe frame a multiple of 8). Outputs: guide, keyframe_mask.

## Related

[User Manual](User-Manual) · [Workflows](Workflows)
