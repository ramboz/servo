---
status: OPEN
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
`ledger.jsonl`. `docs/architecture.md` calls `.servo/gate-runs/` "git-ignored", but no
servo code ignores it.

## Repro (tests, strict `xfail` until the fix)

- `scripts/test_stop_hook.py::test_the_run_log_is_not_left_untracked`: one gated turn in
  a git repo leaves `.servo/runs/s1.jsonl` untracked and not ignored.
- `skills/ready/test_ready.py::test_the_ready_artifact_is_not_left_untracked`: `check`
  plus `approve` leave `.servo/ready/g.json` untracked and not ignored.

With `--runxfail`, both fail on exactly those paths. The fix removes the markers.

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

**Open question for the owner:** is `.servo/ready/<goal>.json`, the approval record, meant to
be committed for audit? Today nothing commits it, and `launch` passes with it untracked.
Option 1 would make it ignored. If it should be kept, the owner commits it after
`approve`, and only `runs/` and `gate-runs/` are ignored.
