---
status: draft
---

# 047-02: The floor, and the skip if it earns it, on the required path

On a target with a required policy, `oracle.sh` ends in `exec python3 ".servo/gate.py" oracle "$0"`
(`skills/quality-gate/gate.py:943-945`). `oracle()` scores each component once in `COMPONENTS` order (`:1709-1778`),
`outcome()` decides (`:1637-1660`), and the consumer checks the payload again (`_validate`, `:2017`). This slice
brings the floor there, and the skip only if slice 01's counts show that it saves enough.

Criteria marked *(skip)* are the skip half. They are dropped, and this file says so, if the owner decides from slice
01's `skipped` rows and `judge_calls_avoided` in real runs that the skip does not earn its place here (ADR-0052's
third kill criterion). The floor half ships either way.

## Acceptance Criteria

1. **Kinds and the floor.** `oracle()` reads each component's kind from the oracle's prefix, as slice 01 declares it.
   A component the required policy binds is deterministic whatever it declares. A `test` component below 1.0 gives
   exit 1 whatever the composite, weight or `THRESHOLD`, with reason `tests_not_passed`, or
   `required_and_quality_failed` when a required item failed too. Checked with the judge at 1.0, once with the
   required checks passing and once with one failing.
2. **The gate applies the floor on its own.** `run_required_gate` and `_validate` read the kinds from `oracle.sh`, as
   they read the threshold and weights, and refuse a payload whose decision ignores a failed `test` component, as an
   environment error.
3. **Version.** A payload from an oracle with a kind declaration carries the new required-path `schema_version`.
   `_version` (`:1996`) and `_validate`'s exit-1 reasons (`:2044-2047`) accept it. A payload from any other oracle is
   byte-identical to today's version 2.
4. *(skip)* **Order.** `test` and `deterministic` components are scored before any judged one. A required component
   is never skipped.
5. *(skip)* **The skip.** No judged component runs when, after the deterministic pass:
   - a deterministic component has rc other than 0, or a required item is `unknown`: exit 2,
     `required_evidence_unavailable`, as `outcome()` gives today;
   - a required item failed: exit 1. The reason is `required_and_quality_failed` only when quality certainly failed
     too (a failed `test` component, or the ceiling below the threshold), else `required_constraints_failed`;
   - a `test` component failed: criterion 1's exit and reason;
   - every required item passed and the ceiling with every judge at 1.0 is below the threshold: exit 1,
     `quality_below_threshold`.

   The composite is the lower bound and is a number in each case.
6. *(skip)* **Payload.** `components` stays in `COMPONENTS` order. A skipped one has `score: null`, `exit_code: null`
   and `skipped: {"reason": <reason>}`, and the payload lists the skipped names in a top-level `skipped`, which the
   Stop hook reads as slice 01's criterion 9 does.
7. *(skip)* **Every skip is checked.** `_validate` works the decided condition out again from the components that ran,
   and refuses a payload that skips when nothing was decided, skips a required component, or exits 0 with a skip.
8. **Same exit.** Slice 01's matrix, plus required items that pass, fail or are unknown, gives today's exit except
   that an exit 0 becomes 1 when a `test` component is below 1.0. With the skip half, slice 01's one named difference
   has its own test here too.
9. **Upgrading is loud.** A required-policy target whose policy pins the old `gate.py` refuses with an environment
   error that names `.servo/gate.py` (`installed_policy`, `:1439-1440`) until its overlays are approved and installed
   again. Then every goal needs `ready check` and `approve`. The required checks' config, fragment and source
   bindings do not change. `docs/v1-field-trial.md` gives the steps.
