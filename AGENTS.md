# AGENTS.md

Rules for any agent working in this repo. CLAUDE.md carries the same rules.

- SEDO: hand edits only. One region per edit, old text copied from a fresh read. No sed, awk, perl, patch, diff, git apply, codemods or scripted rewrites. New files are written whole.
- Contract first: docs/CONTRACT.md is the source of truth. Change the contract before the code that serves it. Apps are written from the contract alone and nothing from this pack is copied into an app.
- No emoji or pictographs, and no U+2014 em dash, anywhere in tracked text. Use a comma, colon, parentheses or the interpunct.
- Near-zero code comments. The reason for a decision goes in HASHOUT_LOG.md, not in the code.
- Local nodes only. Never use ComfyUI partner or API (cloud) nodes in a workflow or a node.
- The pack downloads nothing: no models, no files, no network fetches.
- Never copy third-party source or text. Write fresh.
- No test files in the repo. Checks are tools/check_workflows.py and CI.
- Commit identity: nodemode-ai <mackin@nodemode.ai>. No attribution lines, no Co-Authored-By, no "Generated with".
- Merge commits only. No squash, no rebase.
- Log each decision and its reason in HASHOUT_LOG.md.
