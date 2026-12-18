# Getting Started

FormBridge installs into an existing ComfyUI like any custom node pack. There is no app to download, no build and no desktop or Android package.

## Requirements

- ComfyUI 0.46.0 or newer (the handshake reports `supported: false` on an older server, and every job route answers `409 comfyui_too_old`).
- The Python that runs ComfyUI (its venv or embedded Python), 3.10 or newer.
- `requirements.txt`: OpenEXR and opencolorio. Everything else comes with ComfyUI.
- For `video.clean`, `video.shot`, `video.fluid` and `video.hdr`: the ComfyUI-LTXVideo node pack in the same `custom_nodes` folder.

## Install

macOS and Linux:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/nodemode-dev/Comfy-FormBridge-Suite
cd Comfy-FormBridge-Suite
/path/to/comfyui/python -m pip install -r requirements.txt
```

Windows (ComfyUI portable, from the `ComfyUI_windows_portable` folder):

```bat
cd ComfyUI\custom_nodes
git clone https://github.com/nodemode-dev/Comfy-FormBridge-Suite
cd Comfy-FormBridge-Suite
..\..\..\python_embeded\python.exe -m pip install -r requirements.txt
```

Restart ComfyUI. If the routes fail to register, the log says "FormBridge: routes failed to register" with the reason; a node module that fails to load is logged as "FormBridge: node module ... failed to load" and the rest still load.

## Check it

Open `http://127.0.0.1:8188/formbridge/v1/handshake` (or your server's address) in a browser. The answer names the pack and its version, the contract versions, the ComfyUI version, the registered nodes, companion packs, the device and the limits. Then run the self test from an app (its Test button) or post a job for `formbridge.selftest`; it needs no models.

## Models

The pack never downloads a model. `GET /formbridge/v1/workflows/{id}/readiness` lists what a workflow needs, whether each file is present, and `place`, the folder to put a missing file in. The README's Models table names every file, its source, whether it is gated and its licence.

## Working on the pack

```bash
python -m compileall -q __init__.py formbridge tools
python tools/check_workflows.py
```

These are the CI checks; see [Development Workflow](Development-Workflow).

## Next

[User Manual](User-Manual) · [Architecture](Architecture)
