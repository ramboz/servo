---
status: DRAFT
skill: eval-authoring
use_cases: []
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on first use and link the term to docs/memory/glossary.md (or jig's lexicon). See docs/workflow.md "Self-defining vocabulary". -->

# Spec 048: Judge regression set

> Implements [ADR-0053](../../decisions/adr-0053-judge-regression-rescore.md)
> (Proposed). Investigation record: jig
> [R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md),
> item 12 ("Review the reviewers").
> **Status: parked (owner, 2026-12-24)** — ADR-0053 is left Proposed and
> unaccepted (see its Status), and every slice is `DEFERRED`; 048-01's
> resolution trigger says what re-opens it.

## Overview

servo can already ask "does this eval's judge agree with a human?" — spec
008-06's advisory `eval_authoring.py audit`. It cannot ask "did changing the
judge make it worse?": the audit reads whatever the latest scoring run produced,
its labels are an unfrozen side file, and its record does not say which judge
definition it measured. A judge model, decoding, rubric or policy change forces
a re-freeze, but nothing re-checks the judge against cases with known answers;
a change to the judge code copied into the eval forces nothing at all.
The loop's own judge (`agents/judge.md`) is never evaluated at all.

This spec gives each frozen eval a **regression set** — frozen candidate
artifacts, each with a frozen copy of its reference and a human label judged
against the eval's goal, split into tuning and test (048-01) — and a re-score
that runs the eval's judge over it (048-02); makes a judge-definition change
carry a fresh re-score into its re-freeze, without blocking on the numbers
(048-03); and measures the loop judge the same way (048-04). 048-02 and 048-03
wait until a real eval's set reaches the minimum (ADR-0053's build order).
Everything stays advisory on the composite, inside the refinement-todo
deferral "Judge-audit → composite gating" ("the MVP makes judge-trust
*visible*, not *enforced*").

The judge fingerprint has two halves (ADR-0053 constraint 3). **Machinery**
(judge model, decoding, transport; samples; and the judge code copied into the
eval, which holds transport wrappers, tool flags and reply parsing) is what the
set measures cleanly: same cases, same references, same labels, only the judge
differs. **Assertion** (rubric; prompt-bearing policy fields; the score
semantics — for design-eval, the instruction its copy assembles from
`dimensions` and `ignore` plus code-owned scale anchors) changes what the eval
asserts, so a record after one is not like-for-like with earlier records, and
it counts only labels owned by someone other than the change's author. The
**threshold** is in neither half: it is the AC's authored bar, which no gate
applies (the gate applies `oracle.sh`'s `THRESHOLD` to the composite). A
machinery comparison reads, on the same cases, threshold-free **separation**
(does the judge score a human-`fail` case below a human-`pass` one on the same
frozen reference?; eval-authoring, with no reference, pools across items), two
threshold-free **signed deltas** (the mean per-case score change on human-`fail`
cases, **Δfail**, harmful if it rises, and on human-`pass` cases, **Δpass**,
harmful if it falls; they see a level shift, which moves the composite, and a
judge that compresses scores while keeping their order), and **agreement at the
authored bar** (pass-miss, control over-flag at the eval's `threshold`). A swap
reads as no worse only if separation does not fall and neither delta moves its
harmful way, each beyond a bound that a bootstrap sets from the per-case
scores of two arms re-scored in one invocation; agreement is reported beside
them. When the earlier judge can no longer run (a copilot CLI update, which its
pinned `runtime_version` refuses, or a retired model), the change is
**forced**: the new arm's numbers print beside the earlier record's, unmarked.
A case where the assertion does not ask what its label answers can be
marked an **assertion gap**, so a machinery comparison does not credit a
judge for ignoring the assertion.

Current state (probed 2026-11-21, working tree at `3e92dfc`):

- `audit_target` (`skills/eval-authoring/eval_authoring.py:1698-1777`) reads the
  latest ledger scoring run or `--scores` (`:1493-1560`), never calls a judge,
  and writes a `kind: judge_audit` record without a definition hash
  (`:1751-1772`). Scoring-run detection requires a `cases` list (`:1545`), so
  design-eval ledgers (`screens`) need `--scores`.
- Judge, samples and threshold are in `definition_hash`
  (`skills/_common/fidelity_eval.py:245-259`); the three freeze paths never
  consult an audit (`eval_authoring.py:1290-1320`, `design_eval.py:237-296`,
  `content_fidelity.py:115-142`).
- Retained candidates differ by kind: design-eval ledger rows name the exact
  `shot` each screen was judged on (`skills/design-eval/score.py:1271-1274`;
  `null` when no capture ran, `:980`); eval-authoring rows carry a
  `candidate_snapshot` with its sha256 only under `copilot`
  (`skills/eval-authoring/score.py:586-592`, `:642-645`), since under
  `api`/`cli` a live score raises in `_gather_candidate` until servo spec 049
  (DRAFT) builds candidate gather (`:415-429`, `:606-611`); content-fidelity
  rows retain no candidate text (`skills/content-fidelity/score.py:340-357`).
  So today only design-eval runs with shots and `copilot` eval-authoring runs
  can seed a set (048-01 AC2). Every row records its run's `definition_hash`
  (`design-eval/score.py:1262`, `eval-authoring/score.py:638`). No real
  audit has run end to end (`eval_authoring.py:1475-1478`). Probed
  2026-12-23 at `ee28b02`.
- Each kind has a per-candidate judge entry point with its own signature:
  `design-eval/score.py:762`, `content-fidelity/score.py:177`,
  `eval-authoring/score.py:260`. design-eval and content-fidelity take a
  reference argument, read from the definition's case at score time
  (`design-eval/score.py:986-989`; `content-fidelity/score.py:163-170`,
  `:328-329`); eval-authoring's takes none (`score.py:290-299`: rubric plus
  candidate). Probed 2026-12-21 at `80c2831`.
- Audit labels are bare `pass`/`fail` with an optional score and no basis
  (`parse_labels`, `eval_authoring.py:1581-1614`), and the extra keys of a
  label object are ignored.
- Each judge's fixed prompt text, tool flags and reply parsing are code in its
  `score.py` (`design-eval/score.py:664-681`, `:805-806`;
  `content-fidelity/score.py:202-209`; `eval-authoring/score.py:290-320`),
  copied into the eval by `init` (`design_eval.py:114-122`,
  `content_fidelity.py:101-107`) or, for eval-authoring, `install`
  (`eval_authoring.py:1377-1380`); `oracle.sh` runs the copy
  (`design_eval.py:56`, `eval_authoring.py:1333`). No hash covers the copies
  (`fidelity_eval.py:245-299`). copilot pins its CLI's `runtime_version`
  and refuses any other on every call (`_common/copilot_eval.py:111-115`,
  `:139-143`); `cli` does not pin
  `claude`, and `claude -p` runs from a working directory the copy picks
  (`design-eval/score.py:808-809`) or inherits
  (`content-fidelity/score.py:220-223`), so the project context it loads is
  not fixed. Probed 2026-12-21 at `f7733b6`.
- The eval's `threshold` never reaches a judge prompt and decides no gate: it
  is pinned into `definition_hash` (`fidelity_eval.py:248`) and read only by
  the audit (`eval_authoring.py:1724`) and design-eval's within-δ advisory
  (`design-eval/score.py:1187-1197`). The gate applies `oracle.sh`'s global
  `THRESHOLD` (default 0.5) to the weighted average of all components
  (`templates/oracle.sh.template:25`, `:87-93`;
  `eval-authoring/test_eval_authoring.py:1970-1976`). ADR-0005 calls the eval
  threshold the AC's pass bar (`adr-0005-eval-oracle-component.md:91-92`,
  `:103`, `:140-142`); design-eval's and content-fidelity's SKILL.md tips ramp
  it up from below the first frozen composite
  (`skills/design-eval/SKILL.md:364-365`,
  `skills/content-fidelity/SKILL.md:168-169`); eval-authoring's has no ramp
  tip. content-fidelity and eval-authoring keep scale anchors in the rubric
  (`content-fidelity/templates/config.example.json:7`; eval-authoring's are
  absolute, `eval_authoring.py:577-581`); design-eval's are code
  (`design-eval/score.py:679-681`). Probed 2026-12-22 at `41c8677`.

**Relationship to spec 039 (DRAFT).** 048 does not subsume
[spec 039](../039-variance-gated-eval-judging/spec.md). 039's assumption A1 is
"unmeasured; slice 039-01's judge-audit replay (008-06's `judge_audit` records)
is the measurement", and 039-01's DoR asks for "a judge-audit replay of at least
one real eval (cheap vs frontier on the same cases)". That replay is one
048-02 machinery comparison of a frozen set, one arm per candidate judge
definition; the two differ only in machinery and run on the same judge code
in one invocation, so they compare
like-for-like; 039 reads their per-case samples, not verdicts, so the
threshold plays no part, and the comparison's `worse` marks (048-02 AC2) show
apart from A1 whether the cheap judge alone moves scores the harmful way, as
one that compresses them does. A1 itself needs no human labels, but 048-01
admits only labeled cases (AC1, AC2), so 039's replay waits behind 048-02's
label-supply DoR. 039 keeps its two-tier judge and should list 048-02 as a
dependency when it activates (not edited here).

**Relationship to spec 028-03.** The 0.7998-vs-0.80 field report
(`docs/refinement-todo.md:1221-1231`, "design-eval field report") was not a
judge regression. An agent wrote a rubric that excluded ~9 real divergences,
and with no `cli` or `api` transport available the scores were made
out-of-band and injected through `SERVO_DESIGN_EVAL_FAKE_SCORES`; no servo
judge ran. It produced 028-03's independent re-enumeration of the divergence
catalogue — an authoring-time check that the policy is honest. A regression set
is the measurement-time complement on the assertion side: after a policy edit
(a first approval included), does the eval still fail a candidate that someone
other than the edit's author failed against the goal? A re-score always calls the judge itself, so it
is no check on injected scores.

**Sibling.** jig [ADR-0071](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0071-reviewer-recall-eval.md) /
[spec 126](https://github.com/ramboz/jig/blob/main/docs/specs/126-reviewer-recall-eval/spec.md)
measure jig's reviewer against jig's bug history. 048-04 applies the same method
to servo's loop judge; no shared code.

**Non-goals.** No composite gating or auto-demotion (the deferral stands); no
blocking on metric values; no automatic labeling; no CI-required billed runs
(owner, 2026-12-21: servo's CI never requires a re-score); no change to
`definition_hash` or the frozen `hashes`.

## Assumptions

<!-- Spec 064-02 / ADR-0020 — grounding-by-probe (risk-gated). -->

- **Probed — a regression set can sit outside the freeze.** `definition_hash`
  reads judge, samples, threshold, cases and kind extras only
  (`fidelity_eval.py:245-259`), and `validate_freeze` checks only the paths
  listed in `hashes` (`:275-299`). Files under `<eval>/regression/` that are not
  listed there cannot stale the eval.
- **Probed — audit records cannot be mistaken for scoring runs.**
  `load_judged_scores` skips any record with a `kind` (`eval_authoring.py:1544-1545`),
  so regression records (also `kind: judge_audit`) stay out of the existing
  audit's input.
- **Probed — approval bookkeeping is already stored outside the hash.**
  design-eval stamps `approval_provenance` / `approved_by` on the config at
  freeze (`design_eval.py:286-289`) without hashing them; a regression stamp can
  follow the same pattern.
- **Probed — a reference edit re-freezes the eval but is not a judge change.**
  Reference files are in `hashes` (`fidelity_eval.py:262-272`; design-eval
  `_CASE_FILE_FIELDS`, `design-eval/score.py:50`), and content-fidelity's
  inline reference text is pinned in `definition_hash`
  (`content-fidelity/score.py:66`, `:106`). The judge fingerprint excludes case
  lists, so 048-03 would not fire on one. Each regression case therefore
  carries its own frozen reference (048-01 AC1, AC2; 048-02 AC1).
- **Probed — a distinct-party record already exists.** design-eval's
  `record-reenumeration` requires both `--reviewer` and `--author` and refuses
  them equal (`design_eval.py:161-186`). 048-01's `labeled_by` and 048-02's
  `--author` rule follow it.
- **Probed — loop-judge verdicts are not persisted in run state.** They appear in
  the per-iteration stdout JSON (`skills/agent-loop/loop.py:4933-4938`) but not
  in `state.json`'s `oracle_score_history` (`:4910-4917`). Loop-judge cases are
  therefore authored or harvested from captured run logs.
- **Probed — judge code sits outside every hash.** See Overview; so a re-copy
  changes the eval's judge without staling it. 048-02 hashes the copy into the
  machinery half; 048-03 reports a re-copy.
- **Unverified — whole-file judge-code hashing is precise enough.** It also
  flags edits that miss the judge (design-eval's `score.py` holds capture code
  too). How often servo changes those files is unmeasured: this checkout is a
  shallow clone. 048-02's DoR counts it; ADR-0053's acknowledgement kill
  criterion watches the friction.
- **Unverified — eval copies keep a drivable `judge()`.** The re-score runs the
  eval's copy, and a baseline arm a kept copy, either possibly older than
  servo's tree (048-02 DoR).
- **Probed — the earlier judge does not always still run.** copilot refuses
  all but its pinned binary on every call (`_common/copilot_eval.py:139-143`,
  from `judge()`, `:179-181`), resolves one binary per process (`:28-36`;
  `eval-authoring/score.py:275-277`) and updates itself outside servo's
  calls (`--no-auto-update`, `:16`, `:73`); models retire (ADR-0053
  Assumptions). 048-02 AC2 records such a change as `forced`, side by side
  and unmarked; ADR-0053's acknowledgement kill criterion does not count it.
- **Unverified — the loop judge's code is a few functions.** 048-04 hashes the
  source of the loop functions that build, invoke and parse the judge, not all
  of `loop.py`; a helper the list misses would change the judge unseen
  (048-04 DoR).
- **Unverified — assertion gaps get marked.** An unmarked gap still credits a
  judge that ignores the assertion; the re-ordered-case list is the fallback
  (ADR-0053 kill criteria).
- **Unverified — scores order candidates within a reference.** Separation
  pairs only cases of one stratum (048-01 AC1, AC4; eval-authoring's cases
  share one, on its absolute anchors), so offsets that differ by reference
  cancel in separation (048-02's DoD fixture) and show in the deltas
  (ADR-0053 Assumptions).
- **Unverified, and doubtful — labels will exist.** Real sets must reach five
  counted human-`fail` cases, controls, `pass` cases or disjoint same-stratum
  pairs before the matching number stops reading `insufficient` (048-01
  AC4). Today only design-eval runs with shots and `copilot` eval-authoring
  runs can seed (Current state); content-fidelity sets are hand-built and likely pairless;
  design-eval seeding restarts at each re-freeze (048-01 AC2); and the field
  case had no judge a re-score could call
  (`adr-0034-design-eval-subagent-judge-transport.md:27-35`). So 048-01
  builds only the store, and 048-02's DoR waits for one real set to reach the
  minimum on Δfail, the scarce human-`fail` side (`pass` controls of an
  accepted UI come cheaply); ADR-0053's first kill criterion gives that six
  months.
- **Unverified — the `worse` bound holds its rate.** A comparison marks an
  `ok` signal `worse` only beyond a bootstrap (048-02 AC2) that redraws cases
  within label for the deltas, and references then cases for separation,
  treating them as independent: a shift shared by a whole arm reads as an
  effect. Both arms run in one invocation, case by case, so drift between
  sessions (CLI, user config, serving window, working directory) is shared,
  not measured. 048-02's no-effect fixture checks the rate at the minimum on
  the set shapes servo expects (one stratum, one case per reference, several
  per reference, one of each label per reference); each set's first re-score
  runs twice the same way, a no-effect pair whose marks ADR-0053's second
  kill criterion reads, first asking whether a marked set's shape is one the
  fixture lacks (048-02 AC7). A harm inside the bound goes unmarked.
- **Unverified — identities are honest.** `labeled_by`, a retirer's `--by` and
  `--author` are declared ids, as in `record-reenumeration`; the non-author
  rule makes a self-label visible and keeps it out of the numbers, but cannot
  prove two parties (ADR-0053 Assumptions).

## Decomposition

SPIDR: **Data**, split by ADR-0053's build order into the frozen labeled set
(048-01) and the re-score over it (048-02, gated on a real set reaching the
minimum), then **Rules** (when a re-freeze needs a fresh re-score), then
**Paths** (the loop judge, a different judge with a different output). No
spike: the audit, freeze and judge entry points it extends were probed above;
the label-supply question is 048-02's DoR, answered by 048-01's output.

- **048-01 (Data: store)** — build a regression set per eval from labeled
  scoring runs and explicit historical cases, each case freezing its
  candidate, its reference, a label with a basis and a `labeled_by`, and the
  definition hash it was labeled under; relabel and retire, both attributed,
  never edit in place; `regression status` counts, with no judge call, which
  numbers the test split could read, `insufficient` under five.
- **048-02 (Data: re-score)** — `audit --regression` re-scores the set with
  the current definition and the eval's copied judge code, and records
  metrics bound to a definition hash, both fingerprint halves (judge code
  included) and a set hash, leaving out an `--author`'s labels and comparing
  machinery, re-run in one invocation beside its baseline, by same-reference
  separation and signed per-label score deltas, each marked `worse` only
  beyond a bootstrap bound, with agreement at the authored bar reported
  beside them, all without marked assertion gaps (a baseline that can no
  longer run gives a `forced` record, side by side, unmarked); it makes no
  trust recommendation, and a set's first re-score runs twice, checking the
  bound.
- **048-03 (Rules)** — a re-freeze whose judge fingerprint changed needs a
  matching regression record (one that left out the author's labels, when the
  assertion half changed), or an explicit acknowledgement recorded as
  unaudited. Metrics, cases retired or relabeled since the last stamp, and
  `oracle.sh`'s `THRESHOLD` and weights are stamped, never blocking. A re-copy
  of judge code into an eval with a set reports that its stamp is out of date.
- **048-04 (Paths)** — `agents/judge.md` scored against labeled defect cases and
  clean controls, recall per stage, staleness flagged when the prompt, its
  tools, `models.judge` or the loop code that builds and parses it changes.

**Anti-horizontal-phasing.** 048-01 alone freezes the labels today's audit
reads, bound to the definition they labeled, and says whether a set can carry
a comparison yet; 048-02 lets an author compare two judge definitions on
known answers; 048-03 makes that comparison arrive with every judge change;
048-04 covers the judge the loop actually consults each iteration. Each is
usable on its own.

## Slices

- [048-01 — regression-store](slice-01-regression-store.md) — **DEFERRED (parked).** frozen labeled set per eval (candidate + reference + label + definition hash, tuning/test), seeded from today's audit labels, attributed relabel/retire, `regression status` label-supply counts with no judge call.
- [048-02 — rescore-and-compare](slice-02-rescore-and-compare.md) — **DEFERRED (parked).** DoR: a real set reaches the minimum on Δfail. Assertion-gap marks, `audit --regression` on the eval's copied judge code, machinery comparisons that re-run the baseline in the same invocation (`forced`, side by side and unmarked, when it can no longer run), same-reference separation and signed per-label deltas (Δfail, Δpass) marked `worse` only beyond a bootstrap bound, agreement at the authored bar (per-stage pass-miss, control over-flag) reported, records bound to definition + both fingerprint halves (judge code included) + set, non-author labels on request.
- [048-03 — refreeze-needs-fresh-regression](slice-03-refreeze-needs-fresh-regression.md) — **DEFERRED (parked).** judge-fingerprint change at re-freeze requires a matching regression record (non-author labels for an assertion change; a `forced` one counts) or a recorded unaudited acknowledgement; the stamp lists cases retired or relabeled since the last one; a judge-code re-copy reports a stale stamp; advisory on the composite.
- [048-04 — loop-judge-recall](slice-04-loop-judge-recall.md) — **DEFERRED (parked).** `agents/judge.md` evaluated against labeled cases with per-stage recall and over-flagging controls; stale when its prompt, tools, model or loop code changes.
