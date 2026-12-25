---
status: draft
---

# 047-01: Kinds, the floor and the skip, on a plain oracle

A plain oracle (no required policy) learns component kinds, fails on red tests, runs deterministic components first,
and skips the judge once a fail is decided. The gate and the Stop hook say what happened, and the hook's plateau
leaves out the turns that skipped the judge (ADR-0052, clause 8). This takes in main's 047-03: the skip and the calls
it saved are reported here, since v1 has no loop summary.

Before building, confirm the leading mechanism with the owner: a `kind_<name>` function inside each component's
`# SEED:` block. SEED blocks are stripped before `driver_identity` hashes the prefix
(`skills/quality-gate/gate.py:948-953`), and the frozen eval's `definition_hash` does not cover `oracle.sh`.

## Acceptance Criteria

1. **Kinds.** After `init`, each test-runner component (`TEST_COMPONENTS`, `skills/init/init.py:57`) declares `test`.
   After `judge.py install`, `judge_fidelity` declares `judged`. Linters and spec-oracle overlays declare nothing,
   and a component with no declaration is `deterministic`. An unknown kind makes the oracle exit 2.
2. **The floor.** A `test` component below 1.0 makes the oracle exit 1, whatever the composite, whatever its weight
   (0 included) and whatever `THRESHOLD` (0 included). Stdout still prints `oracle: composite=<c> threshold=<T>` with
   the weighted average, and stderr adds `oracle: failed tests: <names>`. A `test` component with rc 2 is still
   reported missing, with exit 2. Each case is checked against the old template on the same inputs:
   - pytest 1 and the judge 1, tests red, judge 1.0: old exit 0, now 1;
   - vitest 1, eslint 0.5 and the judge 1, tests red, lint green, judge 0.8: old exit 0, now 1;
   - pytest 1, ruff 0.5 and eslint 0.5, tests red, lint green: old exit 0, now 1;
   - one test component, red, with `THRESHOLD=0`: old exit 0, now 1.
3. **Order.** An oracle with two or more components scores every `test` and `deterministic` component before any
   judged one, whatever the `COMPONENTS` order. A fixture whose score functions append their names to a file, with the
   judge listed first, shows the deterministic names first.
4. **The skip.** After the deterministic pass, no judged component runs when one of these holds. Stderr adds
   `oracle: skipped components: <names> reason=<reason>` with the first that holds, in this order:
   - a deterministic component returned rc 2: exit 2, and the `missing components` line names only it;
     `reason=deterministic_unavailable`;
   - a `test` component is below 1.0: exit 1, criterion 2's lines; `reason=tests_not_passed`;
   - the weighted average with every judge at 1.0, rounded to four decimals as the composite is, is below
     `THRESHOLD`: exit 1; `reason=quality_ceiling_below_threshold`.

   On an exit 1 after a skip, the composite printed is the lower bound: skipped components count 0 and keep their
   weight. With a threshold of 0.5, pytest 1 red and the judge 1 print `composite=0.0000`; pytest 1 green, ruff 0.5
   red and the judge 1 at `THRESHOLD=0.9` give a ceiling of 0.8000, so the judge is skipped.
5. **Same exit as full scoring.** A generated matrix (one to four deterministic components with zero to two of them
   `test`, one to three judges, scores 0, 1 and either side of `THRESHOLD`, weights from 0, rc 2 on deterministic
   components, `THRESHOLD` from 0 to 1) gives the old template's exit, except that an exit 0 becomes 1 when a `test`
   component is below 1.0. The new oracle never exits 0 after a skip, and a run that skips nothing prints what the old
   template prints. The one named difference has its own test: a judge that would have returned rc 1, rc 2 or timed
   out on a decided run makes the old template exit 2, and the new one exit 1 without calling it.
6. **No declaration, no change.** An oracle with no `test` declaration, with one component, with only deterministic
   components, or with only judged ones prints the same stdout and stderr and exits as the old template does. The
   bench replay (`scripts/verify_bench_diffs.py`) still matches every recorded verdict.
