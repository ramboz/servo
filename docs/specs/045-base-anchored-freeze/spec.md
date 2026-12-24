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

- **045-01** — on unattended scoring, servo's own gate checks each spec-oracle
  component against the approval record in the anchor's copy of its
  `checks.json`, rather than leaving it to the `checks.py` the block names,
  whose path is the plugin install's, keyed by version. It also introduces the
  layered anchor resolver the other two slices reuse, `gate.py --freeze-anchor
  base` (and the meta-judge's `stamp`, which records what it would refuse and
  never refuses) and the unattended callers that pass it, and has the loop
  drivers hand it their start commit and pin servo's own scoring code for
  the run (045-01 AC11, the one list of that code).
- **045-02** — unattended scoring refuses an `oracle.sh` that differs from its
  anchor copies, region by region: each component's SEED block and COMPONENTS
  entry at the commit that anchors that component's own definition (else
  where a block of its name is), the rest at the first layer with a copy; a
  component no layer holds is stamped worktree-anchored instead, unless a loop
  run added it. That pins the threshold default, component weights and list,
  and the spliced score functions (including the freeze flag itself).
- **045-03** — eval-authoring components' `validate_freeze` reads its frozen
  definition from the anchor copy of the tracked spec-dir config, and each
  component's block pins the untracked runtime that runs it by its judge-code
  hash (ADR-0053); preset evals with no tracked definition are stamped as
  worktree-anchored.

Each slice also re-hashes its files once the oracle exits (045-01 AC10,
045-02 AC8, 045-03 AC8): the change's own tests run inside the oracle and can
rewrite a component's files mid-run. A write left in place is refused
(`oracle_modified_during_run`); one undone before then is a stated residual.

**Anchor resolution (all slices)** (ADR-0054 constraint 2). Per artifact (for
`oracle.sh`, per region: 045-02), the first of these whose tree has a copy of
it:

1. a configured base (`SERVO_FREEZE_BASE`, or `loop.py --freeze-base`); one
   that does not resolve is an error;
2. the merge-base of the default branch with the run's start commit when there
   is one (resolved once at run start, `SERVO_FREEZE_MERGE_BASE`), else with
   `HEAD`. The name is the target of `refs/remotes/origin/HEAD` when set (minus
   `origin/`), else `main`, else `master`. The merge-base is taken with both
   `refs/heads/<name>` and `refs/remotes/origin/<name>`, whichever exist, and
   the later of the two is used (the local one on a tie), so a local branch
   behind its remote does not hold the anchor back and an unpushed local
   approval still counts; when neither contains the other, layer 2 is not used
   (`default_ref_diverged`);
3. the run's start commit (`SERVO_FREEZE_START`, which both loop drivers set
   from their recorded `start_head`);
4. the working tree, never silently.

A configured base replaces layer 2, not layer 3. Layer 2 is computed from the
start commit because, with the default branch checked out, `merge-base HEAD
<default>` is `HEAD`, and a runner's commit would become its own anchor
(ADR-0054 constraint 2); computed from the start commit, it is that commit or an
ancestor of it; resolved at run start, it ignores later moves of the default
ref. No network call in the score path; every git read passes
`--no-replace-objects` and a `GIT_GRAFT_FILE` that does not exist. Every
result names its anchor: `freeze_anchor: {kind: base, ref, source}` or `{kind:
worktree, reason}`, plus `caller` (`loop`, `heartbeat`, `meta_judge`,
`campaign` or `gate`, passed by whoever calls the resolver), so kill
criterion 1 can count by caller. `kind: base` means a commit from any of layers 1–3;
`source` is `configured`, `merge_base` or `start_commit`. A `start_commit` or worktree
stamp also carries `reason`, saying why layer 2 was not used. Every stamp
carries `default_ref` (the ref whose merge-base won) and `local_behind_remote`
(the local branch lacks commits its remote has), `null` where unknown, so a
stale local branch is not read as an oracle that was never landed. A `merge_base`
stamp computed from `HEAD` that is `HEAD` itself carries `reason:
merge_base_is_head` and prints a stderr line: it is not counted as a full
layer-2 anchor.

**What this means for the workflow.** The first copy found is authoritative,
and a merge-base copy wins over the start commit's. To loop on a branch against
an anchored oracle:

1. Plan, install and approve the oracle, and **commit the approval on the
   default branch** before branching from it (in practice, land the spec and
   its approved oracle before the implementation branch). Either default ref
   counts if the branch contains the commit: no push is needed, and a CI
   checkout with no local default branch reads `origin/<name>`, so there it
   means push and fetch. A loop run on the default branch itself is anchored to
   its start commit. Or
