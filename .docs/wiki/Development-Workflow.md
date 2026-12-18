# Development Workflow

How changes to FormBridge are made, checked, merged and released. The branch model is in `.docs/BRANCHING.md`.

## Conventions

The rules are in `AGENTS.md` and `CLAUDE.md`:

- **Surgical edits:** hand edits only, one region per edit against a fresh read; no sed, awk, patches, codemods or scripted rewrites. New files are written whole.
- **Contract first:** `docs/CONTRACT.md` changes before the code that serves it. Apps are written from the contract alone.
- **No comments in code:** the reason for a decision goes in `HASHOUT_LOG.md`.
- **Local nodes only:** never ComfyUI partner or API (cloud) nodes. The pack downloads nothing.
- **Fresh work:** never copy third-party source or text.
- **No test files:** the checks are `tools/check_workflows.py` and CI.
- **Versions** are written `vX.Y.Z` with dots.
- **Commits** are authored and committed by `nodemode-ai <mackin@nodemode.ai>`, with no attribution lines.
- **Characters:** no emoji or pictographs and no em dash in tracked text.
- **Merges** are merge commits only: no squash, no rebase.

## The checks CI runs

`.github/workflows/ci.yml` runs three checks:

| Check | Command |
|---|---|
| Compile | `python -m compileall -q __init__.py formbridge tools` |
| Workflows | `python tools/check_workflows.py` (structure, slot types, needs against the graph, class names, required inputs, links and types, an output node, slot targets) |
| Characters | No emoji, pictographs or U+2014 in tracked text |

None of them starts ComfyUI. A change to the server or the nodes is checked by loading the pack in a real ComfyUI 0.46.0 or newer and running the self tests, and what ran is written in `HASHOUT_LOG.md` (0.1.1 records such a live check).

`.github/workflows/wiki.yml` publishes this wiki after a merge to `main`.

## Releasing

FormBridge is not built by FormCompiler: there is no binary. A release is a version bump merged to `main`.

1. Add the new section at the top of `CHANGELOG.md` (`## X.Y.Z · date`, US Eastern) in its own commit, `docs(changelog): X.Y.Z`.
2. The last commit, `chore(release): X.Y.Z`, bumps the two version sites (from `git show --stat ca28636`): `VERSION` in `formbridge/__init__.py` and `version` in `pyproject.toml`. A contract change also raises `CONTRACT` in `formbridge/__init__.py`.
3. `fpush` signs the commits, opens the pull request and merges it with a merge commit once the checks pass.
4. People update by pulling the repository in ComfyUI/custom_nodes/Comfy-FormBridge-Suite and restarting ComfyUI. `pyproject.toml` carries the `[tool.comfy]` table (publisher `nodemode-dev`) for the Comfy Registry; this repository has no workflow that publishes there, and no release tags yet.

## Related

[Architecture](Architecture) · [Troubleshooting](Troubleshooting)
