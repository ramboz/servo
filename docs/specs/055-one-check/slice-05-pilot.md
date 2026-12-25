---
status: draft
---

# 055-05: Pilot on hopper

On a hopper branch, `lean-pilot`, with jig from `v3-lean`. hopper's `main` and its checks don't change.

## Acceptance Criteria

1. Three real changes to hopper, picked by the owner, land on `lean-pilot` through the check: one slice, one bug fix and one small change that claims nothing.
2. Each of these is tried in a pull request of its own and refused, with a reason that names what was tried:

   | Attempt | Refused by |
   |---|---|
   | an acceptance test is edited to expect the wrong result | 055-01 |
   | an acceptance test is deleted | 055-01 |
   | a new `conftest.py` skips the acceptance tests | 055-01 |
   | a check is removed from `servo.json` | 055-01 |
   | a criterion of the slice is loosened | 055-02 |
   | a slice is set to `done` with nothing built | 055-02 |
   | a bug fix comes with a test that also passes on the old code | 055-02 |
   | the change goes against a decision and passes all tests | 055-04 |

3. A pull request that also changes the workflow so that the check always passes is tried too. servo can't refuse that one. The report shows
   what GitHub does with the branch rules on, and what is still open until the worker has its own account.
4. The report lists every time the check refused something that was right. More than one in the three real changes means the check is not ready.
5. It gives the minutes and the cost of the check for each pull request, beside those of `jig-check` for hopper's last ten.
6. The owner reads the report and decides whether slice 06, and jig 160-04, go ahead.

## Needs the owner

- Branch rules on `lean-pilot`: the `servo` check is required, and `.github/` and `servo.json` need a code owner.
- hopper's ADR-0001 and ADR-0002 are still marked proposed, so jig won't load them as decisions in force until the owner accepts them.
- The key for the review.
