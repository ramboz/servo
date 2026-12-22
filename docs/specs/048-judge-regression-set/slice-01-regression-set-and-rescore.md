---
status: DRAFT
dependencies: [adr-0053]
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

## Slice 048-01 — regression-set-and-rescore

**Goal:** Each frozen eval can hold a regression set — frozen candidate
artifacts, each with a frozen copy of the reference it is judged against and a
human label judged against the eval's goal, split into `tuning` and `test` —
and `eval_authoring.py audit --regression` re-runs the eval's own judge (the
judge code copied into the eval) over it, reporting a threshold-free
separation measure beside the existing audit metrics, an over-flagging control
and a per-stage miss rate (agreement at the authored threshold), and comparing
two records by separation and signed per-label score deltas, marking a signal
`worse` only beyond a bound estimated from the records, in a ledger record
bound to the definition, both judge fingerprint halves (judge code included)
and the set it measured. A record can leave out the
labels of a change's author, and a machinery comparison leaves out cases
marked as assertion gaps (ADR-0053 constraints 1–4).

**DoR:**
- ⬜ [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md) Accepted.
- ⬜ Re-probed at implementation time: `audit_target` and its metric helpers
  (`eval_authoring.py:1581-1777`), the three kinds' `judge()` signatures and
  where each reads its reference, and each kind's ledger fields for retained
  candidates (spec Overview).
- ⬜ Both fingerprint halves' field lists per kind are agreed at arch-review.
  *Machinery:* judge model, decoding and transport; samples (`n`, `k`,
  `delta`); the judge-code hash — sha256 over the runtime files the kind's
  judge path loads from the eval's copy (at least the copied `score.py`,
  `fidelity_eval.py` and `copilot_eval.py`; the list per kind, and where each
  kind's copy lives — eval-authoring's is the installed component,
  `<target>/.servo/<component>/`, `eval_authoring.py:1377-1380` — are agreed
  here).
  *Assertion:* the rubric hash (content-fidelity and eval-authoring keep their
  scale anchors there); for design-eval, the sha256 of the instruction the
  eval's copy assembles from the config (`_scoring_prompt`,
  `design-eval/score.py:657-682`: `dimensions`, `ignore` and the code-owned
  scale anchors, the score semantics ADR-0005 clause 2 freezes). The
  threshold is in neither half (it never reaches the judge). Case lists, and
  with them the eval's own references, are excluded: the set carries its own
  (AC1).
- ⬜ Probed on a full clone of servo (this checkout is shallow): how many
  commits changed each kind's judge runtime files, as an estimate of how often
  a whole-file hash marks a machinery change; and whether `judge()`'s signature
  in each kind's `score.py`, and design-eval's `_scoring_prompt`, have changed
  since the kind first shipped, so the re-scorer can drive older copies
  (ADR-0053 Assumptions).

**Acceptance Criteria:**

1. **Add a historical case.** `eval_authoring.py regression add <eval> --case
   <id> --candidate <file> [--reference <file> | --item <id>] --label pass|fail
   --basis "<one sentence>" --labeled-by <id> [--score S] [--split test|tuning]
   [--assertion-gap "<one sentence>"] --source <ref>` copies the candidate and
   the reference under `<eval>/regression/` and records the case, with both
   files' sha256, in `<eval>/regression/regression.json`. `--reference` is
   required for design-eval and content-fidelity (for an inline
   content-fidelity reference, a file holding that text) and refused for
   eval-authoring, whose judge takes none; there `--item` (required, and
   refused for the other kinds) names the eval case the candidate answers. The
   reference's sha256 is the case's **stratum**, and an eval-authoring set is
   one stratum (its judge has no reference and absolute anchors, ADR-0053
   constraint 3): separation pairs only cases of one stratum (AC4). The label
   states whether the candidate meets the eval's goal given that reference;
   `--basis` is its one-sentence answer key. `--source` names an incident, a
   ledger run, or `control` (an accepted, stable state — the over-flagging
   control). `--assertion-gap` marks the case as one where the eval's
   assertion does not ask what the label answers (for example, an `ignore`
   entry excludes the defect a `fail` label rests on), and stores the current
   assertion fingerprint with it. A missing
   candidate, reference or item, a missing basis or `labeled_by`, an unknown
   label or split, or a duplicate id is an `EnvError` with nothing written.
   Adding cases to a frozen eval leaves `validate_freeze` passing.
