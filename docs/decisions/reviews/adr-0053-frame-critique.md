---
adr: 0053
pass: frame-critique
verdict: needs-changes
reviewer: reviewer
reviewed_at: 2026-12-24T02:37:15Z
prompt_source: review.py frame-critique docs/decisions/adr-0053-judge-regression-rescore.md (round 12; owner parked the ADR on this finding)
---

Round 12 frame-critique: needs-changes. The owner parked ADR-0053 on 2026-12-24 on this finding (left Proposed, unaccepted; spec 048 DEFERRED). Specific issue:
- Assumption: a machinery change (judge code, transport wrappers, reply parsing, tool flags, model) is measured on the eval's own project-labeled set, so all machinery evidence waits on per-eval label supply (`adr-0053-judge-regression-rescore.md:146-153`, 048-02 DoR). Why it could be wrong:
  (1) The record already leans against per-eval supply. No real audit has ever run (`eval_authoring.py:1475-1478`). Content-fidelity runs keep no candidate text. eval-authoring under `api`/`cli` cannot score live until spec 049. Design-eval seeding restarts at every re-freeze (048-01 AC2), and a copilot design eval re-freezes on every CLI auto-update: `runtime_version` sits in `definition_hash` (`fidelity_eval.py:245-248`) and `invoke` refuses any other version (`copilot_eval.py:138-143`). So the main seeding window resets with each update (spec.md:235-246 calls supply "doubtful").
  (2) The share of machinery that Context names as the unhashed gap (`score.py` prompt framing, tool flags, parsing; design-eval's code-owned anchors) is servo's own code. It is the same across every eval of a kind and changes only in servo releases. It could be measured once, in servo, before release, on a small labeled set per kind written by servo. That is how constraint 7 treats the loop judge ("uses cases servo writes, so it does not wait", `:153`), and it is the post's own practice (R-002 item 12: the grader's owner grades it on its own history). Options A–E do not consider this.
  What breaks downstream: if kill criterion 1 fires, which the record expects, 048-02 and 048-03 go DEFERRED. servo's own judge-code changes then stay unmeasured indefinitely; a re-copy only reports a stale stamp (constraint 5). Spec 039's A1 replay, which needs no labels, is also chained behind a label gate it does not need (`:329-333`; spec 039 A1). Finding this out after six months plus the 048-01 build is the expensive way.
  Needed: add this option and either adopt it for the servo-owned share of the judge (per-eval sets keep assertion changes and eval-specific model swaps), or rule it out with evidence, for example that judge-code effects depend too much on the rubric to transfer.
