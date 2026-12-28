---
status: accepted
---

# ADR-0057: the two results are called `servo-tests-and-rules` and `servo-code-review`

The owner chose the names on 2026-12-28. About the old ones: "a regular user will not get what those are about".

## Context

`servo` and `servo-review` don't say what they look at. And `servo-review` turns green with "nothing claimed" when nobody has read the change.

## Decision

1. **`servo-tests-and-rules`** is the job that runs the project's checks and acceptance tests, looks for secrets, and holds a change to the rules on main.
   **`servo-code-review`** is the status that says what a fresh agent found.
2. **The old names go on working.** A project changes to the new ones by the name of the job in its workflow, and servo gives the status the name that goes with it.
   One run sets only one of them. hopper and gauge know both pairs.
   servo reads the workflow in the pull request merged with main, as GitHub does. It takes only the names from it, and all rules still come from main. A wrong name can't let a change
   pass: the result that the branch rules ask for is then missing.
3. **A status for a change that nobody read starts with "not reviewed".** It stays a success, or direct work couldn't be merged. If an owner accepted the change
   with `servo: accept`, it says so, as before.
4. **Later texts use the same words in all four tools:** secret scan, code review, security review. Messages that are there already change when they are touched anyway.

## Replaces

The names `servo` and `servo-review` in points 1 and 5 of [ADR-0055](adr-0055-one-check-on-the-pull-request.md), for projects that change to the new ones. The rest of it holds.

## Options rejected

- **`servo-compliance`.** It could as well mean that the criteria are met, which is the review's part.
- **`servo-craft-review`.** Style is no blocker in it.
- **Set both statuses for a while.** Every pull request would show the same thing twice.
- **Only new names.** Each project whose branch rules ask for the old ones could merge nothing.
