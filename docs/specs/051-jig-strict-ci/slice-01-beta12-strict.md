---
status: ready
---

## Slice 051-01 — jig v3.0.0-beta.12, with CI running `jig check --pr --strict`

**Goal:** servo takes jig beta.12 without weakening its gate: every jig gap still fails the PR.

**Acceptance Criteria:**

1. `.github/workflows/jig-check.yml` pins `JIG_REF` to `0e083e089d4c5b48b396dfac7ca62684c3526b97`, the commit of
   tag `v3.0.0-beta.12`, and its comment names that tag.
2. `.claude/settings.json` declares the `jig-v3` marketplace at `ref: v3.0.0-beta.12`, the same tag as
   `JIG_REF`'s comment.
3. The Copilot and Codex install commands in `AGENTS.md` name `ramboz/jig#v3.0.0-beta.12`. No pin or install
   command in servo names the beta.11 tag or commit.
4. The CI job runs `jig lint`, then `jig check --pr --strict`, in that order.
5. `AGENTS.md` says what CI enforces, that `--strict` is what makes gaps fail, and cites the owner's words and
   the date.
6. A servo test fails if the two pins name different tags, or if the CI step drops `--strict` or runs it
   before `jig lint`.
7. servo's own checks pass: tests, manifests, ruff, install surfaces and the host-package check.

**Check:** `python3 scripts/run_tests.py`, `jig lint`, `jig check --pr --base-ref origin/v1-poc --strict`
with jig at `v3.0.0-beta.12`, and the PR's `jig-check` run.

**Notes (jig specs 150-152, read at `v3.0.0-beta.12`; nothing in servo changes for them here):**

- 151: with a user present, jig's Stop hook blocks only on a committed secret. Only an unattended run
  (`PEGBOARD_UNATTENDED=1`, which servo's `ready launch` sets) blocks on every `jig check --turn` finding. The
  composition with servo's Stop hook (both fire on the same stop) is therefore unchanged only for unattended
  runs. 151-04: a repo that has not adopted jig hears nothing from it.
- 152: the CI job does not inherit `PEGBOARD_UNATTENDED` from the agent, so unattended PRs need `--strict` in
  the workflow: this slice. `--pr` still fails when it finds no base, so `fetch-depth: 0` stays.
- 150: `v3/tools/landed.py` judges a code repo's landing by content. It is a workspace tool outside the plugin;
  servo does not use it.