2. commit it on the branch before the run starts. Edits during the run are then
   refused against the start commit, its block in `oracle.sh` included
   (045-02); earlier branch commits are not checked. This needs a start
   commit, so it works for loop runs: heartbeat and the meta-judge score a
   component committed only on the branch stamped `kind: worktree`
   (`no_base_copy`; ADR-0054 constraint 5). Or
3. pass `--freeze-base <ref>` naming a reviewed commit that carries the
   approval. The choice is recorded in every result, so it is visible in review.

An oracle, or a component, that no layer holds still runs, anchored to the
worktree, and says so on stderr and in its evidence; only a loop refuses one
its run added. An approved oracle on the base that the branch has modified is
refused, and so is a branch change to `oracle.sh`'s skeleton (threshold
default, driver) or to a landed baseline or preset block: land it on the
default branch first, or configure the base. A servo upgrade, or a
reinstall on another machine or in CI, is not an oracle change outside
required mode (045-01 AC9).

**Non-goals.**
- A sandbox. In a fresh loop run no commit, ref move, replace ref or graft
  changes the expected value (every layer is fixed at run start), but a direct
  write under `.git/` can (an overwritten object file is served unchecked); a
  resumed loop is bypassed by a new commit plus an edit to its `state.json`; a
  caller with no start commit, by a commit on the default branch (stamped
  `merge_base_is_head` when it is `HEAD`) or by moving the default ref back to
  an ancestor with a weaker approval (a rollback); servo's plugin code edited
  or added to before a loop starts or resumes, or before the gate starts for
  another caller (045-01 AC11); a `checks.py` block, run without `-I`, loads
  a module planted beside a vendored copy, bytecode in the install's
  `__pycache__` or a user site-packages hook; a test the oracle runs can
  rewrite a file the post-check covers and restore it first (ADR-0054
  constraint 6). The runner is told not to commit or push, nor edit servo's
  files (`agents/runner.md:92`, `:97`); only a branch or `HEAD` moved through
  git shows in the reflog. It is not prevented.
- Changing *what* is hashed (ADR-0022, ADR-0005 clause 2 stay as they are),
  beyond reading a referenced engine path as a placeholder (045-01 AC9).
- Other untracked `.servo/` copies (preset configs and runtimes,
  `install.json`, `required-policy.json`): no base copy exists; they stay
  tripwire-only and are named as the residual in `docs/architecture.md`. An
  eval-authoring runtime is pinned through its block instead (045-03 AC6).
- Version skew of the referenced, unvendored `checks.py`
  (`docs/refinement-todo.md:719`: "a subsequent servo plugin upgrade that changes
  `checks.py`'s behavior silently changes what an *already-approved* oracle
  runs"). The anchored freeze runs in the gate's servo (045-01), but the checks
  run in the `checks.py` the block names; that entry stays open. A *vendored*
  `checks.py` is tracked and does get anchored (045-01).
- The files a `command`-family check or baseline component runs (tests, test
  config, package scripts, verifier scripts). They are code under change, not
  gating config, and stay unpinned on the ordinary path; required mode already
  pins them through `assertion_closure`
  (`skills/quality-gate/required_runtime.py:342-365`). An anchored
  `freeze_anchor` stamp says nothing about them.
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
  have no start commit; the meta-judge fails open on any gate env-error
  (`templates/meta-judge.sh.template:90-97`), and heartbeat's preflight
  dispatches nothing on one (`skills/heartbeat/heartbeat.py:1755-1765`,
  `:2786-2806`). The loop has no branch precondition (`:4442-4501`
  checks only for a dirty tree), so it may run on the default branch. The loop
  driver and heartbeat run servo's own `gate.py` (`loop.py:411`,
  `heartbeat.py:317`); the goal driver's final gate and the meta-judge run the
  untracked copy vendored into the target (`loop.py:5409`, `:5644`;
  `docs/specs/003-agent-loop/slice-07-portable-guardrails.md:125`). The runner
  can write servo's plugin install (servo's own fix hint grants it Bash and
  Edit/Write, `loop.py:327-334`; Copilot runs `--allow-all-tools`, `:2931`),
  and `_invoke_gate` starts `gate.py` afresh on every call (`:3805`), so an
  edit between iterations is what scores the next one; and (probed
  2026-12-24, Python 3.13, scratch plugin copy) a `json.py` planted beside
  `gate.py` loads unless the gate runs `-I`, under which it scores as usual.
  045-01 AC11 relies on this.
