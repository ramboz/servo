---
status: ready
---

# 055-02: A slice or a bug fix is proven

servo reads what a pull request claims from its files and its title. There are no trailers.

## Acceptance Criteria

1. A pull request that sets a slice from `ready` to `done` claims that slice. The files in its `tests:`, taken from main, are run and must
   pass, also when nothing but the status changed.
2. The claim is refused if the slice isn't `ready` on main (it is missing, or `draft`), has no `tests:` on main, or names a file that main
   doesn't have. The message says to merge the plan first.
3. If those tests already pass on main, the claim holds and the job says "nothing was left to build". An earlier slice may have done the work.
4. In a claimed slice, only the `status` line and a `## Notes` section may differ from main. Changing "at most 10" to "at most 20" in a
   criterion is refused. Together with code, a slice that isn't claimed may not differ at all.
5. A pull request claims a bug fix when its title starts with `fix`, as in `fix: …` or `fix(money): …`, and it changes code. `fixture: …`
   doesn't. Then at least one of the `tests` that it adds or changes must fail on main's code, and pass with the fix.
6. It has to fail as a test, which the report calls a failure. A file that can't be loaded, for instance for an import error, a time-out, or no test
   run on main's code is not that proof. The job says which it was.
7. A pull request that claims two slices has to prove both.
8. One that claims nothing passes this part, and the job says "nothing claimed". People's small changes need no slice.
9. One whose branch matches `workers` has to claim something: exactly one slice, or a bug fix, or one slice that is a bug fix and proves both. The exception is one that changes no code and adds a proposed
   decision: that is a worker that stopped, and it passes with the line "stopped: 0063 is proposed".
10. A fix that changes no code, such as one of a flaky test, needs no proof.
11. Changing the title of an open pull request runs the check again: `chore: …` that becomes `fix: …` then has to be proven.
12. `servo check` in a checkout takes `--title`, and reads the branch by itself. Without a title it says that it could not tell whether this is a fix.

## Notes

- "Starts with `fix`" is the whole word in any letter case: `Fix the total` and `fix!: …` count, `fixture: …` and `fixes …` don't.
- The proof is one test by name that fails on main's code and only passes with the fix. Node's runner gives two tests with one name in two
  `describe` blocks the same name in its report. If one of them fails on main and both pass with the fix, that counts. With an error among
  them it doesn't. pytest calls a file that
  can't be loaded an error. Node's runner reports it as a failed test with the file's name, and a file without tests as a passed one. So a
  result named after the file is an error when it failed, and is not counted when it passed.
- "Nothing was left to build" needs a run on main's code, so a claim with code sets up and tests a second copy. If `setup` fails there, for
  instance as the slice brings what it reads, the job says so and the claim holds. The proof of a bug fix is then not known.
- A file that is named like a slice, with a number after `slice`, or a link where slices would be, and that can't be read as one is refused
  when the pull request adds it, changes its status, or changes it together with code. Those on main already are named, the first four. Slices are read as jig reads them, with a byte order mark and any kind of line end.
- A slice has moved, and is no new one, when the file with its number is gone from the old place. Another spec with the same number is no plan.
- A claim counts wherever the slice's file is listed. If that is in `owner_files`, the claimed file isn't one of the plan's.
- On a worker's branch, a fix that changes no code claims nothing and is refused (criterion 9 over 10). So is a worker that stopped and also
  changes `tests`.
- Without a title, a worker's branch that claims no slice is "not checked here", as it may be a fix.
- A slice counts as done when `done` is anywhere in its status, so `status: ready` and `status: done` together don't hide a claim.
