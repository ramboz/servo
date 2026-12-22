---
status: Proposed
dependencies: []
last_verified: 2026-12-21
frame_review: true
---

# ADR-0053: Judge definition changes are re-scored against a frozen labeled set

## Status

Proposed (2026-11-21). **Recorded, not yet built** — implemented by
[spec 048](../specs/048-judge-regression-set/spec.md); this ADR must be Accepted
before 048-01 moves past DRAFT. Investigation record: jig
[R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md),
item 12 ("Review the reviewers").

Revised 2026-12-21 after a `needs-changes` frame-critique: the fingerprint is
split into machinery and assertion halves, each case freezes its reference,
labels are defined, records on assertion changes count only non-author labels,
and the field case is described as it happened. New facts probed at `80c2831`.

## Context

The Claude Code team grades its graders: historical cases with one-sentence
answer keys, merged and stable changes as an over-flagging control, a tuning set
kept apart from a fixed test set, recall measured per pipeline stage, and every
change to a reviewer's prompt, tools or model re-scored (R-002 item 12).

servo has the first piece and none of the rest (probed 2026-11-21, working tree
at `3e92dfc`):

- **An advisory judge-trust audit exists.** Spec 008-06's
  `eval_authoring.py audit` (`skills/eval-authoring/eval_authoring.py:1698-1777`)
  takes the judged case scores from the *latest scoring run* in the eval's
  ledger, or a `--scores` file (`:1493-1560`), joins them with an ad-hoc
  `--labels` file, and computes fail-precision, pass-miss-rate and, above a
  20-label floor, score-vs-human drift (`:1617-1681`). It recommends `auto` or
  `confirmed-only` against thresholds the code calls "starting numbers, not
  derived ones" (`:1473-1484`), appends a `kind: judge_audit` ledger record, and
  provably changes nothing else (008-06 AC4).
- **That audit measures a run, not a definition.** It never calls the judge, its
  labels are not frozen, and its record carries no definition hash
  (`:1751-1772`), so nobody can tell which judge definition it measured. It also
  only reads ledgers whose runs carry a `cases` list (`:1545-1546`);
  design-eval's ledger records `screens` (`skills/design-eval/score.py:1267`), so
  design-eval needs `--scores`.
- **A judge-config change forces re-freeze, not re-audit.** The judge block is
  part of `definition_hash` (`skills/_common/fidelity_eval.py:245-259`) and the
  rubric is in the frozen `hashes`, so changing either makes the eval refuse as
  stale until re-frozen (`:275-299`). None of the three freeze paths
  (`eval_authoring.py:1290-1320`, `skills/design-eval/design_eval.py:237-296`,
  `skills/content-fidelity/content_fidelity.py:115-142`) consults an audit.
- **Part of each judge is code that no hash covers** (probed 2026-12-21 at
  `f7733b6`). Fixed prompt text lives in each kind's `score.py`: design-eval's
  opening instruction and its 1.0/0.5/0.0 scale anchors
  (`skills/design-eval/score.py:664-681`), and the text wrapped around
  content-fidelity's and eval-authoring's rubric
  (`skills/content-fidelity/score.py:202-209`,
  `skills/eval-authoring/score.py:290-299`). So do design-eval's `cli` tool
  flags (`--allowedTools Read`, `design-eval/score.py:805-806`) and reply parsing
  (`eval-authoring/score.py:302-320`). That code is copied into the eval: by
  `init` for design-eval and content-fidelity (`design_eval.py:114-122`,
  `content_fidelity.py:101-107`), by `install` for eval-authoring
  (`eval_authoring.py:1377-1380`). `oracle.sh` runs the copy
  (`design_eval.py:56`, `eval_authoring.py:1333`). Running `init` again with no
  arguments re-copies it and leaves `config.json` alone
  (`design_eval.py:95-126`). Neither `definition_hash` nor `artifact_hashes`
  covers the copies (`fidelity_eval.py:245-272`), and `validate_freeze` never
  reads them (`:275-299`). So a servo upgrade that rewords the scale anchors
  reaches an eval on its next re-copy and stales nothing. The external CLI is
  pinned for one transport only: copilot's judge block carries
  `runtime_version` and a mismatch is refused
  (`skills/_common/copilot_eval.py:111-115`, `:138-143`); the `cli` transport
  runs whatever `claude` it finds (`design-eval/score.py:785-787`, `:803-806`).