- **Probed 2026-12-21 (git 2.43, scratch repo):** with `main` checked out,
  `git merge-base HEAD main` after a commit is that commit, while
  `git merge-base <start> main` stays at the start commit. On a branch, both
  stay at the fork point after a commit on the branch; after a merge of an
  advanced `main`, only `merge-base <start> main` stays there. 045-01 AC1's
  layer 2 relies on this.
- **Probed 2026-12-22 (git 2.43, scratch repo with a bare `origin`):** with
  local `main` behind `origin/main` and the branch cut from `origin/main`, the
  merge-base with `origin/main` is the later one; with local `main` ahead by
  an unpushed commit the branch holds, the local one is, also when
  `origin/main` has moved on separately; the two merge-bases are incomparable
  only once the branch has merged both diverged tips. 045-01 AC1's two-ref
  rule relies on this.
- **Probed 2026-12-22 (git 2.43, scratch repo):** `git show`/`cat-file` serve a
  `git replace` substitute and `git replace --graft` moves `merge-base` unless
  `--no-replace-objects` is passed; a legacy `.git/info/grafts` needs a
  `GIT_GRAFT_FILE` that does not exist. Replace refs and `git commit-tree`
  commits leave no reflog entry; an overwritten loose object is served as-is
  (only `git fsck` notices). 045-01 AC6 relies on this.
- **Probed 2026-12-22 (scratch target, `oracle_overlay.install`):** an install
  adds one SEED block, byte-equal to the overlay's `oracle.sh.fragment` and
  naming its `checks.json`, and one COMPONENTS entry; every other non-blank
  line is left alone, and a reinstall with a new weight changes only the
  entry. eval-authoring uses the same splice helpers
  (`skills/_common/fidelity_eval.py:379-409`, code read). 045-02 AC1 relies on
  this.
- **Probed 2026-12-22 (code read):** a referenced spec-oracle block runs
  `python3 "<absolute path>/checks.py"`, the installing plugin's own copy
  (`skills/spec-oracle/oracle_overlay.py:85`, `:97`, `:148-149`;
  `docs/architecture.md:157-158`), and that is the block's only absolute text
  (`:79-92`) unless the spec dir lies outside the target, when the oracle dir
  is written absolute too (`:216-221`) and compares as written; eval-authoring
  and preset blocks run `.servo/` paths
  (`skills/eval-authoring/eval_authoring.py:1333`). Recorded plugin paths carry
  the version (`~/.claude/plugins/cache/jig/jig/2.7.0/…`, jig
  `docs/bugs/012-decisions-no-template-backfill.md:141`; Codex
  `~/.codex/plugins/cache/jig/jig/2.0.0-rc.2/…`, jig
  `docs/decisions/reviews/adr-0027-frame-critique.md:7`). `gate.py` runs
  `oracle.sh` as a subprocess (`skills/quality-gate/gate.py:185-206`), so it
  sees nothing `checks.py` decides except the component's score. 045-01 AC2,
  AC4 and AC9 rely on this.
- **Probed 2026-12-23 (bash 5.2, `oracle.sh` built from the template):** a
  component's code written in place over the closing lines
  (`templates/oracle.sh.template:91-93`) runs after every component, so it can
  print a passing composite for a failing score; left in place, the file
  differs when the oracle exits; it can also restore the original bytes first.
  Scoring itself writes only ledgers (`skills/spec-oracle/checks.py:1074`,
  `skills/_common/fidelity_eval.py:365`; code read), which no post-check
  hashes. 045-01 AC10, 045-02 AC8 and 045-03 AC8 rely on this.
- **Probed 2026-12-22 (Python 3.13, scratch target):** an installed
  eval-authoring `score.py` loads a planted `.servo/_common/fidelity_eval.py`
  over its own copy (`skills/eval-authoring/score.py:132`); a planted `json.py`
  beside it is imported unless run `-I`; a planted `.pyc` with the source's
  mtime and size runs instead of the source unless `-X pycache_prefix` names a
  path that cannot exist. Otherwise it imports only the standard library.
  045-03 AC6 relies on this.
- **Unverified:** targets resolve a default branch from local refs.
  `skills/heartbeat/heartbeat.py:471-473` records that `origin/HEAD` is unset on
  many clones; `main`/`master` covers the common case, and anything else falls
  to the start commit or the worktree, visibly.
- **Cited, not probed:** a target's local default branch often lags
  `origin/<name>` where jig drives landing: `land.py --mode pr` never touches
  local `main` and direct mode syncs it best-effort (jig
  `skills/slice-land/land.py:40-52`), a stale local `main` already caused a
  landing bug (`:1229-1235`), reservations land on `origin/main` from a
  detached worktree (jig `docs/decisions/adr-0015-worktree-aware-reservation.md:132`),
  and the session-start `git fetch` refreshes only the remote-tracking ref
  (jig `docs/decisions/adr-0048-session-git-freshness-fetch-and-nudge.md:108`).
  Hence 045-01 AC1 reads both refs, and `local_behind_remote` separates the
  rest.
