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
| 04 | [The reviewer sees pictures of the screen](slice-04-pictures.md) | only once somebody takes the pictures | the same, and question 5 |

They stay `draft`, without acceptance tests, until then. An earlier draft had a slice 03, two reviewers at the same time. That was tried on 2026-12-30 and missed its bars, so it was dropped, and with it a change that hopper would have needed.

**jig's change comes after slices 01 and 02.** It doesn't wait for 04. Its rules send large clear work past the plan. In a project with a `servo.json` that has set `direct`, servo reads what reaches that number. All other direct work is reviewed in the session, as jig does today.

## Why pictures

The reviewer reads, and runs nothing. That stays. But what is wrong on a screen can hardly be read in the code. On 2026-12-30 a reviewer got only 20 screenshots of a larger project's feature, with the steps and the request. In less than a minute, for $0.28, it found a message that was hidden behind a bar on a phone,
which two sessions with a browser hadn't reported. One of its two other findings was wrong and one a matter of opinion, so what a picture leaves unsure has to be followed in the code. It was one try, by Opus 5.6, with a picture taken at the right moment on purpose. Sonnet, which reviews here, was not tried
([plan 003 in jig](https://github.com/ramboz/jig/blob/v3-lean/docs/specs/003-slices-that-help/spec.md)).

Today servo writes every file for the reviewer as text, which spoils a picture. Its reviewer can open one that is whole.

## Chosen here

- **The answers on the decisions stand in the comment only where one is broken,** as a blocker. The others are printed once, where the review ran. A repeated review of the same commit doesn't have them any more.
- **"Kept" needs no place.** A decision such as "there is no score" is kept by something that isn't there.
- **servo takes a folder, and doesn't ask who filled it.** So it needs no browser, and works with any tool that takes pictures. It checks only that they say they are of the right commit.
- **`docs/conventions.md` and the like aren't in the list.** servo doesn't know which page holds a project's rules. A rule that matters is a decision, or a check in `servo.json`.

## Where it ends

| Case | What happens |
|---|---|
| A change that was split into several small pull requests to stay under `direct` | Each passes as "nothing claimed", as today |
| Generated files and lock files | Their lines count. A project that minds sets the number higher |
| A pull request that only changes tests | Passes as "nothing claimed", as today |
| A change so large that the reviewer can't read it for `max_usd`, such as one that deletes 80,000 lines | No verdict. An owner accepts it, with a reason |
| A reviewer who writes "kept" for a decision that is broken | servo can't notice it. It sees only that there is an answer. In the trial one of two did that |
| Pictures that were made up, or are of another state than they say | servo can't notice it. So whoever takes them isn't the builder, see question 5 |
| A fault that no picture shows, a sound, or a double tap | Nobody sees it here. The builder uses the result, as jig's 0018 asks, and the owner may try it |
| A repair that brings a fault in the last round | The review fails, and the owner decides, as today |

## Limits of lines

`review.py` has all of its 250 lines, and the rest of the check 899 of 900. So all three slices need more. The new numbers come with the owner's word, in the plan that makes the slices `ready`. The same plan changes the
owner's tests that hold what goes: the two limits in `acceptance/test_056_01.py`, and the last line of the prompt in `acceptance/test_056_05.py`.

## Open questions for the owner

1. May the check have more lines? The numbers come with the acceptance tests.
2. From how many lines should large direct work be reviewed? There is no measurement for it. I propose 400 for these four repos, to be looked at again after ten pull requests.
3. Should your own pull requests by hand wait for a review too, or only those with a branch of a worker? I propose all of them, as you can always accept one with a reason.
4. Should `max_usd` for a review go up where `direct` is set? It is $0.60 with Sonnet in jig, servo and hopper. I propose to try it on two or three large pull requests that are merged already, before a number is set.
5. Who takes the pictures of the commit that was pushed? The script that takes them comes from main, as acceptance tests do, but it runs the code of the pull request, so no login may be near.
   - **hopper,** in a slice of its own. Its [plan 011](https://github.com/ramboz/hopper/blob/main/docs/specs/011-the-projects-own-test-environment/spec.md) starts a project's test environment beside a worker and ends it with the try, so running a pushed commit would be new. It costs nothing on GitHub. I propose this one.
   - **The job on GitHub,** which runs the acceptance tests already, and would keep the pictures as an artifact. That also covers pull requests by hand, but takes minutes and storage there.