- **The loop's judge is never evaluated.** `agents/judge.md` has surface tests
  only (`skills/agent-loop/test_loop.py:4285-4340`); a prompt edit, a
  `models.judge` change (spec 038), or an edit to the loop code that builds
  its prompt and parses its verdict (`skills/agent-loop/loop.py:611`, `:676`)
  ships unmeasured.
- **Two judges score against a reference taken from the definition.**
  design-eval's `judge(app_png, ref_png, config)`
  (`skills/design-eval/score.py:762`) gets the screen's `reference` file at
  score time (`:986-989`); content-fidelity's
  `judge(generated, reference, config)` (`skills/content-fidelity/score.py:177`)
  gets the case's inline text or file (`_reference_text`, `:163-170`, called at
  `:328-329`). eval-authoring's `judge(candidate, config)`
  (`skills/eval-authoring/score.py:260`) takes none; its prompt is rubric plus
  candidate (`:290-299`). A reference edit stales the eval (a reference file is
  in `hashes`, `fidelity_eval.py:262-272`; inline text is in `definition_hash`),
  but it is not a judge change. A set that read the definition's reference
  would be silently retargeted by it.
- **Audit labels are bare.** A label is `pass`/`fail` with an optional score
  and no stated basis (`parse_labels`, `eval_authoring.py:1581-1614`); the
  judge's verdict is `score >= threshold` (`:1487-1490`).

Two records bound the answer:

- **The composite-gating deferral.** `docs/refinement-todo.md`, "Judge-audit →
  composite gating (auto-demote an untrusted judge)": auto-demoting "would touch
  the ADR-0005 frozen-eval gate contract, so it is deliberately out of the MVP
  (the MVP makes judge-trust *visible*, not *enforced*)." Its resolution trigger
  is a real eval whose audit surfaces an untrustworthy judge.
- **The field case.** A frozen, hashed design eval put a UI with ~9 real
  divergences at 0.7998 against a 0.80 bar (`docs/refinement-todo.md:1221-1231`,
  "design-eval field report";
  [ADR-0033](adr-0033-design-eval-structured-scoring-policy.md)). No servo judge
  produced that number. An agent wrote a rubric whose free text excluded the
  divergences, several of which it had flagged itself minutes earlier
  (`:1223-1227`). With neither `cli` nor `api` transport available and no
  capture for the target, the scores were made out-of-band and injected through
  `SERVO_DESIGN_EVAL_FAKE_SCORES` (`:1227-1231`). The record names the root
  cause as "motivated reasoning by the agent" (`:1231`). So the failure was in
  the assertion and in who scored it, not in judge machinery. Spec 028 answered
  it at authoring time: a structured policy, and an independent re-enumeration
  of the divergence catalogue by a reviewer distinct from the author (028-03).
  Injected scores now print a loud `FAKE SCORES` advisory (`:1246-1249`).
  Nothing yet checks, after a later policy edit, that the eval still fails a
  candidate a human failed against the goal.

[Spec 039](../specs/039-variance-gated-eval-judging/spec.md) (DRAFT) rests on
an unmeasured assumption (A1) whose measurement it calls a "judge-audit replay":
cheap and frontier judges scored on the same cases.

## Decision Options Considered

### Option A: Status quo — re-freeze on change, audit when someone thinks to
- **Pros:** no new artifacts; the audit already makes judge trust visible.
- **Cons:** the audit is unbound to a definition and unrepeatable (labels are not
  frozen, the judge is not re-run), so a model or rubric change ships without
  evidence it still fails known-bad candidates.

### Option B: A frozen labeled regression set per eval, re-scored on every judge-definition change; advisory on the composite (chosen)
- **Pros:** the same frozen cases (candidate, reference, label) score every
  candidate definition, so machinery changes are comparable case by case; the
  post's controls (answer keys, over-flagging controls, tuning/test split,
  per-stage numbers) fit the existing audit metrics; stays inside the
  composite-gating deferral; reuses the audit record and the freeze path rather
  than adding a gate.
