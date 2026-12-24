---
status: Accepted
dependencies: []
last_verified: 2026-12-21
frame_review: true
---

# ADR-0052: Deterministic components gate judged components

## Status

Accepted (2026-12-21; proposed 2026-11-21). **Recorded, not yet built** —
implemented by [spec 047](../specs/047-deterministic-first-oracle/spec.md); this
ADR must be Accepted before 047-01 moves past DRAFT. Investigation record: jig
[R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md),
item 10 ("Cheap checks first").

## Context

The Claude Code team runs the cheap deterministic checks — build, lint, tests —
before any model review (R-002 item 10). servo's compiled oracle does the
opposite of "cheap first": it scores every component, every time, and averages.

What the code does today (probed 2026-11-21, re-probed 2026-12-21 at `80c2831`):

- **Plain oracle.** `templates/oracle.sh.template:58-75` loops over `COMPONENTS`
  in array order, calls every `score_<name>`, and only afterwards decides: any
  rc-2 component → exit 2 (`:77-80`), otherwise the weighted average is compared
  to `THRESHOLD` (`:87-93`). Nothing short-circuits.
- **Judged components tend to run first.** The three frozen-eval installers
  (design-eval, content-fidelity, eval-authoring) all register through
  `fidelity_eval.splice_components_entry`, which inserts the new entry at the
  *top* of `COMPONENTS` (`skills/_common/fidelity_eval.py:397-409`).
- **Required-policy oracle.** Once a required policy is installed, everything
  after the `weighted_sum="0"` anchor is replaced by an `exec` into the vendored
  `.servo/required_runtime.py` (`skills/spec-oracle/oracle_overlay.py:392`;
  `skills/quality-gate/required_runtime.py:20-23`). Its `oracle()` again runs
  each component once in `COMPONENTS` order (`required_runtime.py:762-823`), and
  the gate side re-derives the composite and decision from the payload,
  comparing the component list *in `COMPONENTS` order* (`:877-918`).
