---
status: DONE
severity: high
reported: 2026-12-20
regression_test: skills/ready/test_launch_pins.py::test_a_launched_worker_cannot_pass_by_weakening_its_oracle
---

# Bug 012: a worker can pass by weakening its own oracle

## Symptom

A target's oracle scores 0.5714 against 1.0, and the Stop hook blocks. With the default `THRESHOLD` in `oracle.sh`
changed to 0.0, the same hook records `pass`. Bug 008's fix (PR 111) did not change this.

## Root cause

`launch` compares the approved hashes once, before the run. The Stop hook then runs whatever `oracle.sh` is there.
Bug 008 relied on the gate's own hash checks, but those cover the approved checks, not `oracle.sh` or the gate. Its
edit rules stop the edit tools on Claude, but not what a permitted command runs: the project's tests are code that
the worker writes. On Copilot the edit tools can write the whole folder.

## Fix

- `launch` puts the approved hashes of the files that decide the score in the worker's environment, as
  `SERVO_APPROVED_PINS`. Rewriting the approval in `.servo/ready/` or the run ledger does not change them.
- For Claude the printed `--settings` repeat them. Claude applies `env` from the project's `.claude/settings.json` to
  the hooks, over the process's own and also when a script writes it during the run; only the settings on the command
  line come first.
- The Stop hook compares them before it runs the gate, and again after, because the oracle runs code that the worker
  wrote. It checks the hash of `ledger.py`, which does the comparing, before it loads it. A file that differs blocks the stop and is named. The run can end as
  `plateau` or `cap`, never as `pass`.
- `approved_state` in `ledger.py` says which files count and what their state is, for `check`, `launch` and the hook
  alike: the oracle and its settings, and every file in the folders that the worker may never edit (`.servo/` and
  each approved component's), less plain data such as `.json`, run output, dotfiles and installed packages. Besides the hash it holds where a link leads, and which
  files were missing. New code there, or a folder that cannot be listed, counts as a change, since a check could load it in place of
  another.
- The hook and the gate import nothing from the repo (`python3 -I`). `__pycache__` beside the approved files is
  never recorded: it is deleted, and counts as a change if that fails, since cached bytecode can be forged.
- `check` now records these, and the two files that register the hook. `launch` refuses when one changed since
  approval. `check` already says what `launch` will refuse, as each check is paid for.
- An unattended run without the hashes never records `pass` either. `launch` refuses a target whose hook does not
  compare them (`stale_stop_hook`).
- Found while probing bug 008's limits: in a folder Claude trusts, an `Edit(**)` or `Bash` allow rule in the
  project's own `.claude/settings.json` adds to the printed rules and widens the perimeter. `launch` now refuses one
  (`project_allows_edits`).

**Why the hook and not `gate.py`:** the hook decides what is recorded, and it can check the gate too.
**Why not the slice:** jig's `build` skill marks it `done` at the end, so it is compared at `launch` only. The same
goes for the spend ceiling, the launch policy and the perimeter, which do not decide the score.

## What it does not protect against

- A script that rewrites `.servo/stop-hook.sh`, which does the comparing, or the host settings so that another hook or
  another `python3` runs, or that writes to the run log or run ledger.
- Variables that such a script leaves behind. Probed: a test set `env.THRESHOLD` to 0 in `.claude/settings.json` and
  put the file back. Claude kept the variable, and the run ended as `pass` at 0.0. The same route reaches `PATH` and the
  judge's variables, so pinning one name would not close it.
- Code the oracle runs that changes a file and puts it back within that run, or fakes its own result or a later check's, and a process
  that the worker leaves running.
- Installed dependencies inside the target, such as `node_modules` or a virtualenv.
- Weaker tests or test settings, and scripts or data in the project that an approved check runs or reads, unless the
  perimeter denies them. The gate does compare a required check's `evaluator_artifacts`.
- Files outside the target, such as the plugin's check engine and scripts of the owner's that `oracle.sh` calls.
- What a judge loads by itself from the target: its `claude` may read a `CLAUDE.md`, and for a visual judge the root
  `package.json` can swap Playwright. On Claude, `deny` can keep the edit tools off both.
- What lies in a folder that was already a link at approval. Where the link leads is compared, its contents are not.

**CI** runs the branch's own `oracle.sh` and gate and knows no approval, so it cannot catch this. A person has to
review changes to `oracle.sh`, `.servo/`, `.github/` and the approved checks, for example through CODEOWNERS.

## Evidence

The printed command ran unchanged on Claude Code 2.1.339 with a local stand-in model, so without a paid call, on a
target made by `init` and spec-oracle, whose perimeter allows `src/**`, `tests/**` and `python3 -m pytest`. Claude
refused an edit of `oracle.sh` itself. A test file that set its `THRESHOLD` to 0.0 ran:

- Before the fix, the worker then only stopped: `pass`, with nothing built.
- With the fix, the same worker: `block`, `block`, `plateau`.
- With the fix, one that also wrote other hashes and another run id into `.claude/settings.json`: the same, with both
  files named.
- With the fix, a worker that put `oracle.sh` back and did the work: `block`, `block`, `pass`.

Copilot runs the same hook and gets the same hashes (tests only, no real run).
