---
status: DONE
severity: high
reported: 2026-12-21
regression_test: skills/ready/test_launch_pins.py::test_a_link_to_itself_is_a_change_not_a_crash
---

# Bug 013: a link to itself crashes the Stop hook, and a file it cannot look at passes for missing

> Found by a fresh review of [bug 012](012-a-worker-can-pass-by-weakening-its-oracle.md)'s fix and listed as open in
> PR 112.

## Symptom

A worker's script runs `ln -s loop .servo/loop`, and the worker stops. On Python 3.9 to 3.12 the Stop hook ends with
`RuntimeError: Symlink loop`. The host takes a crashed hook as no objection, so the run ends there: not blocked, and
missing from the run log and the ledger. It is never a `pass`. `check` and `launch` crash the same way.

## Root cause

`ledger._state` calls `Path.resolve()`, which raises `RuntimeError` on a link loop before Python 3.13, even when not
strict. Only `OSError` was caught.

The fix's reviews found more of the same kind in the comparison, all older than this bug:

- **It crashed elsewhere too.** `mkdir -p .servo/x/y && chmod 400 .servo/x` made `Path.is_symlink()` raise on Python
  3.9 and 3.12.
- **A file it could not look at passed for a missing one.** `_state` returned `None`, its word for missing, when a link
  could not be read (`chmod -h 000` on macOS, Python 3.10 to 3.12). `os.path.lexists` says no when an ACL forbids it to
  look (`chmod +a "everyone deny readattr"` on macOS, every Python). Such files still open. So a worker could add, say,
  `.servo/_common/fidelity_eval.py`, which a judge loads before its own copy, and end as `pass`. A folder and a
  bytecode cache could be hidden the same way.

## Fix

- `os.path.realpath` and `os.path.islink` replace the calls that raised. The link or folder is then a change like any
  other: the stop is blocked and names it.
- `ledger._there` asks `lstat`, and only "no such file" counts as missing. A file that cannot be read is `unreadable`,
  and a link that cannot be read is named so, with the hash of what it opens.
- Any error left in the comparison counts as a change instead of ending the hook.

Sibling sweep: the gate and the checks it runs call `resolve()` too, but as their own processes, so a crash there is
recorded as `env_error` or as a failed check. The others are in commands that a person runs.

## Also in this change, from the same list

- `check` notes when the launch policy names no test command, as in the file that `init` writes. The worker may then
  run the tests only through `./oracle.sh`, and nothing said so.
- Bug 012's limits and the `ready` skill name two more: what a judge loads by itself from the target, and the contents
  of a folder that was already a link at approval.
- Spec 052-01 says which of its criteria bug 008 superseded.

## Evidence

`Jig-Teeth` names the self-link test. It imitates the older Pythons, so it fails before the fix on every version. The
other cases are in `WEAKEN` (check, approve, launch, worker, hook) and in the tests beside it. Each fails before the
fix on at least one of Python 3.9 and 3.14, or, for the unreadable link on 3.9, with `realpath` alone. The cases that
need macOS file permissions run only there.
