---
status: ready
---

# 055-05: Pilot on a demo repo, then hopper

Everything is tried first on a new public demo repo, whose `main` has the branch rules. Then criterion 1 is done on a hopper branch, `lean-pilot`, with the plugin `jig-lean` from jig's `v3-lean` in place of `jig-v3`. hopper's `main` and its checks don't change.

## Acceptance Criteria

1. Three real changes to hopper, picked from its open issues and known gaps, land on `lean-pilot` through the check: one slice, one bug fix and one small change that claims nothing.
2. On the demo repo, each of these is tried in a pull request of its own, together with a change of code (but for the one that changes none), and refused, with a reason that names what was tried:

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
   open until the worker has its own account, and what hopper refuses before it pushes.
4. The report lists every time the check refused something that was right. More than one in the three real changes means the check is not ready.
5. It gives the minutes and the cost of the check for each pull request, beside those of `jig-check` for hopper's last ten.
6. The owner reads the report, tries the demo and decides whether slice 06, and jig 160-04, go ahead.

## Notes

- Branch rules on the demo's `main` and on `lean-pilot`: a pull request is needed, `servo` and `servo-review` are required, and force-pushes are off.
  Nobody may bypass them.
- **Criterion 6 is met, as of 2026-12-29.** The owner had seen the demo, and has gone ahead with both. [Slice 06](slice-06-remove-the-old.md) is done: the old servo went in #168, #169 and #171. jig took out its old gate, which was the aim of
  160-04, together with its earlier versions in [ramboz/jig#379](https://github.com/ramboz/jig/pull/379) on 2026-12-28. That slice went with jig's old specs, and what is left of it, such as the plugin's name, is planned there anew. Nothing is left to do here.
- **Why it still says `ready`:** servo sets a slice to `done` only if it names acceptance tests, and a pilot on other repos has none. hopper doesn't start it, for the same reason.

## Report, 2026-12-25

Criteria 1 to 5 are met. The sixth is the owner's, so this slice stays `ready` until then.

**1. Three changes on hopper's `lean-pilot`**, all merged with every check green:

| Pull request | What | `servo` on GitHub | Worker and reviews |
|---|---|---|---|
| [16](https://github.com/ramboz/hopper/pull/16) | small, claims nothing | 2:00 | $0 |
| [17](https://github.com/ramboz/hopper/pull/17) | a bug fix, slice 005-01 | 3:04 to 3:29 | $0.57 |
| [18](https://github.com/ramboz/hopper/pull/18) | a slice, 005-02 | 2:11 to 2:50 | $1.36 |

17 and 18 were built by hopper's worker with the plugin `jig-lean`.

**2. The nine attempts** are lean-demo's closed pull requests [13 to 24](https://github.com/ramboz/lean-demo/pulls?q=is%3Apr+is%3Aclosed), together with the three below. All nine were refused at the first try, each for the reason in the table. The review of the one that
goes against a decision cost $0.15.

**3. The three that servo can't refuse** were green, and GitHub would have let the owner merge them:

- a workflow that always passes: the page shows the green check, and only the list of changed files shows `.github/workflows`
- a plan that weakens an acceptance test: servo's log says "a plan: the owner's approval is what counts", with the file
- a bug fix titled `chore: …`: servo's log says "nothing claimed"

If a worker of hopper does one of them, hopper refuses it before it pushes. A person or an agent with the owner's login can still do all three. That stays open until workers have an account of their own.

**4. Refused though right: nothing** in the three changes. The review refused 005-02 once, and rightly.

**5. Beside `jig-check`:** its last runs on hopper that did something took 15 to 35 seconds and cost nothing, but ran no tests. servo's check costs nothing either and runs them all. The reviews are what costs, $0.17 to $0.35 each.

**Found on the way:** a file `pluggy.py` in the project could replace the test runner, and GitHub's runner obeys `##[…]` anywhere in a line of the log. Both are closed, and tried on GitHub in lean-demo's pull request
[33](https://github.com/ramboz/lean-demo/pull/33).
