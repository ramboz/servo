---
status: draft
---

# Spec 047: red tests fail the gate, and a decided gate skips the judge

## Why

[ADR-0052](../../decisions/adr-0052-deterministic-components-gate-judges.md) (Proposed) decides that test results
come before any judge. Today the oracle scores every component and averages (`templates/oracle.sh.template:57-93`),
and `judge.py install` puts the judge first (`skills/_common/fidelity_eval.py:397-409`). At the shipped defaults a
judge score can turn red tests into a pass: tests plus the judge pass on a judge score of 1.0, and tests plus lint
plus the judge on 0.75 (`skills/init/init.py:40`, `:45-54`; `skills/judge/judge.py:53`). The owner ruled that out on
2026-12-21: **red tests cannot pass.**

In a launched run the Stop hook runs the gate at every stop (`templates/stop-hook.sh:77-82`), so the judge is paid on
every red-test turn, within the hook's time limit, and nothing counts that spend (ADR-0052, Context).

This spec gives each component a kind (`deterministic`, `test` or `judged`), makes a `test` component below 1.0 fail
the gate whatever the composite, runs deterministic components first, and skips the judges once a fail is decided.
The result says what it skipped, and how many judge calls that saved. A turn that skipped the judges does not count
toward the Stop hook's plateau, so three red-test stops no longer end a run that has a judge (owner, 2026-12-25).

Read on `v1-poc` at `69357da`. No run was made for this spec. It re-anchors main's spec 047 (at `71e2da9`): its
slice 03, which surfaced the skip in the deleted loop, is folded into slice 01 here, and its required-runtime slice
moves into `gate.py`, where v1 folded `required_runtime.py`.

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [Kinds, the floor and the skip, on a plain oracle](slice-01-plain-oracle-skip.md) | — |
| 02 | [The floor, and the skip if it earns it, on the required path](slice-02-required-path.md) | 01 |

Slice 02 ships its floor half in any case. Its skip half waits until the owner has read slice 01's skip counts from
real runs (ADR-0052's third kill criterion).

## Not in scope

- A floor for anything but test components. Lint and spec-oracle checks stay averaged; a must-hold check stays
  ADR-0044's `required` flag.
- Routing the test suite through a required check (ADR-0052 Option F).
- Changing the judge's default weight or the default `THRESHOLD`, so that one default judge can fail a build whose
  tests are green. ADR-0052's Consequences say what the judge still decides without it.
- A brake of its own for red-test turns. The turn cap and the launch's time limit bound them (ADR-0052, clause 8).
- Telling apart a suite that failed from one that could not run (no tests collected, a missing local package). The
  floor's reason says the tests did not pass. Mapping those exits to rc 2 changes six fragments: a follow-up.
- Counting the judge's spend in dollars. Slice 01 counts calls.
- Spec 039's cheaper judge per case. The two compose: 047 decides whether a judge runs, 039 which tier scores a case.

## Open questions for the owner

1. Which `schema_version` does each path get? Proposed: the next free number for each shape (3 for a plain payload,
   4 for a required one), so a version still names one shape.
2. Should `ready check` note a target whose test components carry no `test` kind, so the owner knows it has no floor?
   Proposed: yes, as a note that does not change the verdict.
