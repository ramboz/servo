---
status: DEFERRED
dependencies: [adr-0053, 048-01]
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

## Slice 048-02 — rescore-and-compare

**Resolution trigger:** re-opens with 048-01 (ADR-0053 parked 2026-12-24; see 048-01's trigger).

**Goal:** `eval_authoring.py audit --regression` re-runs the eval's own judge
(the judge code copied into the eval) over 048-01's regression set,
reporting a threshold-free separation measure beside the existing audit
metrics, an over-flagging control and a per-stage miss rate (agreement at the
authored threshold), and compares two judges by separation and signed
per-label score deltas, re-running the earlier judge's machinery in the same
invocation and marking a signal `worse` only beyond a bound estimated from
the two arms (or, when that machinery can no longer run, printing the new
numbers beside the stored ones, unmarked), in ledger records bound to the
definition, both judge
fingerprint halves (judge code included) and the set they measured. A record
can leave out the labels of a change's author, and a machinery comparison
leaves out cases marked as assertion gaps (ADR-0053 constraints 3–4).

**DoR:**
- ⬜ [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md) Accepted;
  048-01 DONE.
- ⬜ **Label supply (ADR-0053 build order).** One real eval's (a project's,
  not a servo fixture's) `regression status` (048-01 AC4) shows `ok` on
  Δfail for its test split — five counted human-`fail` cases, which
  separation's pairs also need — not merely on Δpass or controls, which an
  accepted UI supplies cheaply: this slice exists to ask whether the eval
  still fails what a human failed. That output is pasted under this slice.
  Until then this slice, and 048-03 behind it, stay DRAFT.
- ⬜ Re-probed at implementation time: `audit_target` and its metric helpers
  (`eval_authoring.py:1581-1777`), and the three kinds' `judge()` signatures
  and where each reads its reference (spec Overview).
- ⬜ Both fingerprint halves' field lists per kind are agreed at arch-review.
  *Machinery:* judge model, decoding and transport (copilot's
  `runtime_version` included); samples (`n`, `k`, `delta`); the judge-code
  hash — sha256 over the runtime files the kind's judge path loads from the
  eval's copy (at least the copied `score.py`,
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
  (048-01 AC1).
- ⬜ Probed on a full clone of servo (this checkout is shallow): how many
  commits changed each kind's judge runtime files, as an estimate of how often
  a whole-file hash marks a machinery change; and whether `judge()`'s signature
  in each kind's `score.py`, and design-eval's `_scoring_prompt`, have changed
  since the kind first shipped, so the re-scorer can drive older copies,
  its own kept ones included (ADR-0053 Assumptions).
- ⬜ Probed per transport: how a refusal of machinery that can no longer run
  reaches the re-scorer — copilot's `CopilotError.reason`, kept as the
  `EnvError`'s cause (`_common/fidelity_eval.py:81-90`), and a retired model
  under `api` (an HTTP error, `:345-347`) and `cli` — so AC2's forced
  reasons are matched, not guessed.

**Acceptance Criteria:**

1. **Re-score the current definition on the eval's own judge code.**
   `eval_authoring.py audit <eval> --regression` loads the working
   `config.json` as written (frozen or not) and the kind's `score.py` copied
   for the eval (DoR) — the copy `oracle.sh` runs — and runs that copy's
   `judge()` `n` times on each **test** case's frozen candidate and, where the
   kind takes one, the case's frozen reference — never the definition's
   current reference — aggregates with the eval's lower bound (the per-case
   score), and computes **separation** (over 048-01 AC4's separation pairs,
   the share in which the `fail` case's score is lower, ties counting 0.5,
   with the pair count; `n/a` when no stratum holds both labels; no pair
   crosses strata), drift, and, at the config's threshold, fail-precision and
   pass-miss-rate, with the existing helpers where they exist. A fixture
   whose eval reference differs from a case's frozen one shows the judge was
   given the case's; a fixture whose copied `score.py` differs from servo's
   shows the copy ran. An eval-authoring eval with no installed copy runs
   servo's own `score.py` and records `judge_code: servo` (else `copy`). A
   copy whose `judge()` (or, for design-eval, `_scoring_prompt`) the
   re-scorer cannot load or call is an `EnvError`, never a fall-back to
   servo's code. It never gathers a fresh candidate, never reads or writes
   `oracle.sh`, and ignores the kinds' fake-score environment hooks.
