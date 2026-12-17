# Architecture

FormBridge runs inside the ComfyUI process. When ComfyUI loads the pack, `__init__.py` registers the routes on ComfyUI's own server (`PromptServer.instance.routes`), installs a progress hook, starts a job monitor, and hands ComfyUI the twelve nodes through the `comfy_api.latest` extension entry point (`comfy_entrypoint`). Apps talk to the routes over HTTP and listen on ComfyUI's own websocket; jobs run on ComfyUI's own queue.

## Top-level folders and files

| Path | What lives there |
|---|---|
| `__init__.py` | The pack entry: registers the routes, returns the node list to ComfyUI |
| `formbridge/__init__.py` | `VERSION`, `CONTRACT`, `MIN_COMFYUI`, `PACK_NAME` |
| `formbridge/types.py` | Custom types such as the `PLATE` socket |
| `formbridge/nodes/` | The nodes: `formbridge/nodes/io_nodes.py`, `formbridge/nodes/colour_nodes.py`, `formbridge/nodes/matte_nodes.py`, `formbridge/nodes/guide_nodes.py` |
| `formbridge/lib/` | Shared code: `formbridge/lib/plateio.py` (reading and writing plates), `formbridge/lib/colour.py` (OpenColorIO), `formbridge/lib/matte.py` |
| `formbridge/server/` | The routes and their parts (below) |
| `workflows/` | The fifteen bundled workflows, one JSON file each |
| `tools/check_workflows.py`, `tools/node_schema.json` | The workflow checker and the node schema it checks against |
| `docs/CONTRACT.md` | Contract version 1, the source of truth |
| `HASHOUT_LOG.md` | Decisions and their reasons |

## The server modules

| Path | Role |
|---|---|
| `formbridge/server/routes.py` | `add_routes`: every route under `/formbridge/v1` |
| `formbridge/server/common.py` | `BridgeError`, the limits, the contract header check, the ComfyUI version |
| `formbridge/server/handshake.py` | The handshake and the memory profile |
| `formbridge/server/catalog.py` | Loading the workflows |
| `formbridge/server/readiness.py` | Nodes, packs and models present or missing, and where to put them |
| `formbridge/server/slots.py` | Filling slots into a graph, dropping empty optional links |
| `formbridge/server/inputs.py`, `formbridge/server/safety.py` | Uploads into `formbridge/<input id>/` under ComfyUI's input folder; cleaned names, no symlinks, nothing outside |
| `formbridge/server/jobs.py`, `formbridge/server/index.py` | Queueing on ComfyUI's queue, the 0.5 s monitor, reuse keys, the out of memory retry, the job index |
| `formbridge/server/events.py` | The progress hook and `formbridge.*` websocket messages |
| `formbridge/server/files.py`, `formbridge/server/housekeeping.py` | Serving output files and archives; cache size and cleanup |

## How a job flows

1. The app calls the handshake, then the workflow list, then readiness for the workflow it wants.
2. It uploads its inputs (`POST /inputs`) and gets input ids.
3. It posts a job with the workflow id and slot values. The pack fills the slots, drops empty optional links, checks readiness, and, when an identical job already finished and its files exist, answers at once with `cached: true`. Otherwise it validates and queues the graph on ComfyUI's prompt queue in-process.
4. The graph reads inputs through PlateIn and MaskIn and writes results through FramesOut, MaskOut, MovieOut and TextOut under `formbridge/` in ComfyUI's output folder.
5. The monitor follows the queue and history; `formbridge.state`, `formbridge.progress` and `formbridge.preview` go out on ComfyUI's websocket. On an out of memory error the pack frees models and memory, waits and queues the graph once more.
6. The app fetches each output file or an archive, and later asks for cleanup.

## The contract

1. `docs/CONTRACT.md` changes first; code follows. Anything that changes the contract is a new contract version.
2. Workflows use local nodes only, never ComfyUI partner or API nodes, and the pack downloads nothing.
3. Every composite keeps untouched pixels bit for bit.
4. Reads come only from ComfyUI's input folder and writes go only inside `formbridge/` in the input and output folders.

## Related

[Workflows](Workflows) · [Contract](Contract) · [Manual: Nodes](Manual-Nodes)
