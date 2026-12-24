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

> **Parked (owner, 2026-12-24).** Not accepted. The twelfth frame review
> ([record](reviews/adr-0053-frame-critique.md), needs-changes) found an
> option Options A–E never weighed: most of the machinery this ADR measures
> (judge code, transport wrappers, reply parsing, tool flags) is servo's own
> code, the same across every eval of a kind, so it could be measured once
> per servo release on a small labeled set servo writes per kind, as the loop
> judge already is (constraint 7), instead of waiting on each project's labels.
> Per-eval label supply is what the ADR itself calls doubtful: no real audit
> has run (`eval_authoring.py:1475-1478`), and a copilot design eval
> re-freezes, and so restarts seeding, on every CLI update. The owner parked
> it: all of spec 048 is `DEFERRED`, and 048-01's resolution trigger says
> what re-opens it. The text below is kept as the starting point for that
> revision.

Revised 2026-12-21 to 2026-12-24 across eleven `needs-changes` frame-critiques;
new facts probed at `80c2831` and later.

## Context

The Claude Code team grades its graders: historical cases with one-sentence
answer keys, merged and stable changes as an over-flagging control, a tuning set
kept apart from a fixed test set, recall measured per pipeline stage, and every
change to a reviewer's prompt, tools or model re-scored (R-002 item 12).

servo has the first piece and none of the rest (probed 2026-11-21, working tree
at `3e92dfc`):

- **An advisory judge-trust audit exists, and measures a run, not a
  definition.** Spec 008-06's `eval_authoring.py audit`
  (`skills/eval-authoring/eval_authoring.py:1698-1777`) joins the judged case
  scores of the *latest scoring run*, or a `--scores` file (`:1493-1560`),
  with an ad-hoc `--labels` file and computes fail-precision, pass-miss-rate
  and, above a 20-label floor, drift (`:1617-1681`), against thresholds the
  code calls "starting numbers, not derived ones" (`:1473-1484`). It never
  calls the judge, its labels are not frozen, and its `kind: judge_audit`
  record carries no definition hash (`:1751-1772`).
- **A judge-config change forces re-freeze, not re-audit.** The judge block is
  in `definition_hash` (`skills/_common/fidelity_eval.py:245-259`) and the
  rubric in the frozen `hashes`, so changing either stales the eval
  (`:275-299`); no freeze path (`eval_authoring.py:1290-1320`,
  `skills/design-eval/design_eval.py:237-296`,
  `skills/content-fidelity/content_fidelity.py:115-142`) consults an audit.
