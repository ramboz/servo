# Vision: servo

> *servo (noun): a mechanism that compares what is with what should be, and corrects the difference.*

## In one sentence

servo answers one question on each pull request, by rules that the author of the change can't touch: is this work what was agreed?

## The problem

An agent that builds something also says that it is done, and often wrote the tests that agree. It can loosen a test, drop a check or rewrite a criterion, by
mistake or because that is the shortest way to green. A person who has to look for that in each change has gained little from the agent.

Earlier versions of servo judged a run from inside it, with a gate, a hook and a ledger of their own. Most of their bugs were in that machinery and not in the
judging, and in a comparison ordinary acceptance tests with a fresh review did as well for less
([ADR-0055](decisions/adr-0055-one-check-on-the-pull-request.md)).

## What servo does about it

- It takes the rules, the acceptance tests and the decisions from main, never from the pull request.
- It asks for proof of what a pull request claims: the tests of the slice pass, or the test of the fix failed before.
- It runs the acceptance tests of all finished slices again, so that new work doesn't break old work unseen.
- It lets a fresh agent read each slice and each fix, for what tests don't show.
- It says why it refuses, in words that the next worker can use.

## Who it is for

Developers with a project on GitHub that has tests, who let agents write code there, attended or not.

It is not for finding out what to build, and it doesn't replace good tests.

## Principles

1. **Main's rules.** Nobody loosens a check in the pull request that it judges.
2. **Unknown is never a pass.** A command that can't run, a time-out, no tests found or a review without a verdict fails the check.
3. **The owner's tests are the measure.** They are ordinary test files. There are no scores, and nothing required can be averaged away.
4. **One gate.** It stands on the pull request and nowhere else. The same check can be run by hand before that.
5. **Someone else reviews.** After two failed reviews of a piece of work, or as many as main says, the owner decides.
6. **The owner decides** on merging, on decisions and on spending.
7. **Small.** At most 820 lines of Python for the check and 240 for the review, the optional judge not counted.

## What servo will not become

- Something that starts, steers or pays for the agents that build. That is hopper. servo starts only its reviewer, with a cap of its own.
- A guide for how to write a plan. That is jig.
- Something that merges.
- A replacement for your test runner, your linter or GitHub's branch rules. It uses them.

## How we know it works

- Each attempt to cheat that [spec 055](specs/055-one-check/slice-05-pilot.md) lists is refused, for the reason given.
- In three real changes it refuses at most once something that was right.

The evidence so far is ten small slices of one project. The first real test is [the demo](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/plan.md),
which hasn't run yet.
