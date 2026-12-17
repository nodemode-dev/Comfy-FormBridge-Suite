# Comfy-FormBridge-Suite

Comfy-FormBridge-Suite (FormBridge) is a ComfyUI custom node pack that gives apps a stable, versioned way to use a person's own ComfyUI server. An app sends a picture, a frame sequence or a movie, picks one of fifteen bundled workflows, fills its named slots, and gets the results back with live progress and previews. The pack adds routes under `/formbridge/v1` to the ComfyUI server already running, adds twelve FormBridge nodes, and adds no sign-in, no port and no downloads. It is built for the Form apps (formvis, formVFX, formcut and formwav), and any client that follows `docs/CONTRACT.md` can use it. It is not a desktop app and is not built by FormCompiler.

**Current version:** v0.1.1 (contract version 1) · **Stack:** Python 3.10 or newer inside ComfyUI 0.46.0 or newer (the `comfy_api.latest` extension API, aiohttp routes), OpenEXR, OpenColorIO · **Platforms:** wherever ComfyUI runs (macOS, Windows, Linux; CPU or GPU)

## Status at a glance

| Area | State |
|---|---|
| Routes: handshake, workflows, readiness, inputs, jobs, files, events, housekeeping | Stable; checked against a live ComfyUI 0.46.0 (CPU only) at 0.1.1 |
| The twelve nodes | Stable; all register on ComfyUI 0.46.0 |
| Self tests (`formbridge.selftest`, `formbridge.selftest.matte`) | Run live for a still, a sequence and a movie |
| Model workflows (FLUX.2 klein, SAM 3.1, SeedVR2, Gemma 3, LTX-2.3) | Structure checked by `tools/check_workflows.py`; **not run with the models** in this repository |
| Tests | No test files by rule; CI runs the workflow checker and a compile check |

## Where to go

- Using the nodes and workflows in ComfyUI: [User Manual](User-Manual) · [Manual: Nodes](Manual-Nodes)
- Installing and running: [Getting Started](Getting-Started)
- How the pack is built and how a job flows: [Architecture](Architecture)
- The bundled workflows and their file format: [Workflows](Workflows)
- The HTTP and websocket contract apps are written against: [Contract](Contract)
- Conventions, CI and releases: [Development Workflow](Development-Workflow)
- Something broke: [Troubleshooting](Troubleshooting)

## Editing this wiki

The source of truth is the `.docs/wiki/` folder in this repository. Change pages there on a `docs/*` branch and merge them through a pull request. The `wiki` workflow (`.github/workflows/wiki.yml`) publishes `.docs/wiki/` to the GitHub wiki on every push to `main` that touches it, and can be run by hand. Direct edits in the GitHub wiki UI are overwritten by the next publish. The GitHub wiki must have one page created by hand once, in the GitHub UI, before the first publish can clone it.

Formatting rule for every page: no emoji anywhere, no em dash (use an interpunct `·`, a comma, a colon or parentheses), versions written with dots, real paths.