- **A judged component costs `n × |cases|` model calls per scoring**
  ([ADR-0005](adr-0005-eval-oracle-component.md) clause 6), plus capture time
  for design-eval. The loop does not meter that spend: it accrues runner/judge
  session cost only (`skills/agent-loop/loop.py:4785`), which
  [ADR-0041](adr-0041-unpriced-oracles-refuse-usd-execution.md)'s Context
  already records ("Current loop reads coding-agent spend, not a priced native
  oracle ledger").
- **Red tests do not decide the gate at the shipped defaults.** The shipped
  deterministic fragments score 1.0 or 0.0 (`templates/components/pytest.sh.fragment:7-11`;
  the other seven have the same shape). Default weights are 1.0 for a test
  runner and 0.5 for a linter (`skills/scaffold-init/scaffold.py:44-53`), and
  1.0 for each judged installer (`skills/design-eval/design_eval.py:48`,
  `skills/content-fidelity/content_fidelity.py:36`,
  `skills/eval-authoring/eval_authoring.py:2596`). `THRESHOLD` defaults to 0.5
  (`scaffold.py:39`, `oracle.sh.template:25`, `required_runtime.py:737`) and
  pass is `composite >= THRESHOLD` (`oracle.sh.template:93`). So, with the tests
  red: tests + one judge pass on a judge score of 1.0; tests + lint + one judge
  pass on a judge score of 0.75; pytest + ruff + eslint pass on green lint alone
  (table under Recommended Decision). That is the shape
  [ADR-0044](adr-0044-required-constraints-cannot-be-averaged-away.md) calls a
  defect for requirements: the average buys off the failure (ADR-0044:29-37).

So on a red-test iteration the vision or text judge runs, its cost is invisible,
and its score can turn a red-test build into a pass. Because it can, a rule that
skips only judges whose score cannot change the verdict does not skip it.

**Owner ruling (2026-12-21): red tests cannot pass.** Failing tests must decide
the gate, whatever the other components score.

Prior decisions shape the answer:

- **ADR-0005 left this open.** Its Open questions ask about eval cadence and
  lean: "gate eval scoring on a green deterministic floor first; revisit if it
  starves iteration." This ADR answers that question in a narrower form.
- **ADR-0044** already makes a failed deterministic requirement decide the gate
  (`required_constraints_failed`) whatever the quality average says — but only
  for checks a target has authored, reviewed and explicitly approved as a
  required policy (`skills/spec-oracle/examples/required-policy.md:161-177`).
  The shipped scaffold writes none.
- **[ADR-0002](adr-0002-gate-caller-contract.md)** fixes the closed `0/1/2`
  exit contract every consumer (loop, oracle-hook, heartbeat, variant-race)
  relies on, and bumps `schema_version` on any semantic shift.
- **A `None` composite is not neutral.** In the required path it means
  `required_evidence_unavailable`, exit 2 (`required_runtime.py:706-708`); the
  loop's plateau detector ignores non-numeric composites (`loop.py:766-770`).
- **[Spec 039](../specs/039-variance-gated-eval-judging/spec.md)** (DRAFT,
  parked "until a consumer shows judge cost matters") is a *different* axis:
  inside one judged component, a cheap judge before a frontier judge, per case,
  gated on sample variance. This ADR is *across* components: deterministic
  before any judge, gated on whether the verdict is already decided.

## Decision Options Considered

### Option A: Status quo — score everything, then average
- **Pros:** no change; every iteration carries a judged score for the runner and
  the judge agent to read; one code path.
- **Cons:** pays for judges on red-test iterations; judged components often run
  *first* (installer order), so a red build still waits on a
  screenshot-and-judge cycle; the waste is unmetered; red tests can pass.

### Option B: Ordering only — deterministic first, judges always run
- **Pros:** trivially verdict-preserving; deterministic failures show up earlier
  in stderr; small change.
- **Cons:** saves nothing — every judge still runs. Ordering alone does not do
  what the post describes.

### Option C: Skip judges when deterministic checks fail; composite from deterministic components only
- **Pros:** saves the spend; simple to explain.
- **Cons:** re-normalizing over deterministic weights can *raise* the composite
  above the full one — a skip could turn a fail into a pass unless the exit is
  forced separately; composites stop being comparable across iterations (some
  over all weights, some over a subset), which corrupts plateau detection
  (ADR-0005 clause 4).

### Option D: Skip judges only when the deterministic results already decide the gate; fail explicitly
Run deterministic components first. Skip every judged component **iff no score
in [0, 1] for the judged components could change the gate's exit code**. Exit
as full scoring would have; record which components were skipped and why.
- **Pros:** verdict-preserving over every score the judges could return —
  testable as a property; never confers a pass; no new knob for authors.
- **Cons:** on its own it does not fire on red tests at the shipped defaults
  (table, rows a, c, h): the judge can still rescue the build, so D preserves
  exactly the verdict the owner has ruled out, and its savings shrink to
  unavailable components, opt-in required failures, tests and lint both red, or
  a raised threshold or reweighted tests (rows d, i–l).
  Also: two runtimes (bash template, required runtime) plus the gate's
  re-derivation must implement the same rule; the composite on a skipped run is
  a lower bound, not the full average; the runner gets no judged feedback while
  the outcome is decided; a judge that is down goes unnoticed until it is
  needed (see constraint 5).

### Option E: Green-floor gating — any deterministic component below 1.0 fails the gate, and judges are skipped
- **Pros:** closest to "cheap checks first" as the post states it; ADR-0005's
  own lean; maximum savings; satisfies the owner's ruling.
- **Cons:** the shipped deterministic fragments are binary, so at the defaults E
  means *any red test, any lint finding, or any failed spec-oracle check fails
  the gate*. (This option's earlier example, tests 0.9 + judge 1.0, matches no
  shipped fragment; it needs a custom fractional test component.) Lint is
  weighted 0.5 so a lint finding can be offset (`scaffold.py:41-43`), the
  trade-off ADR-0044 names for quality dimensions (ADR-0044:20-22). Spec-oracle
  overlays score the fraction of checks passed (`skills/spec-oracle/checks.py:53`,
  `:812-821`), and ADR-0044 lets an author mark single checks `required`; E
  would make every check required, overriding that per-check choice. It also
  skips judges on every lint-red iteration, starving the judged signal further
  (ADR-0005's named risk).

### Option F: Route "tests must be green" through ADR-0044 required constraints
Make the test suite a required `command` check, so a red suite is
`required_constraints_failed`.
- **Pros:** reuses a shipped, reviewed mechanism and its reason codes; no new
  verdict rule.
- **Cons:** reaches only targets that opt in. A required policy is authored,
  reviewed and explicitly approved per target ("Generation and installation do
  not approve", `required-policy.md:175-176`), and scaffold never writes one. As
  a default, scaffold-init would have to author and approve a policy for every
  target — a rubber-stamp approval — and move every target onto gate schema 2
  and the required runtime. Approval pins the test runner's executable bytes and
  needs absolute `PATH` entries (`required_runtime.py:379-392`), so a routine
  pytest or Node upgrade would refuse the gate until re-approval; `node --test`
  (the node_test fallback, `templates/components/node_test.sh.fragment:8-9`) is
  refused outright (`required_runtime.py:411-412`). And the required check runs
  its own command beside the scaffolded `score_<runner>`, so the suite runs
  twice per iteration unless the scaffold drops its test component.

### Option G: A green-tests floor, plus Option D's skip (chosen)
Test-runner components carry a `test` kind. A `test` component that scores below
1.0 fails the gate (exit 1), whatever the composite. Lint, spec-oracle overlays
and every other deterministic component stay averaged. Because red tests now
decide the exit code, Option D's skip fires on every red-test iteration.
- **Pros:** rules out red-test passes at the shipped defaults, on plain and
  required-policy targets alike; narrow — tests only, the check the owner named;
  the skip then saves the spend in the case the post targets; the skip stays
  verdict-preserving given the floor; applies ADR-0044's principle (a
  requirement is a verdict, not points) to tests without a per-target policy.
- **Cons:** a policy change, not a cost optimization — builds that pass today on
  red tests will fail (migration table); it needs a migration step to reach
  existing targets; the gate JSON needs a `schema_version` bump (Open
  questions); one new declaration (`test`) for authors of custom test
  components; plus Option D's cons.

## Recommended Decision

**Option G**, with these constraints. The exact mechanism (where the kind is
declared, field names, reason strings) is spec 047's work, under test.

1. **Each component has a kind: `deterministic` (default), `test`, or
   `judged`.** The kind lives with the *installed component*, not in the frozen
   eval definition. Scaffold's six test-runner fragments (`scaffold.py:56`)
   declare `test`; the three frozen-eval installers declare `judged`; lint
   fragments and spec-oracle overlays declare nothing. `judged` decides
   execution order and skip eligibility — **never** the verdict, so a wrong or
   missing `judged` label can cost savings but cannot change an exit code
   (beyond constraint 5's named unavailable-judge case). `test` decides the
   verdict on purpose (constraint 2); a missing `test` label means no floor,
   today's behaviour.
2. **The green-tests floor.** A `test` component that scores below 1.0 fails the
   gate with exit 1, whatever the composite. Like the required veto, it is not
   cleared by a zero weight or `THRESHOLD=0` (`skills/quality-gate/SKILL.md:51`).
   The composite stays the honest weighted average (no veto multiplier, ADR-0044
   Option C), and the result names the floor in a reason of its own, never as
   `quality_below_threshold`. An unavailable test component (rc 2) is still
   exit 2 — but the shipped fragments return rc 2 only when the runner binary
   is missing, so a suite that could not run often scores 0.0 instead (see
   Assumptions). The floor's reason therefore says the tests did not pass, not
   that they failed: wording that stays true when the suite never ran.
3. **Deterministic components run first** (`test` and `deterministic` alike).
   Required-policy components (ADR-0044) are always deterministic and are never
   skipped.
4. **The skip rule.** After the deterministic pass, skip all judged components
   iff the exit code is already decided:
   - a deterministic component is unavailable (rc 2 / `unknown`) → exit 2;
   - a required constraint failed → exit 1 (ADR-0044);
   - a `test` component scored below 1.0 → exit 1 (the floor);
   - the quality ceiling — the weighted average with every judged component at
     1.0, rounded as the composite is — is below `THRESHOLD` → exit 1.
5. **What a skipped run reports.** The exit code equals what full scoring under
   the same rules (the floor included) would have produced whenever every
   skipped component would have returned a valid score. The one named
   difference: if a skipped judged component would **not** have returned a
   valid score — rc 2, any other non-zero rc (`oracle.sh.template:66-72`), an
   out-of-range or unparseable score on the required path
   (`required_runtime.py:804-809, 820-821`), or a gate timeout
   (`gate.py:542-561`) — full scoring exits 2 (`env_error`) and the skipped run
   exits 1. The judge's failure surfaces on the first iteration that actually
   needs it, and is never read as a 0.0 score. The composite is the **lower bound**: skipped
   components contribute 0 to the numerator and keep their weight in the
   denominator, so it stays numeric (no accidental exit 2) and comparable across
   iterations. The result names each skipped component and the reason. In the
   required path a required failure is reported as `required_and_quality_failed`
   only when the quality side certainly failed too; otherwise as
   `required_constraints_failed`, because quality was not evaluated and must not
   be reported as failed (ADR-0044's side-by-side honesty).
6. **A skip never yields a pass,** and the gate's independent re-derivation
   (`required_runtime.py:877-918`) verifies that any recorded skip was decided;
   an undecided skip is an env error.

**Where the skip fires.** Shipped defaults (`THRESHOLD` 0.5; weights test 1.0,
lint 0.5, judged 1.0) unless the row says otherwise. "Ceiling" is constraint 4's
quality ceiling. A linter is green or red; a judge score is its lower-bound
composite in [0, 1].

| Row | Components (weight) | Deterministic results | Ceiling | Today (full scoring) | Option D alone | Option G (floor + skip) |
|---|---|---|---|---|---|---|
| a | pytest 1, design_fidelity 1 | tests red | 0.5 | passes on a judge score of 1.0 | judge runs | exit 1, judge skipped |
| b | pytest 1, design_fidelity 1 | tests green | 1.0 | passes at any judge score | judge runs | judge runs (cannot fail the build) |
| c | vitest 1, eslint 0.5, one judged 1 | tests red, lint green | 0.6 | passes on a judge score ≥ 0.75 | judge runs | exit 1, judge skipped |
| d | vitest 1, eslint 0.5, one judged 1 | tests and lint red | 0.4 | fails | judge skipped | exit 1, judge skipped |
| e | vitest 1, eslint 0.5, one judged 1 | tests green, lint red | 0.8 | passes on a judge score ≥ 0.25 | judge runs | judge runs |
| f | pytest 1, ruff 0.5, eslint 0.5 (no judge) | tests red, lint green | — (composite 0.5) | passes | nothing to skip | exit 1 |
| g | pytest 1, ruff 0.5 (no judge) | tests red | — (composite ≤ 0.33) | fails | nothing to skip | exit 1 (unchanged) |
| h | pytest 1, ruff 0.5, two judged 1 | tests red, lint green | 0.71 | passes when the two judge scores sum to ≥ 1.25 | judges run | exit 1, judges skipped |
| i | pytest 1, design_fidelity 1; `THRESHOLD` 0.8 | tests red | 0.5 | fails | judge skipped | exit 1, judge skipped |
| j | pytest 2, design_fidelity 1 | tests red | 0.33 | fails | judge skipped | exit 1, judge skipped |
| k | any | a deterministic component rc 2 | — | exit 2 | judges skipped | exit 2, judges skipped |
| l | any, with a required policy | a required check failed | — | exit 1 | judges skipped | exit 1, judges skipped |

Row f is a repository with both linters configured: scaffold adds every linter
it detects beside the one test runner (`scaffold.py:376-383`).

So Option D alone skips on red tests only when lint is red too, the threshold is
raised, the tests are reweighted, or something is unavailable or required-failed
(rows d, i–l). With the floor it skips on every red-test row. **The extra
saving over Option D comes from the floor, an owner policy, not from the
skip's arithmetic — and it lands mostly where the judge does not gate.** With
one judge at the shipped weights, a judge that can fail a green build exists
only when Option D's ceiling already skips on red tests (row i against row
a); in rows a and c the judge cannot fail a green-tests, green-lint build at
all. With two judges (row h) the judges can fail a green build (lower bound
1.5/3.5 < 0.5) and only the floor skips them on red tests. So the floor is
there for the verdict; its savings are a side effect, largest where a single
default judge buys no gate. In row a the outcome change is rare in practice — a rescue needs a
judged lower bound of 1.0, a perfect mean with no spread across samples
(`skills/_common/fidelity_eval.py:306-317`) — but rows c, f and h are ordinary.
Lower-bound judge scores make rescues rarer; they do not move where the skip
fires, because the ceiling sets every judge to 1.0.
Row b shows that the skip never skips into a pass: the build passes whatever the
judge scores, yet the judge still runs and is still paid for.

**Which targets change outcome, and how they migrate.**

| Target | Outcome change | What it takes |
|---|---|---|
| Plain target, not migrated | none — a pre-047 `oracle.sh` has neither the new loop nor any `test` declaration | nothing; it keeps today's outcome until migrated |
| Plain target with a test runner and other components, migrated | red-test passes become exit 1 (rows a, c, f, h); a red test under `THRESHOLD=0` now fails | 047-01's upgrade step (rewrites only bytes servo recognizes), or `scaffold.py --force` (a fresh file, `scaffold.py:558-581`) and then each judged installer again; no re-freeze, no approval |
| Plain target with only a test runner | none, except under `THRESHOLD=0` | the same, optional |
| Plain target with no test runner | none | optional (gets ordering and the skip) |
| Required-policy target | as a migrated plain target, once on the 047-02 runtime | one re-approval and reinstall (047-02), which also gives its recognized scaffold test blocks the `test` declaration; `scaffold.py` refuses these targets (`scaffold.py:548-556`), so this is the only route |
| Frozen eval | none | nothing re-frozen |
| Gate JSON consumer | a 047 oracle's payload carries a new `schema_version` | in-repo consumers learn it in the slice that first emits it; anything pinned to the old version refuses loudly (ADR-0002 Consequences) |

**Existing frozen evals.** The kind is not part of `config.json`, and
`definition_hash` covers only judge, samples, threshold, cases and the kind's
extra fields (`fidelity_eval.py:245-259`), so **no frozen eval goes stale and
nothing is re-frozen**. `oracle.sh` stays the developer's file (product-vision
"Per-project artifacts beat plugin-owned runtime"): servo never rewrites it
without an explicit upgrade or re-scaffold.

**Existing required-policy approvals.** Every approved required binding pins the
bytes of the required runtime it was approved with (`required_runtime.py:450-451`,
written at `oracle_overlay.py:513-518`). So the required-path change (047-02),
like any change to `required_runtime.py`, means each required-policy target
re-approves and reinstalls its required checks once. Until it does, it either
keeps today's behaviour (a vendored runtime pin) or refuses with an env error (a
shared-runtime pin that no longer matches) — never a silent change in what is
scored. Meanwhile a required-policy target can make its suite decide the gate
today with a required `command` check — Option F's route, whose costs (pinned
runner bytes, a second run of the suite) then fall only on a target that has
already opted into reviewed policy.

