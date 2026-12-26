---
status: accepted
---

# ADR-0056: as many reviews as main says, two by default

The owner decided this on 2026-12-26: "I'd do 2 Sonnet runs and escalate to 2 Opus ones if it fails".

## Context

[ADR-0055](adr-0055-one-check-on-the-pull-request.md), point 5, has each piece of work reviewed at most twice. After the second failed review servo gives no third.
hopper now has a stronger model try again after two failed tries (hopper ADR-0005). Each of those tries needs a review, so servo's fixed two would stop it halfway.

## Decision

`review.rounds` in `servo.json` says how many failed reviews a pull request may have before only the owner can decide. It is read from main, like all rules. Without it, two, as before.

This replaces the words "at most twice" in ADR-0055, point 5. All else there stays: a fresh agent each time, one verdict for one commit, and then the owner decides.

## Options rejected

- **No limit.** Then a worker and a reviewer could go on spending against each other, with nobody looking.
- **hopper tells servo how often.** The rule would come from the one who is judged.
- **Four for everybody.** Work that is done by hand has no stronger model waiting, and a third review of the same mind's work taught little in the demo.

## Consequences

- A project that sets `escalate` in `hopper.json` has to set `rounds` to 4. hopper refuses to start otherwise.
- The most that the reviews of one pull request can cost grows with `rounds`.
