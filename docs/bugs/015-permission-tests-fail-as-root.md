---
status: DONE
severity: low
reported: 2026-12-21
regression_test: scripts/test_stop_hook.py::test_a_folder_that_cannot_be_listed_does_not_pass
---

# Bug 015: five permission tests fail when the suite runs as root

> Reported by the coordinating session while checking the beta.4 release (PR 116, closed for PR 115). The owner
> asked for this record and a fix.
>
> Filed as bug 014, then renumbered to 015 because PR 118 took 014 first. Commit 6e6868e still says 014.

## Symptom

Run as root, which is usual in a cloud container, the suite has 5 failures, on `v1-poc` at b36e251 as on the
release branch. GitHub CI runs as a normal user and passes them.

- `skills/ready/test_launch_pins.py::test_a_launched_worker_cannot_pass_by_weakening_its_oracle`, the case
  `.servo/x/y, in a folder that cannot be entered`, for Claude and for Copilot.
- `scripts/test_stop_hook.py::test_forged_bytecode_beside_an_approved_script_is_not_run[read-only]`.
- `scripts/test_stop_hook.py::test_a_folder_that_cannot_be_listed_does_not_pass`, `checks` and `checks/argparse`.

## Root cause

The fixtures use `chmod` to make a folder that cannot be entered, listed or written. Root ignores a folder's mode,
so the fixture never sets up the case it tests. The code under test is not at fault.

## Do the guards still hold as root?

Yes. In every case the hook still blocks; the tests fail on what it names, or in their own cleanup:

- **A folder that cannot be entered:** root enters `.servo/x` and finds an empty folder `y`, which changes no
  score. The hook blocks on the low score and names nothing.
- **A folder that cannot be listed:** root lists it, and the hook names the file inside (`checks/__init__.py`)
  instead of the folder. It blocks.
- **A read-only `__pycache__`:** root can delete it, and the hook does, so the forged bytecode never runs. The test
  then fails in its own cleanup, which restores a mode on a folder that is gone.

## Fix

Those five cases are skipped when `os.geteuid() == 0`, each with the reason "root ignores the folder's mode
(bug 015)" and a comment saying why the guard still holds. Nothing else changes, and no other test is skipped.

The `regression_test` above passes, and guards, wherever folder modes apply; as root it is skipped, which is the
point of this fix.

## Verified

- As root: 109 passed and exactly these 5 skipped, in the two files.
- As an unprivileged user (`runuser -u nobody`, on a copy of the repo): 114 passed and none skipped, so the five
  still run, and pass, wherever modes apply.