- **Cons:** someone must label cases and keep frozen candidates and references;
  an assertion change needs labels from someone other than its author before it
  has numbers; each re-score costs `n × |test cases|` judge calls; a freeze-time
  freshness check is one more step on re-freeze; the judge code copied into each
  eval must be hashed, since no existing hash covers it.

### Option C: Option B plus enforcement — refuse re-freeze, or demote the component at score time, when metrics miss the thresholds
- **Pros:** closes the false-pass-via-untrusted-judge hole the ADR-0027
  frame-critique named.
- **Cons:** resolves the deferral before its trigger has fired, on thresholds the
  code itself calls provisional; touches the ADR-0005 gate contract.

### Option D: Continuous live auditing — sample every scoring run for human labels
- **Pros:** labels stay current with the real candidate distribution.
- **Cons:** needs a human inside an unattended loop; still cannot say whether a
  *definition change* made the judge worse, because each run scores different
  candidates.

### Option E: A second model grades the judge on every score
- **Pros:** fully automatic.
- **Cons:** doubles judge spend; the post found a second reviewer "often a worse
  approach than tuning the primary"; who grades the grader is unanswered.

## Recommended Decision

**Option B**, with these constraints. Mechanism and thresholds are spec 048's.

1. **A regression set is frozen, labeled evidence, kept apart from the eval
   definition.** Each case pairs a *frozen candidate artifact* (the text or
   screenshot the judge scores — never re-gathered, so generator variance cannot
   leak in) with a *frozen copy of the reference* it is judged against (the
   design reference image, or the content-fidelity reference text;
   eval-authoring's judge takes none), a human label, a provenance (a
   `judge_audit` record, an incident, or an accepted-state control) and a split
   (`tuning` or `test`). The set has its own content hash over candidates,
   references and labels, and sits outside `definition_hash` and the frozen
   `hashes`, so growing it never stales an eval. Because each case carries its
   own reference, editing the eval's reference cannot retarget a label: the set
   keeps asking the question its labels answered. If old references stop being
   representative, the author retires those cases and adds new ones.
2. **A label says whether the candidate meets the eval's goal, given the case's
   frozen reference.** It is a person's answer to "should this pass?", not a
   forecast of what the current rubric, policy or threshold will say. So a
   definition change never changes a label by itself. Each label carries a
   one-sentence basis (its answer key) and who gave it (`labeled_by`). A label
   changes only by an explicit relabel, which keeps the old one; a case that no
   longer fits the goal is retired, not deleted. Both change the set hash.
