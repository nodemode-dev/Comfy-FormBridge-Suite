# FormBridge contract, version 1

This is the contract between the FormBridge pack, which runs inside ComfyUI, and any app that talks to it. Each app's client is written from this file alone. A change to anything here is a new contract version.

## 1. Where it lives

- **Server and port.** Every route is served by the user's ComfyUI server, on its own address and port (by default `http://127.0.0.1:8188`). Everything sits under the prefix `/formbridge/v1`.
- **Sign-in.** The pack adds no sign-in of its own. If a proxy in front of ComfyUI asks for credentials, the app sends them as it does for the rest of ComfyUI.
- **Contract header.** Every request carries `X-FormBridge-Contract: 1`. If a request asks for a contract version the pack does not serve, it gets `409` with the code `unsupported_contract`. The header may be left out, and is then read as 1. A `409` with the code `busy` is also used when an input is still in use (section 7).
- **Client identity.** Each request should carry `X-FormBridge-Client: [app]/[version]`, for example `formvis/2.9.0`. The pack logs it and uses it for nothing else.
- **Bodies.** They are JSON (UTF-8) unless a route says otherwise.
- **Times** are ISO 8601 strings in UTC with a `Z`. The apps show them in their own local time.

## 2. Errors

Every error answers with a status code and this body:

```
{"error": {"code": "<code>", "message": "<one plain sentence>", "detail": {...optional}}}
```

