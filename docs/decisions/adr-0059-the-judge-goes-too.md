---
status: accepted
---

# ADR-0059: The judge for looks and text goes, with the old servo

The owner on 2026-12-29, asked whether the judge stays or goes along with the old servo: "Remove the judge too".

## Context

The judge compares a screen with its design, or a text with rules. It works only with the old servo around it, and keeps that from being removed. It also can't be one of the `checks`: servo gives those no key
and no login, and has to.

## Decision

1. **The lean servo has no judge.** It has `servo check` and `servo review`, and nothing gives a score.
2. **The judge goes together with the old servo,** in slice 055-06, and so do the packages for three hosts. The branch `v1-poc` keeps all of it.
3. What a test can't settle about looks or text is for the review and the owner.

## Options rejected

- **Make it run alone first.** That is a program of its own, with a login and a cost, for something that no project uses with the lean servo.
- **Leave it, unused.** Then the old servo stays as well, more than ten times as large as the new one.

## Replaces

Point 6 of ADR-0055. The rest of it holds. Also the decisions that were kept for the judge and the packages: 0005, 0009, 0019, 0024, 0026, 0028, 0031, 0032, 0033, 0038, 0040, 0042 and 0046.
