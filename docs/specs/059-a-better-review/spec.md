---
status: draft
---

# Spec 059: a better review

## Why

See [ADR-0060](../../decisions/adr-0060-two-reviewers-every-decision-and-large-direct-work.md), which is proposed. It goes with plan 003 in jig, "Fewer slices, and a better review".

## Slices

| # | Slice | Of use alone | Waits for |
|---|---|---|---|
| 01 | [An answer for every decision](slice-01-every-decision.md) | yes | trial 1 of jig's plan 003: is the broken decision found when each one needs an answer? |
| 02 | [Two reviewers at once](slice-02-two-at-once.md) | yes | the same trial: does the second reviewer find faults of their own? And hopper has to know `at_once` |
| 03 | [Large direct work is read too](slice-03-direct-work.md) | yes | the owner's word on ADR-0060 |

They stay `draft`, without acceptance tests, until that is settled. **If the trial shows that one of the first two brings nothing, it is dropped, and point 1 or 2 of the decision with it.**

**jig's change comes after this one.** Its rules send large clear work past the plan. In a project with a `servo.json` that is safe only once slice 03 is released and the project has set `direct`.

## What hopper needs, before a project sets `at_once` to 2

`review_rules` in `hopper/project.py` reserves twice `max_usd` for a review. It has to be twice `max_usd` for each reviewer. That is a small change there, with a test, and is released first.

## Chosen here

- **Only the first round has two reviewers.** The first round is the one without a failed review before it.
- **Each reviewer without a verdict is asked once more, as today,** by itself. If one of them still has none, a blocker of the other is a "fail" all the same. If the other passes, there is no verdict.
- **The same blocker from both** stands twice in the comment. servo doesn't guess whether two sentences mean the same.
- **The answers on the decisions stand in the comment only where one is broken,** as a blocker. The others are printed once, where the review ran. A repeated review of the same commit doesn't have them any more.
- **"Kept" needs no place.** A decision such as "there is no score" is kept by something that isn't there.
- **A slice whose title starts with `fix` is a slice** here, and gets two reviewers. hopper writes such titles.
- **`docs/conventions.md` and the like aren't in the list.** servo doesn't know which page holds a project's rules. A rule that matters is a decision, or a check in `servo.json`.

## Where it ends

| Case | What happens |
|---|---|
| A change that was split into several small pull requests to stay under `direct` | Each passes as "nothing claimed", as today |
| Generated files and lock files | Their lines count. A project that minds sets the number higher |
| A pull request that only changes tests | Passes as "nothing claimed", as today |
| A change so large that the reviewer can't read it for `max_usd`, such as one that deletes 80,000 lines | No verdict. An owner accepts it, with a reason |
| A reviewer who writes "kept" for a decision without looking | servo can't notice it. It sees only that there is an answer |

## Limits of lines

`review.py` has all of its 250 lines, and the rest of the check 899 of 900. So each of the three slices needs more, from the first on. The new numbers come with the owner's word, in the plan that makes the slices `ready`. The same plan changes the
owner's tests that hold what goes: the two limits in `acceptance/test_056_01.py`, and the last line of the prompt in `acceptance/test_056_05.py`.

## What the guides say

`check/README.md` and the skill `review` promise that a review costs at most twice `max_usd`. With two reviewers it is four times. The person agrees to that amount before the start, so slice 02 changes both.

## Open questions for the owner

1. Do you accept ADR-0060, and more lines for the check?
2. From how many lines should large direct work be reviewed? There is no measurement for it. I propose 400 for these four repos, to be looked at again after ten pull requests.
3. Should your own pull requests by hand wait for a review too, or only those with a branch of a worker? I propose all of them, as you can always accept one with a reason.
