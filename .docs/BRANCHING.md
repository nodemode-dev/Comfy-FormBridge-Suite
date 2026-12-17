# Branching Model

FormBridge is a small repository with one owner who does all pushing. `main` is the release branch; short-lived work branches land on it through a reviewed pull request merged with a merge commit.

## The branches

```
main ──────●──────────●──────────●──────── always releasable; each release is a chore(release) commit, tags vX.Y.Z
            \        /  \        /
             feat/[topic]  fix/[topic]        work branches, short-lived, deleted after merge
```

| Branch | Role | Rules |
|---|---|---|
| `main` | Stable, releasable at any commit | Receives pull requests only. |
| `feat/[topic]` | New capability | Branch from `main`, pull request back to `main`. |
| `fix/[topic]` | Bug fix | Branch from `main`, pull request back to `main`. |
| `docs/[topic]` | README, contract wording, wiki | Branch from `main`, pull request back to `main`. A change to what `docs/CONTRACT.md` promises is not a docs change: it is a new contract version. |
| `chore/[topic]` | Tooling, CI | Branch from `main`, pull request back to `main`. |

## Workflow

1. `git switch main && git pull`, then `git switch -c fix/[topic]`.
2. Commit in small steps in Conventional Commits form (`fix(handshake): ...`), authored and committed as `nodemode-ai <mackin@nodemode.ai>`, with no attribution lines and no emoji.
3. Open the pull request with `fpush`, which signs the commits and merges with a merge commit once CI passes. No squash, no rebase.
4. Delete the branch after the merge.

## Releases and versioning

Semver for the pack: patch for fixes, minor for new workflows or nodes, major for milestones. Versions and tags read `v` then three dot-separated integers (`v0.1.1`), never underscores or hyphens. The contract has its own integer version (`CONTRACT` in `formbridge/__init__.py`). The release commit `chore(release): X.Y.Z` is the last commit of a release; tags, when made, live on `main` only. See the wiki's Development Workflow page for the steps.

## Keeping branches healthy

- Merge `main` into a work branch when it drifts; resolve conflicts on the branch.
- The wiki is edited only in `.docs/wiki`; `.github/workflows/wiki.yml` publishes it after a merge to `main`.