- **Part of each judge is code that no hash covers** (probed 2026-12-21 at
  `f7733b6`; per-kind citations in spec 048's Current state). Each kind's
  `score.py` holds fixed prompt text (design-eval's opening instruction and
  1.0/0.5/0.0 scale anchors, `skills/design-eval/score.py:664-681`), tool
  flags (`--allowedTools Read`, `:805-806`) and reply parsing. `init` copies
  it into the eval (`install` for eval-authoring) and `oracle.sh` runs the
  copy; re-running `init` re-copies it and leaves `config.json` alone
  (`design_eval.py:95-126`). Neither hash covers the copies and
  `validate_freeze` never reads them (`fidelity_eval.py:245-299`), so a servo
  upgrade that rewords the anchors reaches an eval on its next re-copy and
  stales nothing. Only copilot pins its CLI (`runtime_version`,
  `skills/_common/copilot_eval.py:111-115`); `cli` runs whatever `claude` it
  finds, from a working directory the copy picks (`design-eval/score.py:808-809`)
  or inherits (`content-fidelity/score.py:220-223`).
- **The loop's judge is never evaluated.** `agents/judge.md` has surface tests
  only (`skills/agent-loop/test_loop.py:4285-4340`); a prompt edit, a
  `models.judge` change (spec 038), or an edit to the loop code that builds
  its prompt and parses its verdict (`skills/agent-loop/loop.py:611`, `:676`)
  ships unmeasured.
- **Two judges score against a reference taken from the definition** at
  score time (design-eval's and content-fidelity's; eval-authoring's takes
  none; citations in spec 048's Current state). A reference edit stales the
  eval (`fidelity_eval.py:262-272`) but is not a judge change; a set that read
  the definition's reference would be silently retargeted by it.
- **Audit labels are bare, and the eval's `threshold` decides no gate**
  (probed 2026-12-22 at `41c8677`; full citations in spec 048's Current
  state). A label is `pass`/`fail` with an optional score and no basis
  (`parse_labels`, `eval_authoring.py:1581-1614`); the audit's case verdict
  is `score >= threshold` (`:1487-1490`). That `threshold`, the AC's
  *authored* bar, is pinned into `definition_hash` and never reaches a judge
  prompt. The gate applies `oracle.sh`'s `THRESHOLD` (default 0.5) to the
  weighted average of all components (`templates/oracle.sh.template:25`,
  `:87-93`). ADR-0005 calls the eval threshold the AC's pass bar
  (`adr-0005-eval-oracle-component.md:91-92`, `:103`); its clause 7, "a
  composite pass … means the frozen eval scored ≥ threshold" (`:140-142`), is
  an Accepted claim the code does not meet. Two kinds' SKILL.md tips ramp the
  bar up from below the first frozen composite.

Two records bound the answer:

- **The composite-gating deferral.** `docs/refinement-todo.md`, "Judge-audit →
  composite gating (auto-demote an untrusted judge)": auto-demoting "would touch
  the ADR-0005 frozen-eval gate contract, so it is deliberately out of the MVP
  (the MVP makes judge-trust *visible*, not *enforced*)." Its trigger is a real
  eval whose audit surfaces an untrustworthy judge.
- **The field case.** A frozen, hashed design eval put a UI with ~9 real
  divergences at 0.7998 against its authored 0.80 bar
  (`docs/refinement-todo.md:1221-1231`, "design-eval field report";
  [ADR-0033](adr-0033-design-eval-structured-scoring-policy.md)). No servo judge
  produced that number: an agent wrote a rubric whose free text excluded the
  divergences, several of which it had flagged itself (`:1223-1227`), and with
  no `cli` or `api` transport the scores were made out-of-band and injected
  through `SERVO_DESIGN_EVAL_FAKE_SCORES` (`:1227-1231`). The root cause is
  "motivated reasoning by the agent" (`:1231`): the assertion and who scored
  it, not judge machinery. Spec 028 answered it at authoring time (028-03's
  independent re-enumeration). Nothing yet checks, after a later policy edit,
  that the eval still fails a candidate a human failed.

## Decision Options Considered

### Option A: Status quo — re-freeze on change, audit when someone thinks to
- **Pros:** no new artifacts; the audit already makes judge trust visible.
- **Cons:** the audit is unbound to a definition and unrepeatable (labels are not
  frozen, the judge is not re-run), so a model or rubric change ships without
  evidence it still scores known-bad candidates below accepted ones.

### Option B: A frozen labeled regression set per eval, re-scored on every judge-definition change; advisory on the composite (chosen)
- **Pros:** the same frozen cases (candidate, reference, label) score every
  candidate definition, so voluntary machinery swaps compare case by case; the
  post's controls fit the existing audit metrics plus threshold-free
  separation and per-label deltas; stays inside the composite-gating deferral;
  reuses the audit record and the freeze path rather than adding a gate.
- **Cons:** someone must label cases and keep frozen candidates and references;
  records make no trust recommendation and are `insufficient` below a minimum
  size, and for an assertion change only labels from someone other than its
  author count; each re-score costs `n × |test cases|` judge calls (twice for a
  set's first and for a machinery comparison); a freeze-time freshness check
  is one more step on re-freeze; the copied judge code must be hashed.

### Option C: Option B plus enforcement — refuse re-freeze, or demote the component at score time, when metrics miss the thresholds
- **Pros:** closes the false-pass-via-untrusted-judge hole the ADR-0027
  frame-critique named.
- **Cons:** resolves the deferral before its trigger has fired, on thresholds the
  code itself calls provisional; touches the ADR-0005 gate contract.

### Option D: Continuous live auditing — sample every scoring run for human labels
- **Pros:** labels stay current with the real candidate distribution.
- **Cons:** needs a human inside an unattended loop; cannot say whether a
  *definition change* made the judge worse, as each run scores new candidates.

### Option E: A second model grades the judge on every score
- **Pros:** fully automatic.
- **Cons:** doubles judge spend; the post found a second reviewer "often a worse
  approach than tuning the primary"; who grades the grader is unanswered.

## Recommended Decision

**Option B**, with these constraints. Mechanism and thresholds are spec 048's,
except the minimum set size (constraint 4) and the `worse` rate (constraint 3).

**Build order: the store first, the machinery on signal** (ADR-0005's "integrate
on signal", `adr-0005-eval-oracle-component.md:12-25`, `:71-76`). 048-01
builds only constraints 1–2's store, seeded from the label file today's audit
reads, and a judge-free count of what its test split could read. The re-score
(048-02) and the freeze check (048-03) wait until one real eval's count
reaches the minimum on Δfail (048-02 DoR), not on cheap `pass` controls: the
question is whether the eval still fails what a human failed. The loop judge
(constraint 7, 048-04) uses cases servo writes, so it does not wait.

1. **A regression set is frozen, labeled evidence, kept apart from the eval
   definition.** Each case pairs a *frozen candidate artifact* (the text or
   screenshot the judge scores — never re-gathered, so generator variance cannot
   leak in) with a *frozen copy of the reference* it is judged against (the
   design reference image, or the content-fidelity reference text;
   eval-authoring's judge takes none, so its case names the eval case it
   answers), a human label, a provenance (a `judge_audit` record, an incident,
   or an accepted-state control), the definition hash it was labeled under,
   and a split (`tuning` or `test`). The set has its own content hash over
   candidates, references and labels, and sits outside `definition_hash` and
   the frozen `hashes`, so growing it never stales an eval. Because each case
   carries its own reference, editing the eval's reference cannot retarget a
   label; cases on an outdated reference are retired, not edited.
2. **A label says whether the candidate meets the eval's goal, given the case's
   frozen reference.** It is a person's answer to "should this pass?", not a
   forecast of what the current rubric, policy or threshold will say. Each
   label carries a one-sentence basis (its answer key) and who gave it
   (`labeled_by`). A label changes only by an explicit relabel, which keeps the
   old one; a case that no longer fits the goal is retired, not deleted. Both
   record who and why, and change the set hash.
3. **The judge fingerprint has two halves, and the set measures one cleanly.**
   - *Machinery:* judge model, decoding and transport; samples (`n`, `k`,
     `delta`); and the **judge code**, a hash of the runtime files the eval's
     judge runs from (its copied `score.py` and the helpers copied beside it),
     which hold the transport wrappers, tool flags, reply format and parsing
     (Context). These change how the question is answered, not the question,
     so two re-scores of one set that differ only here are like-for-like, if
     both still run (below). copilot's pinned `runtime_version` is machinery
     (it sits in the judge block). Under `cli`, which pins no version, the
     `claude` CLI and the project context it loads from its working directory
     are in neither half (Context): a record stores the version, an upgrade
     alone goes unmeasured, and a re-score's context need not match the gate's.
   - *Assertion:* rubric; prompt-bearing policy fields; and the score
     semantics, which ADR-0005 clause 2 freezes as part of the definition
     ("what `0.0` and `1.0` mean", `adr-0005-eval-oracle-component.md:104`).
     content-fidelity and eval-authoring keep their scale anchors in the
     rubric (`content-fidelity/templates/config.example.json:7`,
     `eval_authoring.py:577-581`); design-eval appends fixed anchors in code to
     the instruction it builds from `dimensions` and `ignore`
     (`_scoring_prompt`, `design-eval/score.py:657-682`), so its assertion half
     hashes the instruction the eval's copy assembles. An anchor reword thus
     changes both halves and reads as an assertion change. These change what
     the eval asserts, so a record after one says how the new definition
     agrees with the labels, not whether the judge got better or worse. If
     the change reflects a real change in the goal, the affected cases are
     relabeled or retired; otherwise the labels stand and any added pass-miss
     or lost separation is the change's real cost. Either way, **the labels
     such a record counts must be owned by someone other than the change's
     author**: cases labeled by the author are left out and counted, and too
     few left gives `insufficient` (constraint 4). An author who narrows a
     policy to pass a candidate cannot count their own labels that say it
     should pass — the field case's shape. They can still retire or relabel
     the cases that say it should fail; the freeze stamp lists that
     (constraint 5), never stops it.
   - *The threshold is in neither half (it never reaches the judge). A
     machinery comparison re-runs the earlier record's machinery (kept
     verbatim, judge code included) beside the new in one invocation, so the
     pair shares the CLI, user config, serving window and working directory
     no hash covers. It reads, on the same cases:*
     **Separation** (ordering, threshold-free): over *pairs* of one counted
     human-`fail` and one counted human-`pass` test case (controls included) on
     one frozen reference, the share in which the `fail` case scores lower,
     ties counting half, with the pair count. Pairs never cross references:
     anchors such as design-eval's are relative to one
     (`design-eval/score.py:679-681`); eval-authoring's judge sees only rubric
     and candidate under absolute anchors (`eval-authoring/score.py:290-299`;
     Context), so its pairs pool across items. Two **signed deltas** (level,
     threshold-free) average the per-case score change over counted test cases
     in both arms: **Δfail** over human-`fail` cases, harmful only if it
     rises, and **Δpass** over human-`pass` ones, harmful only if it falls.
     They see what separation misses: a level shift, which moves the composite
     the gate reads, and a judge that compresses (fail 0.2→0.3, pass 0.9→0.8,
     order kept). **Agreement at the authored bar**: pass-miss on human-`fail`
     cases and over-flag on controls at the eval's `threshold` — agreement with
     the labels at the bar the author wrote, not the gate's decision (Context);
     under a ramp it reads high pass-miss by design. A swap reads `no worse`
     only if separation and both deltas read (constraint 4) and none moves its
     harmful way beyond a one-sided bound from a seeded bootstrap of each
     signal's unit (048-02), set to mark a change with no effect about one
     time in twenty, a rate 048-02's fixture tests at the minimum on each set
     shape servo expects; `no worse` means not shown worse at this set's size.
     The comparison reports agreement and lists **re-ordered** cases (whose
     share of correctly ordered pairs changed) with both scores. A baseline
     arm refused because its machinery no longer runs (Assumptions) makes the
     change **forced**: the new arm's per-label numbers print beside the
     earlier record's stored ones, labelled `forced`, not like-for-like, and
     never marked. The refusal reason tells it from a voluntary change.
   - *Assertion gaps.* A machinery comparison says which judge agrees more
     with the goal labels, not which follows the assertion better. Where the
     assertion does not ask what a label answers — an `ignore` entry excludes
     the defect a `fail` label rests on (`design-eval/score.py:673-678`) — a
     judge that follows the assertion disagrees with the label, and one that
     ignores it agrees. So a labeler can mark such a case as an assertion gap:
     one sentence, tied to the assertion fingerprint it was judged under, set
     or cleared like a label. Headline metrics still count it (the label
     stands; the gap is the assertion's cost). A machinery comparison leaves
     it out of every signal, and lists any gap case the new judge orders more
     in line with its label as a possible departure from the assertion. Under
     another assertion fingerprint the mark is unconfirmed and the case counts
     as usual. The field case was a gap.
4. **Re-scoring runs the eval's own judge over the set**: the judge code copied
   into the eval, which is what scores it at gate time, not servo's current
   code (an eval-authoring eval not yet installed runs servo's, and says so;
   a copy the re-scorer cannot drive is an error, never a fall-back). Newer
   servo code is measured by re-copying it (`init` again, or `install`) and
   re-scoring, as a machinery change. The re-score uses the definition as
   written (frozen or not), on each case's frozen candidate and frozen
   reference — never the definition's current reference, and never through
   the fake-score hooks. It reports separation, agreement at the authored bar
   (constraint 3) and the audit's fail-precision on the **test** split, with
   pass-miss per stage, in a `judge_audit` record bound to what it measured,
   per-case samples included (048-02 AC6). It makes no `auto` or
   `confirmed-only` recommendation: those read agreement at the authored bar,
   which a ramp inflates and no gate applies. **Each number is `insufficient`
   below five of its unit**, and is then never marked: a counted case of its
   label, pooled across references, or for separation a fail–pass pair sharing
   no case with another (each reference adds the smaller of its two label
   counts), what 048-02's bootstrap needs to vary. A set with one case per
   reference thus reads its deltas and agreement, never separation or
   `no worse`. The floor is provisional: at five, one flip moves a number by
   0.20, the audit's pass-miss bar (`eval_authoring.py:1481`); it rises for a
   signal only if 048-02 cannot hold its `worse` rate at five. A set's first
   test-split re-score runs twice in one invocation, a no-effect pair that
   checks the bound (kill criterion 2).
5. **Freshness, not a pass mark, at re-freeze.** When an eval has a regression
   set and either fingerprint half changes since its last approval, freeze needs
   a regression record for the new fingerprint against the current set — one
   that leaves out the author's labels when the assertion half changed, a
   `forced` one included — or an explicit acknowledgement, recorded on the
   approval as unaudited (the `self_approved` pattern of design-eval 028-02).
   A first approval counts as an assertion change, as in the field case. The
   stamp says which half changed (for an assertion or forced change, that its
   numbers are not like-for-like), lists each case retired or relabeled since
   the last stamp with who and why, and shows the metrics, as `insufficient`
   below the minimum; they never block. Its agreement numbers are re-read
   from the record's per-case samples at the threshold being frozen, so a
   raised or lowered authored bar needs no re-score. It also records the
   `THRESHOLD` and `COMPONENTS` weights (`templates/oracle.sh.template:25-30`):
   Δfail or Δpass × weight ÷ total weight estimates the composite shift per
   label. An eval without a set freezes exactly as today. A re-copy of judge
   code stales nothing (Context), so for an eval with a set the re-copy
   reports when its hash differs from the last stamp's, naming the re-score
   command; it never refuses (constraint 6).
6. **Score time is untouched.** No composite, `oracle.sh` or `gate.py` change; the
   composite-gating deferral stands. Its trigger reads pass-miss and
   fail-precision (`docs/refinement-todo.md:846`); records supply them as
   agreement at the authored bar, not a gate false-pass rate, since the gate
   decides at `oracle.sh`'s `THRESHOLD` (constraints 3, 5).
7. **The loop's judge gets the same treatment, advisory.** `agents/judge.md` is
   scored against labeled cases — defects with one-sentence answer keys and
   clean controls, at least five of each — with recall per stage (the finding
   in `reasoning`, then the verdict). A change to the prompt, its tools,
   `models.judge`, or the loop code that builds its prompt and parses its
   verdict marks the last result stale until re-run. ADR-0005 clause 1 holds:
   the loop judge is measured, not made an oracle component.

**Relationship to existing ADRs — none superseded.**
- **[ADR-0005](adr-0005-eval-oracle-component.md):** clause 2 (freeze) gains an
  approval-time freshness check, not a new definition field, and judge code
  stays outside the freeze hashes (open question). Its score semantics are
  assertion (constraint 3). Clause 7 (ledger) gains regression records; its
  claim about a composite pass is unmet (Context), a gap this ADR inherits
  and does not fix (open question). Clauses 1 and 3–6 unchanged.
- **[ADR-0027](adr-0027-goal-to-eval-assisted-authoring.md):** its frame-critique
  produced the deferral this ADR leaves in place.
- **ADR-0033:** its policy builds design-eval's assertion half (constraint 3).
  A regression set is the measurement-time complement to 028-03's
  authoring-time re-enumeration, and borrows its rule: the party who checks is
  not the author (`design_eval.py:161-186`).
- **Unchanged:** [ADR-0036](adr-0036-frozen-evals-satisfy-suitability-signal.md)
  (open question on its `reviewed` provenance); [ADR-0003](adr-0003-fresh-subagent-roster.md) /
  [ADR-0047](adr-0047-per-node-model-tiering-and-escalation-ladder.md), whose
  roster and per-node model changes become re-run triggers.

**[Spec 039](../specs/039-variance-gated-eval-judging/spec.md) (DRAFT)** is
not subsumed: 039-01's DoR replay (cheap and frontier judges on the same
cases) is one 048-02 machinery comparison, so it waits behind 048-02's build
gate, and 039 should take 048-02 as a dependency (spec 048's Relationship
to spec 039).

**jig sibling.** jig [ADR-0071](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0071-reviewer-recall-eval.md) /
[spec 126](https://github.com/ramboz/jig/blob/main/docs/specs/126-reviewer-recall-eval/spec.md)
measure jig's own reviewer by the same method; servo shares no code with it.

## Consequences

**Becomes easier:**
- Today's audit labels become frozen, attributed cases bound to a definition.
- Once the build gate opens, a voluntary judge model, decoding or judge-code
  change arrives with like-for-like numbers (does it raise known-bad scores,
  lower accepted ones, or mis-order them?); a forced one (a copilot CLI
  update, a retired model) beside the last numbers, unmarked. A rubric or
  policy change arrives with numbers against labels its author did not write,
  marked as not like-for-like. A threshold raise needs no re-score.
- The composite-gating deferral can be decided on recorded evidence.
- A loop-judge prompt or loop-code edit stops shipping blind.

**Becomes harder:**
- Authors must label cases, with a basis, mark the assertion gaps they see,
  and keep candidate artifacts and their references under the eval directory.
- Both fingerprint halves must be defined per eval kind and kept current as kinds
  add prompt-bearing fields or judge runtime files.

## Assumptions

- **Labels can be had.** Real evals will reach the minimum (constraint 4) on
  human-`fail` cases, and for assertion changes someone other than the author
  will label them. Unverified, and the record leans against it (spec 048's
  Current state and Assumptions). The build order, keyed to human-`fail`
  cases, limits the loss to the store; kill criterion 1 bounds the wait, kill
  criterion 4 the non-author side.
- **The bound holds its rate.** The bootstrap treats cases, and separation's
  references, as independent, so a shift shared by a whole arm reads as an
  effect; one invocation keeps session drift out. 048-02's fixture tests
  rate and power only on the shapes it builds, kill criterion 2 on real sets.
- **Scores order candidates within a reference.** Per-reference offsets cancel
  in separation (048-02's DoD fixture) and show in the deltas. eval-authoring
  pools items (constraint 3); a judge biased by item would show as re-ordered
  cases bunched on one item.
- **Frozen candidates stay representative** of what the loop produces later.
- **The earlier judge still runs.** The re-scorer drives the eval's copy
  (constraint 4) or a baseline's kept copy (constraint 3), either older than
  servo's tree; that every shipped copy kept its kind's `judge()` signature
  and design-eval's `_scoring_prompt` is unverified (048-02's DoR checks
  servo's full history). A comparison also needs the earlier machinery served
  beside the new, often false: copilot refuses all but its pinned binary on
  every call, resolves one per process and updates itself outside servo's
  calls, which pass `--no-auto-update` (`skills/_common/copilot_eval.py:139-143`,
  `:28-36`, `:73`); models retire (`adr-0005-eval-oracle-component.md:178-179`).
  So forced changes (constraint 3) are routine; 048-02's DoR probes how each
  transport refuses, and kill criterion 3 omits them.
- **Whole-file hashing is precise enough.** The copied runtime is all the judge
  code in servo's process (the `claude` CLI, its project context and the model
  behind an `api` id are stated gaps, constraint 3). It also flags edits that
  miss the judge (a capture fix in design-eval's `score.py`); 048-02's DoR
  counts how often, kill criterion 3 watches the friction.
- **The loop judge's code is a few functions.** 048-04 hashes the loop
  functions that build the judge's prompt, invoke it and parse its verdict,
  not all of `loop.py` (6,777 lines at `f7733b6`); a helper they call that the
  list misses would change the judge unseen. 048-04's DoR lists them.
- **Distinct identities are declared, not proven.** `labeled_by`, a retirer and
  the change's author are caller-supplied ids, as in 028-03's
  `record-reenumeration` (`design_eval.py:161-186`). A self-label is left out
  of the numbers; nothing stops someone declaring a second name.
- **Assertion gaps get marked.** Unverified. A gap nobody marks still rewards a
  judge that ignores the assertion; the re-ordered list is the only fallback.
  048-02's fixture shows the mark works; kill criterion 5 watches its use.

## Kill criteria

- Six months after 048-01 is DONE, no real eval's test split has reached the
  minimum on Δfail in 048-01's count. The gate never opens: mark 048-02 and
  048-03 DEFERRED for that reason; the store stays as frozen audit labels.
- Three or more of the first ten real sets' repeat pairs (no effect by
  construction; one invocation, as a comparison's arms) are marked `worse`,
  against a rate of one in twenty. If the marked sets have a shape 048-02's
  fixture lacks, add it there and fix the resampling for it; otherwise the
  bound understates re-score noise, so print the signals unmarked.
- Most re-freezes after a voluntary change take the unaudited acknowledgement:
  friction without information; drop the check, keep the on-demand re-score.
- Records on assertion changes are mostly `insufficient` for lack of
  non-author labels. The assertion side measures nothing; keep the set for
  machinery changes only and say so.
- Re-ordered cases of real machinery comparisons often turn out to hide an
  unmarked assertion gap. Marking does not happen; machinery records then say
  only which judge agrees more with the labels, and stop printing `no worse`.

## Open questions

- **Adopt servo-owned sets per kind, rule them out, or park?** **Resolved
  (owner, 2026-12-24):** park it — leave this ADR Proposed and unaccepted,
  with the finding recorded under Status, and set all of spec 048
  `DEFERRED`. Not chosen: servo-owned labeled sets per eval kind for
  servo's own machinery; ruling them out as rubric-bound.

- Minimum test-split size, and label ownership (author, a distinct reviewer as in
  028-03, or either)?

  **Resolved (owner, 2026-12-21):** the minimum size is left to spec 048.
  Superseded in part: 048 set none, so constraint 4 sets five per number. For
  assertion changes, constraint 3's non-author rule supersedes "author or
  either"; who should own labels for machinery changes is still open.
- Should ADR-0036's `reviewed` provenance require a fresh regression record?
- Who pays for loop-judge re-runs, and should servo's CI ever require one?
  (R-002 asks the same of jig ADR-0071.)

  **Resolved (owner, 2026-12-21):** no — servo's CI never requires a re-score.
  Who pays for loop-judge re-runs is still open.
- Should the loop-judge case format align with jig spec 126's, so one labeling
  practice serves both?

  **Resolved (owner, 2026-12-21):** yes.
- When an agent makes an assertion change for its owner, do the owner's labels
  count as non-author? In the field case's autonomous mode the owner may be the
  only human labeler (ADR-0033's OQ5–6 ask the like of its re-enumerator).
- Is an `agents/judge.md` prompt edit an assertion change for the loop judge, so
  that 048-04's case labels also need a non-author owner?
- Should the `cli` transport pin the `claude` version (as copilot pins
  `runtime_version`) and its working directory? An upgrade would then stale
  the eval and arrive as a forced change, side by side, not measured.
- What should a re-score get when the earlier judge can no longer run?

  **Resolved (owner, 2026-12-24):** side by side, unmarked. `runtime_version`
  is machinery; such a change is `forced` (constraint 3), which replaces
  048-02's `--no-baseline`, and kill criterion 3 does not count it; no new
  statistics. Not chosen: cross-run marks bounded by the repeat-pair noise;
  `--no-baseline` kept as the only exit.
- ADR-0005 clause 7 says a composite pass means the frozen eval scored ≥
  threshold; no gate applies that threshold (Context). Fix the gate or amend
  the clause? Not this ADR's call: its agreement numbers read either way.
- Should the copied judge code join the frozen `hashes`, so that a re-copy
  stales the eval? This revision only reports it (constraint 5), to keep score
  time untouched. design-eval's code-owned anchors are the sharpest case:
  ADR-0005 clause 2 already counts score semantics as frozen.
- Should content-fidelity runs keep the text they judged, as design-eval keeps
  each shot, so that seeding from runs yields pairs (Assumptions)?
