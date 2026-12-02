# Comfy-FormBridge-Suite

A ComfyUI custom node pack that gives apps a stable, versioned way to use your own ComfyUI server. An app sends a picture, a frame sequence or a movie, picks one of the bundled workflows, and gets the results back with live progress and previews. The pack is built for the Form apps (formvis, formVFX, formcut and formwav) but any client that speaks the contract can use it.

| App | What it sends | What comes back |
| --- | --- | --- |
| formvis | the picture, a layer or a selection | pictures, mattes and captions as new layers |
| formVFX | a layer's frames or footage | frames and mattes on the timeline |
| formcut | a clip from the media bin | a new clip in the media bin, or a caption |
| formwav | the session's picture (sound to picture) | a new picture for the session, or a caption |

The pack adds its own routes under `/formbridge/v1` on the ComfyUI server you already run. It adds no sign-in, opens no new port, and never downloads anything.

## What you get

- A handshake that tells an app the pack version, the ComfyUI version, the device, the memory profile and the limits.
- Fifteen bundled workflows, each with named slots an app can fill, and a readiness check that lists missing models and where to put them.
- Input upload, job queueing through ComfyUI's own queue, cancel, reuse of identical jobs, a retry after an out of memory error, and file and archive download.
- Twelve FormBridge nodes: plate in, mask in, frames out, mask out, movie out, text out, colour convert, HDR level match, matte composite, fit and feather, matte follow and keyframe guide.

## Install

You need ComfyUI 0.46.0 or newer.

```
cd ComfyUI/custom_nodes
git clone https://github.com/nodemode-dev/Comfy-FormBridge-Suite
cd Comfy-FormBridge-Suite
<ComfyUI's python> -m pip install -r requirements.txt
```

Use the Python that runs ComfyUI (its own venv or embedded Python), not the system one. Restart ComfyUI. The requirements are OpenEXR and opencolorio; everything else comes with ComfyUI.

The LTX video workflows that use an IC-LoRA (`video.clean`, `video.shot`, `video.fluid` and `video.hdr`) also need the ComfyUI-LTXVideo node pack installed in the same custom_nodes folder; `video.animate` uses ComfyUI's own LTX nodes only. The handshake reports whether it is present.

## Workflows

| id | media | What it does | Models | Companion pack |
| --- | --- | --- | --- | --- |
| `formbridge.selftest` | still or video | Inverts the input | none | none |
| `formbridge.selftest.matte` | still or video | Inverts the input and returns a matte from its red channel | none | none |
| `still.erase` | still | Removes what the mask covers | FLUX.2 klein | none |
| `still.add` | still | Adds what the prompt describes where the strokes are | FLUX.2 klein | none |
| `still.relight` | still | Relights from painted light and shade strokes | FLUX.2 klein | none |
| `still.snap` | still | Finds an object's mask from points and/or a name | SAM 3.1 | none |
| `still.upscale` | still | Restores and upscales a picture | SeedVR2 3B | none |
| `text.caption` | text | Describes a picture in words | Gemma 3 12B | none |
| `video.clean` | video | Removes what the mask covers through a shot | LTX-2.3, Gemma 3, In-Outpainting IC-LoRA | ComfyUI-LTXVideo |
| `video.shot` | video | Carries an edited first frame through a shot | LTX-2.3, Gemma 3, Union Control IC-LoRA | ComfyUI-LTXVideo |
| `video.animate` | video | Makes a shot from one picture and a prompt | LTX-2.3, Gemma 3 | none |
| `video.fluid` | video | Makes a fluid shot from painted keyframes | LTX-2.3, Gemma 3, Union Control IC-LoRA | ComfyUI-LTXVideo |
| `video.matte` | video | Tracks an object and returns a matte per frame | SAM 3.1 | none |
| `video.upscale` | video | Upscales a shot in overlapping windows | SeedVR2 7B | none |
| `video.hdr` | video | Turns an SDR shot into scene-linear half-float EXR | LTX-2.3, HDR IC-LoRA | ComfyUI-LTXVideo |

## Models

The pack never downloads a model. Get each file from its source, accept the terms where the source asks for it (gated), and put it in the folder shown. The readiness check reports the exact path on your machine. Sizes are approximate.

| Folder | File | Source | Gated | Licence | Used by |
| --- | --- | --- | --- | --- | --- |
| diffusion_models | flux-2-klein-4b-fp8.safetensors | Hugging Face black-forest-labs/FLUX.2-klein-4b-fp8 | no | Apache-2.0 | still.add, still.erase, still.relight |
| text_encoders | qwen_3_4b.safetensors | Hugging Face Comfy-Org/flux2-klein-4B | no | See the source page | still.add, still.erase, still.relight |
| vae | flux2-vae.safetensors | Hugging Face Comfy-Org/flux2-dev | no | See the source page | still.add, still.erase, still.relight |
| checkpoints | sam3.1_multiplex_fp16.safetensors | Hugging Face Comfy-Org/sam3.1 | no | See the source page | still.snap, video.matte |
| diffusion_models | seedvr2_3b_fp16.safetensors | Hugging Face Comfy-Org/SeedVR2 | no | See the source page | still.upscale |
| diffusion_models | seedvr2_7b_fp16.safetensors | Hugging Face Comfy-Org/SeedVR2 | no | See the source page | video.upscale |
| vae | seedvr2_ema_vae_fp16.safetensors | Hugging Face Comfy-Org/SeedVR2 | no | See the source page | still.upscale, video.upscale |
| text_encoders | gemma_3_12B_it_fp8_scaled.safetensors | Hugging Face Comfy-Org/ltx-2 | no | See the source page | text.caption, video.animate, video.clean, video.fluid, video.shot |
| checkpoints | ltx-2.3-22b-distilled-fp8.safetensors | Hugging Face Lightricks/LTX-2.3-fp8 | no | LTX-2 Community License | video.animate, video.clean, video.fluid, video.hdr, video.shot |
| loras | ltx-2.3-22b-ic-lora-in-outpainting-0.9.safetensors | Hugging Face Lightricks/LTX-2.3-22b-IC-LoRA-In-Outpainting | yes | LTX-2 Community License | video.clean |
| loras | ltx-2.3-22b-ic-lora-union-control-ref0.5.safetensors | Hugging Face Lightricks/LTX-2.3-22b-IC-LoRA-Union-Control | no | LTX-2 Community License | video.fluid, video.shot |
| loras | ltx-2.3-22b-ic-lora-hdr-0.9.safetensors | Hugging Face Lightricks/LTX-2.3-22b-IC-LoRA-HDR | yes | LTX-2 Community License | video.hdr |
| embeddings | ltx-2.3-22b-ic-lora-hdr-scene-emb.safetensors | Hugging Face Lightricks/LTX-2.3-22b-IC-LoRA-HDR | yes | LTX-2 Community License | video.hdr |

The licence column is what each workflow file records. Where it says to see the source page, read the model card before use. The self test needs no models.

## The contract

Apps are written against [docs/CONTRACT.md](docs/CONTRACT.md) alone. It covers the handshake, errors, workflows, readiness, slot types, inputs, jobs, files, events, housekeeping and the guarantees (untouched pixels stay bit for bit, colour handling, file access).

## Licence

Apache-2.0. Copyright 2026 NodeAgentc, Inc. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