| Status | Codes |
| --- | --- |
| 400 | `bad_request`, `bad_slot`, `bad_input` |
| 403 | `path_refused` |
| 404 | `not_found` |
| 409 | `unsupported_contract`, `not_ready` (detail is the readiness answer), `comfyui_too_old`, `busy` (an input that a queued or running job still uses, section 11) |
| 413 | `too_large` |
| 422 | `queue_refused` (ComfyUI refused the graph; detail holds ComfyUI's own node errors) |
| 500 | `internal` |

A failed job is not an HTTP error. It is a job whose `state` is `failed`, with `error.code` set to `execution_failed`, `out_of_memory` or `cancelled`.

## 3. Handshake

`GET /formbridge/v1/handshake`

The answer gives:
- `pack`: the pack's name (`Comfy-FormBridge-Suite`) and its version.
- `contract`: the contract versions served, for example `[1]`.
- `comfyui`: the server's version string, the oldest version the pack supports (`minimum`), and whether this server meets it (`supported`, true or false).
- `nodes`: the FormBridge node ids that registered, and the companion node packs found (`packs`), each with its name and whether it is present. The video workflows need `ltxvideo`.
- `device`: the device name, total VRAM in MB (0 on a CPU-only server) and total RAM in MB.
- `memory_profile`: `small` below 24 GB of VRAM, `medium` from 24 GB, and `large` from 60 GB. The pack uses it to fill size-related slot defaults.
- `limits`: `max_upload_mb`, `max_frames`, `max_files_per_input` and `max_jobs_kept`.
- `time`: the server's clock.

An app calls the handshake before anything else. If the route does not answer, the pack is not installed. If `supported` is false, the server is too old, and every job route answers `409 comfyui_too_old`.

## 4. Workflows

`GET /formbridge/v1/workflows` returns `{"workflows": [ ... ]}`, and `GET /formbridge/v1/workflows/{id}` returns one entry, which is:

- `id`: a dotted, stable name, for example `still.erase`.
- `version`: an integer that goes up whenever the graph changes.
- `title`, `task` and `description`: plain words.
- `media`: `still`, `video` or `text`.
- `slots`: a list. Each slot has:
  - `name` and `type` (section 6);
  - `required`;
  - `default`;
  - `min`, `max` and `step` for numbers;
  - `choices` for `choice`;
  - `description`.
- `outputs`: a list of `{name, kind, description}`. `kind` is `image`, `frames`, `movie`, `mask`, `matte` or `text`.
- `needs`:
  - `nodes`: the class names;
  - `packs`: the companion pack names;
  - `models`: a list of `{folder, file, role, size_mb, gated, source}`. `folder` is a ComfyUI model folder type such as `checkpoints`, `diffusion_models`, `loras`, `text_encoders`, `vae` or `upscale_models`. `gated` is true when the user must accept terms at the source before downloading. `source` names where the file comes from, in plain words.

The bundled ids in contract 1:

| id | media | What it does |
| --- | --- | --- |
| `formbridge.selftest` | video (its one slot, `source`, is of type `media`, so it also takes a still) | Inverts the input. Uses core nodes only and no models; used for tests and the app's Test button |
| `formbridge.selftest.matte` | video (its one slot, `source`, is of type `media`, so it also takes a still) | Inverts the input and returns a matte from its red channel. Uses core nodes only and no models; checks that an app lands a picture and its matte together |
| `still.erase` | still | Removes what the mask covers and fills in the background |
| `still.add` | still | Adds what the prompt describes where the strokes are, following their shape and colours |
| `still.relight` | still | Relights from painted light and shade strokes |
| `still.snap` | still | Finds an object's mask from points and/or a name |
| `still.upscale` | still | Restores and upscales a picture |
| `text.caption` | text | Describes a picture in words, as a prompt for the other workflows |
| `video.clean` | video | Removes what the mask covers through a whole shot |
| `video.shot` | video | Carries an edited first frame through a shot |
| `video.animate` | video | Makes a shot from one picture and a prompt |
| `video.fluid` | video | Makes a fluid shot (smoke, fire, water, fog) from painted keyframes |
| `video.matte` | video | Tracks an object through a shot and returns a matte for each frame |
| `video.upscale` | video | Upscales a shot in overlapping windows |
| `video.hdr` | video | Turns an SDR shot into scene-linear half-float EXR |

## 5. Readiness and models

`GET /formbridge/v1/workflows/{id}/readiness`, or `POST /formbridge/v1/models/check` with the body `{"workflow": "<id>"}` or `{"models": [{"folder": "...", "file": "..."}]}`.

The answer has:
- `ready`: true or false.
- `nodes`: a list of `{class, present}`.
- `packs`: a list of `{name, present}`.
- `models`: a list of `{folder, file, role, present, size_mb, gated, source, place}`. `place` names the folder to put a missing file in: the ComfyUI model folder type, then the first configured path for that type, `extra_model_paths` included.

Models are looked up through ComfyUI's own model folders. The pack never downloads anything.

## 6. Slot types

| type | JSON value |
| --- | --- |
| `text` | string |
| `int`, `float` | number, inside `min`/`max` |
| `bool` | true or false |
| `seed` | integer from 0 to 2^53-1, or `-1` for a random one; the pack reports the seed it used |
| `choice` | one of `choices` |
| `image` | an input id of kind `still` |
| `mask` | an input id of kind `still`; white keeps, black is left alone |
| `frames` | an input id of kind `sequence` |
| `movie` | an input id of kind `movie` |
| `video` | an input id of kind `sequence` or `movie` |
| `media` | an input id of any kind: `still`, `sequence` or `movie` |
| `points` | a list of `[x, y]` in source pixels, at most 16 |
| `keyframes` | a list of `{"frame": n, "input": "<input id of kind still>"}`; each `frame` is a multiple of 8 (0, 8, 16 and so on), so a shot of 8k+1 frames has its last keyframe on frame 8k |
| `size` | `[width, height]`; both sides are multiples of 8 |

A slot that is not given, or given as `null`, takes its `default`. An optional `text` slot given as `""` also takes its `default` when that is not empty. An optional slot left empty drops the graph links it feeds, and every node that only fed those links goes with them.

## 7. Inputs

`POST /formbridge/v1/inputs` (multipart)

| Field | Meaning |
| --- | --- |
| `kind` | `still`, `sequence` or `movie` |
| `files` | one or more file parts. A `sequence` takes its frames in name order, or the order given in `order` |
| `fps` | optional, for a sequence |
| `first_frame` | optional, for a sequence |

The answer is `201` with `{"input": {...}}`, which holds:
- `id`: `in_` followed by 24 hex characters;
- `kind`, `files`, `frames`, `width`, `height`, `fps`, `bytes`;
- `sha256`: one hash over the bytes of every file, taken in the order the input keeps them (natural name order, or the order given in `order`).

Accepted:
- **Stills:** PNG, JPEG, WebP, TIFF and EXR.
- **Sequences:** the same formats, numbered.
- **Movies:** MP4, MOV, MKV and WebM.

Inputs are stored under ComfyUI's input folder in `formbridge/<input id>/`. File names are cleaned, symlinks are never followed, and nothing is written outside that folder. The limits are the handshake's `max_upload_mb`, `max_frames` and `max_files_per_input`, and going over one answers `413 too_large`.

`DELETE /formbridge/v1/inputs/{id}` removes an input and answers `{"removed": true}`.

## 8. Jobs

`POST /formbridge/v1/jobs`

```
{"workflow": "<id>", "slots": {"<name>": <value>, ...}, "client_id": "<ws client id>", "reuse": true}
```

The answer is `201` with `{"job": {...}}`, or `409 not_ready` with the readiness answer as `detail`. The pack does the following:
1. Fills the slots.
2. Drops the optional links that are empty.
3. Checks readiness.
4. Queues the graph through ComfyUI's own queue.

**Reuse.** When `reuse` is true (the default) and the same job ran before, the answer comes straight back with `cached: true` and `state: done`. "The same job" means the same workflow id and version, the same slot values with input ids replaced by input `sha256` (for a sequence or movie also its `fps`, `first_frame` and frame numbers), the same ComfyUI version, the same pack version, and the same name, size and modification time for every model the workflow needs. `reuse: false`, or a new seed, always runs a new job.

**Out of memory.** When ComfyUI runs out of memory, the pack frees models and cached memory, waits until the memory is released, and queues the same graph once more. The job then reports `retried: true`. A second failure ends the job with `out_of_memory`.

`GET /formbridge/v1/jobs/{id}` returns `{"job": {...}}`, which holds:
- `id`: `job_` followed by 24 hex characters.
- `workflow`, `client_id`, and the `prompt_id` that ComfyUI gave it.
- `state`: `queued`, `running`, `done`, `failed` or `cancelled`. While the job is queued, `queue_position` is filled.
- `progress`: `{value, max, node}` while the job is running.
- `seed_used`.
- `cached` and `retried`.
- `outputs`: a list, one entry per output name. Each entry has `kind`, `width`, `height`, `frames` and `fps`, plus `files`, a list of `{file_id, name, bytes, frame}`. Picture outputs follow the source's frame numbering. Matte and mask outputs are numbered from 0. Every output lists its files in frame order, so an app pairs a matte with its pictures by position.
- `error`: `{code, message}` when the job failed.
- `created` and `finished`.

**File formats.** Picture outputs follow the source's depth: half-float EXR for an EXR source, 16-bit PNG for a source with more than 8 bits, and 8-bit PNG otherwise. There are these exceptions: the upscales write 16-bit PNG unless the source is EXR, `video.hdr` always writes EXR, and `video.fluid` and the two self tests always write 8-bit PNG. Matte and mask files are 16-bit grey PNG. MP4 outputs are BT.709, limited range, and linear sources are converted to sRGB for them.

`GET /formbridge/v1/jobs?client_id=<id>` lists that client's jobs, newest first, at most 50.

`POST /formbridge/v1/jobs/{id}/cancel` takes the job out of the queue if it has not started, or interrupts it if it is running, and answers with the job.

## 9. Files

- `GET /formbridge/v1/files/{file_id}` streams one output file with its content type. `file_id` is `f_` followed by 32 hex characters, and only files the pack wrote for a job are served.
- `GET /formbridge/v1/jobs/{id}/archive?output=<name>` streams a zip of one output, stored without compression, or of all outputs when `output` is left out.

## 10. Events on ComfyUI's websocket

The app opens ComfyUI's `/ws?clientId=<client_id>` and uses the same `client_id` in its jobs. Besides ComfyUI's own messages, the pack sends:

| type | data |
| --- | --- |
| `formbridge.state` | `{job, state}` |
| `formbridge.progress` | `{job, value, max, node}` |
| `formbridge.preview` | `{job, step, steps, mime, width, height, image}`, where `image` is base64 JPEG with a long side of at most 512 px, sent at most 4 times a second |

If the websocket drops, the app polls `GET /jobs/{id}` every 1.5 s and reconnects the websocket after 2 s.

## 11. Housekeeping

- `GET /formbridge/v1/cache` reports `{inputs: {count, bytes}, outputs: {count, bytes}, jobs: n}`.
- `POST /formbridge/v1/cleanup` with `{"older_than_hours": 24, "jobs": ["job_..."]}` (both optional) removes inputs and outputs, and answers `{removed_files, freed_bytes}`. A job that is queued or running is never touched, nor are the inputs it uses. `DELETE /inputs/{id}` answers `409 busy` while a queued or running job uses that input.

The handshake and the file, cache and cleanup routes answer on any ComfyUI version, so an app can always show the version message and tidy up.

## 12. Guarantees

- **Untouched pixels.** In every composite output, a pixel where the matte is 0 is the source pixel, bit for bit. A `layer` output is made so that plate x (1 - matte) + layer x matte rebuilds the composite.
- **Colour.** A workflow's colour handling is reversible for in-gamut values. Values above 1.0 are tone-mapped by the batch peak on the way in and restored on the way out. Colours outside the model's gamut, and the brightest values near the batch peak, are clipped on the way in, so they come back close to the original but not exact.
- **File access.** For jobs, the pack reads only from ComfyUI's input folder and writes only inside `formbridge/` in the input and output folders. The one exception is the operator's own OCIO config, read from the `OCIO` environment variable when a workflow asks for it.
- **Identical jobs.** No job with a reuse key that was already answered is run twice while its files still exist.
