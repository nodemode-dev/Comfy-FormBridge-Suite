# HASHOUT_LOG

Decisions and the reasons behind them. The code carries almost no comments, so the reasoning lives here.

## 0.1.2, results follow their source · logged 2026-12-25

- FramesOut's `auto` and `auto16` were appended to the format list and the default stays png, so saved graphs load as before. `auto16` exists so the upscales keep writing 16-bit from an 8-bit source. The self tests still write png. EXR output is half float, so full-float sources are rounded to half.
- MovieOut converts a linear plate's frames to sRGB, and no longer takes the frame count or rate from a still plate. video.animate passes its plate to FramesOut and MovieOut.
- MP4 is converted and tagged BT.709 limited. Untagged movies are read as BT.709 from 720 lines up and BT.601 below. The matrix is passed on every read with a different destination value, because PyAV 14 otherwise falls back to BT.601 for a tagged file. PQ and HLG sources written to MP4 carry the BT.709 tags too.
- KeyframeGuide reads through load_plate; the Pillow-only reader is gone.
- An empty optional text takes its non-empty default, and null counts as not given. Only requests that were refused before behave differently.
- The reuse identity of a sequence or movie includes fps, first_frame and the frame numbers, so old reuse keys for them stop matching.
- Contract stays 1: the changes in sections 6 and 8 add to what was accepted and describe what comes back. No route or field changed.
- Not run for 0.1.2: ComfyUI and any model.

## 0.1.1, checked against a live ComfyUI · logged 2026-12-01

- Checked on ComfyUI 0.46.0, CPU only: the pack loads in 0.1 s, all 12 nodes register, every core node of the 15 workflows is present, and both self tests ran for a still, a 9-frame sequence and an MP4, through the formvis and formVFX clients. Every output frame was the exact inverse of its source and kept the source's numbering (1001 to 1009). No model workflow was run.
- busy is 409 in the table and in STATUS. delete_input already passed 409; the old 503 default was never sent.
- video.animate lists no companion pack. Readiness found every node it uses in ComfyUI itself; only the IC-LoRA workflows (clean, shot, fluid, hdr) use nodes from ComfyUI-LTXVideo. Its graph was not run with the 22B model here.
- ram_mb takes ComfyUI's cgroup_ram_limit when it is set. In a container psutil gave the host's 8023 MB while ComfyUI was held to 6144 MB.
- The README names the four apps with a client (formvis, formVFX, formcut, formwav) and what each sends and gets back.

## Server and queueing · logged 2026-11-29

- Jobs are queued in-process, mirroring ComfyUI's post_prompt (validate, then put on the prompt queue). This needs no own address, proxy or TLS handling and lets the pack choose the prompt id.
- ComfyUI installs its own progress hook after custom nodes load, so the pack re-wraps the hook lazily on each monitor tick. Pack code runs first, then ComfyUI's hook.
- A 0.5 s monitor polls the queue and history for pack jobs.
- On an out of memory error the pack sets the unload models and free memory flags (the /free path), waits 3 s and requeues once. A second failure ends the job with out_of_memory.
- `place` in readiness is the folder type, then the first configured path for it.
- The job index is JSON under `<output>/formbridge/index/{jobs,keys}`. A reuse key hits only when the job is done and its files still exist.
- Cleanup defaults to jobs older than 24 h. Limits: 4096 MB, 2000 frames, 2000 files per input, 500 jobs kept.
- Keyframes pass through as a JSON string. Input order is natural sort or the given order, and numbered names map to a frame, else the trailing digits.

## Input and output nodes, colour · logged 2026-11-29

- OCIO defaults to the built-in studio-config-latest. `$OCIO` and registry names are allowed; file paths are refused.
- to_model tone-maps luminance with the batch peak as white, pulls out-of-gamut values toward grey, then clips to 0..1. from_model is the closed-form inverse. The clip is why values near the peak (above 0.8 of it) can lose more than 1 percent.
- MovieOut uses the plate's fps when a plate is connected.
- MaskOut numbers frames from 0 when there is no plate input.
- Output paths must stay under `formbridge/` in the output folder. Links and `..` are refused.
- 16-bit PNG is written through PyAV because Pillow cannot write 16-bit RGB. 16-bit sources are detected through the PyAV pixel format.
- OpenEXR 3.x Python needs the header read inside the `with` block.

## Matte and guide nodes · logged 2026-11-29

- Nodes take plates as IMAGE and do not import PLATE. resolve_input is imported lazily.
- Untouched pixels are exact because the blend is `torch.where(matte > 0, blend, plate)`. The layer is the shot inside the matte and 0 outside, so the rebuild is exact.
- Alignment uses phase correlation on structure maps (log luma minus blurred log luma), a Hann window, a weight toward the visible plate and a parabola for sub-pixel. A shift over 8 px counts as 0. A median then mean over steady+1 frames smooths it.
- Colour match is one clamped (plus or minus 0.4 log) per-channel gain per frame from a ring outside the matte (10th to 90th percentile), averaged over time.
- Grain is sqrt(max(plate^2 - shot^2, 0)) as soft noise, measured once, seeded per frame and applied inside the matte.
- MatteFollow uses no scipy. Masks count only near the last matte, in a zone of 1/16 of the width that grows with the gap.

## Workflows and checker · logged 2026-11-29

- Image edits use FLUX.2 klein 4B (Apache-2.0, not gated), with strokes as a second reference latent.
- video.shot takes the Canny of the plate through the Union Control IC-LoRA, with the edited frame as the first latent frame.
- video.fluid uses Union Control as coarse guidance from KeyframeGuide. No general fluid LoRA is published, and the workflow says so.
- video.hdr follows the LTXV HDR decode post-process (ACEScct guide, float32 VAE, 128-frame tiles with 32 overlap), then HDRLevelMatch.
- Size slots feed one ImageScale; other workflows read size with GetImageSize. video.clean broadcasts one still mask, then FitFeather.
- The HDR scene embedding folder (embeddings) is inferred from the LTXVideo loader. Some model sizes are approximate and the In-Outpainting size is unconfirmed.
- tools/check_workflows.py is stdlib only and checks structure, slot types, needs against the graph, class names, required inputs, links and types, an output node and slot targets.
