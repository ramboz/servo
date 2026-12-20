---
status: DONE
resolved: 2026-12-20
severity: medium
reported: 2026-12-20
---

# Bug 011: oracle-component-run-output-left-untracked

> Found by the fresh review of [bug 010](010-servo-run-state-left-untracked-blocks-jig.md)'s
> fix (2026-12-20). Filed as a follow-up at the owner's request: "File follow-up bug".

## Symptom

Bug 010 kept servo's own run state out of git. Two oracle components still write run output
into the target each gated turn, and leave it untracked and not ignored:

- **A judge component** appends to `.servo/judge/ledger.jsonl`
  (`skills/_common/fidelity_eval.py` `write_ledger`, called from `skills/judge/score.py`). It
  also keeps every screenshot as `.servo/judge/shots/app-<screen>-<run>.png`
  (`score._shot_out_path`).
- **A required spec-oracle component** writes `<oracle_dir>/runs/<run_id>/result.json`.
  `skills/quality-gate/gate.py` `component_result` names the path.
  `oracle_overlay._ignore_run_ledger` ignores only `ledger.jsonl` there.

In a jig-adopted target, jig's unattended Stop hook blocks `UNCOMMITTED` on these files,
exactly as in bug 010. The worker won't commit files it didn't write, so it hands off.
Committing them instead dirties the tree on every run, and `ready launch` refuses
`dirty_tree`.

No probe has hit this yet. Bug 008's probes used an oracle with neither a judge component nor
a required one.

## Root cause

Same as bug 010: jig counts every untracked, non-ignored file as uncommitted work. Both
components write run output beside files the owner commits: the judge's `config.json` and
runtime, and the oracle's `checks.json` and fragment. Only the oracle's `ledger.jsonl` is
ignored.

## Repro (tests; `expectedFailure` in d7cbb8b, red until the fix)

- `skills/judge/test_judge.py::RunOutputIgnoredTests::test_judge_run_output_is_not_left_untracked`:
  after `judge init`, a ledger record and a retained shot are untracked and not ignored.
- `skills/spec-oracle/test_oracle_overlay.py::GenerateTests::test_generate_keeps_required_component_results_out_of_git`:
  after `generate`, `runs/r1/result.json` is untracked and not ignored.

Each fails on exactly those paths before the fix.

## Where the fix belongs (recommendation)

- **Whole folders, `shots/` and `runs/`:** self-ignore them when written, with a `*`
  `.gitignore` as in bug 010.
  - `shots/`: `judge init` creates it empty, and `score._shot_out_path` creates it when it
    is missing. Both should drop the file; the second covers existing installs.
  - `runs/`: `gate.publish` creates `runs/<run_id>/`, called from `component_result`. The
    file goes beside that publish, as `context()` does for `gate-runs/` in bug 010.
  - Existing installs are covered on their next write.
- **The single file, the judge's `ledger.jsonl`:** it sits beside committed files, so it needs
  an entry in `.servo/judge/.gitignore`, written at `judge init`. That is the same
  append-if-missing step `oracle_overlay._ignore_run_ledger` uses.
  - That `.gitignore` is committed with the judge's config.
  - An existing install gets it when `init` or `install` runs again. Writing it at run time
    would dirty a tracked file.

As in bug 010, the generated host copies under `hosts/` (of `score.py`, `judge.py`,
`gate.py` and `oracle_overlay.py`) must be rebuilt with `scripts/build_host_packages.py`.

Nothing moves and jig doesn't change, so no owner decision is needed beyond the go-ahead to
build. The owner gave it: "Build bug 011 fix".

## Fix

As recommended:
- **`oracle_overlay._ignore_run_ledger`** now adds `runs/` beside `ledger.jsonl` in the
  oracle's committed `.gitignore`. It runs at `generate`, and so at a plain `install`.
- **`gate.component_result`** drops a `*` `.gitignore` into `runs/`. It does this before
  publishing a result, best-effort, at the resolved path it verified. That covers an oracle generated before the fix without touching its tracked
  `.gitignore`. Test: `test_required_gate.py::…::test_required_results_ignore_themselves`.
- **`judge.init`** (and so `install`) adds `ledger.jsonl` to `.servo/judge/.gitignore`, and
  drops a `*` `.gitignore` into `shots/`.
- **`score._shot_out_path`** does the same for `shots/` when the file is missing, for
  installs from before the fix.
- The host copies are rebuilt.

**Existing installs:** a judge's ledger stays untracked until `judge init` or `install` runs
again; then commit the new `.gitignore`. Oracle `runs/` and judge `shots/` are covered on
their next write.

**Review:** pass, no blockers. Nits fixed: the resolved path, the best-effort write and its
order, the record's wording, and the judge SKILL.md note. Nit left: a text-modality
`install` also gets a self-ignoring `shots/`; this predates the fix and is harmless.

**Verified by tests:** the two repro tests plus the gate test. Five mutations, one per guard,
each turn a test red. Not probed live: no probe yet uses a judge or a required component.
