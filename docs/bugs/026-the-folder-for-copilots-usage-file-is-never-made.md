---
status: DONE
severity: medium
reported: 2026-12-25
regression_test: skills/ready/test_ready.py::test_copilot_launch_reports_usage_to_a_file_the_ledger_settles_from
---

# Bug 026: the folder for Copilot's usage file is never made

> [Issue 132](https://github.com/ramboz/servo/issues/132). The owner asked for the fix on 2026-12-25.

## Symptom

For Copilot, `launch` prints `--usage-output-file <ledger folder>/usage/<run id>.json`, but nothing makes the `usage`
folder. A stand-in for `copilot` that writes to that path fails with "No such file or directory".

Without the file, servo can settle the run only from Copilot's session log, and only if a final total was logged there.
Otherwise the run counts at its full reservation until someone settles it by hand.

## Root cause

`launch` made up the path and wrote it in the ledger, and left the folder to Copilot. The test of this path made the folder
itself before it wrote the file, so it passed.

## Fix

`launch` makes the folder just before it writes the run's line in the ledger. The path is absolute and beside the ledger,
so the folder is also there when hopper runs the command in another worktree, and when `SERVO_LEDGER` names the ledger.
The printed command is the same as before. Claude and Codex launches make no folder.

- **If the folder cannot be made,** `launch` refuses (`no_usage_folder`). It prints no command and reserves nothing.
- **The folder ignores itself in git,** with a `.gitignore` of `*` as in bug 010. The default ledger is inside `.git`, but
  `SERVO_LEDGER` may name a place in the repository. An untracked usage file there would count as uncommitted work, and as
  a file that a later Copilot run must leave as it is (bug 024).

Not chosen: `start`, which runs just before Copilot. It would refuse only after hopper has claimed the slice, and after the
budget was reserved.

## Limits

- Only the `usage` folder is covered. A ledger that `SERVO_LEDGER` puts in the repository, and the `launch` folder beside it
  (bug 024), are still untracked files there unless the repository ignores them.
- If `usage` beside such a ledger is already a folder of the project's own, it gets the `.gitignore` too, unless it has one.

## Not checked

- Whether the real Copilot CLI makes the folder itself. No paid run was made; the tests use a stand-in.
