---
status: ready
---

## Slice 050-01 — jig v3 as a pinned plugin, checked in CI, with the old specs mapped

**Goal:** agents on the v1 line work under jig v3, and CI checks each PR with a checker the PR cannot edit.

**Acceptance Criteria:**

1. `.github/workflows/jig-check.yml` runs `jig lint`, then `jig check --pr`, on every pull request. The checker
   is fetched from `ramboz/jig` at a full commit SHA, the commit of tag `v3.0.0-beta.11`, never from the PR.
2. `.claude/settings.json` declares the `jig-v3` marketplace at that tag and enables the plugin. It is the only
   file under `.claude/` that git tracks.
3. `.github/CODEOWNERS` names the owner for the workflows, itself, the plugin pin, jig's secret approvals, and
   the release and install files.
4. `AGENTS.md`, which `CLAUDE.md` points to, says how to install jig on Claude Code, Copilot and Codex, how work
   is done here, and which places to change together when upgrading jig.
5. `jig lint` reports nothing.
6. No old spec loses meaning. A `DEFERRED` or `ABANDONED` slice becomes `draft` and keeps its v2 status in a
   note, its trigger or reason stays, criteria are numbered without changing their wording, and a placeholder
   says that it is one.
7. `scaffold.json` is gone and nothing in servo reads its own copy. v2's generated board says it is frozen and
   where to look instead.
8. servo's own checks pass: tests, manifests, ruff and the host-package check.

**Check:** `jig lint`, `python3 scripts/run_tests.py`, `python3 scripts/validate_manifests.py`,
`python3 scripts/build_host_packages.py --check`, and the PR's `jig-check` run.
