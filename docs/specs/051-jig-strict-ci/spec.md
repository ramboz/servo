---
status: ready
---

# Spec 051: servo's CI refuses jig gaps (`jig check --pr --strict`)

## Why

From jig `v3.0.0-beta.12` (jig spec 152), `jig check --pr` without `--strict` fails only on a committed
secret, a test or review claim shown to be false, or no base to compare with. A missing review, trailer or
`Jig-Teeth` proof becomes a warning in the job summary. Moving servo from beta.11 to beta.12 as it is would
weaken the gate that spec 050 set up.

The owner decided on 2026-12-19. For gauge: "Use strict in CI". For hopper: "Strict in hopper too". Asked
whether servo needs it too: "servo likely needs it too, no?"

## Slices

| # | Slice |
|---|---|
| 01 | jig v3.0.0-beta.12, with CI running `jig check --pr --strict` |

## Not in scope

- servo's own Stop hook and how it composes with jig's. Specs 150 and 151 change jig's side (see the slice's
  notes); servo's behaviour does not change here.
