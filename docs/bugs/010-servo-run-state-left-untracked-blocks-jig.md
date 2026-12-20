---
status: DONE
resolved: 2026-12-20
severity: high
reported: 2026-12-20
---

# Bug 010: servo-run-state-left-untracked-blocks-jig

> Found by probe 6 of [bug 008](008-ready-launch-grants-the-worker-no-tools.md) (2026-12-20).

## Symptom

A run launched by `ready launch --jig …` in a jig-adopted target can't finish a jig slice.
jig's unattended Stop hook runs `jig check --turn`. It blocks `UNCOMMITTED` on two files
servo wrote:

- `.servo/ready/<goal>.json`, written by `ready check` and `ready approve`;
- `.servo/runs/<session>.jsonl`, written each turn by servo's Stop hook
  (`templates/stop-hook.sh`).

jig's hint says to commit your changes and leave files you didn't change alone. The worker
followed it: it didn't commit servo's files, and handed off (probe 6, $0.0117). Probe 5 hit
the same block, plus an untracked `__pycache__/`, which is the target's own business.

## Root cause

servo and jig disagree about what counts as part of the work:
- servo's `tree_state` (`skills/ready/ready.py`) never counts untracked files.
- jig's `changed_files` (`jig/gitx.py`) adds `git ls-files -o --exclude-standard`, which
  is every untracked file that isn't ignored.

servo writes its run state into the work tree and ignores none of it. The one exception is
`oracle_overlay._ignore_run_ledger`, which writes a `.gitignore` for an oracle's
`ledger.jsonl`. `docs/architecture.md` calls `.servo/` and `.servo/gate-runs/`
"git-ignored", in its v0 heartbeat and campaign sections, but no servo code ignores them.

## Repro (tests; strict `xfail` in 4898d0b, red until the fix)

- `scripts/test_stop_hook.py::test_the_run_log_is_not_left_untracked`: one gated turn in
  a git repo leaves `.servo/runs/s1.jsonl` untracked and not ignored.
- `skills/ready/test_ready.py::test_the_ready_artifact_is_not_left_untracked`: `check`
  plus `approve` leave `.servo/ready/g.json` untracked and not ignored.
- `skills/quality-gate/test_gate.py::RunStateIgnoredTests`: the gate's `context()`, which
  makes `.servo/gate-runs/<run>/` when oracle components run, leaves it untracked.

Each fails on exactly its own path before the fix.

## Where the fix belongs

1. **Recommended: servo ignores its own run state.** Each writer (the Stop hook,
   `ready check`/`approve`, the gate's result dir) makes sure `.servo/.gitignore` names its
   directory. `init` writes the file too. This follows the precedent in
   `oracle_overlay._ignore_run_ledger`.
   - jig already honours it, through `--exclude-standard`.
   - Nothing moves, and jig doesn't change.
   - Writing lazily also covers targets set up before the fix.
2. **`.git/info/exclude`.** It is local and never committed. But it is less visible, and it
   needs a write under `.git/`, the path servo protects from the worker.
3. **Keep the run state under the git dir, as the run ledger already is.** This moves where
   servo keeps state, and the docs, tests and the campaign verifier read `.servo/runs/`.
4. **Have jig ignore `.servo/`.** This needs a jig change, and it hard-codes one tool's
   directory into another.

**Owner decision (2026-12-20):** "Ignore approval record". So `.servo/ready/` is ignored
with the rest.

## Fix

Option 1, in its simplest form. Each writer drops a `.gitignore` of `*` into its own folder
when the file is missing, the way pytest keeps its cache out of git. The file ignores the
folder and itself, so it is never tracked and never dirties a tree. No `init` change is
needed, and targets set up before the fix are covered on their next write.

- `ready.py` `write_artifact` covers `.servo/ready/`, through `ignore_dir`.
- `templates/stop-hook.sh` covers `.servo/runs/`. The hook stays within its 100-line limit.
- `gate.py` `context()` covers `.servo/gate-runs/`.

A target's installed `.servo/stop-hook.sh` and `.servo/gate.py` are copies, so they get the
fix when servo is installed again. Until then, `ready check` still ignores `.servo/ready/`.

**Reviews:**
- **The record (4898d0b):** pass, by a separate fresh reviewer. Its nit was that `docs/architecture.md` calls all of
  `.servo/` git-ignored, not just `gate-runs/`; the root cause above now says so.
- **The fix (a478be1):** pass, no blockers. The reviewer checked each reader of these folders
  it found: pins, `tree_state`, the gate-runs readers, `verify_bench_diffs`, bench `w9`
  and `init`. None trips over the `.gitignore` or the ignored files. A pre-existing
  `.gitignore` is left alone, and concurrent writes are harmless.
  - **Nits fixed:** the gate test class now sits above `__main__`; the follow-ups below.
  - **Nits left:** the v0 architecture text, and the Stop hook at its 100-line limit.

**Not covered, for a follow-up** (the first is filed as [bug 011](011-oracle-component-run-output-left-untracked.md)):
- **Other run-state writers.** These stay untracked and not ignored when an oracle
  component writes them, so jig would still block `UNCOMMITTED` on them:
  - a judge component's `.servo/judge/ledger.jsonl` and `shots/app-*.png`
    (`skills/_common/fidelity_eval.py`, `skills/judge/score.py`);
  - a required spec-oracle component's `<oracle_dir>/runs/<run_id>/result.json`
    (`gate.py`). `_ignore_run_ledger` ignores only `ledger.jsonl`.

  The probes didn't hit them, because their oracle had no judge component and no required
  one.
- **Already-tracked approval records.** `.gitignore` doesn't untrack a file. A target that
  already committed `.servo/ready/<goal>.json`, say by `git add -A`, runs
  `git rm -r --cached .servo/ready` once. Otherwise each `check`/`approve` dirties the tree,
  as before the fix.

**Verified live (probe 7, $0.0128):** this was bug 008's probe 6, rerun on the fix. jig's
plugin was loaded with `--plugin-dir`, with `jig.enforce` and `--jig`. The worker committed,
and `git status` in the target was empty: `.servo/ready/` and `.servo/runs/` each held a
`*` `.gitignore`. jig no longer blocked `UNCOMMITTED`. It stopped at its next rule instead:
the commit must name a slice, and the probe's prompt-based goal has none. The worker
handed off there, with no denials. A probe built on a real jig slice would go further.