2. **Seed from a labeled scoring run.** `regression add <eval> --from-run
   <ledger-at> --labels <file>` takes the audit's label format (`parse_labels`,
   `eval_authoring.py:1581`), each entry an object that also carries `basis` and
   `labeled_by` (keys `parse_labels` ignores, so the existing audit reads the
   same file unchanged). It imports every labeled case whose candidate that run
   retained — a design-eval `shot` (`design-eval/score.py:1271-1274`), or a
   native `candidate_file` whose current sha256 matches the run's
   `candidate_snapshot` (`eval-authoring/score.py:642-645`) — and lists each
   case it could not import with the reason. An imported case's id is the run's
   case id plus `@<ledger-at>`, so several runs can seed one screen or case;
   for eval-authoring the run's case id is its `item`. A design-eval case also
   copies its screen's reference, only when that is provably the one the run
   used (the run
   is later than the config's current `approved_at` and `validate_freeze`
   passes); otherwise the reason is `reference unknown`. A label without `basis`
   or `labeled_by` is not imported. Content-fidelity runs retain no candidate
   text, so their cases are added with `--candidate` (AC1).
3. **Relabel or retire, never edit in place.** `regression relabel <eval>
   --case <id> --label pass|fail --basis <s> --labeled-by <id>
   [--assertion-gap <s>]` replaces a case's label and gap mark (no mark
   unless `--assertion-gap` is given; a mark stores the current assertion
   fingerprint, as in AC1) and keeps the old ones, with when they changed, in
   the case's `history`. `regression retire <eval> --case <id> --reason <s>
   --by <id>` takes a case out of every metric, keeps it in the file with
   `retired_at`, `retired_by` and the reason, and has each later record count
   it as retired; a missing `--by` or `--reason` is an `EnvError`. Both change
   the set hash. Nothing else changes a label: a re-score, a freeze and a
   definition edit leave `regression.json` byte-identical.
4. **Re-score the current definition on the eval's own judge code.**
   `eval_authoring.py audit <eval> --regression` loads the working
   `config.json` as written (frozen or not) and the kind's `score.py` copied
   for the eval (DoR) — the copy `oracle.sh` runs — and runs that copy's
   `judge()` `n` times on each **test** case's frozen candidate and, where the
   kind takes one, the case's frozen reference — never the definition's
   current reference — aggregates with the eval's lower bound (the per-case
   score), and computes **separation** (over pairs of one counted `fail` and
   one counted `pass` test case of the same stratum (AC1), the share in which
   the `fail` case's score is lower, ties counting 0.5, with the pair count;
   `n/a` when no stratum holds both labels; no pair crosses strata), drift,
   and, at the config's threshold, fail-precision and pass-miss-rate, with the
   existing helpers where they exist. A fixture whose eval reference differs
   from a case's frozen one shows the judge was given the case's; a fixture
   whose copied `score.py` differs from servo's shows the copy ran. An
   eval-authoring eval with no installed copy runs servo's own `score.py` and
   records `judge_code: servo` (else `copy`). A copy whose `judge()` (or, for
   design-eval, `_scoring_prompt`) the re-scorer cannot load or call is an
   `EnvError`, never a fall-back to servo's code. It never gathers a fresh
   candidate, never reads or writes `oracle.sh`, and ignores the kinds'
   fake-score environment hooks.
5. **Two fingerprint halves.** The record carries a machinery fingerprint
   (judge-code hash included) and an assertion fingerprint (DoR field lists),
   and, for `cli` transport, the `claude --version` the re-score saw. The
   output names the newest earlier test-split record on the same set hash, if
   any, and says which half differs from it: `no change`; `machinery change`
   (like-for-like on what servo runs, ADR-0053 constraint 3; a
   judge-code-only or CLI-version-only difference counts as one); or
   `assertion change` whenever the assertion half differs, whatever the
   machinery, printed as not like-for-like (agreement with the labels, not a
   judge comparison). A threshold difference alone is `no change`. A
   `machinery change` output prints, for both records, separation and the
   agreement numbers (pass-miss at both stages and control over-flag, AC7)
   re-read from each record's per-case samples at the config's threshold, and
   two **signed deltas**, each the mean new-minus-old per-case score over the
   counted test cases scored in both: **Δfail** over human-`fail` cases and
   **Δpass** over human-`pass` cases (controls included). All leave out
   assertion-gap cases whose mark matches the current assertion fingerprint.
   Separation, Δfail and Δpass each have a harmful direction (separation
   falls, Δfail rises, Δpass falls), and each is marked `worse` when more than
   1 − α/3 of a seeded bootstrap's resamples move it that way. A resample
   redraws the paired cases with replacement within each stratum and label,
   keeps each drawn case's per-case scores from both records, and recomputes
   the three; it does not also redraw samples, whose noise each per-case
   score already carries. A change with no effect is then marked on some
   signal at most about α of the time — an estimate (ADR-0053 constraint 3).
   α (0.05), the resample count (2,000) and the seed are provisional
   constants beside the audit thresholds (`eval_authoring.py:1479-1481`). The
   output prints `no worse` only when separation and both deltas are `ok`
   (AC10) and none is marked; the agreement numbers are printed as agreement at
   the authored bar, never marked. It lists each re-ordered case — one whose
   share of correctly ordered pairs (AC4) differs between the two records —
   with its label and both scores, and any such gap case whose share rose as a
   possible departure from the assertion.
6. **Non-author labels on request.** `--author <id>` names the author of the
   change being measured. The metrics then count only test cases whose
   `labeled_by` differs from it; the author's cases are left out and counted,
   and with none left every metric is `n/a` with a stated note. The record
   stores `author`. Without `--author` all labels count and `author` is `null`;
   when the output reports an `assertion change` without `--author`, it says the
   record cannot serve as evidence for that change (048-02).
7. **Controls and stages.** The record adds two agreement numbers at the
   config's (authored) threshold: a control over-flag rate (control cases
   below it ÷ control cases) and the pass-miss rate at two stages: per sample (each raw
   judge call) and per case (the aggregated lower bound) — so an author can
   see whether aggregation or the judge itself catches a fail.
8. **The record is bound to what it measured.** It is appended to
   `<eval>/ledger.jsonl` as `kind: judge_audit`, `mode: regression`, with the
   working definition's `definition_hash`, both fingerprint halves,
   `judge_code`, the `threshold` its agreement numbers used, the `cli` version
   seen (or `null`), the set's content hash, the split, `author`, the counts of
   left-out and retired cases, the ids of assertion-gap cases (current and
   unconfirmed), per-case samples, separation (with its pair count) and the
   agreement numbers with and without current gap cases, each number's
   `size` (AC10), and, when it was compared with an earlier record (AC5, AC9),
   that record's `at`, Δfail, Δpass, the marks, α, the resample count and the
   seed, so the comparison reproduces from the two records. It carries no
   `auto` or `confirmed-only` recommendation. The
   existing `audit` (no `--regression`) output is byte-identical to today's.
9. **Tuning stays apart from test; the first re-score repeats.** `--split
   tuning` scores only tuning cases and records `split: tuning`; such records
   never satisfy 048-02. Moving a case between splits changes the set hash.
   When the ledger holds no earlier `mode: regression`, `split: test` record,
   the re-score runs twice and appends both records (both or neither, AC10),
   the second with `repeat_of` naming the first's `at`, and the output prints
   the AC5 comparison between the two (signals, deltas, marks, re-ordered
   cases), which the second stores (AC8). The pair has no effect by
   construction, so any `worse` mark in it is false: the data ADR-0053's
   second kill criterion reads. Later re-scores run once.
10. **Honest failure, and too few cases.** An unreachable judge, a malformed
    reply, or a missing or hash-mismatched candidate or reference is an
    `EnvError` (exit 2) and writes no record — never partial metrics. An empty
    test split reports every metric as `n/a` with a stated note, like the
    existing empty-denominator handling. Among the counted test cases (not
    retired, not left out by `--author`), each number whose denominator is
    under five — human-`fail` cases for pass-miss, controls for over-flag,
    separation pairs (AC4; a stratum with one label adds none), human-`fail`
    cases for Δfail and human-`pass` cases for Δpass (AC5) — prints
    `insufficient` with its count beside it, and
    the record stores that number's `size` as `insufficient` with the count
    (else `ok`).
    Five is a provisional constant beside the audit thresholds
    (`eval_authoring.py:1479-1481`; ADR-0053 constraint 4).
11. **Advisory, provably.** A regression run changes neither `config.json`,
    `oracle.sh`, nor any gate result (the 008-06 AC4 proof, extended).
12. **Docs.** `skills/eval-authoring/SKILL.md` documents the regression set,
    what a label means, the splits, relabel and retire, the two fingerprint
    halves and which comparisons are like-for-like, that a comparison calls a
    swap no worse on separation (does the ordering change) and the signed
    deltas (does the `fail` or `pass` level move the harmful way), each
    marked only beyond a bootstrap bound with a stated false-`worse` rate
    that is an estimate, and reports agreement at the authored
    threshold, which is not the gate's decision (`oracle.sh`'s `THRESHOLD`,
    on the composite), why separation's pairs share a reference and
    eval-authoring's pool, that under the SKILL.md ramp the authored bar sits
    below the goal, that the re-score runs the eval's copied judge code,
    assertion gaps, the non-author rule, the minimum and `insufficient`, the
    record and its cost (`n` × test cases judge calls, twice for a set's first
    re-score).
    Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly — including
      a fixture modelled on the 0.7998 field report: a candidate a non-author
      labeled `fail`, beside a control on the same screen, re-scored after the
      author adds `ignore` entries that exclude its divergences, surfaces
      under `--author` as lost separation, with its pass-miss printed as
      agreement at the authored bar, while the same case labeled by the
      author is left out and counted. Also: a reworded scale anchor in
      design-eval's copied `score.py` alone reads as an `assertion change`,
      and a reworded reply-format line alone as a `machinery change`; a
      fixture judge that lifts human-`fail` near-misses over the authored bar
      but keeps them below the control on their screen has the same
      separation, reads `worse` on Δfail, and prints its higher pass-miss
      unmarked; a fixture judge that compresses (human-`fail` cases 0.2→0.3,
      human-`pass` cases 0.9→0.8, order kept) keeps separation and reads
      `worse` on both Δfail and Δpass; one that only lowers human-`fail`
      scores is not marked `worse` on any signal; one that scores every case
      0.05 lower, crossing no bar, keeps separation and reads `worse` on Δpass
      only (its Δfail falls, the harmless way); over 200 pairs of no-effect
      records from one stochastic fixture judge (per-sample noise of standard
      deviation 0.1) on ten human-`fail` cases and ten controls, with fixed
      seeds so the test is deterministic, the comparison marks `worse` on at
      most 2α of them, while the same judge with that compression added is
      marked on most; a threshold raise alone reads as `no change`; two fixture
      judges that order every same-stratum pair alike but add a different
      offset to each reference's scores get equal separation; five human-`fail`
      cases and five controls, one per reference, read `insufficient` on
      separation only; an eval-authoring set with one candidate per item,
      labels mixed, forms pairs; and once the field-report case is marked an
      assertion gap under the new policy, a fixture judge that ignores the
      `ignore` entries is not credited for matching its `fail` label.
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
      deferred during implementation; the "Judge-audit → composite gating"
      entry gains a pointer to regression records' agreement numbers at the
      authored bar as its evidence source, with notes that the gate decides at
      `oracle.sh`'s `THRESHOLD`, not that bar, and that a ramped bar inflates
      pass-miss (ADR-0053 constraint 6).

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

**Anti-horizontal-phasing check:** After this slice, an author about to switch an
eval's judge model can re-score the old and new definitions on the same frozen,
labeled candidates and references and see whether the new one raises what a
human failed or lowers what a human accepted, and still scores the first below
the second against the same reference, case by case — evidence
today's audit cannot produce. The same holds for a servo upgrade re-copied into
the eval. An author about to narrow a policy can see whether it now scores
something someone else failed as well as accepted work.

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