- **Unverified (ADR-0054's load-bearing assumption):** approved oracles exist on
  the default branch before branch runs score them. Overlays are per slice
  (`docs/architecture.md:262`), and the documented flow has no land step
  between approve and run (`skills/spec-oracle/SKILL.md:84-94`), so a slice
  planned on its own branch lands on layer 3 in a loop, else on the worktree
  (stamped, not refused: 045-02 AC1), unless its oracle is landed first.
  Counted by spec 046-02's `gate.py evidence --summary` over the gate ledgers
  of the target and of the dispatch and campaign worktrees nested in its
  `.servo/`: rows by `caller` and by each stamp's (045-01 AC4, 045-02 AC2–AC3)
  `source` or `kind`, `reason` and `local_behind_remote`, so
  `merge_base_is_head`, `default_ref_diverged` and a local `default_ref`
  behind its remote count apart, not as layer 2; refusals (045-01 AC2, 045-02
  AC1) by reason and region, with post-check refusals
  (`oracle_modified_during_run`, 045-01 AC10) and the meta-judge's
  `unenforced` records (045-01 AC8) apart. ADR-0054 kill criterion 1 reads
  that count once 046-02 is built, on the first target where a caller logs 20
  unattended evaluations; 045 does not wait for 046. The ledger is
  runner-writable, so the counts describe honest use, not tampering.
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
  the gate's spec-oracle check and its unattended callers (045-01), the gate's
  `oracle.sh` check (045-02), the shared eval harness `validate_freeze`
  (045-03).
- **Paths** (inside each slice): copy at the anchor present and matching /
  present and differing / present but not approved / absent at the merge-base
  but present at the start commit (for `oracle.sh`: one component's block) /
  a component no layer holds, with and without a start commit /
  committed by the runner during the run / default ref moved back during the
  run / local default branch behind, ahead of or diverged from its remote /
  merge-base equal to `HEAD` with no start commit / absent at every
  layer / no anchor at all; for a spec-oracle block, an engine path from
  another install; for an eval, its installed runtime edited or shadowed; an
  anchored file rewritten while the oracle runs, left in place or restored;
  for a loop, servo's own scoring code edited between iterations.
- **Data:** tracked artifacts are anchored; an eval-authoring runtime is pinned
  by hash from its anchored block; other untracked `.servo/` copies are stamped
  and named as the residual.
- **Rules:** the first copy found is authoritative; layer 2 is the later
  merge-base with either default ref, computed from the start commit when
  there is one, and its copy wins over the start commit's; `oracle.sh` is
  compared region by region; a copy that differs is refused, no copy is
  stamped; every fallback is explicit and recorded.

**Anti-horizontal-phasing.** 045-01 alone stops a branch or a loop run scored
unattended from relaxing an approved spec-oracle and rewriting its hash,
whichever servo installed its block, and a loop run from editing servo's
checker instead. 045-02 alone stops a run
from editing its own `oracle.sh`, and closes the bypass 045-01 leaves open: a
block edited to score without the engine. 045-03 alone does the same for judged
eval-authoring definitions and the runtime that scores them. Each ships a
refusal a user can observe, and a post-check that refuses an edit its tests
make mid-run and leave in place.

## Slices

- [045-01 — spec-oracle-base-anchor](slice-01-spec-oracle-base-anchor.md) — layered anchor resolver (layer 2 from both default refs, computed from the start commit, once at run start, when there is one) + the gate checks each spec-oracle component against the anchor copy's approval record (engine path read as a placeholder); unattended callers pass `--freeze-anchor base` and the loop its start commit; explicit start-commit / `merge_base_is_head` / worktree stamps; the meta-judge stamp-only; anchored files re-hashed once the oracle exits; the loop pins servo's scoring code from run start.
- [045-02 — oracle-sh-base-anchor](slice-02-oracle-sh-base-anchor.md) — unattended gate calls refuse an `oracle.sh` region that differs from its anchor copy (component blocks where their definition or block is, the skeleton at the first layer); a component no layer holds is stamped, not refused, unless a loop run added it; refusals carry the region; threshold source recorded.
- [045-03 — eval-freeze-base-anchor](slice-03-eval-freeze-base-anchor.md) — eval-authoring definitions anchored to their tracked anchor copy, and their installed runtime pinned by its block's judge-code hash; presets stamped worktree-anchored.
