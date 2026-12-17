# Contract

Apps are written against `docs/CONTRACT.md` alone, and that file is the source of truth: this page is a map of it, with the code that serves each part. Contract version 1 is served by v0.1.1. Every route sits under `/formbridge/v1` on the person's ComfyUI server (by default `http://127.0.0.1:8188`); requests carry `X-FormBridge-Contract: 1` (read as 1 when left out) and should carry `X-FormBridge-Client: <app>/<version>`.

## Routes

| Route | Section | Served by |
|---|---|---|
| `GET /handshake` | 3 | `formbridge/server/handshake.py` |
| `GET /workflows`, `GET /workflows/{id}` | 4 | `formbridge/server/catalog.py` |
| `GET /workflows/{id}/readiness`, `POST /models/check` | 5 | `formbridge/server/readiness.py` |
| `POST /inputs` (multipart), `DELETE /inputs/{id}` | 7 | `formbridge/server/inputs.py` |
| `POST /jobs`, `GET /jobs?client_id=`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel` | 8 | `formbridge/server/jobs.py` |
| `GET /files/{file_id}`, `GET /jobs/{id}/archive` | 9 | `formbridge/server/files.py` |
| websocket messages `formbridge.state`, `formbridge.progress`, `formbridge.preview` | 10 | `formbridge/server/events.py` |
| `GET /cache`, `POST /cleanup` | 11 | `formbridge/server/housekeeping.py` |

All are registered in `formbridge/server/routes.py`.

## Data formats

- **Errors:** `{"error": {"code", "message", "detail"}}` with 400 `bad_request`, `bad_slot`, `bad_input`; 403 `path_refused`; 404 `not_found`; 409 `unsupported_contract`, `not_ready`, `comfyui_too_old`, `busy`; 413 `too_large`; 422 `queue_refused`; 500 `internal`. A failed job is not an HTTP error: its `state` is `failed` with `execution_failed`, `out_of_memory` or `cancelled`.
- **Ids:** inputs `in_` plus 24 hex characters, jobs `job_` plus 24, files `f_` plus 32.
- **Inputs:** stills PNG, JPEG, WebP, TIFF and EXR; numbered sequences of the same; movies MP4, MOV, MKV and WebM. Limits: 4096 MB per upload, 2000 frames, 2000 files per input, 500 jobs kept.
- **Times** in the contract are ISO 8601 in UTC with a `Z`; apps show them in local time.

## Guarantees

Untouched pixels stay bit for bit in every composite, and a `layer` output rebuilds the composite exactly; colour handling is reversible for in-gamut values; reads only from ComfyUI's input folder and writes only inside `formbridge/`; an identical job is not run twice while its files exist.

## How other repos use it

formvis, formVFX, formcut and formwav each carry their own client written from `docs/CONTRACT.md`; nothing from this pack is copied into an app. An app calls the handshake first: no answer means the pack is not installed, and `supported: false` means the server is too old.

## Changing it safely

1. Edit `docs/CONTRACT.md` first. Any change to what is there is a new contract version (the handshake's `contract` list names the versions served).
2. Then change the code that serves it, and log the reason in `HASHOUT_LOG.md`.
3. Keep the handshake, file, cache and cleanup routes answering on every ComfyUI version.

## Related

[Architecture](Architecture) · [Workflows](Workflows)