**Sequencing.** 047-01 (plain path: kinds, floor and skip together, the gate's
reason and version) → 047-03 (skip and savings telemetry) → 047-02 (required
path). The plain path goes first: it is the shipped default and costs no
re-approval. 047-02 carries the floor whatever the telemetry says — the ruling
covers required-policy targets too, and a target that opts into a required
policy must not lose the floor. Its skip half (the skip in the required runtime
and the gate's skip check, the part that adds the most code to keep in sync)
ships only if 047-03's telemetry shows the skip earns it (kill criterion 3).
Either way the target re-approves once.

**Relationship to existing ADRs — none superseded.**
- **ADR-0002:** the closed `0/1/2` set holds. Exit 1 now also covers a fired
  floor beside a composite at or above the threshold — a semantic shift, so a
  047 oracle's gate payload carries a new `schema_version` (Open questions,
  resolved). Clause 1's gloss ("1 — composite < threshold") was already not the
  whole story on the required path (`required-policy.md:237-280`); whether to
  amend it is an open question for the owner.
- **ADR-0005:** answers its "eval cadence" open question with a narrower floor
  than its lean — tests only, not every deterministic component — plus the
  verdict-preserving skip. Clause 1 holds (an eval stays an ordinary
  `score_<name>`); clause 5 holds (a skip is a recorded decision, not
  unavailability read as 0.0).
