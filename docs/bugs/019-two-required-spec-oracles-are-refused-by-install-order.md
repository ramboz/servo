---
status: DONE
severity: medium
reported: 2026-12-22
regression_test: skills/spec-oracle/test_required_gate.py::InstalledRequiredGateTests::test_two_required_spec_oracles_pass_when_installed_in_name_order
---

# Bug 019: two required spec-oracles are refused, depending on install order

> Reported as [issue 128](https://github.com/ramboz/servo/issues/128), found while rehearsing the upgrade to
> beta.5. The owner asked for the fix ("fix servo #128", 2026-12-22).

## Symptom

With two spec-oracles that have required checks, installed in name order (`001-01`, then `002-01`), the gate exits 2
(`required_evidence_unavailable`, `invalid oracle aggregate/decision`) although every check passes. When a check
fails, it also exits 2, not 1. Installed the other way round, both cases are right. Nothing passes wrongly.

## Root cause

`install` puts a new component at the top of `COMPONENTS` in `oracle.sh`, and writes the required policy sorted by
name. The driver reports the required checks in `COMPONENTS` order. `run_required_gate` rebuilt that list in the
policy's order and compared the two exactly, order included.

## Fix

The gate goes through the required components in `COMPONENTS` order. It has already refused a run whose components,
order or weights differ from `oracle.sh`. The comparison stays exact: a missing, added or changed check is refused
as before.

The reader of stored gate results (`_validate`) looks each check up and does not depend on order.

## What a target needs

The Stop hook and CI run the copy of the gate in `.servo/`, so updating the plugin is not enough: until then the
plugin's own `quality-gate` passes where they refuse. Run `generate`, `approve` and `install --enable-required`
again for each required spec-oracle, with the `--weight` you first used (without it, `install` resets the weight to
1.0). Commit, then run `ready check` and `approve` for each open goal. `oracle.sh` does not have to be reordered. On
an older gate, putting the required spec-oracles in name order in `COMPONENTS` works around it.
