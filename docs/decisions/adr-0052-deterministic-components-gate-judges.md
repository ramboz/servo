---
status: Proposed
---

# ADR-0052: Deterministic components gate judged components

## Status

Proposed (2026-12-25). Re-anchored on v1 from main's ADR-0052 (Accepted 2026-12-21,
[`71e2da9`](https://github.com/ramboz/servo/blob/71e2da9/docs/decisions/adr-0052-deterministic-components-gate-judges.md)).
The decision is main's Option G, a green-tests floor plus a skip of the judges once the deterministic results decide
a fail, with one rule added on v1: a turn that skipped the judges does not count toward the Stop hook's plateau
(clause 8, owner 2026-12-25). Otherwise only the anchors moved, to v1's `init.py`, `judge.py` and `gate.py`, and the
loop, heartbeat and variant-race consumers went with the code v1 deleted. The owner re-accepts it after a fresh frame
critique of this text. On v1, two frame critiques found needs-changes: the first's three findings changed the text
(clause 8, Options H and I), the second's two were accuracy fixes that leave the decision as it is. Main's critique
record reviewed the 0.x text and is not carried; it stays at `71e2da9`.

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
  (`skills/init/init.py:45-54`), the judge weighs 1.0 (`judge.py:53`), and `THRESHOLD` is 0.5 (`init.py:40`,
  `oracle.sh.template:25`). With the tests red, tests plus the judge pass on a judge score of 1.0, tests plus lint
  plus the judge pass on 0.75, and pytest plus ruff plus eslint pass on green lint alone. ADR-0044 calls that shape a
  defect for requirements: the average buys off the failure.
- **The judge is paid at every stop, and nobody counts it.** In a launched run the Stop hook runs the gate at every
  stop (`templates/stop-hook.sh:77-82`), within a 25-second default (`skills/ready/ledger.py:49`). A judged
  component costs `n × |cases|` model calls per score (ADR-0005 clause 6). The run ledger's `observe` reads only the
  worker host's log (`ledger.py:474-483`), and the judge's own ledger rows record no cost for the `api` and `cli`
  transports (`skills/judge/score.py:769-778`).
- **The plateau brake reads composites.** The Stop hook ends a run in `plateau` when its last `SERVO_STOP_K` (3)
  composites are equal (`templates/stop-hook.sh:15`, `:91-99`), and ADR-0051 then refuses to relaunch the goal under
  the same pins (`ledger.py:50`, `:526-543`). Every fragment in `templates/components/` scores 1.0 or 0.0, so on a
  red-test turn only the judge's score moves the composite, unless a linter flips or a spec-oracle overlay's score
  changes (it scores the share of checks passing, `skills/spec-oracle/checks.py:479-492`).
- **The required path lives in `gate.py`.** A required install replaces the template's driver with
  `exec python3 ".servo/gate.py" oracle "$0"` (`skills/quality-gate/gate.py:943-945`). `oracle()` scores each
  component once, in `COMPONENTS` order (`:1709-1778`), and `outcome()` decides (`:1637-1660`). The installed
  policy pins `gate.py`'s bytes (`:1439-1440`).

**Owner ruling (2026-12-21), kept: red tests cannot pass.** ADR-0005 left this open ("gate eval scoring on a green
deterministic floor first", `adr-0005-eval-oracle-component.md:235-238`); ADR-0044 already lets a failed required
check decide, but only for checks a target authored and approved.

## Options considered

### Option A: score everything, then average (today)
Rejected: pays for the judge on red-test turns, and red tests can pass.

### Option B: deterministic components first, judges always run
Rejected: it keeps every verdict but saves nothing.

### Option C: skip judges when a deterministic check fails, and average the rest
Rejected: averaging over a subset can raise the composite, so a skip could turn a fail into a pass.

### Option D: skip judges only when the deterministic results already decide a fail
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
a fail, Option D's skip fires on every red-test turn.

| Row | Components (weight) | Deterministic results | Today | Option G |
|---|---|---|---|---|
| a | pytest 1, judge 1 | tests red | passes on a judge score of 1.0 | exit 1, judge skipped |
| b | pytest 1, judge 1 | tests green | passes at any judge score | judge runs, cannot change the exit |
| c | vitest 1, eslint 0.5, judge 1 | tests red, lint green | passes on a judge score ≥ 0.75 | exit 1, judge skipped |
| f | pytest 1, ruff 0.5, eslint 0.5 | tests red, lint green | passes (composite 0.5) | exit 1 |
| h | pytest 1, ruff 0.5, two judged 1 | tests red, lint green | passes when the judges sum to ≥ 1.25 | exit 1, judges skipped |

A target holds one `judge_fidelity` (`skills/judge/SKILL.md:93-94`), so row h needs a custom judged component.

### Option H: raise the default test weight above the sum of the others
Rejected: it holds only at the shipped weights and `THRESHOLD`. An owner's own weights, one more component (a second
judge, a spec-oracle overlay) or `THRESHOLD=0` undo it, so it cannot keep the ruling that red tests never pass. The
judge also still runs, and is paid, on every red-test turn.

### Option I: also skip the judges on a decided pass
In row b the judge cannot change the exit. Rejected: a pass is the verdict that ships, and the skip would hide a judge
outage there, where today a judge that fails to score turns the pass into exit 2. It saves little, since a pass ends
a launched run, and the required path would have to trust a skip that yields a pass (clause 6).

## Decision

We will give each oracle component a kind, make a failed `test` component fail the gate, run deterministic
components first and skip the judged ones once a fail is decided, as main's ADR-0052 decided (clauses 1 to 7). On v1
we will also leave the turns that skipped the judges out of the Stop hook's plateau (clause 8):

1. **Kinds.** `deterministic` (the default), `test` or `judged`. The kind lives with the installed component, not in
   the frozen eval definition. `init`'s test runners (`TEST_COMPONENTS`, `init.py:57`) declare `test`; `judge.py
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
   weight), so it stays numeric and never overstates the build. The result names each skipped component and why.