- **ADR-0044:** builds on it — the required veto is one of the decided
  conditions; required components are never skipped. The floor applies its
  principle to test components without a reviewed policy. It is not a required
  constraint (no approval, no evidence record), so ADR-0044's scope
  (ADR-0044:39-46) is unchanged, and per-check must-hold stays its `required`
  flag (Options E and F).
- **ADR-0041 / [ADR-0048](adr-0048-copilot-credit-budget-contract.md):**
  unchanged. A skip-eligible component can still run, so the up-front
  unpriced/USD refusals stay.
- **[ADR-0050](adr-0050-eval-is-signal-not-evaluability.md):** unchanged;
  suitability legs are untouched.

**Composition with spec 039.** The two compose: ADR-0052 decides *whether* a
judged component runs on this iteration; when it runs, 039 (if activated)
decides *which judge tier* scores each case. Neither reads the other's state.
047-03's skip telemetry is also part of the measurement 039's activation
trigger asks for (judge spend as a share of a run).

## Consequences

**Becomes easier:**
- Red tests fail the gate on every migrated target; no judge or lint score can
  buy them off.
- A loop with red tests stops paying for judged scoring every red-test
  iteration, and the iteration finishes sooner (no capture/judge wait).
- The runner gets a clearer instruction: make the tests green first.
- Judge spend becomes visible as "calls avoided" (047-03), the first per-run
  signal of how much judge cost a target carries.

