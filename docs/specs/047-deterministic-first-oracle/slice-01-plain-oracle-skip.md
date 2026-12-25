---
status: DRAFT
dependencies: [adr-0052]
last_verified: 2026-12-21
arch_review: true
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on
     first use and link the term to docs/memory/glossary.md (or jig's lexicon).
     See docs/workflow.md "Self-defining vocabulary". -->

<!-- jig grounding (spec 064-02 / ADR-0020): ground factual claims about
     runnable surfaces by probe first (run it / read source) or a citation,
     else mark them as assumptions in the spec's `## Assumptions` section —
     never assert an unverified claim as fact. -->

## Slice 047-01 — plain-oracle-skip

**Goal:** In a plain (no required policy) servo oracle, every component has a
kind; a `test` component that scores below 1.0 fails the gate whatever the
composite (the green-tests floor, the owner's 2026-12-21 ruling); judged
components run after the deterministic ones; when the deterministic results
already decide the exit code, the oracle skips the judged components, exits as
full scoring under the same rules would, prints a lower-bound composite, and
says on stderr what it skipped and why; and the gate reports the floor under a
new `schema_version` (ADR-0052 Option G).

**DoR:**
- ⬜ [ADR-0052](../../decisions/adr-0052-deterministic-components-gate-judges.md)
  Accepted.
- ⬜ Arch-review confirms the kind mechanism: a `kind_<name>` shell function
  inside the component's `# SEED:` block — `test` in the six scaffold
  test-runner fragments (`templates/components/{pytest,vitest,jest,node_test,cargo,go}.sh.fragment`),
  `judged` written by the shared `fidelity_eval.splice_component` when an
  installer passes a judged kind. Check that nothing seals SEED-block content
  beyond what the spec's Assumptions probed (`driver_identity` strips SEED
  blocks; the required-policy `fragment_hash` covers spec-oracle fragments only,
  which stay `deterministic`).
- ⬜ Arch-review fixes the gate side of ADR-0052's resolved open question: the
  new `schema_version` number for plain payloads from a 047 oracle (2 is the
  required path's `gate_result`), how `gate.py` recognizes one (leading option:
  any `test` or `judged` declaration in `oracle.sh`; oracle stdout must not
  change, AC5–AC6), and the exit-1 reason strings (leading names:
  `tests_not_passed`, `quality_below_threshold`).
- ⬜ The pre-047 `templates/oracle.sh.template` and the pre-047 component and
  installer fragments are captured as test fixtures — the baseline for AC5–AC9.

**Acceptance Criteria:**

1. **Components declare their kind.** After scaffold-init, each test-runner
   component's SEED block declares `test`. After `design_eval.py install`,
   `content_fidelity.py install` and `eval_authoring.py install`, the
   component's SEED block declares it `judged` and names the directory holding
   its frozen `config.json` (the three installers use different layouts:
   `.servo/design-eval/`, `.servo/content-fidelity/`, `.servo/<component>/`).
   The lint fragments (`eslint`, `ruff`) and spec-oracle overlays declare
   nothing, and a component with no declaration is `deterministic`. An unknown
   kind makes the oracle exit 2. Observable: `oracle.sh` fixtures after scaffold
   and after each install, plus a probe that prints each component's kind.
2. **Red tests fail the gate (the floor).** A `test` component that scores below
   1.0 makes the oracle exit 1 whatever the composite, whatever that
   component's weight (0 included) and whatever `THRESHOLD` (0 included). Stdout
   still prints `oracle: composite=<c> threshold=<T>` with `<c>` the weighted
   average (AC4's lower bound when judges were skipped), never forced below the
   threshold, and stderr reads `oracle: failed tests: <names>`. A `test` component that returns rc 2
   is still reported as missing and exits 2. Observable, each against the
   pre-047 fixture on the same inputs: pytest 1 + design_fidelity 1 with tests
   red and judge 1.0 (pre-047 exit 0, now exit 1); vitest 1 + eslint 0.5 +
   judged 1 with tests red, lint green and judge 0.8 (pre-047 exit 0, now
   exit 1); pytest 1 + ruff 0.5 + eslint 0.5 with tests red and lint green
   (pre-047 exit 0, now exit 1); a single test component, red, under
   `THRESHOLD=0` (pre-047 exit 0, now exit 1).
3. **Deterministic components run first.** A newly scaffolded `oracle.sh` with
   two or more components scores every `test` and `deterministic` component
   before any judged one, whatever the `COMPONENTS` order. Observable: a fixture
   whose score functions append their names to a trace file, with the judged
   component listed first in `COMPONENTS`; the trace lists the deterministic
   names first.
4. **A decided outcome skips the judges.** After the deterministic pass, no
   judged `score_<name>` is called (trace) when any of these holds, and stderr
   gains `oracle: skipped components: <names> reason=<reason>`, with the first
   reason that holds in this order:
   - a deterministic component returned rc 2 → exit 2; the existing
     `oracle: missing components:` line names only the deterministic
     component(s); `reason=deterministic_unavailable`;
   - a `test` component scored below 1.0 → exit 1; AC2's lines;
     `reason=tests_not_passed`;
   - the weighted average with every judged component at 1.0, rounded to four
     decimals as the composite is, is below `THRESHOLD` → exit 1;
     `reason=quality_ceiling_below_threshold`.

   On every exit-1 skip, stdout prints `oracle: composite=<lower bound>
   threshold=<T>` (skipped components count 0 and keep their weight in the
   denominator). Observable: one fixture per condition, plus one where two hold
   (the reason is the first in the order above).
5. **Exit-code equivalence (property test).** Over a generated matrix — one to
   four deterministic components (zero to two of them `test`) and one to three
   judged components; scores in [0, 1] including 0, 1 and values either side of
   `THRESHOLD`; weights ≥ 0 including 0; rc-2 injections on deterministic
   components; `THRESHOLD` from 0 to 1 — the new oracle's exit code equals the
   reference: the pre-047 template's exit code, except that an exit 0 becomes 1
   when a `test` component scored below 1.0. The new oracle never exits 0 after
   skipping anything, and every run it does not skip prints the same stdout as
   the pre-047 template. The one named difference is pinned by its own tests:
   when a judged component would not have returned a valid score on a decided
   run — rc 2, rc 1, or a timeout — the reference exits 2 and the new oracle
   exits 1 without calling it (ADR-0052 constraint 5).
6. **Unaffected oracles stay byte-identical.** With no `test` declaration, a
   single-component oracle, an all-deterministic oracle, an all-judged oracle,
   and an oracle whose judged components carry no declaration produce the same
   stdout, stderr and exit code as the pre-047 template.
7. **The gate reports the floor.** For a 047 oracle — one that declares any
   `test` or `judged` component — `gate.py --json` carries the new
   `schema_version` (DoR), and every exit 1 carries a `reason`: `tests_not_passed`
   when the oracle printed `oracle: failed tests:`, else
   `quality_below_threshold`; text mode appends `reason=<reason>`. For any other
   oracle (pre-047, or new-template with no declarations, AC6) the payload is
   byte-identical to today's v1. `gate_consumer.py` (used by the loop and
   heartbeat) and the oracle-hook script accept the new version and act on its
   exit codes exactly as on v1's; an unknown version still refuses. Observable: gate fixtures for a 047 and a pre-047 oracle on
   the same red-tests inputs, and consumer fixtures for both versions.
8. **Existing installs keep working; nothing is re-frozen.** (a) An `oracle.sh`
   rendered from the pre-047 template, and one rendered from the new template,
   both pass `oracle_overlay`'s canonical-driver check
   (`oracle_overlay.py:338-357`). (b) Re-installing an already-frozen
   design-eval, content-fidelity or eval-authoring component adds the
   declaration and leaves its frozen `config.json` valid: `validate_freeze`
   passes with no stale refusal.
9. **Existing plain oracles upgrade without loss.** An explicit upgrade step
   (`scaffold.py upgrade <target>` or the name arch-review picks) rewrites an
   `oracle.sh` whose driver passes the pre-047 canonical check (AC8a): it
   replaces the driver loop with the 047 loop, and each SEED block byte-identical
   to a captured pre-047 fragment (the six test runners, the three judged
   installers) with its 047 version. Every other SEED block, every `COMPONENTS`
   entry and the `THRESHOLD` default stay byte-identical. A test-runner block
   that is not byte-identical is named on stderr and left without a `test`
   declaration. It refuses, writing nothing, on a required-policy target
   (`scaffold.py:548-556`) and on a non-canonical driver. Observable: fixtures
   for a scaffold-only oracle, a scaffold + design-eval oracle with a custom
   weight and `THRESHOLD`, and one with a customized test block.
10. **Docs.** The template's header comment and `docs/architecture.md` describe
    kinds, the floor (including that `THRESHOLD=0` and a zero weight do not
    clear it), run order, the skip rule and the lower-bound composite; the
    "Adding a component" convention explains how a custom test or judged
    component declares itself; the scaffold-init docs describe the upgrade step.
    Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore). In particular, dropping the
      floor reds AC2 and AC5, and dropping the ceiling rounding reds an AC5
      boundary case.