2. **Two fingerprint halves; a machinery comparison re-runs its baseline.**
   The record carries a machinery fingerprint (judge-code hash included), an
   assertion fingerprint (DoR field lists), the machinery fields verbatim,
   and, for `cli` transport, the `claude --version` the re-score saw; the
   re-score keeps a copy of the judge-code files it ran under
   `<eval>/regression/code/<judge-code hash>/`. The output names the newest
   earlier `mode: regression`, `split: test` record, if any, on any set hash,
   and says which half differs from it: `no change`; `machinery change`
   (like-for-like on what servo runs, ADR-0053 constraint 3; a judge-code-only
   difference counts as one); or `assertion change` whenever the assertion
   half differs, whatever the machinery, printed as not like-for-like
   (agreement with the labels, not a judge comparison). A threshold
   difference alone is `no change`, and so is a `claude --version` difference
   alone under `cli`, which pins no version (both versions printed). copilot's
   `runtime_version` is a machinery field (it sits in the judge block), so a
   copilot CLI update is a `machinery change`. On a `machinery change` the
   same invocation also re-scores the earlier
   record's machinery — its verbatim fields and its kept judge-code copy, on
   the current set — alternating the two arms case by case, so both share
   the CLI, user config, serving window and working directory that no hash
   covers.
   It appends both arms' records, baseline first, with `baseline_of` naming
   the earlier record's `at` (both or neither, AC8); the earlier record is
   kept for audit, never compared directly. A missing kept copy is an
   `EnvError`. **Forced.** If the baseline arm is refused on its first call
   because its machinery can no longer run — copilot's
   `copilot_runtime_mismatch` (`_common/copilot_eval.py:139-143`) after a CLI
   update, or a model the transport no longer serves (the earlier record ran
   on it, so it was retired), as the DoR's probe names them — the invocation
   drops that arm and appends the new arm alone, with `forced` holding the
   refusal reason and the earlier record's `at`. It prints the new arm's
   separation, agreement numbers and mean score per label beside the same
   numbers re-read from the earlier record's stored per-case samples at the
   config's threshold, with both set hashes, labelled `forced`, not
   like-for-like, and with no `worse` mark or `no worse`. Any other baseline
   failure is an `EnvError` (AC8). Otherwise the output prints, for both
   arms, separation and the agreement numbers (pass-miss at both stages and
   control over-flag, AC5) re-read from each arm's per-case samples at the
   config's threshold, and two **signed deltas**, each the mean
   new-minus-baseline per-case score over the counted test cases: **Δfail**
   over human-`fail` cases and **Δpass** over
   human-`pass` cases (controls included). All leave out assertion-gap cases
   whose mark matches the current assertion fingerprint (AC3). Separation,
   Δfail and Δpass each have a harmful direction (separation falls, Δfail
   rises, Δpass falls), and each that is `ok` (AC8) is marked `worse` when
   more than 1 − α/3 of a seeded bootstrap's resamples move it that way; an
   `insufficient` one (048-01 AC4) is never marked. Draws are with
   replacement and keep each drawn case's per-case scores from both arms:
   Δfail and Δpass redraw counted cases of their label, pooled across strata
   (a reference's offset cancels in its cases' change); separation redraws
   its pair-bearing strata, then each drawn stratum's cases within label.
   Either stage alone leaves some case fixed in every resample — a
   one-stratum set (eval-authoring's) under the first, a one-case cell (the
   field report's shape) under the second — and so understates the noise.
   No resample redraws samples, whose noise each per-case score already
   carries. A change with no effect is then marked on some signal at most
   about α of the time, which the DoD's no-effect fixture tests at each
   signal's minimum; where a percentile bound runs loose there, as it can at
   five units, this slice corrects it for small samples or raises that
   signal's minimum, and records which (ADR-0053 constraint 4). α (0.05),
   the resample count (2,000) and the seed are provisional constants beside
   the audit thresholds (`eval_authoring.py:1479-1481`). The output prints
   `no worse` only when separation and both deltas are `ok` (AC8) and none is
   marked; the agreement numbers are printed as agreement at the authored bar,
   never marked. It lists each re-ordered case — one whose share of correctly
   ordered pairs (AC1) differs between the two arms — with its label and both
   scores, and any such gap case whose share rose as a possible departure from
   the assertion.
3. **Assertion-gap marks.** `regression add` and `regression relabel`
   (048-01 AC1, AC3) gain `--assertion-gap "<one sentence>"`, which marks the
   case as one where the eval's assertion does not ask what the label answers
   (for example, an `ignore` entry excludes the defect a `fail` label rests
   on) and stores the current assertion fingerprint (AC2) with it. A relabel
   without it clears the mark, the old one going to the case's `history`;
   both change the set hash. A mark stored under another assertion
   fingerprint is unconfirmed, and its case counts as usual.
4. **Non-author labels on request.** `--author <id>` names the author of the
   change being measured. The metrics then count only test cases whose
   `labeled_by` differs from it (as 048-01 AC4 counts them); the author's
   cases are left out and counted, and with none left every metric is `n/a`
   with a stated note. The record stores `author`. Without `--author` all
   labels count and `author` is `null`; when the output reports an
   `assertion change` without `--author`, it says the record cannot serve as
   evidence for that change (048-03).
5. **Controls and stages.** The record adds two agreement numbers at the
   config's (authored) threshold: a control over-flag rate (control cases
   below it ÷ control cases) and the pass-miss rate at two stages: per sample
   (each raw judge call) and per case (the aggregated lower bound) — so an
   author can see whether aggregation or the judge itself catches a fail.
