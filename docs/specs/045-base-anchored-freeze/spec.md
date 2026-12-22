---
status: DRAFT
skill: spec-oracle
use_cases: []
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on first use and link the term to docs/memory/glossary.md (or jig's lexicon). See docs/workflow.md "Self-defining vocabulary". -->

# Spec 045: Base-anchored freeze

> Implements [ADR-0054](../../decisions/adr-0054-base-anchored-freeze.md)
> (Proposed). Investigation record:
> [R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md).
> **Status: recorded, not yet built** — reserved alongside the ADR so the
> decision has a home for its build; the ADR must be Accepted before 045-01
> moves past DRAFT. Sibling for jig's gates:
> [jig ADR-0082](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0082-base-anchored-gate-definitions.md)
> / [jig spec 148](https://github.com/ramboz/jig/blob/main/docs/specs/148-base-anchored-gate-definitions/spec.md)
> (not merged yet).

## Overview

"If a change can modify the check that judges it, the check is broken." Servo's
freeze today reads the values it checks against from the same working tree the
runner edits, so a run that relaxes a check and rewrites its recorded hash, or
deletes `--enforce-freeze` from the spliced block in `oracle.sh`, is scored as
if nothing happened (ADR-0054 Context, facts 1–2).

This spec moves the **expected values** to a commit — the default-branch
merge-base, or the run's start commit — for every tracked gating artifact, in
three slices:

- **045-01** — the spec-oracle freeze (`checks.py --enforce-freeze`) reads its
  approval record from the anchor's copy of `checks.json`. It also introduces
  the layered anchor resolver the other two slices reuse, and has the loop
  drivers hand it their start commit.
- **045-02** — unattended scoring refuses when `oracle.sh` differs from its
  anchor copy, which pins the threshold default, component weights and list,
  and the spliced score functions (including the freeze flag itself).
- **045-03** — eval-authoring components' `validate_freeze` reads its frozen
  definition from the anchor copy of the tracked spec-dir config; preset evals
  with no tracked definition are stamped as worktree-anchored.

**Anchor resolution (all slices)** (ADR-0054 constraint 2). Per artifact, the
first of these whose tree has a copy of it:

1. a configured base (`SERVO_FREEZE_BASE`, or `loop.py --freeze-base`); one
   that does not resolve is an error;
2. the merge-base of the default branch with the run's start commit when there
   is one, else with `HEAD`. The name is the target of
   `refs/remotes/origin/HEAD` when set (minus `origin/`), else `main`, else
   `master`; the local branch of that name is used when it exists, else
   `refs/remotes/origin/<name>`;
3. the run's start commit (`SERVO_FREEZE_START`, which both loop drivers set
   from their recorded `start_head`);
4. the working tree, never silently.

A configured base replaces layer 2, not layer 3. Layer 2 is computed from the
start commit because, with the default branch checked out, `merge-base HEAD
<default>` is `HEAD`, and a runner's commit would become its own anchor
(ADR-0054 constraint 2); computed from the start commit, it is that commit or an
ancestor of it. No network call in the score path. Every result names its
anchor: `freeze_anchor: {kind: base, ref, source}` or `{kind: worktree,
reason}`. `kind: base` means a commit from any of layers 1–3; `source` is
`configured`, `merge_base` or `start_commit`. A `start_commit` or worktree
stamp also carries `reason`, saying why layer 2 was not used. A `merge_base`
stamp computed from `HEAD` that is `HEAD` itself carries `reason:
merge_base_is_head` and prints a stderr line: it is not counted as a full
layer-2 anchor.

**What this means for the workflow.** The first copy found is authoritative,
and a merge-base copy wins over the start commit's. To loop on a branch against
an anchored oracle:

1. Plan, install and approve the oracle, and **commit the approval on the local
   default branch** before branching (in practice, land the spec and its
   approved oracle before the implementation branch). No push is needed; a CI
   checkout with no local default branch reads `origin/<name>`, so there it
   means push and fetch. A loop run on the default branch itself is anchored to
   its start commit. Or
2. commit it on the branch before the run starts. Edits during the run are then
   refused against the start commit; earlier branch commits are not checked.
   Or
3. pass `--freeze-base <ref>` naming a reviewed commit that carries the
   approval. The choice is recorded in every result, so it is visible in review.

An oracle that was never committed still runs, anchored to the worktree, and
says so on stderr and in its evidence. An approved oracle on the base that the
branch has modified is refused.

**Non-goals.**
- A sandbox. In a fresh loop run no git write makes the run's own content the
  expected value (layers 2 and 3 are the start commit or its ancestors); a
  resumed loop is bypassed by a new commit plus an edit to its `state.json`; a
  caller with no start commit, by a commit on the default branch (stamped
  `merge_base_is_head` when it is `HEAD`). The runner is told not to commit or
  push (`agents/runner.md:92`), and a ref write shows in the reflog. It is not
  prevented.
- Changing *what* is hashed (ADR-0022, ADR-0005 clause 2 stay as they are).
- Untracked `.servo/` copies (installed `score.py` / `fidelity_eval.py`,
  `install.json`, `required-policy.json`): no base copy exists; they stay
  tripwire-only and are named as the residual in `docs/architecture.md`.
- Version skew of the referenced, unvendored `checks.py`
  (`docs/refinement-todo.md:719`: "a subsequent servo plugin upgrade that changes
  `checks.py`'s behavior silently changes what an *already-approved* oracle
  runs"). Plugin files have no base copy; that entry stays open. A *vendored*
  `checks.py` is tracked and does get anchored (045-01).
- Test files the checks invoke. They are code under change, not gating config;
  required mode already pins them through `assertion_closure`
  (`skills/quality-gate/required_runtime.py:342-365`).
- Binding evaluation evidence to commits — that is
  [spec 046](../046-commit-bound-eval-evidence/spec.md), which records this
  spec's `freeze_anchor` when present.

## Assumptions

<!-- Spec 064-02 / ADR-0020 — grounding-by-probe (risk-gated). -->

- **Probed 2026-11-21 (code read):** the spec-oracle approval record lives
  inside the `checks.json` it protects (`skills/spec-oracle/oracle_overlay.py:508-522`);
  `freeze_violation` reads its expected values from that same file
  (`skills/spec-oracle/checks.py:929-970`); the spliced fragment carries
  `--enforce-freeze` as plain text (`oracle_overlay.py:79-92`); nothing pins
  `oracle.sh` on the ordinary path (`skills/agent-loop/loop.py:1872` only checks
  it exists; `skills/quality-gate/gate.py` hashes nothing); eval-authoring
  freezes a tracked copy under `<spec_dir>/eval/` and copies it into the
  git-ignored `.servo/<component>/` without recording where it came from
  (`skills/eval-authoring/eval_authoring.py:1375-1381`, `:1404-1446`); the
  design-eval and content-fidelity presets keep their frozen config only under
  `.servo/` (`skills/design-eval/design_eval.py:82`,
  `skills/content-fidelity/content_fidelity.py:69-70`).
- **Probed 2026-11-21 (git 2.43, scratch repo):** `git show <rev>:./<path>`
  reads a repo-relative path from a subdirectory target and from a linked
  worktree. A missing path and an unknown rev both exit 128, so the resolver
  verifies the rev before testing the path.
- **Probed 2026-12-21 (code read):** both loop drivers refuse a fresh run on
  dirty tracked files, then record `start_head` (`skills/agent-loop/loop.py:4442-4455`,
  `:4501`; goal driver `:5396-5403`, `:5452`); the dirty check ignores untracked
  files (`:2068-2097`); a resume keeps the persisted value (`:4496-4500`). Both
  drivers' gate calls go through `_invoke_gate` (`:3776`; `:4866`, `:5644`).
  The meta-judge (`templates/meta-judge.sh.template:55`) and heartbeat's
  `_run_gate_json` (`skills/heartbeat/heartbeat.py:1707`, reused by campaign)
  have no start commit. The loop has no branch precondition (`:4442-4501`
  checks only for a dirty tree), so it may run on the default branch.
- **Probed 2026-12-21 (git 2.43, scratch repo):** with `main` checked out,
  `git merge-base HEAD main` after a commit is that commit, while
  `git merge-base <start> main` stays at the start commit. On a branch, both
  stay at the fork point after a commit on the branch; after a merge of an
  advanced `main`, only `merge-base <start> main` stays there. 045-01 AC1's
  layer 2 relies on this.
- **Unverified:** targets resolve a default branch from local refs.
  `skills/heartbeat/heartbeat.py:471-473` records that `origin/HEAD` is unset on
  many clones; `main`/`master`, local branch first, covers the common case, and
  anything else falls to the start commit or the worktree, visibly.
- **Unverified (ADR-0054's load-bearing assumption):** approved oracles exist on
  the default branch before branch runs score them. Overlays are per slice
  (`docs/architecture.md:262`), so a slice planned on its own branch lands on
  layer 3 or the worktree unless its oracle is landed first. Observed through
  the stamps this spec writes: count `freeze_anchor.source` / `reason` over the
  spec-oracle ledger rows (045-01 AC4), the eval ledger records (045-03 AC3–AC4)
  and the gate ledger spec 046-02 writes; `merge_base` stamps with reason
  `merge_base_is_head` are counted apart, by caller, not as layer 2. ADR-0054
  kill criterion 1 reads that count.
- **Unverified:** `merge_base_is_head` is a coarse signal: it also fires when
  no commit was made (a fresh branch, heartbeat's dispatch worktree) and misses
  a commit that reaches the branch through a merge. It is read only as "not a
  full layer-2 anchor" (ADR-0054 Assumptions).
- **Unverified:** CI checkouts that run servo fetch the base commit. A depth-1
  clone has no merge-base: it falls to the start commit when a loop runs there,
  else to the worktree; 045-01's stderr line makes either visible.

## Decomposition

SPIDR (Spike / Paths / Interfaces / Data / Rules — see the jig glossary):

- **Spike:** none needed. The git mechanics were probed (Assumptions) and the
  decision is ADR-0054's.
- **Interfaces** (the split axis): one slice per place a freeze is verified —
  `checks.py --enforce-freeze` (045-01), the gate and its unattended callers
  (045-02), the shared eval harness `validate_freeze` (045-03).
- **Paths** (inside each slice): copy at the anchor present and matching /
  present and differing / present but not approved / absent at the merge-base
  but present at the start commit / committed by the runner during the run /
  merge-base equal to `HEAD` with no start commit / absent at every layer / no
  anchor at all.
- **Data:** tracked artifacts are anchored; untracked `.servo/` copies are
  stamped and named as the residual.
- **Rules:** the first copy found is authoritative; layer 2 is computed from
  the start commit when there is one, and its copy wins over the start
  commit's; every fallback is explicit and recorded.

**Anti-horizontal-phasing.** 045-01 alone stops a branch or a loop run from
relaxing an approved spec-oracle and rewriting its hash. 045-02 alone stops a run
from editing its own `oracle.sh`, and closes the `--enforce-freeze` deletion
bypass that 045-01 leaves open. 045-03 alone does the same for judged eval
definitions. Each ships a refusal a user can observe.

## Slices

- [045-01 — spec-oracle-base-anchor](slice-01-spec-oracle-base-anchor.md) — layered anchor resolver (layer 2 computed from the start commit when there is one) + spec-oracle freeze reads its approval record from the anchor copy; the loop passes its start commit; explicit start-commit / `merge_base_is_head` / worktree stamps.
- [045-02 — oracle-sh-base-anchor](slice-02-oracle-sh-base-anchor.md) — unattended gate calls refuse an `oracle.sh` that differs from its anchor copy; threshold source recorded.
- [045-03 — eval-freeze-base-anchor](slice-03-eval-freeze-base-anchor.md) — eval-authoring definitions anchored to their tracked anchor copy; presets stamped worktree-anchored.
