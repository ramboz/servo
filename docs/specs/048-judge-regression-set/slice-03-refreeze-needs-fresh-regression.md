---
status: DEFERRED
dependencies: [adr-0053, 048-02]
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

## Slice 048-03 — refreeze-needs-fresh-regression

**Resolution trigger:** re-opens with 048-01 (ADR-0053 parked 2026-12-24; see 048-01's trigger).

**Goal:** When an eval that has a regression set is re-frozen with a changed
judge fingerprint, the freeze requires a test-split regression record for the
new fingerprint against the current set — one that left out the change
author's labels, when the assertion half changed — or an explicit
acknowledgement recorded as unaudited, and stamps the result on the approval,
saying which half changed. Judge code is part of the machinery half, and a
re-copy of judge code into such an eval, which stales nothing, reports that the
stamp is out of date. The numbers are shown, never enforced; score time is
untouched (ADR-0053 constraint 5).

**DoR:**
- ⬜ [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md) Accepted;
  048-02 DONE (both fingerprint halves and the bound record), and with it
  048-02's label-supply DoR.
- ✅ Re-probed: the three freeze paths (`eval_authoring.py:1290-1320`,
  `design_eval.py:237-296`, `content_fidelity.py:115-142`) and design-eval's
  `reviewed` / `self_approved` provenance, the pattern this slice mirrors
  (`design_eval.py:256-289`).
- ⬜ Re-probed at implementation time: the three runtime-copy paths, `init`
  for design-eval and content-fidelity (`design_eval.py:114-122`,
  `content_fidelity.py:101-107`) and `install` for eval-authoring
  (`eval_authoring.py:1377-1380`).

**Acceptance Criteria:**

1. **No set, no change.** Freezing an eval with no regression set behaves
   byte-identically to today on all three freeze paths.
2. **A changed fingerprint needs a fresh record.** For an eval with a regression
   set, freeze computes the machinery fingerprint (from the config plus the
   judge-code hash of the eval's copy; for eval-authoring, of the files
   `install` copies) and the assertion fingerprint (048-02 AC2), and compares
   them with those in the `regression_audit` stamp of its last approval. If
   either differs, or there is no earlier stamp, freeze looks for a
   `mode: regression`, `split: test` record whose two fingerprint halves and
   set hash match the eval being frozen; a `forced` record (048-02 AC2)
   matches like any other. With none, freeze refuses with an `EnvError` that
   names the command to run (`audit <eval> --regression`) and the
   acknowledgement flag.
3. **An assertion change needs non-author labels.** When the assertion half
   differs — or there is no earlier stamp, which covers a first approval and an
   eval approved before this slice — the matching record must have a non-null
   `author` (048-02 AC4). A record without one is refused with the same
   `EnvError`, naming `--author`.
4. **Freshness, not a pass mark.** A matching record lets freeze proceed
   whatever its metrics say. Freeze prints them and stamps `regression_audit`
   (record timestamp, both fingerprint halves, set hash,
   `change: machinery|assertion|forced`, `author`, separation, the record's
   Δfail, Δpass and `worse` marks when it holds a comparison (048-02 AC6),
   each number's `size`,
   the agreement numbers re-read from the record's per-case samples at the
   threshold being frozen, with that threshold, no judge call; and the
   `THRESHOLD` default and this eval's and the total `COMPONENTS` weight from
   the target's `oracle.sh`, `null` when freeze has no target, as for
   eval-authoring) on the config beside the other approval fields — outside
   `definition_hash`. The weights let a reader estimate the composite shift per
   label, as Δfail or Δpass × weight ÷ total weight (ADR-0053 constraint 5).
   For an assertion or a forced change, freeze prints, and the stamp records,
   that the numbers are not like-for-like with the previous stamp. For each
   number below 048-01's minimum (048-01 AC4), freeze prints that it is too
   small to read, and the stamp records its `size: insufficient` with the
   count. The stamp carries its own `stamped_at`; freeze also prints, and the
   stamp lists, every case retired or relabeled since the last stamp's
   `stamped_at` (all of them when there is none), with who did it and the
   reason or basis (048-01 AC3). A stamp kept as it was (AC6) keeps its
   `stamped_at`, so a change made before such a re-freeze shows on the next
   new stamp. The list never refuses a freeze.
5. **Explicit acknowledgement.** `--acknowledge-no-regression` (or its
   environment-variable twin, mirroring design-eval's
   `SERVO_DESIGN_EVAL_ACK_EXCLUSIONS`) lets freeze proceed and stamps
   `regression_audit: {"status": "unaudited", ...}` with both fingerprint
   halves, so the next freeze can compare against it, and AC4's `stamped_at`
   and list of retired and relabeled cases. It is never silently upgraded to
   audited.
6. **Only judge changes trigger it.** A re-freeze that leaves both fingerprint
   halves unchanged, judge code included (for example, only the eval's dataset
   cases or a reference changed — the set carries its own references), needs no
   new record and keeps the last `regression_audit` stamp as it was. A
   threshold-only change (raised or lowered) is the same, except that the
   stamp's agreement numbers are re-read at the new threshold (AC4). A
   re-freeze after a judge-code-only change needs a record like any machinery
   change.
7. **A re-copy reports a judge-code change.** For an eval with a regression
   set, re-running `init` (design-eval, content-fidelity) or `install`
   (eval-authoring) compares the new copy's judge-code hash with the last
   `regression_audit` stamp. When they differ, it prints that the stamp no
   longer describes the judge that scores the eval, naming `audit <eval>
   --regression`. It never refuses, and its files, exit status and the gate
   results are otherwise as today. Without a set, or without a stamp, it
   prints nothing new.
8. **Score time unchanged.** For every fixture above, the installed component's
   score, `oracle.sh` and `gate.py` results are identical before and after the
   stamp; `validate_freeze` ignores the stamp. The refinement-todo deferral
   "Judge-audit → composite gating" is untouched.
9. **Docs.** The eval-authoring, design-eval and content-fidelity `SKILL.md`
   freeze sections describe the check, the two fingerprint halves (judge code
   included), the non-author rule for assertion changes, that a `forced`
   record counts, the acknowledgement, the re-copy report, that a threshold
   change needs no new record, that the stamp's agreement numbers read the
   authored threshold while the gate reads `oracle.sh`'s `THRESHOLD`, and
   that it does not gate on the numbers.
   Surface-tested.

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
author's own labels, and retiring the cases against it shows on the approval.
A servo upgrade re-copied into it says its last numbers no
longer describe its judge.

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