6. **The record is bound to what it measured.** It is appended to
   `<eval>/ledger.jsonl` as `kind: judge_audit`, `mode: regression`, with the
   working definition's `definition_hash`, both fingerprint halves, the
   machinery fields, `judge_code` and its kept copy's hash, the `threshold`
   its agreement numbers used, the `cli` version seen (or `null`), the set's
   content hash, the split, `author`, the counts of left-out and retired
   cases, the ids of assertion-gap cases (current and unconfirmed), per-case
   samples, separation (with its pair count) and the agreement numbers with
   and without current gap cases, each number's `size` (AC8), and, when it
   was compared (AC2, AC7), the other arm's `at`, Δfail, Δpass, the marks, α,
   the resample count and the seed, so the comparison reproduces from the two
   records; a forced record (AC2) stores `forced` instead. It carries no
   `auto` or `confirmed-only` recommendation. The
   existing `audit` (no `--regression`) output is byte-identical to today's.
7. **Tuning stays apart from test; the first re-score repeats.** `--split
   tuning` scores only tuning cases and records `split: tuning`; such records
   never satisfy 048-03 and are never a baseline. When the ledger holds no
   earlier `mode: regression`, `split: test` record, the re-score runs twice
   in one invocation, alternating case by case as AC2's arms do, and appends
   both records (both or neither, AC8), the second with `repeat_of` naming
   the first's `at`, and the output prints the AC2 comparison between the two
   (signals, deltas, marks, re-ordered cases), which the second stores (AC6).
   The pair has no effect by construction, so any `worse` mark in it is
   false: the data ADR-0053's second kill criterion reads. Later re-scores
   run once, plus a baseline arm on a machinery change (AC2).
8. **Honest failure, and too few cases.** An unreachable judge, a malformed
   reply, or a missing or hash-mismatched candidate, reference or kept
   judge-code copy is an `EnvError` (exit 2) and writes no record — never
   partial metrics — save a baseline arm refused as forced (AC2). An empty
   test split reports every metric as `n/a` with a stated note, like the
   existing empty-denominator handling. Each number
   whose unit 048-01 AC4 counts as `insufficient` (with `--author` applied,
   AC4) prints `insufficient` with its count beside it, never a `worse`
   mark, and the record stores that number's `size` as `insufficient` with
   the count (else `ok`).
