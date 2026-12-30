---
status: draft
---

# Spec 059: a better review

## Why

See [ADR-0060](../../decisions/adr-0060-every-decision-the-repair-and-large-direct-work.md), which the owner accepted on 2026-12-30. It goes with plan 003 in jig, "Fewer slices, and a better review".

## Slices

| # | Slice | Of use alone | Waits for |
|---|---|---|---|
| 01 | [An answer for every decision, and a look at the repair](slice-01-decisions-and-repairs.md) | yes | acceptance tests, and the owner's word on the lines |
| 02 | [Large direct work is read too](slice-02-direct-work.md) | yes | the same |

They stay `draft`, without acceptance tests, until then. An earlier draft had a third one, two reviewers at the same time. That was tried on 2026-12-30 and missed its bars, so it was dropped, and with it a change that hopper would have needed.

**jig's change comes after this one.** Its rules send large clear work past the plan. In a project with a `servo.json` that has set `direct`, servo reads what reaches that number. All other direct work is reviewed in the session, as jig does today.

## Chosen here

- **The answers on the decisions stand in the comment only where one is broken,** as a blocker. The others are printed once, where the review ran. A repeated review of the same commit doesn't have them any more.
- **"Kept" needs no place.** A decision such as "there is no score" is kept by something that isn't there.
- **`docs/conventions.md` and the like aren't in the list.** servo doesn't know which page holds a project's rules. A rule that matters is a decision, or a check in `servo.json`.

## Where it ends

| Case | What happens |
|---|---|
| A change that was split into several small pull requests to stay under `direct` | Each passes as "nothing claimed", as today |
| Generated files and lock files | Their lines count. A project that minds sets the number higher |
| A pull request that only changes tests | Passes as "nothing claimed", as today |
| A change so large that the reviewer can't read it for `max_usd`, such as one that deletes 80,000 lines | No verdict. An owner accepts it, with a reason |
| A reviewer who writes "kept" for a decision that is broken | servo can't notice it. It sees only that there is an answer. In the trial one of two did that |
| A repair that brings a fault in the last round | The review fails, and the owner decides, as today |

## Limits of lines

`review.py` has all of its 250 lines, and the rest of the check 899 of 900. So both slices need more. The new numbers come with the owner's word, in the plan that makes the slices `ready`. The same plan changes the
owner's tests that hold what goes: the two limits in `acceptance/test_056_01.py`, and the last line of the prompt in `acceptance/test_056_05.py`.

## Open questions for the owner

1. May the check have more lines? The numbers come with the acceptance tests.
2. From how many lines should large direct work be reviewed? There is no measurement for it. I propose 400 for these four repos, to be looked at again after ten pull requests.
3. Should your own pull requests by hand wait for a review too, or only those with a branch of a worker? I propose all of them, as you can always accept one with a reason.
4. Should `max_usd` for a review go up where `direct` is set? It is $0.60 with Sonnet in jig, servo and hopper. I propose to try it on two or three large pull requests that are merged already, before a number is set.