**Becomes harder:**
- The floor changes outcomes: builds that pass today on red tests fail once
  migrated (migration table), and a flaky suite now fails the gate on any bad
  run instead of being averaged.
- The rule — floor and skip — must be implemented identically in the bash
  template, the required runtime, and the gate's re-derivation, and kept in
  sync (047-02's skip half waits on evidence; see Sequencing).
- Shipping the required-runtime half costs every required-policy target one
  re-approval and reinstall (see above). Batch 047-02 with other
  required-runtime changes where possible.
- `oracle_overlay`'s canonical-template check (`oracle_overlay.py:356`) must
  accept both the pre-047 and the new template, or existing targets cannot take
  a first required install.
- The gate JSON from a 047 oracle carries a new `schema_version`; every consumer
  must learn it, and outside automation pinned to the old version refuses until
  updated.
- On skipped runs the composite reads lower than full scoring would; consumers
  that rank or plateau on it (loop plateau and the 038 escalation ladder,
  variant-race ranking, the judge agent's prompt) see that, now on every
  red-test iteration. A loop that keeps tests red while improving judged quality
  now plateaus rather than continuing — intended (progress the gate cannot see
  yet) but a behaviour change.
- The judged signal is withheld while the tests are red, and so is a judge
  outage: a run that full scoring would end as `env_error` (judge unreachable)
  ends as a fail (exit 1) until the tests are green.

## Assumptions

- **Scores lie in [0, 1] and weights are non-negative.** The verdict-preservation
  argument depends on it. The template states it as the contract
  (`oracle.sh.template:9-13`) but does not enforce it; the required runtime
  enforces it (`required_runtime.py:765`, `:807`, `:888`). The three
  frozen-eval scorers clamp their composite to [0, 1]
  (`skills/design-eval/score.py:999`, `skills/content-fidelity/score.py:337`,
  `skills/eval-authoring/score.py:623`).
- **Judge spend is material for real targets.** Unmeasured, the same premise as
  spec 039's activation trigger. 047-03's telemetry measures it.
- **Withholding judged feedback while the tests are red does not slow
  convergence.** Unmeasured; see Kill criteria.
- **A per-component kind declaration can travel with the installed fragment**
  without touching `definition_hash` or the required-policy seal: SEED blocks
  are already stripped from `driver_identity` (`required_runtime.py:25-31`).
  Spec 047 confirms the exact mechanism at 047-01's DoR. The `test` declaration
  is then no better protected than the test's own score: on the plain path
  nothing pins `oracle.sh` until spec 045-02 (DRAFT) ships
  (its "Context (probed)" paragraph,
  `docs/specs/045-approval-anchored-freeze/slice-02-oracle-sh-approval-anchor.md`),
  so a runner that can delete the label can already edit the score.
- **A red test runner means the build is not done — or could not be
  verified.** The floor reads the component's score, not why it is 0.0. The
  shipped fragments return rc 2 only when the runner binary is missing from
  `PATH`; every other non-zero runner exit scores 0.0 (`pytest.sh.fragment:7-11`).
  That covers tests that failed, but also: vitest and jest falling back to
  `npx --no-install …` when the package is not installed locally
  (`vitest.sh.fragment:5-6,11-15`, `jest.sh.fragment:5-6,11-15`); pytest's
  usage, internal and collection errors; and no tests collected (runner
  behaviour, not probed here). Heartbeat dispatches loops into fresh
  `git worktree add` checkouts and provisions only `.servo/`
  (`skills/heartbeat/heartbeat.py:242-246`), so an unprovisioned checkout is a
  plausible case. The error fails safe — a suite that could not be verified
  still cannot pass, which is the owner's ruling — but it costs a misleading
  diagnosis and keeps the loop paying for runner sessions where an honest
  "unknown" (exit 2) would halt it (`loop.py:4957-4963`). This ADR applies only
  half of ADR-0044 here: ADR-0044 also makes unavailable evidence an
  `env_error` that takes precedence over any score (ADR-0044:35-37, 79-80).
  Mapping runner non-failure exits to rc 2 is a follow-up (Open questions); the
  floor's neutral reason (constraint 2) is the floor-level mitigation.

## Kill criteria

- A skipped run ever produces a different exit code than full scoring under the
  same rules (the floor included) on the same inputs, other than the named
  case — a skipped judged component that would not have returned a valid score
  (constraint 5) — (the property fails in a real case). Fall back to
  ordering plus the floor (Option B with constraint 2).
- Judged-heavy targets measurably need more iterations to converge, or
  plateau-halt early, with skipping than without. Revisit — likely keep the
  floor and stop skipping on it (judges run on red tests for feedback; the
  verdict is unchanged).
- 047-03 telemetry shows skips are rare or the calls avoided are negligible
  across real runs. The skip is not earning its upkeep: keep ordering plus the
  floor, and 047-02 ships the floor alone.
- Owners strip `test` labels, or report red-test failures they judge wrong
  (flaky or environment-bound suites), often enough that the floor is being
  routed around. The floor is the owner's policy; revisit its scope with the
  owner.

## Open questions

- Does the lower-bound composite on skipped runs count as an ADR-0002 "semantic
  shift" requiring a `schema_version` bump, or is the explicit skip record
  enough? Lean: no bump (exit semantics are unchanged and the basis is marked);
  arch-review on 047-03 decides.

  **Resolved (owner, 2026-12-21):** superseded by the red-tests ruling; the
  revised answer is **bump**. The floor lets exit 1 sit beside a composite at or
  above the threshold, so exit semantics do change — the semantic shift ADR-0002
  clause 2 names. The required path's own shift of that kind
  (`required_constraints_failed` beside a passing composite) shipped as gate
  schema 2 with an explicit `reason` (`required-policy.md:237-280`). So the gate
  payload from a 047 oracle, plain or required, carries a new `schema_version`
  and a `reason` on every exit 1; one bump covers both the floor and the
  lower-bound composite. Payloads from oracles that cannot fire either (pre-047,
  or with no `test` or `judged` declaration) keep their current version. The
  in-repo consumers (`gate_consumer.py`, the loop, heartbeat,
  oracle-hook) learn the new version in the slice that first emits it (047-01
  plain, 047-02 required). The numbering, and how the gate recognizes a 047
  oracle, are 047-01's arch-review.
- Should a target be able to opt into Option E (green floor) as an explicit,
  reviewed policy? Out of scope; it changes outcomes and needs its own decision.

  **Resolved (owner, 2026-12-21):** superseded by the red-tests ruling. This ADR
  now adopts Option E narrowed to test components and on by default (Option G),
  so it is no longer an opt-in policy. A broader floor (lint, spec-oracle checks)
  is not offered: per-check must-hold is ADR-0044's `required` flag, which
  already lets a target make any deterministic check decide the gate.
- Should plateau detection treat skipped iterations differently (exclude them,
  or count them only against the deterministic part)?
- Should heartbeat's whole-pass ceiling ([ADR-0012](adr-0012-heartbeat-whole-pass-cost-ceiling.md))
  report calls avoided across dispatched loops?
- At the shipped defaults a green-tests build passes whatever its single judge
  scores (row b; row c's configuration with lint green). The loop stops on exit 0
  (`loop.py:4952-4955`), and on the plain path the runner's prompt carries only
  gate.py's JSON, which has no per-component scores (`loop.py:698-705`,
  `gate.py:353-360`). So with the floor, a single judge at the default weight
  reaches no runner prompt and no loop decision: red-test iterations skip it and
  the green-test iteration ends the run. (The skip still never fires into a
  pass, because a judge that is down would then read as a pass instead of
  `env_error` — ADR-0044's "unavailable evidence never reads as pass";
  constraint 6.) Should the judged installers' default weight or scaffold's
  default `THRESHOLD` change, so a default judge gates? Outside this ADR.
- ADR-0002 clause 1 glosses exit 1 as "composite < threshold". Exit 1 already
  covers required failures beside a passing composite, and now covers the floor.
  Does clause 1 need an amendment? Amending an Accepted record needs the owner's
  approval; this ADR does not edit it.
- Should the shipped test-runner fragments map a runner's non-failure exits
  (missing local package behind the `npx` fallback; pytest usage, internal or
  collection errors; no tests collected) to rc 2, so an unverifiable suite is
  an `env_error` rather than a floor failure? That changes six fragments and
  their tests; it is a follow-up to spec 047, not part of it.
