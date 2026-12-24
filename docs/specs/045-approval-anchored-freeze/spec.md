---
status: DRAFT
skill: spec-oracle
use_cases: []
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on first use and link the term to docs/memory/glossary.md (or jig's lexicon). See docs/workflow.md "Self-defining vocabulary". -->

# Spec 045: Approval-anchored freeze

> Implements [ADR-0054](../../decisions/adr-0054-approval-anchored-freeze.md)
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

This spec moves the **expected values** to the oracle's **approval commit**:
the command that completes an approval (`approve`; in required mode, the
`install --enable-required` after it) commits the approved oracle on the
current branch and points a git ref, `refs/servo/approved/<component>`, at
that commit (ADR-0054 constraint 2). It covers every tracked gating artifact,
in three slices:

- **045-01** — `spec-oracle approve` (in required mode, `install
  --enable-required`) makes the commit and the ref, and on unattended scoring
  servo's own gate checks each spec-oracle component against the approval
  record in the anchor's copy of its `checks.json`, rather than leaving it to
  the `checks.py` the block names, whose path is the plugin install's, keyed by
  version. It also introduces the anchor resolver the other two slices reuse,
  `gate.py --freeze-anchor base` (and the meta-judge's `stamp`, which records
  what it would refuse and never refuses) and the unattended callers that pass
  it, and has the loop drivers read the refs once at run start and pin servo's
  own scoring code for the run (045-01 AC11, the one list of that code).
- **045-02** — unattended scoring refuses an `oracle.sh` that differs from its
  anchor copies, region by region: each component's SEED block and COMPONENTS
  entry at its own approval commit, the rest (blocks that name no definition
  included) at a configured base that holds it, else at the commit
  `refs/servo/approved/_skeleton` names, which only an approval that accepts a
  skeleton change (or a clone's first) moves; a component with no anchor is
  stamped worktree-anchored instead, and a loop refuses any change to
  `oracle.sh` during its run. That pins the threshold default, component weights
  and list, and the spliced score functions (including the freeze flag itself).
- **045-03** — eval-authoring components' `validate_freeze` reads its frozen
  definition from the anchor copy of the tracked spec-dir config, whose
  `emit --target` writes the ref, and each component's block pins the
  untracked runtime that runs it by its judge-code hash (ADR-0053); preset
  evals with no tracked definition are stamped as worktree-anchored.

Each slice also re-hashes its files once the oracle exits (045-01 AC10,
045-02 AC8, 045-03 AC8): the change's own tests run inside the oracle and can
rewrite a component's files mid-run. A write left in place is refused
(`oracle_modified_during_run`); one undone before then is a stated residual.

**Anchor resolution (all slices)** (ADR-0054 constraint 2). Per component
(for `oracle.sh`, per region: 045-02), the first of:

1. a configured base (`SERVO_FREEZE_BASE`, or `loop.py --freeze-base`) that
   holds the component's copy; one that does not resolve is an error;
2. the component's approval commit, named by `refs/servo/approved/<component>`
   (for the skeleton, `refs/servo/approved/_skeleton`: 045-02), in `HEAD`'s
   history or not (one that is not is stamped `approval_off_history`);
3. the working tree, never silently.

The working tree's and `HEAD`'s copies must match the anchor's, by blob id (an
engine path read as a placeholder, 045-01 AC9; `oracle.sh` by region, 045-02):
content refuses, history stamps. The loop drivers read the refs once at run
start and pass them to every gate call from memory (`SERVO_FREEZE_APPROVALS`),
so no ref move or commit during the run changes the anchor; heartbeat, campaign
re-checks and the meta-judge read them on each call, from dispatch and campaign
worktrees too (linked worktrees share `refs/`). The ref sits outside tracked
files, so it is a deliberateness gate, and refs under `refs/servo/` are neither
pushed nor cloned unless named: anchoring holds only in clones that hold the
ref, so the completing command prints the push and fetch that share it and
pushes nothing itself (045-01 AC3; Non-goals). No network call in the score
path; every git read passes `--no-replace-objects`. Every result names its
anchor: `freeze_anchor: {kind: base, ref, source, reason?}` (`source` is
`configured` or `approval`; `reason` only `approval_off_history`) or
`{kind: worktree, reason}`, plus `caller` (`loop`, `heartbeat`, `meta_judge`,
`campaign` or `gate`, passed by whoever calls the resolver), so kill criterion
1 can count by caller.

**What this means for the workflow.** The approval commit is authoritative.
To score an oracle anchored:

1. plan, install and approve it, as the documented flow already does
   (`skills/spec-oracle/SKILL.md:84-98`), or in required mode generate,
   approve and `install --enable-required` (`:206`); the last step now makes
   the commit and the ref, on whatever branch is checked out, as the user
   would commit (hooks and signing apply), and prints the push and fetch that
   share the ref with teammates and schedulers (045-01 AC3). Then
2. re-approve after any change to its content, its `oracle.sh` regions included:
   until then the component is refused. An approval anchors only the block it
   checked against its fragment and the other `oracle.sh` changes it shows and
   the user accepts with `--accept-oracle-sh` (045-01 AC3, 045-02 AC9); a
   skeleton change accepted on one branch refuses the others until they merge
   it. A rebase, amend or squash merge that keeps the content needs none, and a
   slice transition needs no re-plan: `approve` compares parsed ACs, not the
   slice's bytes (ADR-0022; 045-01 AC3). Or
3. pass `--freeze-base <ref>` naming a reviewed commit that carries the
   approval (in CI, the pull request's base); a component it lacks, such as
   one the branch adds, falls back to its approval ref when that is fetched.
   The choice is recorded in every result, so it is visible in review.

An oracle, or a component, with no anchor still runs, anchored to the
worktree, and says so on stderr and in its evidence; only a loop refuses a
change to `oracle.sh` made during its run. A servo upgrade, or a reinstall on
another machine or in CI, is not an oracle change outside required mode
(045-01 AC9).

**Non-goals.**
- A sandbox. In a fresh loop run no commit, rebase, ref move or replace ref
  changes the expected value (the loop holds its anchors from run start), but a
  direct write under `.git/` can (an overwritten object file is served
  unchecked); so can an approval ref re-pointed with `git update-ref` or a
  re-run `approve` before a loop starts or resumes, or at any time for a caller
  that reads the refs per call; servo's plugin code edited or added to before a
  loop starts or resumes, or before the gate starts for another caller (045-01
  AC11); a `checks.py` block, run without `-I`, loads a module planted beside a
  vendored copy, bytecode in the install's `__pycache__` or a user
  site-packages hook; a test the oracle runs can rewrite a file the post-check
  covers and restore it first (ADR-0054 constraint 6). The runner is told not
  to commit or push, nor edit servo's files (`agents/runner.md:92`, `:97`);
  each ref keeps a reflog from its first write. It is not prevented.
- Changing *what* is hashed (ADR-0022, ADR-0005 clause 2 stay as they are),
  beyond reading a referenced engine path as a placeholder (045-01 AC9) and
  comparing anchored files by blob id with the approval copy (045-01 AC2).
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
- Sharing refs automatically. Refs are shared on request (ADR-0054 Open
  questions): a clone that fetches none scores worktree-anchored outside a
  configured base; teammates and schedulers run the printed fetch of the
  `+refs/servo/*:refs/servo/*` the approver pushed, and heartbeat's Actions
  and Routine recipes (`skills/heartbeat/SKILL.md:521-559`) add it at build
  time (045-01 AC7). Nothing pushes or fetches on its own. A `/goal` Routine
  with no local driver stays unanchored: its verdict is the vendored gate its
  agent runs (045-01 AC8; ADR-0054 constraint 6).
- Moving run output (`ledger.jsonl`, `runs/`) under `.servo/`, where ADR-0023
  puts it. It stays beside the artifacts, never committed (045-01 AC3); the
  move is a follow-up (045-01 DoD).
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
  run once per call, with no run to hold state; the meta-judge fails open on
  any gate env-error (`templates/meta-judge.sh.template:90-97`), and
  heartbeat's preflight dispatches nothing on one
  (`skills/heartbeat/heartbeat.py:1755-1765`, `:2786-2806`). The loop driver
  and heartbeat run servo's own `gate.py` (`loop.py:411`,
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
- **Probed 2026-12-24 (git 2.43, scratch repo with a bare `origin`):** a ref
  `refs/servo/approved/<name>` written in the repository is read in a linked
  worktree made by `git worktree add`, as heartbeat's dispatch and campaign
  worktrees are (`skills/heartbeat/heartbeat.py:1839`,
  `skills/heartbeat/campaign.py:1773`), and one written there is read in the
  repository (git-worktree(1), REFS: only `refs/bisect`, `refs/worktree` and
  `refs/rewritten` are per worktree). `git push` of a branch and `git push
  --all` send no `refs/servo/` ref and `git clone`, `--depth 1` too, fetches
  none; `git reset --hard` keeps them; an explicit
  `'+refs/servo/*:refs/servo/*'` refspec pushes and fetches them (in a `--depth
  1` clone too, each approval copy then readable; exit 0 when origin has none).
  After `git rebase` onto an advanced `main`, and on `main` after a squash
  merge, `git merge-base --is-ancestor <approval> HEAD` fails though the files
  are unchanged: `git rev-parse <approval>:<path>` equals `HEAD`'s blob and
  `git hash-object` of the working-tree file, and once the branch is deleted
  and `git gc --prune=now` runs the ref still serves the commit and its copy.
  `update-ref --create-reflog` starts the ref's reflog and
  a later plain `update-ref` appends to it; a ref made without it has none
  (`core.logAllRefUpdates=true` logs only branches, remotes, notes and `HEAD`),
  and `update-ref -d` then recreation leaves none. The loop writes no
  `oracle.sh` (`skills/agent-loop/loop.py:1872` only checks it exists; code
  read), and the `/goal` prompt a Routine runs calls the vendored gate with no
  `--freeze-anchor` (`skills/agent-loop/loop.py:5111`, `:5734-5750`; code
  read). 045-01 AC1, AC3 and AC6 and 045-02 AC1 rely on this.
- **Probed 2026-12-22 (git 2.43, scratch repo):** `git show`/`cat-file` serve a
  `git replace` substitute unless `--no-replace-objects` is passed; a graft
  (`git replace --graft`, `.git/info/grafts`) changes only ancestry, which
  decides only a stamp (045-01 AC1). Replace refs and `git commit-tree` commits
  leave no reflog entry; an overwritten loose object is served as-is (only `git
  fsck` notices). 045-01 AC6 relies on this.
- **Probed 2026-12-24 (git 2.43, scratch repo):** with `git commit -- <paths>`,
  a `pre-commit` hook that rewrites and stages a listed file commits the hook's
  bytes and leaves other dirty files uncommitted; a hook that exits 1, or a
  signer that cannot run (`gpg failed to sign the data`), fails the commit and
  makes none; on a detached `HEAD` the commit succeeds on no branch; during a
  merge a partial commit is refused (`cannot do a partial commit during a
  merge`). 045-01 AC3 relies on this.
- **Probed 2026-12-24 (git 2.43, scratch repo; code read):** `git commit --
  <paths>` naming a never-committed overlay fails (`pathspec … did not match
  any file(s) known to git`); `git add -- <paths>` then `git commit --
  <paths>` commits only those paths, leaves other staged and unstaged changes
  as they were and `ledger.jsonl` and `runs/` untracked, on a re-approval
  after a scored run too; `git add --dry-run -- <path>` exits 1 on an ignored
  path, tracked or not, staging nothing. The loops' dirty check skips
  untracked entries (`skills/agent-loop/loop.py:2093-2094`): on that repository
  after another scored run `_dirty_tree_paths` finds nothing, and it lists
  `ledger.jsonl` once that is tracked. Scoring writes run output into the
  overlay (`skills/spec-oracle/oracle_overlay.py:88`;
  `skills/quality-gate/required_runtime.py:594`, `runs/`), not under `.servo/`
  as ADR-0023 decided
  (`docs/decisions/adr-0023-colocate-durable-spec-oracle-artifacts.md:44-45`);
  an installed eval scores into `.servo/<component>/ledger.jsonl`
  (`skills/eval-authoring/score.py:622`, `:662`), and only `audit` appends to
  the definition's (`skills/eval-authoring/eval_authoring.py:1775`). 045-01
  AC3 and 045-03 AC1 rely on this.
- **Probed 2026-12-22 (scratch target, `oracle_overlay.install`):** an install
  adds one SEED block, byte-equal to the overlay's `oracle.sh.fragment` and
  naming its `checks.json`, and one COMPONENTS entry; every other non-blank
  line is left alone, and a reinstall with a new weight changes only the
  entry. eval-authoring uses the same splice helpers
  (`skills/_common/fidelity_eval.py:379-409`, code read). 045-01 AC3's block
  check and 045-02 AC1 and AC9 rely on this.
- **Probed 2026-12-24 (code read):** a plan carrying `required_policy`
  installs only through `install --enable-required`
  (`skills/spec-oracle/oracle_overlay.py:262-267`), which refuses without the
  `approved_required_binding` `approve` writes and validates it by hash
  (`:319-322`; `skills/quality-gate/required_runtime.py:457-485`), then writes
  `oracle.sh` as its prefix with the approved fragment spliced, unregenerated,
  plus `runtime.DRIVER`, replacing the canonical driver on first enable, and
  otherwise only git-ignored `.servo/` files (`oracle_overlay.py:368-393`);
  the `THRESHOLD` line `approve` binds (`:519`) stays in that prefix. A plain
  `install` regenerates the fragment and splices it (`:268-309`); `uninstall`
  removes a block and its entry, refusing a still-required one (`:411-421`);
  `emit --target` freezes, then splices
  (`skills/eval-authoring/eval_authoring.py:1439-1446`); the presets splice
  with no approval step (`skills/design-eval/design_eval.py:321-323`,
  `skills/content-fidelity/content_fidelity.py:175-177`), and a `--force`
  re-scaffold rewrites `oracle.sh` whole outside required mode
  (`skills/scaffold-init/scaffold.py:548-566`). No other servo code writes the
  target's `oracle.sh` (heartbeat copies it into a dispatch worktree,
  `skills/heartbeat/heartbeat.py:1851-1854`). 045-01 AC3 and 045-02 AC1 rely
  on this.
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
  Scoring itself writes only ledgers and required mode's `runs/`
  (`skills/spec-oracle/checks.py:1074`, `skills/_common/fidelity_eval.py:365`,
  `skills/quality-gate/required_runtime.py:594`; code read), which no
  post-check hashes. 045-01 AC10, 045-02 AC8 and 045-03 AC8 rely on this.
- **Probed 2026-12-22 (Python 3.13, scratch target):** an installed
  eval-authoring `score.py` loads a planted `.servo/_common/fidelity_eval.py`
  over its own copy (`skills/eval-authoring/score.py:132`); a planted `json.py`
  beside it is imported unless run `-I`; a planted `.pyc` with the source's
  mtime and size runs instead of the source unless `-X pycache_prefix` names a
  path that cannot exist. Otherwise it imports only the standard library.
  045-03 AC6 relies on this.
- **Probed 2026-12-24 (code read):** `approve` refuses when the slice file's
  sha256 differs from the plan's `source_hash`
  (`skills/spec-oracle/oracle_overlay.py:467-477`; `docs/architecture.md:276`),
  the raw check ADR-0022 dropped from the freeze but not from `approve`
  (`docs/decisions/adr-0022-freeze-against-parsed-acs.md:27-35`, `:39-44`);
  jig's `transition` rewrites `status:` and stamps or clears `claimed_by:`
  (jig `skills/spec-workflow/workflow.py:1457`, `:1811`); a re-plan rewrites
  `checks.json` and `plan.md` whole (`skills/spec-oracle/oracle_plan.py:588-589`),
  dropping the executable fields the documented flow adds by hand
  (`skills/spec-oracle/SKILL.md:79-82`); `extract_acs` yields each AC's `id`,
  `statement` and `source_line` (`oracle_plan.py:138-145`); `install
  --enable-required` and `emit` check no source
  (`skills/eval-authoring/eval_authoring.py:1404-1446`). 045-01 AC3 and AC9
  rely on this.
- **Unverified:** today's `extract_acs` yields a plan's ids and statements
  for an unchanged AC section, also when an earlier extractor wrote the plan
  (`PLANNER_VERSION` is still `0.1.0`, `oracle_plan.py:75`). Where it does
  not, `approve` refuses naming the AC: a re-plan, never a pass. 045-01 AC9's
  fixture probes a current plan; the first pre-045 overlay re-approved probes
  an older one.
- **Unverified (ADR-0054's load-bearing assumption):** unattended runs score
  each oracle in a clone that holds its ref (approved there or fetched). The
  documented flows complete approval before scoring
  (`skills/spec-oracle/SKILL.md:84-98`, `:206`) and the completing command
  prints the fetch; a fresh clone that fetches none is a non-goal. Counted by
  spec 046-02's `gate.py evidence --summary` over the gate ledgers of the
  target and of the dispatch and campaign worktrees nested in its `.servo/`:
  per `caller`, the distinct components carrying each stamp's (045-01 AC4,
  045-02 AC2–AC3) `source` or `kind` and `reason`, so `no_approval_ref` and
  `approval_off_history` count apart; refusals (045-01 AC1–AC2, 045-02 AC1) by
  reason and region, with post-check refusals (`oracle_modified_during_run`,
  045-01 AC10) and the meta-judge's `unenforced` records (045-01 AC8) apart;
  and the latest stamp of each component installed in `oracle.sh`. ADR-0054
  kill criterion 1 reads it once 046-02 is built, on the first target where a
  caller has scored 5 distinct components unattended (045 does not wait for
  046): an installed component still `no_approval_ref` at two successive reads
  falsifies it. The ledger is runner-writable, so the counts describe honest
  use, not tampering.
- **Unverified:** CI checkouts that run servo fetch the configured base
  commit; a missing one is an error (`freeze_base_invalid`), so it shows.
- **Unverified:** a skeleton change accepted on one branch is merged into the
  others before they score unattended; until then they refuse `region:
  "skeleton"` (045-02 AC1). ADR-0054 kill criterion 2 reads it from the
  skeleton ref's reflog, which lists each acceptance (045-02 AC9).

## Decomposition

SPIDR (Spike / Paths / Interfaces / Data / Rules — see the jig glossary):

- **Spike:** none needed. The git mechanics were probed (Assumptions) and the
  decision is ADR-0054's.
- **Interfaces** (the split axis): one slice per place a freeze is verified —
  the gate's spec-oracle check and its unattended callers (045-01), the gate's
  `oracle.sh` check (045-02), the shared eval harness `validate_freeze`
  (045-03).
- **Paths** (inside each slice): copy at the anchor present and matching /
  present and differing, in the working tree or at `HEAD` / present but not
  approved / approval commit outside `HEAD`'s history (rebased, squashed:
  stamped) / a configured base without the component's copy, with and without
  its ref / a component with no anchor, with and without a loop / committed by
  the runner during the run / ref re-pointed during the run / no anchor at all;
  for a spec-oracle block, an engine path from another install; for an eval, its
  installed runtime edited or shadowed; an anchored file rewritten while the
  oracle runs, left in place or restored; for a loop, servo's own scoring code
  or `oracle.sh` edited between iterations; for `approve`, a block edited since
  install, another `oracle.sh` change with and without `--accept-oracle-sh`, a
  hook that rewrites a file, a commit that fails, a never-committed overlay, run
  output beside it, an ignored path, or a slice transitioned since planning,
  with and without an AC change; a clone with no skeleton ref; two approved
  branches merged, one having accepted a skeleton change, before and after the
  merge; a second clone with and without the fetched refs; in required mode,
  `approve` then `install --enable-required`, on first enable and to remove
  membership; a plain reinstall or an `uninstall` after approval.