6. **A skip never yields a pass.** On the required path, `gate.py` re-derives the outcome and refuses a skip that was
   not decided.
7. **Version.** A payload from an oracle that declares a kind carries a new `schema_version`, since exit 1 can now sit
   beside a composite at or above the threshold (ADR-0002's semantic shift). Other oracles keep today's payload.
8. **Skipped turns do not count toward the plateau** (owner, 2026-12-25). The Stop hook's plateau leaves out every
   turn on which the gate skipped a judge and compares the last `SERVO_STOP_K` of the others. A run gets as many
   red-test turns as it needs, within the turn cap (`SERVO_STOP_N`, 20 by default, `stop-hook.sh:15`), which still
   counts every turn, and, for a Claude worker, the launch policy's `timeout_minutes`
   (`skills/ready/ready.py:1448-1453`). An oracle with no judged component skips nothing, so it keeps today's brake:
   three red stops at one composite still plateau.

## Consequences

**Easier:** red tests fail the gate on every moved target. A red-test turn stops paying for the judge and ends sooner,
inside the hook's time limit. The worker's instruction gets clearer: make the tests green first.

**Harder:**
- Outcomes change. A build that passes on red tests today fails once its target moves. A flaky suite now fails the
  gate on any bad run.
- At the shipped defaults the judge decides less. With a test runner and the judge alone (rows a and b) it changes no
  verdict: it is skipped while the tests are red, and once they are green it is paid at every gate run but cannot move
  the exit. With a linter it still decides one case, green tests and red lint: vitest 1, eslint 0.5 and the judge 1
  fail on a judge score below 0.25. Giving the judge a say over green tests takes new default weights or `THRESHOLD`,
  which spec 047 leaves out.
- A run stuck on red tests no longer plateaus. It runs to the turn cap or the time limit, as it does today while the
  judge's score keeps changing. ADR-0051's repeat-failure stop reads only the decision in the run ledger's `observe`
  rows and takes a run's last decision other than `block` (`ledger.py:526-543`). Red-test stops are `block`, so a
  run that ends on `cap` still stops the relaunch (`ledger.py:50`), but one that its time limit kills before an
  allowed stop records no end and does not (ADR-0051, Negative).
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
- The turn cap and the time limit are brake enough for a run stuck on red tests, as they are today while the judge's
  score keeps changing. Unmeasured; 047-01's run rows show how such runs end.

## Kill criteria

- A skipped run exits differently from full scoring under the same rules, other than the named case: fall back to
  ordering plus the floor.
- Runs stuck on red tests often spend their whole turn cap or time limit: ask the owner whether red-test turns need a
  brake of their own.
- 047-01's skip counts show skips are rare or save little: 047-02 ships the floor alone.
- Owners strip `test` labels, or report floor failures they judge wrong, often enough that the floor is routed around:
  revisit its scope with the owner.