9. **Advisory, provably.** A regression run changes neither `config.json`,
   `oracle.sh`, nor any gate result (the 008-06 AC4 proof, extended).
10. **Docs.** `skills/eval-authoring/SKILL.md` documents the two fingerprint
    halves and which comparisons are like-for-like, that a machinery
    comparison re-runs the earlier judge in the same invocation (and that a
    forced change, whose earlier judge can no longer run, prints side by
    side, unmarked), that it
    calls a swap no worse on separation (does the ordering change) and the
    signed deltas (does the `fail` or `pass` level move the harmful way),
    each marked only beyond a bootstrap bound (cases for the deltas;
    references, then cases within them, for separation) with a stated,
    tested false-`worse` rate, and reports agreement at the authored
    threshold, which is not the gate's decision (`oracle.sh`'s `THRESHOLD`,
    on the composite), why separation's pairs share a reference and
    eval-authoring's pool, that under the SKILL.md ramp the authored bar sits
    below the goal, that the re-score runs the eval's copied judge code,
    assertion gaps, the non-author rule, and the record and its cost (`n` ×
    test cases judge calls, twice for a set's first re-score and for a
    machinery comparison). Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one fixture.
      Edge cases listed in the slice are covered explicitly — including a
      fixture modelled on the 0.7998 field report: a candidate a non-author
      labeled `fail`, beside a control on the same screen, re-scored after the
      author adds `ignore` entries that exclude its divergences, surfaces
      under `--author` as lost separation, with its pass-miss printed as
      agreement at the authored bar, while the same case labeled by the author
      is left out and counted. Also: a reworded scale anchor in design-eval's
      copied `score.py` alone reads as an `assertion change`, and a reworded
      reply-format line alone as a `machinery change` whose baseline arm runs
      the kept copy of the old file (a fixture copy that tags its scores shows
      both ran); a `claude --version` difference alone reads `no change`
      under `cli`; a copilot fixture whose earlier record pins a stale
      `runtime_version` reads as a `machinery change`, its baseline arm is
      refused as `copilot_runtime_mismatch`, and the run appends one record
      marked `forced`, whose numbers print beside the earlier record's stored
      ones with no `worse` mark or `no worse`, while a baseline call that
      fails for another reason (a timeout) writes no record; a
      fixture judge that lifts human-`fail` near-misses over the authored bar
      but keeps them below the control on their screen has the same
      separation, reads `worse` on Δfail, and prints its higher pass-miss
      unmarked; a fixture judge that compresses (human-`fail` cases 0.2→0.3,
      human-`pass` cases 0.9→0.8, order kept) keeps separation and reads
      `worse` on both Δfail and Δpass; one that only lowers human-`fail`
      scores is not marked `worse` on any signal; one that scores every case
      0.05 lower, crossing no bar, keeps separation and reads `worse` on Δpass
      only (its Δfail falls, the harmless way); over 200 pairs of no-effect
      arms from one stochastic fixture judge (per-sample noise of standard
      deviation 0.1), with fixed seeds so the test is deterministic, the
      comparison marks `worse` on at most 2α of them on each of three set
      shapes at the minimum (048-01 AC4) — one stratum of five human-`fail`
      cases and five controls (eval-authoring's), the same ten cases each on
      its own reference (content-fidelity's; separation `n/a`), and two
      references holding three and two of each label (design-eval's) — and
      on five references holding one of each, the field report's shape, which
      a within-cell draw marks most of the time; with four such references
      every signal prints `insufficient` and none is marked;
      on ten human-`fail` cases and ten controls the same judge with the
      compression above added is marked on most; a threshold raise alone
      reads as `no change`; two fixture judges that order every same-stratum
      pair alike but add a different offset to each reference's scores get
      equal separation; and once the field-report case is marked an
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
