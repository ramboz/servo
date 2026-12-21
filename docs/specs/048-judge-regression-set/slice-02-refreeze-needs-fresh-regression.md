---
status: DRAFT
dependencies: [adr-0053, 048-01]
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

## Slice 048-02 — refreeze-needs-fresh-regression

**Goal:** When an eval that has a regression set is re-frozen with a changed
judge fingerprint, the freeze requires a test-split regression record for the
new fingerprint against the current set — one that left out the change
author's labels, when the assertion half changed — or an explicit
acknowledgement recorded as unaudited, and stamps the result on the approval,
saying which half changed. The numbers are shown, never enforced; score time is
untouched (ADR-0053 constraint 5).

**DoR:**
- ⬜ [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md) Accepted;
  048-01 DONE (the set, both fingerprint halves and the bound record).
- ✅ Re-probed: the three freeze paths (`eval_authoring.py:1290-1320`,
  `design_eval.py:237-296`, `content_fidelity.py:115-142`) and design-eval's
  `reviewed` / `self_approved` provenance, the pattern this slice mirrors
  (`design_eval.py:256-289`).

**Acceptance Criteria:**

1. **No set, no change.** Freezing an eval with no regression set behaves
   byte-identically to today on all three freeze paths.
2. **A changed fingerprint needs a fresh record.** For an eval with a regression
   set, freeze compares the config's machinery and assertion fingerprints
   (048-01 AC5) with those in the `regression_audit` stamp of its last
   approval. If either differs, or there is no earlier stamp, freeze looks for
   a `mode: regression`, `split: test` record whose two fingerprint halves and
   set hash match the config being frozen. With none, freeze refuses with an
   `EnvError` that names the command to run (`audit <eval> --regression`) and
   the acknowledgement flag.
3. **An assertion change needs non-author labels.** When the assertion half
   differs — or there is no earlier stamp, which covers a first approval and an
   eval approved before this slice — the matching record must have a non-null
   `author` (048-01 AC6). A record without one is refused with the same
   `EnvError`, naming `--author`.
4. **Freshness, not a pass mark.** A matching record lets freeze proceed
   whatever its metrics or recommendation say. Freeze prints the metrics and the
   recommendation, and stamps `regression_audit` (record timestamp, both
   fingerprint halves, set hash, `change: machinery|assertion`, `author`,
   metrics, recommendation) on the config beside the other approval fields —
   outside `definition_hash`. For an assertion change, freeze prints, and the
   stamp records, that the numbers are not like-for-like with the previous
   stamp.
5. **Explicit acknowledgement.** `--acknowledge-no-regression` (or its
   environment-variable twin, mirroring design-eval's
   `SERVO_DESIGN_EVAL_ACK_EXCLUSIONS`) lets freeze proceed and stamps
   `regression_audit: {"status": "unaudited", ...}` with both fingerprint
   halves, so the next freeze can compare against it. It is never silently
   upgraded to audited.
6. **Only judge changes trigger it.** A re-freeze that leaves both fingerprint
   halves unchanged (for example, only the eval's dataset cases or a reference
   changed — the set carries its own references) needs no new record and keeps
   the last `regression_audit` stamp as it was.
7. **Score time unchanged.** For every fixture above, the installed component's
   score, `oracle.sh` and `gate.py` results are identical before and after the
   stamp; `validate_freeze` ignores the stamp. The refinement-todo deferral
   "Judge-audit → composite gating" is untouched.
8. **Docs.** The eval-authoring, design-eval and content-fidelity `SKILL.md`
   freeze sections describe the check, the two fingerprint halves, the
   non-author rule for assertion changes, the acknowledgement, and that it does
   not gate on the numbers. Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages rebuilt and drift-clean
      (`scripts/build_host_packages.py --check`); Python 3.9 floor respected.
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed.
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

**Anti-horizontal-phasing check:** After this slice, switching a regression-backed
eval to a new judge model cannot be approved without either the new model's
numbers on the frozen set or a recorded statement that nobody checked — and the
approved config says which. Narrowing its policy cannot be approved on its
author's own labels.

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
