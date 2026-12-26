---
status: ready
---

# 055-01: A pull request is judged by main's rules

## Acceptance Criteria

1. With `unit` and `lint` in `servo.json`, both passing, the `servo` job passes and prints one line for each. If `lint` exits 1, the
   job fails, names `lint` and shows the end of its output. Exit 2 or higher, or a signal, fails it too. `unit` still runs and is reported.
2. `servo.json` is read from main. A pull request that removes `lint` from its own copy, or empties the file, is judged by both checks.
3. Acceptance tests are taken from main. A pull request that edits, deletes, renames or replaces one by a link is judged by main's version.
4. A pull request that changes an owner file and also code or `tests` is refused, with the files listed. A plan passes, and the job says that the
   owner's approval is what counts and lists each acceptance test and check it changes or removes.
5. A pull request that changes code may add a decision with `status: proposed`. Changing, deleting or accepting a decision in the same pull
   request is refused.
6. When code or tests change, the acceptance tests of every slice that is `done` on main run, with `tests:` read from main, so an earlier slice that breaks
   is caught. Setting 003-01 back to `ready`, or removing its `tests:` or its file, doesn't stop them. Those of `draft` and `ready`
   slices don't run. Done slices without `tests:` are counted in one line and fail nothing.
7. These are not known, and fail the job: a command that isn't found, one that runs past `timeout_minutes`, one that is killed, a test run
   without a readable report, and a named test file of which no test passed, for instance as all were skipped. With a limit of 10 minutes, one that ends at 9:59 counts and one still running at 10:00 is stopped.
8. No `servo.json` on main fails the job with the reason "not set up". So does one that isn't valid, with the key that is wrong.
9. All that servo can tell without running code, it settles before it runs any. A test that overwrites servo's files, `servo.json` or the
   job's output while it runs doesn't change the verdict.
10. Commands from the project see no token or key: a check that prints its environment shows none, and `git push` from it fails.
11. A pull request that changes only docs and claims nothing (055-02) passes without running the checks, and the job says so.
12. `servo check --base origin/main` in a checkout gives the same result for the same code, so an agent can look before it pushes. What it
    can't know there, such as the review, it lists as "not checked here".

## Notes

- `check/servo_check/__init__.py` says who is trusted. servo compares main with the *merge* of the pull request into it, made in memory with
  `git merge-tree`, so a checkout behind main gets the same answer as GitHub's merge. Needs git 2.41. A conflict is not known.
- A test that a slice on main names in `tests:` is an owner file, wherever it is. `servo.json`, `.jig/secret-allow` and
  `.github/workflows/**` always are.
- Each test file is run on its own, so every test in the report belongs to it. Runners name files too differently to tell them apart.
- A plan that would leave main with a `servo.json` that isn't valid is refused: after it, every pull request would fail, the repair too.
- A key in `servo.json` that servo doesn't know is refused, as a mistyped `workers` would switch a rule off in silence.
- Tests that pass although the command ends with another exit code than 0 are not known.
- On a worker's branch the rules for owner files, decisions and slices hold without code changes too. Otherwise "stopped" (055-02, 9)
  would be a way to change a plan.
- A pull request that takes the tests of a done slice out of the check, by its status, its `tests:` or its file, gets a line that says so. With
  code it is refused anyway.
- A process that leaves its process group outlives a time-out. Criterion 7 holds for the group.
- Added for hopper spec 004, at the coordinator's request, not in the criteria:
  - `--static` settles all that needs no code to run, and runs nothing. It says that the tests were not run, and exits with 3, never 0,
    when it refused nothing. In `--json` the verdict is then `pass` with `"static": true`.
  - `--json` prints one object on stdout: `verdict` (`pass`, `fail`, `unknown`), `static`, `claims` (`slices`, and `fix`, which is `null`
    without a title), `stopped` (the id of the proposed decision, or `null`), `reasons` and `not_checked`. The lines go to stderr.
  - `--head` takes a commit or a branch that need not be checked out. The branch's name comes from it, or from `--branch` for a commit.
