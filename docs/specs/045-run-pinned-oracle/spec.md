---
status: draft
---

# Spec 045: a launched run is scored only by what the owner approved

## Why

[ADR-0054](../../decisions/adr-0054-run-pinned-oracle.md) (Proposed) keeps the worker out of its oracle and scores
it against what was approved at run start. v1 already does most of that:

- `ready launch` grants a Claude worker an allowlist under `dontAsk` and a Copilot worker allow and deny rules with a
  servo-owned home, and never the oracle, `.servo/`, the hosts' settings or `.git` (spec 052, bugs 008, 020, 023 and
  024).
- `check` pins the files that decide the score, a person approves them, and `launch` refuses a dirty tree or any pin
  that changed. The approved state travels in the worker's environment (bug 012).
- The Stop hook compares that state before and after every gate call, and blocks a stop while any of it differs
  (`templates/stop-hook.sh`, bug 012).

Three gaps are left (ADR-0054, "What v1 lacks"):

1. A weakened oracle that a run committed is pinned again by the next `check` without a word, and ADR-0051 counts
   that change as new evidence (`skills/ready/ready.py:1149`, `:1192-1201`).
2. The oracle's own `claude -p` judges run with the target's settings, hooks and `CLAUDE.md`
   (`skills/judge/score.py:508-512`, `:697-700`), unlike the readiness judge (`ready.py:63`).
3. CI shows nobody which approved files a pull request changed (`templates/servo-gate.yml:18`); the review that
   should catch it has nothing to look at (`skills/ready/SKILL.md:383-385`).

Read on `v1-poc` at `69357da`. No run was made for this spec. Main's spec 045 (at `71e2da9`) built a different
design for the deleted loop; none of its slices carry over.

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [`check` shows the approved files a run changed](slice-01-check-shows-run-changes.md) | — |
| 02 | [The oracle's judges load nothing from the target](slice-02-judges-load-nothing.md) | — |
| 03 | [CI lists the approved files a pull request changed](slice-03-ci-lists-approved-changes.md) | — |

## Not in scope

- A sandbox. Spec 052 left it out on purpose, the worker must commit, and spec 053's time left reads the parent
  processes. Deferred with a trigger: `docs/refinement-todo.md`, "v1: a sandbox for launched workers".
- A judge that asks whether a change weakened verification (main's layer 3). Dropped as a residual: weaker tests or
  test settings stay the worker's to change unless the perimeter denies them (`skills/ready/SKILL.md:372-374`). For
  jig slices, jig v3's required review asks about tests that check nothing.
- Halting, restoring or adopting a changed file, `state.json`, `--resume` and a goal driver. v1 blocks the stop.
- Running the base's oracle in CI, or failing CI on what the report finds.
- Writing a CODEOWNERS file for a target, or turning on branch settings.
- Anything `skills/ready/SKILL.md:361-381` lists as not covered, apart from what slice 02 changes.

## Limits

- A run cut off by `timeout` reaches no last stop, so a change in its last turn has no hook row. 045-01 lists it
  without marking it.
- The CI step comes from the pull request's head, like the rest of `servo-gate`, so a pull request can remove it.

## Open questions for the owner

1. 045-01: should a run-made change keep the repeat-failure stop only after `plateau` or `cap`, as ADR-0054 says, or
   also make `approve` refuse until `override`? Proposed: the former; `approve` shows the list either way.
2. 045-03: should the report also name the pull request's changes to the perimeter and the launch policy? Proposed:
   no. They are the owner's own files, not what scores a run, and `launch` refuses a change to them until `check`
   and `approve` run again.
