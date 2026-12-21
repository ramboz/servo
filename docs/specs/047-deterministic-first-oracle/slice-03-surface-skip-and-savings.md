---
status: DRAFT
dependencies: [047-01]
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

## Slice 047-03 — surface-skip-and-savings

**Goal:** Callers can see deterministic-first skips: `gate.py --json` reports
which judged components were skipped and why, the agent loop records skips per
iteration, and the run summary totals the judge calls avoided — counted from the
frozen definitions, never in dollars. Built second (after 047-01, before
047-02): its counts are the evidence 047-02's skip half waits on.

**DoR:**
- ⬜ 047-01 DONE (the oracle's skip line, the judged declaration naming each
  component's definition directory, and the plain payload's new
  `schema_version`). 047-02 comes after this slice; if its skip half ships, its
  required-path payload carries `skipped` (047-02 AC6) and surfaces through the
  same fields.
- ⬜ ADR-0052's `schema_version` question is resolved (owner, 2026-12-21: bump,
  carried by 047-01). This slice's fields are additive under that version; no
  second bump.

**Acceptance Criteria:**

1. **Gate JSON reports skips.** `gate.py <target> --json` parses the oracle's
   `oracle: skipped components:` line (alongside the existing missing-components
   parse, `gate.py:102-107`) and adds
   `skipped: [{"component": <name>, "reason": <reason>}]` only when non-empty;
   text mode appends `skipped=<names>`. A run with no skip prints byte-for-byte
   the payload without this slice's fields (other specs' additive fields, such
   as 046-01's `evaluated_tree` or 045-02's `freeze_anchor`, may already be
   there), under the `schema_version` 047-01 set.
2. **Loop records skips per iteration.** The per-iteration JSON line and the
   `oracle_score_history` entry in `state.json` (`loop.py:4910-4917`) carry
   `skipped_components` when the gate reported a skip, read from any gate
   payload version the consumer accepts; the key is absent otherwise, so runs
   without skips keep their existing state shape (an additive field under
   ADR-0004).
3. **The runner and judge see the skip.** Because the iteration prompt embeds the
   gate JSON verbatim (`loop.py:698-704`), the "Last oracle output" section
   shows the `skipped` entries. Observable: a prompt fixture after a skipped
   iteration contains them.
4. **Judge calls avoided per run.** The run summary (`_summary_payload`,
   `loop.py:3829`) adds `judged_skips` (component-iterations skipped),
   `judged_skips_by_reason` (the same count split by skip reason, so the floor's
   share is visible) and `judge_calls_avoided`. Each skip counts `samples.n` × scored cases
   (`skip_case` excluded) from the skipped component's frozen `config.json`,
   per ADR-0005 clause 6. If any skipped component's definition cannot be read,
   `judge_calls_avoided` is `null` and `judge_calls_avoided_note` names the
   component — never an estimate. No USD figure is reported: oracle spend is not
   metered (ADR-0041 Context).
5. **No skip, no change.** A loop run whose iterations never skip emits a summary
   and state file byte-for-byte the same as without this slice's fields, apart
   from `judged_skips: 0`, `judged_skips_by_reason: {}` and
   `judge_calls_avoided: 0` in the summary.
6. **Docs.** `docs/architecture.md` ("Quality-gate JSON contract") documents
   `skipped`; `skills/agent-loop/SKILL.md` documents `judged_skips`,
   `judged_skips_by_reason` and `judge_calls_avoided` and states they are call
   counts, not cost.
   Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages rebuilt and drift-clean
      (`scripts/build_host_packages.py --check`); the vendored gate copy
      (`.claude/skills/servo-quality-gate/gate.py`) carries the parse.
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

**Anti-horizontal-phasing check:** After this slice, an owner reading a loop's
summary sees how many judged scorings were skipped, for which reason, and how
many judge calls that avoided — the first per-run measure of judge spend servo
has, and the evidence ADR-0052's third kill criterion, 047-02's skip half and
spec 039's activation trigger all need.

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
