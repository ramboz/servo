---
status: DRAFT
skill: quality-gate
use_cases: []
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on first use and link the term to docs/memory/glossary.md (or jig's lexicon). See docs/workflow.md "Self-defining vocabulary". -->

# Spec 047: Deterministic-first oracle

> Implements [ADR-0052](../../decisions/adr-0052-deterministic-components-gate-judges.md)
> (Proposed). Investigation record: jig
> [R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md),
> item 10 ("Cheap checks first").
> **Status: recorded, not yet built** — reserved alongside the ADR so the
> decision has a home for its build; the ADR must be Accepted before 047-01
> moves past DRAFT.

## Overview

The Claude Code team runs build, lint and tests before any model review.
servo's compiled oracle scores every component and then averages, so a vision or
text judge runs — and costs `n × |cases|` model calls (ADR-0005 clause 6) — even
when the tests fail. Worse, at servo's shipped defaults the judge's score can
turn a red-test build into a pass (ADR-0052's "Where the skip fires" table). The
owner has ruled that out (2026-12-21): **red tests cannot pass.**

This spec makes the oracle **deterministic-first with a green-tests floor**, per
ADR-0052 Option G:

1. Each component has a kind: `deterministic` (default), `test` or `judged`.
   Scaffold's six test-runner fragments declare `test`; the three frozen-eval
   installers declare `judged`.
2. **The floor.** A `test` component that scores below 1.0 fails the gate
   (exit 1) whatever the composite, weight or `THRESHOLD`; the composite stays
   honest and the result names the floor in its own reason.
3. The oracle runs deterministic components first.
4. When their results already decide the exit code — a deterministic component
   unavailable, a required constraint failed, a test failed, or the quality
   ceiling (judged components at 1.0) below `THRESHOLD` — judged components are
   skipped, the oracle exits as full scoring under the same rules would for any
   score the judges could return, reports a lower-bound composite, and records
   what it skipped and why. (The one named difference: a judge that would not
   have returned a valid score — unreachable, any non-zero rc, an invalid score,
   a timeout — no longer turns a decided fail into an env error.) With the
   floor, this fires on every red-test iteration.
5. The gate JSON from a 047 oracle carries a new `schema_version` (ADR-0052 Open
   questions, resolved 2026-12-21), and the quality gate and the agent loop
   surface the skip and the judge calls it avoided.

Current state (probed 2026-11-21, re-probed 2026-12-21 at `80c2831`):

- Plain oracle: `templates/oracle.sh.template:58-93` scores every component in
  `COMPONENTS` order, then decides. No short-circuit, no floor.
- Shipped defaults: deterministic fragments score 1.0 or 0.0
  (`templates/components/pytest.sh.fragment:7-11`); weights test 1.0, lint 0.5
  (`skills/scaffold-init/scaffold.py:44-53`), judged 1.0 (`design_eval.py:48`,
  `content_fidelity.py:36`, `eval_authoring.py:2596`); `THRESHOLD` 0.5
  (`scaffold.py:39`, `oracle.sh.template:25`, `required_runtime.py:737`); pass
  is `composite >= THRESHOLD` (`oracle.sh.template:93`). So red tests pass on a
  judge score of 1.0 (tests + one judge), 0.75 (tests + lint + one judge), or on
  green lint alone (pytest + ruff + eslint).
- Judged components are registered at the *top* of `COMPONENTS`
  (`skills/_common/fidelity_eval.py:397-409`), via the shared splice that
  design-eval (`design_eval.py:321-322`), content-fidelity
  (`content_fidelity.py:175-176`) and eval-authoring
  (`eval_authoring.py:1384-1385`) all call.
- Required-policy oracle: the template's loop is replaced by an `exec` into the
  vendored required runtime (`oracle_overlay.py:392`), whose `oracle()` scores
  every component once in `COMPONENTS` order (`required_runtime.py:762-823`).
  The gate side then re-derives composite and decision from the published
  payload, matching components *in `COMPONENTS` order* and requiring every
  component to have a score (`required_runtime.py:877-918`); it reads
  `oracle.sh` itself for the threshold and weights (`:861-869`), so it can read
  kinds the same way.
- `gate.py --json` already carries optional keys (`reason`, `code`,
  `timeout_seconds`; `gate.py:353-369`). Plain-path status comes from the
  oracle's exit code alone (`gate.py:619-623`), and `gate_consumer.py` maps a
  v1 exit 1 to `below_threshold` and accepts only versions 1 and 2
  (`gate_consumer.py:59-69`).

**Relationship to spec 039 (DRAFT).** [Spec 039](../039-variance-gated-eval-judging/spec.md)
is parked "until a consumer shows judge cost matters" and works *inside* one
judged component (cheap judge first, frontier judge on high-variance cases).
047 works *across* components (deterministic before any judge). They compose: 047
decides whether a judged component runs this iteration; 039 decides which judge
tier scores each case when it does. 047-03's "judge calls avoided" counts feed
039's activation trigger rather than replacing it.

**Siblings.** jig [spec 129](https://github.com/ramboz/jig/blob/main/docs/specs/129-verification-loop-hardening/spec.md)
(tests green before review) is the jig-side analog for review passes; nothing
here depends on it. servo [spec 046](../046-commit-bound-eval-evidence/spec.md)
(commit-bound evaluation evidence) adds the evaluated tree to the same gate
payload and loop history 047-03 extends — coordinate field placement, no shared
scope. servo [spec 045](../045-run-pinned-oracle/spec.md)-01 pins `oracle.sh`
— including the SEED blocks where 047-01's kind declarations live — for the length
of a loop run, and 045-02 denies the runner writes to it, so a run cannot re-label its
own components (and a skip can never confer a pass in any case); between runs the
label is whatever was committed. Until 045-01 ships, a `test` label is exactly as
protected as the test's own score.

**Non-goals.** No floor beyond test components (ADR-0052 Option E): lint and
spec-oracle checks stay averaged, and per-check must-hold stays ADR-0044's
`required` flag. No routing of the test suite through required constraints
(Option F). No change to judged default weights or the default `THRESHOLD`. No
change to frozen eval definitions or `definition_hash`; no change to suitability
(ADR-0050); no USD metering of oracle spend (the ADR-0041 boundary stays —
047-03 counts calls, not dollars); no heartbeat or variant-race changes beyond
what they inherit from the gate.

## Assumptions

<!-- Spec 064-02 / ADR-0020 — grounding-by-probe (risk-gated). -->

- **Probed — kinds can travel with the installed fragment without touching any
  seal.** SEED blocks are stripped before `driver_identity` hashes the oracle
  prefix (`required_runtime.py:25-31`), and `definition_hash` reads only judge,
  samples, threshold, cases and kind-specific extras (`fidelity_eval.py:245-259`).
  So a `kind_<name>` declaration inside a component's SEED block (`test` in a
  scaffold test-runner fragment, `judged` in a frozen-eval fragment) changes
  neither the required-policy `driver_prefix_hash` nor any frozen eval's hash.
  This is the leading mechanism; 047-01's DoR confirms it with arch-review.
- **Probed — red tests do not decide the gate today.** At the shipped defaults
  (Overview, Current state) the floor changes outcomes for targets with a test
  runner beside lint or a judge; ADR-0052's tables list where, and how each
  target class migrates.
- **Probed — the plain-path change only reaches new, re-scaffolded or upgraded
  oracles.** A pre-047 `oracle.sh` has neither the new loop nor any declaration,
  and servo does not rewrite a developer's `oracle.sh` unasked.
  `scaffold.py --force` writes a fresh file (`scaffold.py:558-581`), dropping
  judged components and local edits, hence 047-01's lossless upgrade. The
  required path replaces the template loop with the driver
  (`oracle_overlay.py:392`), and a first required install compares the target's
  `oracle.sh` against the canonical template (`oracle_overlay.py:338-357`). A
  changed template loop would make every older `oracle.sh` look "customized"
  there, so 047-01 must keep accepting the pre-047 loop.
- **Probed — required-policy targets cannot re-scaffold.** `scaffold.py` refuses
  any target with a required policy (`scaffold.py:548-556`), so their scaffold
  test blocks gain the `test` declaration only through 047-02's re-approval and
  reinstall.
- **Probed — skips must keep a numeric composite.** A `None` composite is exit 2
  in the required path (`required_runtime.py:706-708`) and is ignored by the
  plateau detector (`loop.py:766-770`); ADR-0052 therefore reports a lower bound.
- **Probed — score range.** The required runtime enforces scores in [0, 1] and
  non-negative weights (`required_runtime.py:765`, `:807`, `:888`); the template
  only documents it (`oracle.sh.template:9-13`). The exit-code equivalence
  property (047-01 AC5) assumes the documented contract.
- **Unverified — a red runner means unfinished work.** The shipped fragments map
  any non-zero runner exit to 0.0 (`pytest.sh.fragment:7-11`); pytest, vitest
  and jest also exit non-zero when they find no tests (runner behaviour, not
  probed here). So with the floor a target with a configured runner and no tests
  yet cannot pass (ADR-0052 Assumptions).
- **Unverified — judge spend matters.** Not yet measured for any real target
  (servo's loop does not meter oracle spend, ADR-0041 Context). 047-03 provides
  the measurement; ADR-0052's third kill criterion and 047-02's skip half use
  it.
- **Unverified — judge calls avoided can be estimated from the frozen
  definition** (`samples.n` × scored cases, ADR-0005 clause 6) by reading the
  skipped component's `config.json`. Where that is not readable the count is
  reported as unknown, never guessed.

## Decomposition

SPIDR: **Rules** (the green-tests floor changes outcomes; the skip only saves
spend) across **Paths** (the plain bash oracle and the required-policy runtime
are separate execution paths with separate seals) and **Interfaces** (the gate
JSON and loop records that expose the skip). No spike: ADR-0052 fixes the rule,
and every touched surface was probed above.

Build order is **047-01 → 047-03 → 047-02**:

- **047-01 (Paths: plain oracle)** — kinds, the floor, a two-pass template loop
  that skips judged components when the exit is decided, stderr floor and skip
  records, the gate's reason and new `schema_version` for 047 oracles, a
  lossless upgrade for existing plain oracles, and back-compat for pre-047
  oracles. The floor and the skip ship in one template change, so the canonical
  check accepts two template versions, not three. End-to-end: a scaffolded
  target with tests + design-eval fails while its tests are red, whatever the
  judge would score, and stops calling the judge.
- **047-03 (Interfaces)** — `gate.py --json` reports skipped components; the
  loop records skips per iteration and totals judge calls avoided per run.
  End-to-end: a loop summary says how much judging was avoided. With the floor,
  047-01 skips for real on every red-test iteration, so this counts actual
  skips, not would-have-skipped ones.
- **047-02 (Paths: required runtime)** — the floor (always) and the skip (only
  if 047-03's telemetry earns it) in `required_runtime.oracle()` plus the
  gate-side re-derivation, with honest reason codes. It costs every
  required-policy target one re-approval, paid for the floor either way.
  End-to-end: a required-policy target with red tests fails, and (skip half)
  stops running its judge.

**Anti-horizontal-phasing.** 047-01 alone delivers the ruling and the savings
for the common (plain-oracle) target and is observable in oracle stderr and gate
JSON; 047-03 makes the savings visible to callers; 047-02 extends the floor (and
possibly the skip) to required-policy targets. None is an internal-only layer.

## Slices

Listed by number; build order is 047-01 → 047-03 → 047-02 (Decomposition).

- [047-01 — plain-oracle-skip](slice-01-plain-oracle-skip.md) — component kinds, the green-tests floor, deterministic-first template loop, decided-outcome skip, the gate's reason and version, lossless upgrade, pre-047 compatibility.
- [047-02 — required-runtime-skip](slice-02-required-runtime-skip.md) — the floor, and (evidence-gated) the skip, in the required runtime and the gate's re-derivation; reason-code honesty. Built last.
- [047-03 — surface-skip-and-savings](slice-03-surface-skip-and-savings.md) — gate JSON `skipped`, loop per-iteration skip record, judge calls avoided per run. Built second.
