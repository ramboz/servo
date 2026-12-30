---
status: proposed
---

# ADR-0060: Two reviewers at once, an answer for every decision, and large direct work is read too

## Context

jig's proposed decision 0018 plans less and leans more on the review. Larger work often comes as one piece, or as a direct request without a slice. The owner, 2026-12-30: "then we need to make sure to change it accordingly".
Three things in servo don't fit that yet:

- **It reads only slices and bug fixes.** All else is "nothing claimed" and passes. Large direct work would reach main with no independent review at all.
- **It gives one review for each version.** In a larger project, three readers of the same result found 6, 8 and 11 of 16 known faults, and any two of them together 12 to 14.
- **Its reviewer is told to go through the decisions, but doesn't show what came out.** In the same project one decision was broken in part, and none of 14 reviews named it. Readers who had to answer for each decision, with its sentence
  and the place in the code, found it in both results that broke it.

## Decision

1. **The reviewer answers for each decision in force:** not touched, kept, or broken. Broken needs a place and an input that shows it, as any blocker does. An answer that leaves a decision out is no verdict.
2. **`review.at_once` in `servo.json` says how many reviewers read a new slice or large direct work at the same time:** 1 or 2, and 1 without it. They know nothing of each other. A blocker of one is enough to fail, also if the other gave no verdict, and a pass needs both. A later round, and
   a bug fix, has one. Together they are one round and one verdict.
3. **`review.direct` in `servo.json` says from how many changed lines a pull request that claims nothing is reviewed too.** Without it, none is, as today. Only lines in files count that servo calls code: not `docs`, `tests` or the owner's files. There is no slice to compare with, so the reviewer
   judges decisions, behaviour that broke, weakened tests and harm. What the author says about the change is no measure.

All three are read from main. What holds stays: a required check can't be averaged away, unknown is never a pass, the reviewer runs nothing, and in the end the owner decides.

## Options rejected

- **Two reviewers for everybody.** It doubles the cost of small slices, where one was enough so far.
- **Two in every round.** After the first, the question is mostly whether the blockers are gone.
- **Every pull request is reviewed.** A changed comment would cost money and wait for somebody to start the review.
- **servo counts parts, as jig does.** That takes a judgement. Lines can be counted, though a small change can do harm too.
- **A word in the pull request asks for the review.** Then the one who is judged decides whether there is a judge.

## Consequences

- A review can cost up to four times `max_usd` in place of twice. hopper reserves room for it in the day's limit, so it has to know `at_once` before a project may set it.
- An older servo refuses a field that it doesn't know. So a project first moves its pin and its own copy, and then sets one.
- With `direct`, a large pull request by hand waits until somebody runs `servo review`.

## Replaces

In [ADR-0057](adr-0057-names-that-say-what-is-checked.md), point 3, for changes as large as `direct` or larger: that the status of a change that nobody read is a success. In [ADR-0055](adr-0055-one-check-on-the-pull-request.md), point 5: that only slices and bug fixes are reviewed, and that one agent does it. In [ADR-0056](adr-0056-as-many-reviews-as-main-says.md) nothing: rounds are counted as before.