3. **The judge fingerprint has two halves, and the set measures one cleanly.**
   - *Machinery:* judge model, decoding and transport; samples (`n`, `k`,
     `delta`); and the **judge code**, a hash of the runtime files the eval's
     judge runs from (its copied `score.py` and the helpers copied beside it),
     which hold the fixed prompt text, tool flags and reply parsing (Context).
     These change how the question is answered, not the question. Two
     re-scores of one set that differ only here are like-for-like and
     comparable case by case. This is what the set is for. The hash covers
     whole files, so an edit that misses the judge (a capture fix in
     design-eval's `score.py`) also counts as a change: it errs toward an extra
     re-score, never a missed one. For `cli` transport the `claude` version is
     not pinned (Context). A record stores the version it saw, and two records
     that saw different versions compare as a machinery change, not as noise.
     Freeze cannot check it, since nothing pins it, and a CLI upgrade between
     records still goes unseen at score time.
   - *Assertion:* threshold; rubric; the kind's prompt-bearing policy fields
     (design-eval `dimensions` and `ignore`, from which the judge instruction is
     assembled, `design-eval/score.py:657-682`). These change what the eval
     asserts. A record after an assertion change says how the new definition
     agrees with the labels; it is not like-for-like with records under the old
     assertion fields, so it cannot say on its own that the judge got better or
     worse. (A threshold-only change leaves per-sample scores comparable; only
     verdicts move.) If the change reflects a real change in the goal, the
     affected cases are relabeled or retired; otherwise the labels stand and any
     new pass-miss is the change's real cost. Either way, **the labels such a
     record counts must be owned by someone other than the change's author**:
     cases labeled by the author are left out and counted, and with none left
     the metrics are `n/a`. An author who narrows a policy to pass a candidate
     cannot also supply the labels that say it should pass — the field case's
     shape.
   - *Assertion gaps.* A machinery comparison says which judge agrees more
     with the goal labels, not which follows the assertion better. Where the
     assertion does not ask what a label answers — an `ignore` entry excludes
     the defect a `fail` label rests on (`design-eval/score.py:673-678`) — a
     judge that follows the assertion disagrees with the label, and one that
     ignores it agrees. So a labeler can mark such a case as an assertion gap:
     one sentence, tied to the assertion fingerprint it was judged under, set
     or cleared like a label. Headline metrics still count it (the label
     stands; the gap is the assertion's cost). A machinery comparison leaves
     it out, and lists any gap case whose verdict moved toward its label as a
     possible departure from the assertion. Under another assertion
     fingerprint the mark is unconfirmed and the case counts as usual. Every
     machinery comparison also lists its flipped cases, so an unmarked gap can
     be found by reading them. Incident-sourced cases are the likeliest gaps;
     the field case was one.
4. **Re-scoring runs the eval's own judge over the set**: the judge code copied
   into the eval, which is what scores it at gate time, not servo's current
   code. A record made on servo's code would measure a judge the eval does not
   run, and its judge-code hash would name the wrong files. To measure newer
   servo code, the author re-copies it (`init` again, or `install` for
   eval-authoring) and re-scores; the hash change shows as a machinery change.
   An eval-authoring eval not yet installed has no copy, so the re-score runs
   servo's own code and the record says so. A copy whose `judge()` the
   re-scorer cannot drive is an error, never a fall-back to servo's code. The
   re-score uses the definition as written (frozen or not), on each case's
   frozen candidate and frozen reference — never the definition's current
   reference, and never through the fake-score hooks. It reports the existing
   audit metrics on the **test** split plus a control over-flag rate and the
   pass-miss rate per stage (single samples vs the aggregated lower bound), and
   appends a `judge_audit` record that names the definition hash, both
   fingerprint halves (judge code included), the `claude` version it saw under
   `cli` transport, the set hash, its gap cases and any author whose labels it
   left out.
5. **Freshness, not a pass mark, at re-freeze.** When an eval has a regression
   set and either fingerprint half changes since its last approval, freeze needs
   a regression record for the new fingerprint against the current set — one
   that leaves out the author's labels when the assertion half changed — or an
   explicit acknowledgement, recorded on the approval as unaudited (the
   `self_approved` pattern of design-eval 028-02). A first approval counts as
   an assertion change: the author is setting what the eval asserts, as in the
   field case. The stamp says which half changed, and an assertion stamp says
   its numbers are not like-for-like with the last. The metrics are shown and
   stamped; they never block. An eval without a set freezes exactly as today.
   Judge code can change without a re-freeze: a re-copy stales nothing
   (Context). So, for an eval with a set, the re-copy (`init` again, or
   `install`) compares the new copy's hash with the last approval's stamp and,
   when they differ, says that the stamp no longer describes the judge that
   scores the eval and names the re-score command. It only reports. Making a
   re-copy stale the eval would change the freeze contract and score time,
   which constraint 6 rules out.
6. **Score time is untouched.** No composite, `oracle.sh` or `gate.py` change; the
   composite-gating deferral stands. The regression records are the evidence its
   trigger asks for.
7. **The loop's judge gets the same treatment, advisory.** `agents/judge.md` is
   scored against labeled cases — defects with one-sentence answer keys, plus
   clean controls — with recall per stage (the finding in `reasoning`, then the
   verdict). A change to the prompt, its tools, `models.judge`, or the loop
   code that builds the judge's prompt and parses its verdict leaves the last
   result marked stale until re-run. ADR-0005 clause 1's distinction holds:
   the loop judge is measured, not made an oracle component.

**Relationship to existing ADRs — none superseded.**
- **[ADR-0005](adr-0005-eval-oracle-component.md):** clause 2 (freeze) gains an
  approval-time freshness check, not a new definition field, and judge code
  stays outside the freeze hashes; clause 7 (ledger) gains regression records.
  Clauses 1 and 3–6 unchanged.
- **[ADR-0027](adr-0027-goal-to-eval-assisted-authoring.md):** its frame-critique
  produced the deferral this ADR leaves in place.
- **ADR-0033:** design-eval's `dimensions` and `ignore` build the judge
  instruction, so they belong in the assertion half of its fingerprint. A
  regression set is the measurement-time complement to 028-03's authoring-time
  re-enumeration, and borrows its rule: the party who checks is not the author
  (`design_eval.py:161-186`).
- **[ADR-0036](adr-0036-frozen-evals-satisfy-suitability-signal.md):** unchanged;
  whether `reviewed` provenance should also require a fresh regression record is
  an open question.
- **[ADR-0003](adr-0003-fresh-subagent-roster.md) /
  [ADR-0047](adr-0047-per-node-model-tiering-and-escalation-ladder.md):** the
  roster and per-node models are unchanged; their changes become re-run triggers.

**Spec 039.** 048 does not subsume it. 039-01's DoR replay — cheap and frontier
judges on the same cases — is two 048-01 re-scores of the same frozen set, one
per candidate judge definition, compared case by case. The two definitions
differ only in machinery and run on the same judge code, so the comparison is
like-for-like. 039 keeps its two-tier judge; it should take 048-01 as a
dependency when activated.

**jig sibling.** jig [ADR-0071](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0071-reviewer-recall-eval.md) /
[spec 126](https://github.com/ramboz/jig/blob/main/docs/specs/126-reviewer-recall-eval/spec.md)
measure jig's own reviewer against jig's bug history. Same method, different
subject; servo shares no code with it.

## Consequences

**Becomes easier:**
- A judge model, decoding or judge-code change arrives with like-for-like
  numbers: did it start passing a known-bad candidate, or failing an accepted
  one? A rubric, policy or threshold change arrives with numbers against
  labels its author did not write, marked as not like-for-like.
- The composite-gating deferral can be decided on recorded evidence when its
  trigger fires, rather than on the first ad-hoc audit.
- Spec 039's A1 becomes measurable without a separate replay tool.
- A loop-judge prompt or loop-code edit stops shipping blind.

**Becomes harder:**
- Authors must label cases, with a basis, and keep candidate artifacts
  (screenshots, generated text) and their references under the eval directory.
- An assertion change has no numbers until someone other than its author has
  labeled test cases.
- Re-scoring spends model calls; re-freeze gains a step for evals that have a set.
- Both fingerprint halves must be defined per eval kind and kept current as kinds
  add prompt-bearing fields or judge runtime files.
- Re-copying judge code into an eval with a set reports its regression
  evidence out of date, including after edits that miss the judge.
- A labeler who sees that the assertion does not ask what their label answers
  must mark the gap, or machinery comparisons can favour a judge that ignores
  the assertion.

## Assumptions

- **Labels can be had.** At least some real evals will accumulate enough labeled
  cases (the drift floor is 20, `eval_authoring.py:1479`) for the metrics to be
  more than `n/a`. Unverified; no real eval has run an audit end to end
  (the thresholds are "expected to be re-tuned once a real judge audit has run",
  `:1474-1478`).
- **Re-score noise is smaller than the change it must detect.** A judge is
  stochastic; two re-scores of one definition differ. The `n`-sample lower bound
  damps this, but by how much on a regression set is unmeasured.
- **Frozen candidates stay representative** of what the loop produces later.
- **Each eval kind exposes a per-candidate judge call** a re-scorer can drive:
  `judge()` exists in design-eval (`score.py:762`), content-fidelity
  (`score.py:177`) and eval-authoring (`score.py:260`), each with a different
  signature. Verified to exist in servo's tree. The first two take the
  reference as an argument, so a re-scorer can pass the case's frozen copy
  instead of the definition's (Context). But the re-scorer drives the eval's
  copy (constraint 4), which may be older than servo's tree; whether every copy
  servo has shipped keeps these signatures is unverified. This checkout is a
  shallow clone (`git rev-parse --is-shallow-repository` is `true` at
  `f7733b6`), so its history cannot say. 048-01's DoR checks it against
  servo's full history. The adapter shape is spec 048's.
- **Whole-file hashing is precise enough.** The copied runtime is all the judge
  code that runs in servo's process; the external `claude` CLI is not (a stated
  gap), nor is the model behind an `api` id. A whole-file hash also flags edits
  that miss the judge. If those files change often, most machinery stamps will
  be code-only and re-freezes will need a re-score or an acknowledgement.
  Unmeasured, for the same shallow-clone reason. 048-01's DoR lists per kind
  the files the judge path loads and counts how often servo changed them; kill
  criterion 3 watches the friction.
- **The loop judge's code is a few functions.** 048-03 hashes the source of the
  loop functions that build the judge's prompt, invoke it and parse its
  verdict, not all of `loop.py` (6,777 lines at `f7733b6`), which changes for
  unrelated reasons. A helper they call that the list misses would change the
  judge unseen; 048-03's DoR lists them.
- **Distinct identities are declared, not proven.** `labeled_by` and the
  change's author are ids the caller supplies, as in 028-03's
  `record-reenumeration`, which checks the two differ but cannot verify either
  (`design_eval.py:161-186`). The non-author rule puts a self-label on the
  record and out of the numbers; it cannot stop someone declaring a second name.
- **Someone other than the author will label.** Unverified. For an eval with
  one author, the assertion side has no numbers until a second person labels.
- **Assertion gaps get marked.** Unverified. A gap nobody marks still rewards a
  judge that ignores the assertion; the flipped-case list is the only fallback.
  048-01's fixture shows the mark works; whether people set it is watched by
  the flipped-case kill criterion.

## Kill criteria

- After a reasonable period, no real eval holds a regression set large enough
  for non-`n/a` metrics. The machinery measures nothing; retire it to the
  existing advisory audit.
- Re-scoring the *same* definition on the same judge code twice moves the
  metrics as much as the definition changes do. The numbers cannot tell a
  better judge from a worse one.
- Most re-freezes take the unaudited acknowledgement. The check is friction
  without information; drop it and keep the on-demand re-score.
- Records on assertion changes are mostly `n/a` because no non-author labels
  exist. The assertion side measures nothing; keep the set for machinery
  changes only and say so.
- Reading the flipped cases of real machinery comparisons often finds an
  unmarked assertion gap behind a flip. Marking does not happen in practice;
  machinery records then say only which judge agrees more with the labels, and
  stop claiming which judge is better.

## Open questions

- Minimum test-split size, and label ownership (author, a distinct reviewer as in
  028-03, or either)?

  **Resolved (owner, 2026-12-21):** the minimum size is left to spec 048.
  Ownership is partly answered by this revision's non-author rule
  (constraint 3): a record on an assertion change counts only labels owned by
  someone other than the change's author. That supersedes "author or either"
  for assertion changes. The revision sets no rule for machinery changes; who
  should own those labels is still open.
- Should ADR-0036's `reviewed` provenance require a fresh regression record?
- Who pays for loop-judge re-runs, and should servo's CI ever require one?
  (R-002 asks the same of jig ADR-0071.)

  **Resolved (owner, 2026-12-21):** no — servo's CI never requires a re-score.
  Who pays for loop-judge re-runs is still open.
- Should the loop-judge case format align with jig spec 126's, so one labeling
  practice serves both?

  **Resolved (owner, 2026-12-21):** yes.
- When an agent makes an assertion change for its owner, do the owner's labels
  count as non-author? Labels are human (constraint 1), so in the field case's
  autonomous mode the owner may be the only labeler. (ADR-0033's OQ5–6 ask the
  like of its re-enumerator.)
- Is an `agents/judge.md` prompt edit an assertion change for the loop judge, so
  that 048-03's case labels also need a non-author owner?
- Should the `cli` transport pin the `claude` version in the judge block, as
  copilot pins `runtime_version`? A CLI upgrade would then stale the eval; this
  revision only records the version a re-score saw (constraint 3).
- Should the copied judge code join the frozen `hashes`, so that a re-copy
  stales the eval? This revision only reports it (constraint 5), to keep score
  time untouched.
