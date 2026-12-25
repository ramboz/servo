---
status: Proposed
---

# ADR-0052: Deterministic components gate judged components

## Status

Proposed (2026-12-25). Re-anchored on v1 from main's ADR-0052 (Accepted 2026-12-21,
[`71e2da9`](https://github.com/ramboz/servo/blob/71e2da9/docs/decisions/adr-0052-deterministic-components-gate-judges.md)).
The decision is unchanged: Option G, a green-tests floor plus a skip of the judges whose score can no longer change
the verdict. Only the anchors moved, to v1's `init.py`, `judge.py` and `gate.py`, and the loop, heartbeat and
variant-race consumers went with the code v1 deleted. The owner re-accepts it after a fresh frame critique of this
text. Main's critique record reviewed the 0.x text and is not carried; it stays at `71e2da9`.

Built by [spec 047](../specs/047-deterministic-first-oracle/spec.md). Investigation record: jig
[R-002](https://github.com/ramboz/jig/blob/v3-poc/docs/research/R-002-claude-code-verification-assessment.md),
item 10 ("Cheap checks first").

## Context

The Claude Code team runs build, lint and tests before any model review. servo's oracle does the opposite. Read on
`v1-poc` at `69357da`:

- **Every component runs, then the average decides.** `templates/oracle.sh.template:57-89` calls each
  `score_<name>` in `COMPONENTS` order and averages them; `:91-93` compares the composite with `THRESHOLD`. Nothing
  stops early, and no component decides on its own.
- **The judge tends to run first.** `judge.py install` (`skills/judge/judge.py:372-399`) registers `judge_fidelity`
  through `fidelity_eval.splice_components_entry`, which puts it at the top of `COMPONENTS`
  (`skills/_common/fidelity_eval.py:397-409`).
- **Red tests can pass at the shipped defaults.** A shipped test fragment scores 1.0 or 0.0
  (`templates/components/pytest.sh.fragment:7-11`). `init` weights a test runner 1.0 and a linter 0.5
  (`skills/init/init.py:44-53`), the judge weighs 1.0 (`judge.py:53`), and `THRESHOLD` is 0.5 (`init.py:39`,
  `oracle.sh.template:25`). With the tests red, tests plus the judge pass on a judge score of 1.0, tests plus lint
  plus the judge pass on 0.75, and pytest plus ruff plus eslint pass on green lint alone. ADR-0044 calls that shape a
  defect for requirements: the average buys off the failure.
- **The judge is paid at every stop, and nobody counts it.** In a launched run the Stop hook runs the gate at every
  stop (`templates/stop-hook.sh:77-82`), within a 25-second default (`skills/ready/ledger.py:49`). A judged
  component costs `n × |cases|` model calls per score (ADR-0005 clause 6). The run ledger's `observe` reads only the
  worker host's log (`ledger.py:474-484`), and the judge's own ledger rows record no cost for the `api` and `cli`
  transports (`skills/judge/score.py:769-778`).
- **The required path lives in `gate.py`.** A required install replaces the template's driver with
  `exec python3 ".servo/gate.py" oracle "$0"` (`skills/quality-gate/gate.py:943-945`). `oracle()` scores each
  component once, in `COMPONENTS` order (`:1709-1777`), and `outcome()` decides (`:1637-1660`). The installed
  policy pins `gate.py`'s bytes (`:1437-1438`).

**Owner ruling (2026-12-21), kept: red tests cannot pass.** ADR-0005 left this open ("gate eval scoring on a green
deterministic floor first", `adr-0005-eval-oracle-component.md:235-238`); ADR-0044 already lets a failed required
check decide, but only for checks a target authored and approved.

## Options considered

### Option A: score everything, then average (today)
Rejected: pays for the judge on red-test turns, and red tests can pass.

### Option B: deterministic components first, judges always run
Rejected: it keeps every verdict but saves nothing.

### Option C: skip judges when a deterministic check fails, and average the rest
Rejected: averaging over a subset can raise the composite, so a skip could turn a fail into a pass, and composites
stop being comparable from turn to turn, which the Stop hook's plateau test needs (`stop-hook.sh:91-93`).

### Option D: skip judges only when the deterministic results already decide the exit
Rejected alone: at the shipped defaults it does not fire on red tests (rows a, c and h below), because the judge can
still rescue the build. That keeps exactly the verdict the owner ruled out.

### Option E: any deterministic component below 1.0 fails the gate
Rejected: it makes every lint finding and every spec-oracle check required, overriding ADR-0044's per-check
`required` flag and the 0.5 lint weight.

### Option F: route the test suite through an ADR-0044 required check
Rejected: it reaches only targets that opt in. `init` would have to author and approve a policy for every target, a
rubber stamp, and the approved binding pins the runner's bytes, so a routine pytest upgrade would refuse the gate.

### Option G: a green-tests floor, plus Option D's skip (chosen)
Test-runner components carry a `test` kind. A `test` component below 1.0 fails the gate (exit 1), whatever the
composite. Lint, spec-oracle checks and other deterministic components stay averaged. Because red tests now decide
the exit, Option D's skip fires on every red-test turn.

| Row | Components (weight) | Deterministic results | Today | Option G |
|---|---|---|---|---|
| a | pytest 1, judge 1 | tests red | passes on a judge score of 1.0 | exit 1, judge skipped |
| b | pytest 1, judge 1 | tests green | passes at any judge score | judge runs |
| c | vitest 1, eslint 0.5, judge 1 | tests red, lint green | passes on a judge score ≥ 0.75 | exit 1, judge skipped |
| f | pytest 1, ruff 0.5, eslint 0.5 | tests red, lint green | passes (composite 0.5) | exit 1 |
| h | pytest 1, ruff 0.5, two judged 1 | tests red, lint green | passes when the judges sum to ≥ 1.25 | exit 1, judges skipped |

A target holds one `judge_fidelity` (`skills/judge/SKILL.md:93-94`), so row h needs a custom judged component.

## Decision

We will give each oracle component a kind, make a failed `test` component fail the gate, run deterministic
components first, and skip the judged ones when the exit is already decided, as main's ADR-0052 decided:

1. **Kinds.** `deterministic` (the default), `test` or `judged`. The kind lives with the installed component, not in
   the frozen eval definition. `init`'s test runners (`TEST_COMPONENTS`, `init.py:56`) declare `test`; `judge.py
   install` declares `judged`. `judged` decides order and skipping, never the verdict. A missing `test` label means
   no floor, as today.
2. **The floor.** A `test` component below 1.0 gives exit 1, also at weight 0 or `THRESHOLD=0`. The composite stays
   the honest weighted average, and the result names the floor in its own reason. The reason says the tests did not
   pass, not that they failed, since a suite that could not run scores 0.0 too.
3. **Order.** Deterministic components run first. Required components (ADR-0044) are never skipped.
4. **The skip.** After the deterministic pass, judged components are skipped when: a deterministic component is
   unavailable (exit 2); a required check failed (exit 1); a `test` component is below 1.0 (exit 1); or the weighted
   average with every judge at 1.0, rounded as the composite is, is below `THRESHOLD` (exit 1).
5. **What a skipped run reports.** The exit equals full scoring's for every score the judges could return. The one
   named difference: a skipped judge that would have failed to score (unreachable, a non-zero exit, a timeout) no
   longer turns a decided fail into exit 2. The composite is a lower bound (skipped components count 0 and keep their
   weight), so it stays numeric and comparable. The result names each skipped component and why.
6. **A skip never yields a pass.** On the required path, `gate.py` re-derives the outcome and refuses a skip that was
   not decided.
7. **Version.** A payload from an oracle that declares a kind carries a new `schema_version`, since exit 1 can now sit
   beside a composite at or above the threshold (ADR-0002's semantic shift). Other oracles keep today's payload.

## Consequences

**Easier:** red tests fail the gate on every moved target. A red-test turn stops paying for the judge and ends sooner,
inside the hook's time limit. The worker's instruction gets clearer: make the tests green first.

**Harder:**
- Outcomes change. A build that passes on red tests today fails once its target moves. A flaky suite now fails the
  gate on any bad run.
- The rule lives twice, in the bash template and in `gate.py`'s required path, and must agree.
- `gate.py`'s CI trimming (bug 018) works only while `oracle.sh` ends with exactly `TEMPLATE_DRIVER`
  (`gate.py:578-637`, `:641-665`); otherwise CI scores every component (`:725-730`). The new driver changes both
  together. `oracle_overlay`'s first required install must accept the old and the new template
  (`skills/spec-oracle/oracle_overlay.py:274-275`).
- `ready` pins `.servo/gate.py` and `.servo/stop-hook.sh` (`skills/ready/ready.py:213-227`), so every goal needs a new
  `check` and `approve` after the update, as at any upgrade (`docs/v1-field-trial.md`). A required-policy target also
  re-approves and reinstalls its checks once, since its policy pins `gate.py`.
- The judge is withheld while the tests are red, and so is a judge outage: it shows on the first turn that needs the
  judge.

## Assumptions

- Scores lie in [0, 1] and weights are not negative. The template states it (`oracle.sh.template:9-13`); the required
  path enforces it (`gate.py:1711-1712`, `:1757-1758`).
- A kind declaration can travel in the component's `# SEED:` block without touching a seal: `driver_identity` strips
  SEED blocks (`gate.py:948-953`). Spec 047-01 confirms the mechanism before building.
- Judge spend matters for real targets. Unmeasured; 047-01's skip counts are the first measure.
- Withholding the judge while tests are red does not slow a run down. Unmeasured.

## Kill criteria

- A skipped run exits differently from full scoring under the same rules, other than the named case: fall back to
  ordering plus the floor.
- Judged-heavy runs plateau earlier with the skip than without: keep the floor, stop skipping on it.
- 047-01's skip counts show skips are rare or save little: 047-02 ships the floor alone.
- Owners strip `test` labels, or report floor failures they judge wrong, often enough that the floor is routed around:
  revisit its scope with the owner.
