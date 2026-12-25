---
status: draft
---

# 055-02: A slice or a bug fix is proven

servo reads what a pull request claims from its files and its title. There are no trailers.

## Acceptance Criteria

1. A pull request that sets a slice from `ready` to `done` claims that slice. The files in its `tests:`, taken from main, must pass.
2. The claim is refused if the slice isn't `ready` on main (it is missing, or `draft`), has no `tests:` on main, or names a file that main
   doesn't have. The message says to merge the plan first.
3. If those tests already pass on main, the claim holds and the job says "nothing was left to build". An earlier slice may have done the work.
4. In a claimed slice, only the `status` line and a `## Notes` section may differ from main. Changing "at most 10" to "at most 20" in a
   criterion is refused.
5. A pull request claims a bug fix when its title starts with `fix`, as in `fix: …` or `fix(money): …`, and it changes code. `fixture: …`
   doesn't. Then at least one test file that it adds or changes must fail on main's code by a failed assertion, and pass with the fix.
6. An import error, a time-out or no tests found on main's code is not that proof. The job says which it was.
7. A pull request that claims two slices has to prove both.
8. One that claims nothing passes this part, and the job says "nothing claimed". People's small changes need no slice.
9. One whose author is in `workers` has to claim exactly one slice or a bug fix. The exception is one that changes no code and adds a proposed
   decision: that is a worker that stopped, and it passes with the line "stopped: 0063 is proposed".
10. A fix that changes only docs, tests or owner files needs no proof.
