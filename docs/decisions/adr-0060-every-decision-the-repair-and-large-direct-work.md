---
status: accepted
---

# ADR-0060: An answer for every decision, a look at the repair, and large direct work is read too

## Context

jig's proposed decision 0018 plans less and leans more on the review. Larger work often comes as one piece, or as a direct request without a slice. The owner, 2026-12-30: "then we need to make sure to change it accordingly".
Three things in servo don't fit that yet:

- **It reads only slices and bug fixes.** All else is "nothing claimed" and passes. Large direct work would reach main with no independent review at all.
- **A later reviewer isn't told to look for what the repair broke.** They get its diff, but the prompt only asks whether each old blocker is solved. In a larger project a repair of 543 lines brought at least two new wrong answers and broke two hidden
  checks, while the project's own tests showed nothing. A fresh agent that looked at the repair alone found the causes. That agent could run small scripts, which servo's reviewer can't. How much one finds by reading was not tried.
- **Its reviewer is told to go through the decisions, but doesn't show what came out.** In the same project one decision was broken in part, and none of 14 reviews named it. Readers who had to answer for each decision found it in both
  results that broke it. Of two more, asked in the same way, one found it and the other wrote "kept". So it helps, and is no proof.

## Decision

1. **The reviewer answers for each decision in force:** not touched, kept, or broken. Broken needs a place and an input that shows it, as any blocker does. An answer that leaves a decision out is no verdict.
2. **After a failed review, the next reviewer also looks at the repair by itself:** what is wrong in it, and what worked before it and no longer does. The verdict is still about the whole change.
3. **`review.direct` in `servo.json` says from how many changed lines a pull request that claims nothing is reviewed too.** Without it, none is, as today. Only lines in files count that servo calls code: not `docs`, `tests` or the owner's files. There is no slice to compare with, so the reviewer
   judges decisions, behaviour that broke, weakened tests and harm. What the author says about the change is no measure.

`review.direct` is read from main. What holds stays: a required check can't be averaged away, unknown is never a pass, the reviewer runs nothing, and in the end the owner decides.

## Options rejected

- **Two reviewers at the same time.** It was tried on that project, on 2026-12-30. It began with 17 known faults and ended with 13, one of them new, where at most 8 were allowed, and cost almost twice as much as one review with one repair, which ended with 13 too.
- **A later reviewer who reads only the repair.** Then nobody would have seen the whole that is merged.
- **Every pull request is reviewed.** A changed comment would cost money and wait for somebody to start the review.
- **servo counts parts, as jig does.** That takes a judgement. Lines can be counted, though a small change can do harm too.
- **A word in the pull request asks for the review.** Then the one who is judged decides whether there is a judge.

## Consequences

- The limit for a review stays what it is, twice `max_usd`. But a large change needs more of it: three reviews of a whole feature cost $1.95 to $2.32 each, with a stronger model. A project that sets `direct` may have to raise `max_usd`, or it gets no verdict.
- One repair and one look fit into the two rounds that a project has without a setting, and jig's proposed 0018 ends there too. More rounds are no promise of fewer faults: in the project above a second repair mended five faults and brought back five that the first had mended. Whether a project
  should have fewer than the 4 that `escalate` in `hopper.json` needs was not tried.
- An older servo refuses a field that it doesn't know. So a project first moves its pin and its own copy, and then sets `direct`.
- With `direct`, a large pull request by hand waits until somebody runs `servo review`.

## Replaces

In [ADR-0057](adr-0057-names-that-say-what-is-checked.md), point 3, for changes as large as `direct` or larger: that the status of a change that nobody read is a success. In [ADR-0055](adr-0055-one-check-on-the-pull-request.md), point 5: that only slices and bug fixes are reviewed. Rounds are counted as before.
