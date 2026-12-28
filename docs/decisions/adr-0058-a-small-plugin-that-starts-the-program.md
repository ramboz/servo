---
status: accepted
---

# ADR-0058: servo is also a small plugin, with two skills that start the program

The owner on 2026-12-28: "wouldn't a simple servo plugin with a review skill that triggers the script be more appropriate?", and on the check: "that way we can pre-validate before we push to github, no?"
The merge of the plan that brings this file accepts it.

## Context

The program needs a clone and a line in the `PATH`, while jig, gauge and hopper install as plugins. In a session nobody hears that `servo check` and `servo review` exist. The only plugin in this repo is `servo-v1`, the old servo.

## Decision

1. **The folder `check/` is the plugin `servo`.** It has the program and two skills, `check` and `review`. The skills start the program and say in plain words what came of it. They judge nothing themselves.
2. **They run only when the person asks.** A check takes as long as the project's tests, and a review uses the person's allowance and writes on the pull request.
3. **No hook, no agent, and no second reviewer in the session.** ADR-0055 says why judging from inside a session was given up. That holds.
4. **The check on GitHub stays the one that counts.** It is named by a commit in the project's workflow, as before, and the plugin changes nothing about it.
5. **It is followed on a branch that moves only at a release,** as in [jig's decision 0010](https://github.com/ramboz/jig/blob/v3-lean/docs/decisions/adr-0010-how-releases-reach-people.md). A clone goes on working.

## Replaces

What slice 055-06 says: that a skill for the check isn't needed. It was written when hopper's setup was the only way in.

## Options rejected

- **One skill for both.** One is free and comes before the push. The other costs money, needs a pull request and writes on it.
- **The five skills of the old servo.** They serve the oracle and the gate, which go.
- **A check on each push, by a hook.** It would hold up each push for as long as the tests take. jig already stops a commit or push with a secret.
- **A folder of its own with a copy of the program.** The two copies would soon differ.
