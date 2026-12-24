---
status: DEFERRED
dependencies: [adr-0053]
last_verified: 2026-12-23
arch_review: true
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on
     first use and link the term to docs/memory/glossary.md (or jig's lexicon).
     See docs/workflow.md "Self-defining vocabulary". -->

<!-- jig grounding (spec 064-02 / ADR-0020): ground factual claims about
     runnable surfaces by probe first (run it / read source) or a citation,
     else mark them as assumptions in the spec's `## Assumptions` section —
     never assert an unverified claim as fact. -->

## Slice 048-01 — regression-store

**Resolution trigger:** a real eval whose human-`fail` labels reach 048-02's minimum, or a servo judge-code or transport change that a user reports moved scores, whichever comes first. Then ADR-0053 is revised, weighing servo-owned labeled sets per eval kind for servo's own machinery (its twelfth review), and re-reviewed before this slice re-opens via DEFERRED → DRAFT.

Parked 2026-12-24 (owner): ADR-0053 left Proposed; see its Status.

**Goal:** Each eval can hold a regression set — frozen candidate artifacts,
each with a frozen copy of the reference it is judged against, a human label
judged against the eval's goal with a one-sentence basis and a `labeled_by`,
the definition hash it was labeled under, and a split (`tuning` or `test`) —
added by hand or seeded from the label file today's audit reads, and changed
only by an attributed relabel or retire. `regression status` says, without a
judge call, which of 048-02's numbers the test split could read: the
label-supply signal 048-02's DoR waits for (ADR-0053 build order,
constraints 1–2). No re-score, fingerprint or comparison is built here.

**DoR:**
- ⬜ [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md) Accepted.
- ⬜ Re-probed at implementation time: `parse_labels`
  (`eval_authoring.py:1581-1614`), each kind's ledger fields for retained
  candidates and the run's `definition_hash` (spec Current state), and
  design-eval's `approved_at` (`design_eval.py:289`).

**Acceptance Criteria:**

1. **Add a historical case.** `eval_authoring.py regression add <eval> --case
   <id> --candidate <file> [--reference <file> | --item <id>] --label pass|fail
   --basis "<one sentence>" --labeled-by <id> [--score S] [--split test|tuning]
   --source <ref>` copies the candidate and the reference under
   `<eval>/regression/` and records the case, with both files' sha256 and the
   eval's current `approved_content_hash` as the definition hash it was
   labeled under (`null` when the eval is not frozen), in
   `<eval>/regression/regression.json`. The content hash over the cases'
   candidates, references, labels and splits is the **set hash**.
   `--reference` is required for design-eval and content-fidelity (for an
   inline content-fidelity reference, a file holding that text) and refused
   for eval-authoring, whose judge takes none; there `--item` (required, and
   refused for the other kinds) names the eval case the candidate answers.
   The reference's sha256 is the case's **stratum**, and an eval-authoring set
   is one stratum (its judge has no reference and absolute anchors, ADR-0053
   constraint 3). The label states whether the candidate meets the eval's
   goal given that reference; `--basis` is its one-sentence answer key.
   `--source` names an incident, a ledger run, or `control` (an accepted,
   stable state — the over-flagging control). A missing candidate, reference
   or item, a missing basis or `labeled_by`, an unknown label or split, or a
   duplicate id is an `EnvError` with nothing written.
