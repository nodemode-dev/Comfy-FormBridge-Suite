# Changelog

## 0.1.2 · 2026-12-25

A fix release. ComfyUI and the models were not run for it.

### Fixed

- `video.clean`, `video.shot` and `video.hdr` work on clips of any length, not only 8k+1 frames.
- EXR sources come back as EXR and 16-bit sources as 16-bit PNG, not as 8-bit PNG.
- HD movies keep their colours on the way in and out, and movies above 8 bits are read at full depth.
- EXR keyframes can be read, and rotated keyframes are turned upright.
- Sequences named with a version suffix keep one file per frame.
- A job removed in ComfyUI's own queue ends as cancelled.
- ComfyUI stays responsive while a large upload is finished.
- Cleanup keeps a job that has only just failed.
- Rotated photographs report their upright width and height.
- An empty optional prompt or a `null` value takes the slot's default.
- A sequence or movie sent with other frame numbers or another rate runs a new job.

### Changed

- `FramesOut` has two new formats, `auto` and `auto16`, which follow the source. Graphs saved with the older formats load as before.
- Changed workflows carry version 2.
- The contract, still version 1, describes the file formats, the empty values and what makes two jobs the same.

## 0.1.1 · 2026-12-01

A small fix release, checked against a live ComfyUI 0.46.0.

### Fixed

- `video.animate` no longer reports itself not ready when the ComfyUI-LTXVideo pack is missing. It uses only ComfyUI's own nodes.
- The handshake's RAM figure is now the memory ComfyUI may use, so a server in a container shows its limit, not the host's total.

### Changed

- The contract's error table lists `busy` as 409, which is what the pack always sent, and the self tests' row names their one slot, `source`.
- The README names the four Form apps that use the pack (formvis, formVFX, formcut, formwav) and what each sends and gets back.

## 0.1.0 · 2026-11-29

The first release: a ComfyUI custom node pack that lets Form apps and any other client of the FormBridge contract send inputs, run bundled workflows and fetch results.

### New

- Send pictures, frame sequences and movies to your ComfyUI server and get the results back, with live progress and previews.
- Fifteen workflows: erase, add, relight, snap to an object, upscale and caption for stills, and clean, carry an edit, animate, fluid shot, matte, upscale and SDR to HDR for video, plus two self tests that need no models, one of which also returns a matte.
- A readiness check that tells you which models are missing and which folder each one belongs in. The pack never downloads anything.
- Identical jobs are answered from the earlier result, and a job that runs out of memory is retried once after memory is freed.
- Composites keep every untouched pixel exactly as it was.
- Plate, mask, frames, movie and text nodes, colour conversion with OpenColorIO, and matte nodes that fit, feather and follow a matte.
