# Troubleshooting

Real failure modes from `docs/CONTRACT.md`, `CHANGELOG.md` and `HASHOUT_LOG.md`, with their fixes.

| Symptom | Cause and fix |
|---|---|
| `/formbridge/v1/handshake` does not answer (404) | The pack is not installed or did not load. Check it is in ComfyUI's custom_nodes folder, that `requirements.txt` was installed with ComfyUI's own Python, and restart ComfyUI. Look for "FormBridge: routes failed to register" in the log. |
| A node module is missing from the node menu | The log says "FormBridge: node module ... failed to load" with the reason, usually a missing OpenEXR or opencolorio. Install `requirements.txt` with ComfyUI's Python. |
| Every job answers `409 comfyui_too_old` | The handshake's `supported` is false: ComfyUI is older than 0.46.0. Update ComfyUI. |
| A job answers `409 not_ready` | Models, nodes or a companion pack are missing. The `detail` is the readiness answer: put each missing file in the folder `place` names, and accept the terms at the source first for gated ones. |
| `video.clean`, `video.shot`, `video.fluid` or `video.hdr` not ready | They need the ComfyUI-LTXVideo pack in the same `custom_nodes` folder. |
| `video.animate` reported not ready without ComfyUI-LTXVideo (0.1.0) | Fixed in 0.1.1: it uses only ComfyUI's own nodes. |
| The handshake showed the host's RAM in a container (0.1.0) | Fixed in 0.1.1: `ram_mb` is the memory ComfyUI may use. |
| A job failed with `out_of_memory` | The pack already freed models and memory and retried once. Use a smaller `size`, fewer frames, or a machine with more memory. |
| `409 busy` when deleting an input | A queued or running job still uses it. Wait for the job, or cancel it. |
| `413 too_large` on upload | Over the limits: 4096 MB, 2000 frames, 2000 files per input. |
| `403 path_refused` | An output name or subfolder tried to leave `formbridge/` (a link or `..`), or a colour config was given as a file path. |
| `422 queue_refused` | ComfyUI refused the graph; `detail` holds ComfyUI's own node errors. |
| Bright values look clipped after a round trip | Values near the batch peak and outside the model's gamut are clipped by design; in-gamut values are reversible. |
| A frame sequence fails with "Frame N has a different size from the first frame." | Every frame of a sequence must be the same size. |

## Related

[Getting Started](Getting-Started) · [Contract](Contract)