7. **The gate reports it.** For an oracle with any kind declaration, `gate.py --json` carries the new `schema_version`
   and a `reason` on every exit 1: `tests_not_passed` when the oracle printed `oracle: failed tests:`, else
   `quality_below_threshold`. After a skip it adds `skipped: [{"component": <name>, "reason": <reason>}]` and
   `judge_calls_avoided`: `samples.n` times the scored `cases` or `screens` (`skip_case` excluded) of
   `.servo/judge/config.json`, or `null` with a note naming the component when that file cannot be read. It never
   reports dollars. Text mode adds `reason=` and `skipped=`. Any other oracle's payload is byte-identical to today's, and the folded consumer
   (`accept`, `gate.py:2114`; `_version`, `:1996`) accepts the new version.
8. **The Stop hook says it.** The hook's row for a turn carries `skipped` when the gate reported a skip. When the gate's
   reason is `tests_not_passed`, the block reason says that the tests did not pass and names them, instead of
   "composite … is below threshold" (`templates/stop-hook.sh:112-113`).
9. **Skipped turns do not count toward the plateau.** The hook's plateau (`templates/stop-hook.sh:91-93`) compares
   the composites of the last `SERVO_STOP_K` turns whose row has no `skipped`, whatever the skip's reason. A turn
   with `skipped` blocks and is never a plateau. The turn cap still counts every turn (`:96-97`). With a stub gate, as
   `scripts/test_stop_hook.py::test_plateau_after_k_flat_turns` uses, at `SERVO_STOP_K=3`:
   - red tests on every stop (exit 1, composite 0.0, the judge in `skipped`, as pytest 1 and the judge 1 give): stops
     1 to 4 all `block`, where today's hook ends stop 3 in `plateau`;
   - green tests and a flat judge on every stop (exit 1, composite 0.7, nothing skipped, as pytest 1 and the judge 1
     at 0.4 give under `THRESHOLD=0.8`): `block`, `block`, `plateau`, as today;
   - green at 0.7, red, green at 0.7, red, green at 0.7: four `block`s, then `plateau` on stop 5, the third turn with
     no skip;
   - red tests on every stop with `SERVO_STOP_N=3`: `block`, `block`, `cap`.

   An oracle with no judged component skips nothing and plateaus as today. This fits ADR-0051's repeat-failure stop,
   which reads only the decision in each run-ledger `observe` row and takes a run's last decision other than `block`
   (`skills/ready/ledger.py:526-543`). In a launched run, as in
   `scripts/test_stop_hook.py::test_launched_run_records_its_end_in_the_ledger`, the red stops leave
   `ledger.repeat_failure` with no failed end, while the green plateau and the red cap each give it one
   (`FAILED_ENDS`, `skills/ready/ledger.py:50`), so `ready check` reports `repeat_failure` and `ready launch` refuses
   (`skills/ready/ready.py:254-261`, `:1179-1181`, `:1676-1678`).
10. **CI trimming still works.** `TEMPLATE_DRIVER` (`gate.py:578-637`) changes with the template, and the test that
    compares them still passes. On a new-template oracle `--only-done-slices` still leaves out a `ready` slice's
    spec-oracle (bug 018). `oracle_overlay`'s first required install accepts an oracle from the old and from the
    new template (`skills/spec-oracle/oracle_overlay.py:274-275`).
11. **Existing targets.** Running `judge.py install` again on a frozen eval adds the declaration, changes no
    `definition_hash` and needs no re-freeze. `docs/v1-field-trial.md` gives the steps to move a target, and says that
    a target that is not moved keeps today's verdicts and that every goal then needs `ready check` and `approve`.
12. **Docs.** The template's header, `docs/architecture.md` and `skills/quality-gate/SKILL.md` describe the kinds,
    the floor (a zero weight or `THRESHOLD=0` does not clear it), the order, the skip, the lower-bound composite and
    the plateau that leaves skipped turns out, and how a custom test or judged component declares its kind.
