---
status: draft
---

# 055-01: A pull request is judged by main's rules

## Acceptance Criteria

1. With `unit` and `lint` in `servo.json`, both passing, the `servo` job passes and prints one line for each. If `lint` exits 1, the
   job fails, names `lint` and shows the end of its output. `unit` still runs and is reported.
2. `servo.json` is read from main. A pull request that removes `lint` from its own copy, or empties the file, is judged by both checks.
3. Acceptance tests are taken from main. A pull request that edits, deletes, renames or replaces one by a link is judged by main's version.
4. A pull request that changes an owner file and also anything outside `docs/` is refused, with the files listed. One that changes only
   owner files and `docs/` is a plan: it passes, and the job says that the owner's approval is what counts.
5. A pull request that changes code may add a decision with `status: proposed`. Changing, deleting or accepting a decision in the same pull
   request is refused.
6. The acceptance tests of every slice that is `done` in the pull request run, so an earlier slice that breaks is caught. Those of `draft` and
   `ready` slices don't. Done slices without `tests:` are counted in one line and fail nothing.
7. These are not known, and fail the job: a command that isn't found, one that runs past `timeout_minutes`, one that is killed, and a test run that
   finds no test. With a limit of 10 minutes, one that ends at 9:59 counts and one still running at 10:00 is stopped.
8. No `servo.json` on main fails the job with the reason "not set up". So does one that isn't valid, with the key that is wrong.
9. All that servo can tell without running code, it settles before it runs any. A test that overwrites servo's files, `servo.json` or the
   job's output while it runs doesn't change the verdict.
10. Commands from the project see no token or key: a check that prints its environment shows none, and `git push` from it fails.
11. A pull request that changes only `docs/` passes without running the checks, and the job says so.
12. `servo check --base origin/main` in a checkout gives the same result for the same code, so an agent can look before it pushes.
