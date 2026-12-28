# Workflows

The fifteen bundled workflows in `workflows/` are what apps run. Each is one JSON file that carries a ComfyUI graph together with the description an app needs: named slots to fill, the outputs it returns, and the nodes, packs and models it needs. The pack serves them through `GET /formbridge/v1/workflows`, and `tools/check_workflows.py` checks every file in CI.

## Layout

| Path | What lives there |
|---|---|
| `workflows/formbridge.selftest.json`, `workflows/formbridge.selftest.matte.json` | Self tests: invert the input (and return a matte from its red channel); core nodes only, no models |
| `workflows/still.erase.json`, `workflows/still.add.json`, `workflows/still.relight.json` | FLUX.2 klein 4B reference edits for stills |
| `workflows/still.snap.json` | SAM 3.1: an object's mask from points or a name |
| `workflows/still.upscale.json` | SeedVR2 3B restore and upscale |
| `workflows/text.caption.json` | Gemma 3 12B caption |
| `workflows/video.clean.json`, `workflows/video.shot.json`, `workflows/video.fluid.json`, `workflows/video.hdr.json` | LTX-2.3 with IC-LoRAs; need ComfyUI-LTXVideo |
| `workflows/video.animate.json` | LTX-2.3 from one picture and a prompt; ComfyUI's own LTX nodes only |
| `workflows/video.matte.json` | SAM 3.1 tracking, then MatteFollow |
| `workflows/video.upscale.json` | SeedVR2 7B in overlapping windows |
| `tools/check_workflows.py`, `tools/node_schema.json` | The checker (standard library only) and the node schema |
| `formbridge/server/catalog.py`, `formbridge/server/slots.py` | Loading the files and filling slots |

## The file format

Top-level keys, all required: `id` (dotted, stable), `version` (an integer that goes up whenever the graph changes), `title`, `task`, `description`, `media` (`still`, `video` or `text`), `slots`, `outputs`, `needs` and `graph` (ComfyUI's API-format prompt).

A **slot** has `name`, `type`, `required`, `default`, `description` and `targets`, a list of `{node, input}` pairs in the graph that receive the value, plus `min`, `max` and `step` for numbers and `choices` for `choice`. A default may be one value or a map by memory profile (`small`, `medium`, `large`), which the handshake's `memory_profile` picks. Slot types are `text`, `int`, `float`, `bool`, `seed`, `choice`, `image`, `mask`, `frames`, `movie`, `video`, `media`, `points`, `keyframes` and `size`; their JSON values are in `docs/CONTRACT.md` section 6.

An **output** is `{name, kind, description}` with `kind` one of `image`, `frames`, `movie`, `mask`, `matte` or `text`. **needs** lists node class names, companion `packs`, and `models` as `{folder, file, role, size_mb, gated, source}`.

## How it works

A job fills each slot into its targets; a `null` value, or an empty optional text with a non-empty default, takes the default. An optional slot left empty drops the links it feeds and every node that only fed them. Readiness then checks the needs against ComfyUI's nodes and model folders before the graph is queued.

## The contract

1. Change the graph, then raise `version`, so reuse keys of older results stop matching.
2. Run `python tools/check_workflows.py` before committing: it checks structure, slot types, needs against the graph, class names, required inputs, links and types, an output node and slot targets.
3. Local nodes only; never a partner or API (cloud) node.
4. A new workflow id is part of the contract: add it to `docs/CONTRACT.md` section 4 and to the README.

## Gotchas

- Some model sizes in `needs` are approximate, and the In-Outpainting LoRA's size is unconfirmed (`HASHOUT_LOG.md`).
- `video.fluid` uses Union Control as coarse guidance from KeyframeGuide; no general fluid LoRA is published, and the workflow says so.

## Related

[Architecture](Architecture) · [Contract](Contract) · [Manual: Nodes](Manual-Nodes)