2. **Seed from a labeled scoring run.** `regression add <eval> --from-run
   <ledger-at> --labels <file>` takes the audit's label format (`parse_labels`,
   `eval_authoring.py:1581`), each entry an object that also carries `basis` and
   `labeled_by` (keys `parse_labels` ignores, so the existing audit reads the
   same file unchanged). It imports every labeled case whose candidate that run
   retained — a design-eval `shot` (`design-eval/score.py:1271-1274`; `null`
   when no capture ran, `:980`), or a native `candidate_file` whose current
   sha256 matches the run's `candidate_snapshot`
   (`eval-authoring/score.py:642-645`) — and lists each case it could not
   import with the reason. Each imported case's definition hash is the run's
   `definition_hash` (`design-eval/score.py:1262`,
   `eval-authoring/score.py:638`). An imported case's id is the run's case id
   plus `@<ledger-at>`, so several runs can seed one screen or case; for
   eval-authoring the run's case id is its `item`. A design-eval case also
   copies its screen's reference, only when that is provably the one the run
   used (the run is later than the config's current `approved_at` and
   `validate_freeze` passes); otherwise the reason is `reference unknown`. A
   label without `basis` or `labeled_by` is not imported. Which runs can seed
   today: design-eval runs with shots, and eval-authoring runs under
   `copilot`, the only transport whose rows keep a `candidate_snapshot`
   (`eval-authoring/score.py:586-592`); under `api`/`cli` a live score cannot
   gather a candidate until servo spec 049 (`:415-429`). Content-fidelity runs
   retain no candidate text (`content-fidelity/score.py:353-355`), so their
   cases are added with `--candidate` (AC1).
3. **Relabel or retire, never edit in place.** `regression relabel <eval>
   --case <id> --label pass|fail --basis <s> --labeled-by <id>` replaces a
   case's label and keeps the old one, with when it changed, in the case's
   `history`. `regression retire <eval> --case <id> --reason <s> --by <id>`
   takes a case out of every count and metric, keeps it in the file with
   `retired_at`, `retired_by` and the reason; a missing `--by` or `--reason`
   is an `EnvError`. Both change the set hash, as does moving a case between
   splits. Nothing else changes a label: a freeze and a definition edit leave
   `regression.json` byte-identical.
4. **Label supply, without a judge.** `regression status <eval> [--author
   <id>]` prints the set hash and, over the counted test cases (not retired;
   with `--author`, not labeled by that id, whose cases are left out and
   counted), the count of each number's **unit**, what 048-02's bootstrap
   needs to vary: human-`fail` cases (pass-miss, Δfail), controls
   (over-flag), human-`pass` cases, controls included (Δpass), and, for
   separation, **disjoint pairs** — the most fail–pass pairs of one stratum
   (AC1) that share no case, so each stratum adds the smaller of its two
   label counts — with the **separation pairs** (every counted fail–pass
   combination within a stratum) counted beside. Each prints `ok` at five or
   more, else `insufficient` with its count. Five is a provisional constant
   beside the audit thresholds (`eval_authoring.py:1479-1481`; ADR-0053
   constraint 4). A missing or hash-mismatched candidate or reference is an
   `EnvError` (exit 2). This output is the format 048-02's DoR reads.
5. **Advisory, provably.** `regression add`, `relabel`, `retire` and `status`
   leave `validate_freeze` passing and change neither `config.json`,
   `oracle.sh` nor any gate result; the existing `audit` output is
   byte-identical to today's.
6. **Docs.** `skills/eval-authoring/SKILL.md` documents the regression set,
   what a label means, the splits, seeding and which kinds can seed today,
   relabel and retire, `regression status` and the minimum, and that the
   re-score (048-02) waits until a real set reaches it. Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly —
      including: a design-eval run older than the config's current
      `approved_at` seeds only `reference unknown`; an eval-authoring `api`
      run imports nothing, listing each case's reason, while a `copilot` run
      whose `candidate_file` still matches its snapshot imports; five
      human-`fail` cases and five controls, one per reference, read
      `insufficient` on separation only, while five references holding one of
      each read `ok` on it and one reference holding four of each reads
      `insufficient` (16 pairs, four disjoint); an eval-authoring set with one
      candidate per item, labels mixed, forms pairs; `--author` leaves that
      id's cases out and counts them.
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

**Anti-horizontal-phasing check:** After this slice, the labels an author
gives today's audit become frozen, attributed cases bound to the definition
they labeled, and `regression status` tells the owner whether any real eval
has enough of them yet for a comparison to read — the signal that opens
048-02.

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
