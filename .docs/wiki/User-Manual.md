# FormBridge User Manual

This manual is for the person who runs ComfyUI and wants the Form apps (or their own graphs) to use it through FormBridge. Most people never touch the nodes: an app does the work. You install the pack, put the models where the readiness check says, and keep ComfyUI running.

## Pages

| Area | Page |
|---|---|
| Installing the pack and checking it answers | [Getting Started](Getting-Started) |
| Every FormBridge node, its inputs, outputs and settings | [Manual: Nodes](Manual-Nodes) |
| The fifteen workflows and what each needs | [Workflows](Workflows) |
| When something goes wrong | [Troubleshooting](Troubleshooting) |

## Using FormBridge from a Form app

1. Install the pack in ComfyUI and restart ComfyUI ([Getting Started](Getting-Started)).
2. In the app (formvis, formVFX, formcut or formwav), set the ComfyUI address (by default `http://127.0.0.1:8188`) and press its Test button: the app runs `formbridge.selftest`, which needs no models.
3. Pick a task in the app. If models are missing, the app shows the readiness list: each file, whether it is gated (you must accept terms at the source first), and the folder to put it in. Download them yourself; FormBridge never downloads anything.
4. Run the task. Progress and previews arrive while ComfyUI works; results come back to the app as new layers, clips or pictures.

## What each app sends

| App | Sends | Gets back |
|---|---|---|
| formvis | the picture, a layer or a selection | pictures, mattes and captions as new layers |
| formVFX | a layer's frames or footage | frames and mattes on the timeline |
| formcut | a clip from the media bin | a new clip in the media bin, or a caption |
| formwav | the session's picture | a new picture for the session, or a caption |

## Using the nodes in your own graphs

All twelve nodes are in ComfyUI's node menu under the **FormBridge** category. PlateIn and MaskIn read files an app uploaded (by input id); the output nodes write under `formbridge/` in ComfyUI's output folder (formbridge/manual when you run a graph by hand). The colour, matte and guide nodes work on any image and mask. See [Manual: Nodes](Manual-Nodes).

## Tidying up

Uploaded inputs and results stay in ComfyUI's input and output folders under `formbridge/`. Apps ask the pack to clean up; by default cleanup removes what is older than 24 hours and never touches a job that is queued or running.

## Related

[Home](Home) · [Manual: Nodes](Manual-Nodes)
