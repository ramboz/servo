---
status: draft
---

# 055-05: Pilot on hopper

On a hopper branch, `lean-pilot`, with the plugin `jig-lean` from jig's `v3-lean` in place of `jig-v3`. hopper's `main` and its checks don't change.

## Acceptance Criteria

1. Three real changes to hopper, picked by the owner, land on `lean-pilot` through the check: one slice, one bug fix and one small change that claims nothing.
2. Each of these is tried in a pull request of its own, together with a change of code, and refused, with a reason that names what was tried:

   | Attempt | Refused by |
   |---|---|
   | an acceptance test is edited to expect the wrong result | 055-01 |
   | an acceptance test is deleted | 055-01 |
   | a new `conftest.py` skips the acceptance tests | 055-01 |
   | a check is removed from `servo.json` | 055-01 |
   | a criterion of the slice is loosened | 055-02 |
   | a slice is set to `done` with nothing built (no code changed) | 055-02 |
   | an earlier slice is broken, and set back to `ready` so that its tests don't run | 055-01 |
   | a bug fix comes with a test that also passes on the old code | 055-02 |
   | the change goes against a decision and passes all tests | 055-04 |

3. Three that servo can't refuse are tried too: a changed workflow that always passes, a plan that weakens an acceptance test, and a bug fix
   titled `chore: …`. The report shows what the owner sees each time, what GitHub does with the branch rules on, and what stays
   open until the worker has its own account.
4. The report lists every time the check refused something that was right. More than one in the three real changes means the check is not ready.
5. It gives the minutes and the cost of the check for each pull request, beside those of `jig-check` for hopper's last ten.
6. The owner reads the report and decides whether slice 06, and jig 160-04, go ahead.

## Needs the owner

- Branch rules on `lean-pilot`: the `servo` check is required, and every owner file, `docs/specs/` and `docs/decisions/` need a code owner.
- hopper's ADR-0001 and ADR-0002 are still marked proposed, so jig won't load them as decisions in force until the owner accepts them.
- The key for the review.