- [ ] `scripts/shellcheck.sh` clean on the template; host packages rebuilt and
      drift-clean (`scripts/build_host_packages.py --check`); Python 3.9 floor
      respected (ADR-0020).
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed (compliance + craft + arch).
- [ ] Deviation log produced under this slice heading.
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md` updated if any decisions were
      deferred during implementation.

### Close-out (post-DONE)

These items can only be ticked AFTER the final `RECONCILED → DONE`
transition. Slice-land's `check_dod` (slice 009-01) excludes them
from the count.

- [ ] `docs/specs/README.md` regenerated by `workflow.py status-board`.
      Notes column receives any load-bearing per-slice invariant
      (it's preserved across regen).
- [ ] Primer hygiene per spec 025-01 rule: **if this slice closes the
      spec** (all non-deferred slices DONE), check `CLAUDE.md`,
      `AGENTS.md`, and scaffold templates when present, then **compress**
      the spec's Active-specs entry — drop facts derivable from the
      spec dir + status board, migrate load-bearing per-slice
      invariants to the status board Notes column, keep at most a
      one-liner only for cross-cutting facts. If the spec is still
      in flight (other slices DRAFT / READY / IN_PROGRESS), leave
      the entry. If this slice introduces a new skill, add or
      update its row in the Skills table.

**Anti-horizontal-phasing check:** After this slice, a scaffolded (or
upgraded) target with a test suite and a frozen design-fidelity eval whose tests
are failing gets exit 1 with `reason: tests_not_passed` — even when its judge would
have scored 1.0 — without waiting for a screenshot-and-judge cycle, and its
oracle stderr names the failed tests and what was skipped.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_TODO: numbered sections covering deviations from the planned shape,
reviewer findings folded back in, doc updates, plan adherence._

### Reconciliation sweep

Record the drift-prone surfaces checked during reconciliation. The transition
gate only requires this subsection to exist; the reconciliation reviewer judges
whether coverage and rationales are honest.

| Artifact | Disposition | Rationale |
|----------|-------------|-----------|
| `README.md` | `no-op` | _TODO: why this slice did not affect the project front door, or summarize the update._ |
| `docs/specs/README.md` | `updated` | _TODO: regenerated by `workflow.py status-board`, or explain why deferred._ |
| `docs/product-vision.md` | `no-op` | _TODO: checked for behavior / scope drift._ |
| `docs/architecture.md` | `no-op` | _TODO: checked for module-boundary / public-contract drift._ |
| Primer surfaces: `CLAUDE.md` / `AGENTS.md` / scaffold templates | `no-op` | _TODO: primer hygiene checked; note compression or template updates if any._ |
| `docs/inbox.md` | `no-op` | _TODO: checked for items resolved by this slice._ |
| `docs/refinement-todo.md` | `no-op` | _TODO: checked for resolved items or new deferred decisions._ |
| `docs/memory/**` | `no-op` | _TODO: note memory-sync result or why nothing was worth capturing._ |
| `docs/decisions/README.md` / ADR index | `no-op` | _TODO: use `updated` when the slice touched ADRs; otherwise mark checked._ |
| Additional live prose / generated templates touched by this slice | `deferred` | _TODO: name owner or trigger when real cleanup remains; otherwise replace with `no-op`._ |
