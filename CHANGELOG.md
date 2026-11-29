# Changelog

## 0.1.0 · 2026-11-29

The first release: a ComfyUI custom node pack that lets Form apps and any other client of the FormBridge contract send inputs, run bundled workflows and fetch results.

### New

- Send pictures, frame sequences and movies to your ComfyUI server and get the results back, with live progress and previews.
- Fifteen workflows: erase, add, relight, snap to an object, upscale and caption for stills, and clean, carry an edit, animate, fluid shot, matte, upscale and SDR to HDR for video, plus two self tests that need no models, one of which also returns a matte.
- A readiness check that tells you which models are missing and which folder each one belongs in. The pack never downloads anything.
- Identical jobs are answered from the earlier result, and a job that runs out of memory is retried once after memory is freed.
- Composites keep every untouched pixel exactly as it was.
- Plate, mask, frames, movie and text nodes, colour conversion with OpenColorIO, and matte nodes that fit, feather and follow a matte.