- **Data:** tracked artifacts are anchored; an eval-authoring runtime is pinned
  by hash from its anchored block; other untracked `.servo/` copies are stamped
  and named as the residual.
- **Rules:** the approval commit's content is authoritative and history only
  stamps; a loop reads the refs once; `oracle.sh` is compared region by region,
  the skeleton at its own ref; a copy that differs is refused, no copy is
  stamped; every fallback is explicit and recorded.

**Anti-horizontal-phasing.** 045-01 alone stops a branch or a loop run scored
unattended from relaxing an approved spec-oracle and rewriting its hash,
committed or not, whichever servo installed its block, and a loop run from
editing servo's checker instead. 045-02 alone stops a run
from editing its own `oracle.sh`, and closes the bypass 045-01 leaves open: a
block edited to score without the engine. 045-03 alone does the same for judged
eval-authoring definitions and the runtime that scores them. Each ships a
refusal a user can observe, and a post-check that refuses an edit its tests
make mid-run and leave in place.

## Slices

- [045-01 — spec-oracle-approval-anchor](slice-01-spec-oracle-approval-anchor.md) — `approve` (in required mode, `install --enable-required`) commits the oracle, refusing a block that differs from its fragment, writes `refs/servo/approved/<component>` and prints the push and fetch that share it; `approve`'s source check compares parsed ACs (ADR-0022); anchor resolver (a configured base that holds the copy, else the approval commit; content refuses, history stamps) + the gate checks each spec-oracle component against the anchor copy's approval record (engine path read as a placeholder); unattended callers pass `--freeze-anchor base`, and the loop the refs it read at run start; explicit worktree stamps; the meta-judge stamp-only; anchored files re-hashed once the oracle exits; the loop pins servo's scoring code from run start.
- [045-02 — oracle-sh-approval-anchor](slice-02-oracle-sh-approval-anchor.md) — unattended gate calls refuse an `oracle.sh` region that differs from its anchor copy (component blocks at their approval commit, the skeleton and definition-less blocks at a configured base, else at `refs/servo/approved/_skeleton`, which only an accepted skeleton change moves); a component with no anchor is stamped, not refused; a loop refuses any change to `oracle.sh` during its run; refusals carry the region; approving shows any other `oracle.sh` change and anchors it only under `--accept-oracle-sh`; threshold source recorded.
- [045-03 — eval-freeze-approval-anchor](slice-03-eval-freeze-approval-anchor.md) — `emit --target` commits the eval's definition and writes its approval ref; eval-authoring definitions anchored to their approval commit's copy, and their installed runtime pinned by its block's judge-code hash; presets stamped worktree-anchored.
