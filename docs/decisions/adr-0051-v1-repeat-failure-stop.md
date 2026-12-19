---
status: Accepted
date: 2026-12-17
deciders: ramboz
supersedes: ADR-0030 (part A, durable cross-run quarantine) for the v1 line; specs 024 and 025
superseded-by:
---

# ADR-0051: v1 repeat-failure stop replaces quarantine

## Status

Accepted (2026-12-18), on the `v1-poc` line; proposed 2026-12-17.

The number was not reserved on `origin/main` with `adr.py new`. Open PR
ramboz/servo#76, based on `main`, had also drafted an ADR-0051 (base-anchored
freeze); that draft is now ADR-0054, so this record keeps the number.

## Context

On `main`, ADR-0030 keeps a goal from being retried in a loop.
`heartbeat.py` writes `.servo/quarantine/<finding_id>.json` when a dispatched loop
ends in `oracle_plateau`. That marks the finding `quarantined`. It is re-admitted
when its evidence pointer changes, or when a human deletes the record. Specs 024
(durable cross-run quarantine) and 025 (lifecycle-aware coordinator) built that.

v1 removed the heartbeat, `loop.py` and their quarantine (W1). The host, or a
dispatcher such as hopper, now schedules and runs the work. Servo only decides
readiness (`ready check`), prints one capped command (`ready launch`), and gates
each turn with the Stop hook. The hook already logs `decision: plateau|cap`. With
no quarantine, a scheduler could relaunch a goal that just stalled, under the same
pins, forever. Each relaunch spends again and teaches nothing. The owner asked
that some of this stop live in servo itself.

## Decision

Servo's run ledger and the ready artifact replace the quarantine. There is no
separate quarantine store.

- **Record.** `ready launch` appends a `launch` entry to the run ledger
  (`<git common dir>/servo/ledger.jsonl`, see `skills/ready/ledger.py`). The
  entry holds the goal and a fingerprint of its pins: the goal text, the approved
  criteria and `oracle.sh`. The Stop hook appends each turn's decision.
- **Stop.** If the goal's most recently ended run stopped on `plateau` or `cap`
  under the same fingerprint, `ready check` reports `repeat_failure` (so the goal
  is not `ready`), and `ready launch` refuses `repeat_failure`.
- **Release by new evidence.** Changing any pin changes the fingerprint and
  releases the stop. That is ADR-0030's "retry requires new evidence" rule, and
  jig ADR-0050's. A change to the spend ceiling (`.servo/spend.json`) is pinned
  for approval but is **not** new evidence.
- **Release by the owner.** `ready.py override --target T --goal G --reason …`
  appends an `override` entry for the current fingerprint. It releases only a
  failure that ended before it. `check` and `approve` then run again as usual.

This supersedes, for the v1 line only, ADR-0030 part A and specs 024 and 025.
Those records are not edited. ADR-0030 part B (the lifecycle-aware coordinator)
has no v1 counterpart: the host or dispatcher picks the work.

## Consequences

**Positive.**
- The anti-thrash property survives the heartbeat's removal, with no new store:
  the run ledger already exists for the cross-run spend ceiling.
- The stop is keyed on what a run can change (its pins). A run cannot edit
  its way out quietly: changed pins also break the frozen-hash check at launch,
  so it needs a fresh `check` and `approve`.
- The release valve is an explicit, logged owner act, not a file deletion.

**Negative.**
- The ledger is local to one clone (shared by its worktrees). Separate clones or
  cloud sessions do not share stops unless `SERVO_LEDGER` points at shared
  storage. This is deferred until hopper runs outside one clone.
- Only runs started by `ready launch` with a registered Stop hook are seen. A run
  killed before any allowed stop records no end, so it neither stops nor
  releases the goal.
- `env_error` ends are not failures, so a broken oracle can be relaunched. The
  gate's fail-open rule (exit 2) is unchanged. Since GH-90 a gate *timeout* is the
  exception: the Stop hook blocks on it, so a run of timeouts ends in plateau or cap.
  Raising the limit in `.servo/install.json` is not new evidence; the owner runs `override`.

**Neutral.**
- On `main`, `oracle_plateau` is the only quarantine trigger. v1 also stops on
  `cap` (N turns), because a run that used every turn without passing is the same
  evidence.

## Alternatives considered

- **Keep a quarantine store** (`.servo/quarantine/`). Rejected: it duplicates the
  ledger and, in the tree, can be committed or deleted by the run it guards.
- **Leave it to the dispatcher.** Rejected by the owner: the rule protects every
  launcher, not only hopper.
- **Count failures (stop after k).** Deferred: one failure under unchanged pins
  is already the signal ADR-0030 used.

## Verification

- `skills/ready/test_ledger.py::test_last_failure_and_override`
- `skills/ready/test_ready.py::test_repeat_failure_refuses_until_a_pin_changes_or_the_owner_overrides`
- `skills/ready/test_ready.py::test_repeat_failure_released_by_new_evidence`
- `skills/ready/test_ready.py::test_ceiling_change_is_not_new_evidence_for_a_failed_goal`
- `scripts/test_stop_hook.py::test_launched_run_records_its_end_in_the_ledger`

## References

- ADR-0030, specs 024 and 025 (superseded for v1, not edited)
- `docs/research/servo-v1-poc-plan.md`, phase 3 (W12, W16)
- jig ADR-0050 (retry requires new diagnostic evidence)
