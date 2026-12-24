---
status: DRAFT
dependencies: [adr-0054, adr-0022, adr-0023]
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

## Slice 045-01 — spec-oracle-approval-anchor

**Goal:** `spec-oracle approve` (for a `required_policy` plan, the `install
--enable-required` after it) commits the approved oracle and points
`refs/servo/approved/<component>` at that commit, printing the push and fetch
that share it; re-approving a slice that has since advanced needs no re-plan
unless an AC changed (AC3). On unattended scoring,
servo's own `gate.py` then checks each spec-oracle component, before running
the oracle, against the approval record — `approval_status`,
`approved_content_hash`, `approved_artifacts`, and in required mode
`approved_required_binding` — in the anchor's copy of its `checks.json`: a
configured base that holds it, else the approval commit, in `HEAD`'s history or
not (ADR-0054 constraints 2 and 5). The working tree's and `HEAD`'s copies must
match it, blob for blob. The check does not run in the `checks.py` the block
names: that path is the plugin install's, keyed by version, so it would be
whichever servo installed the block. A change that edits a check and rewrites
its recorded hash in the same file, committed or not, is then refused, also
when its tests make the edit mid-run and leave it (AC10). Where there is no
anchor, the gate checks the working tree as `checks.py` does today and says so.
A loop run reads the refs once at its start and pins servo's own scoring code,
so a runner can move neither the anchor nor the checker (AC1, AC11).

**DoR:**
- ⬜ [ADR-0054](../../decisions/adr-0054-approval-anchored-freeze.md) Accepted.
- ⬜ Home for the anchor resolver and the anchored spec-oracle comparison
  agreed at arch review. Both must be in `gate.py`'s portable closure (copied
  with it, like `required_runtime.py`, `skills/agent-loop/loop.py:3758-3764`),
  the comparison shared with `checks.py`'s working-tree freeze and the resolver
  with the eval harness (045-03) through the existing dynamic-load pattern,
  never a static cross-skill import.
- ✅ Fixture: a scratch git repo with an overlay approved (committed, with its
  ref) on a feature branch, a linked worktree, a local bare `origin` and
  clones of it, built in the test (no network).

**Acceptance Criteria:**

1. **Anchor resolution.** Under `gate.py --freeze-anchor base` (AC8), the
   anchor for each spec-oracle block's `checks.json` (the path the block names,
   `skills/spec-oracle/oracle_overlay.py:86`) is the first of:
   1. `SERVO_FREEZE_BASE` when set, if its commit holds that `checks.json`.
      It must resolve to a commit, otherwise rc=2 with reason
      `freeze_base_invalid` (a configured base that does not resolve is an
      error, not a fallback); one without the file says nothing about the
      component, so item 2 decides (the skeleton stays at the base, 045-02
      AC1);
   2. the component's approval commit: from `SERVO_FREEZE_APPROVALS` when set
      (a JSON map of component name to commit; a component it omits has
      none), else from `refs/servo/approved/<component>` (AC3);
   3. otherwise no anchor (AC4).

   An approval commit anchors whether or not it is an ancestor of `HEAD`: when
   `git merge-base --is-ancestor <commit> HEAD` fails (a rebase, squash merge
   or amend), the stamp adds `reason: "approval_off_history"` (AC4) and nothing
   is refused on that ground; AC2's content check decides. No network call is
   made. Right after recording `start_head` (`skills/agent-loop/loop.py:4501`,
   `:5452`), both loop drivers read every `refs/servo/approved/*` once and pass
   the map as `SERVO_FREEZE_APPROVALS` in the environment of every
   `_invoke_gate` call (`:3776`), from memory; a resumed run reads the refs
   afresh. Fixtures cover each anchor, and:
   - during a loop run, the runner commits a relaxed, re-hashed copy and
     re-points the ref at that commit with `git update-ref`: the gate still
     anchors at the commit the loop read at run start and refuses; a
     heartbeat call after the same moves scores (the per-call residual,
     asserted so it stays documented);
   - the branch rebased onto an advanced `main` after approval, or
     squash-merged into it, files unchanged: scores anchored, stamped
     `approval_off_history`; a rebase that also commits AC2's relaxed check:
     refused as AC2;
   - heartbeat's dispatch worktree (`git worktree add`,
     `skills/heartbeat/heartbeat.py:1839`) reads the repository's ref and
     scores anchored;
   - after the approver runs AC3's printed push, a second clone of the bare
     `origin` that ran the printed fetch scores the overlay anchored
     (`source: "approval"`) and refuses AC2's edit; one that did not stamps
     `no_approval_ref`;
   - `SERVO_FREEZE_BASE` set to a commit from before the overlay existed (a
     pull request's base, in a fresh clone of the bare `origin`): with the
     refs fetched (`'+refs/servo/*:refs/servo/*'`), the overlay anchors at its
     approval commit (`source: "approval"`) and AC2's edit is refused; without
     them it stamps `no_approval_ref`; a component the base holds anchors there
     (`source: "configured"`).
2. **The anchor copy is the expected value.** When the anchor commit has the
   overlay's `checks.json`, the gate compares `checks.json` and (when vendored)
   `checks.py`, in the working tree and at `HEAD`, by blob id with *that copy*
   (`git hash-object <path>`, `git rev-parse HEAD:<path>` against `git
   rev-parse <commit>:<path>`), `oracle.sh.fragment` by its bytes with AC9's
   placeholder, and the copy against the hashes it records. A difference exits
   2 with `status: env_error`, `reason: spec_oracle_plan_modified` for
   `checks.json`, else `spec_oracle_artifact_modified` (the reasons
   `freeze_violation` gives today, `skills/spec-oracle/checks.py:929-970`), and
   `region` (the component), without running the oracle. Fixture: approve on a
   branch, then relax a check and recompute `approved_content_hash` in the
   working tree. Before this slice the gate passes; after,
   `spec_oracle_plan_modified`, with stderr naming the anchor (`approval
   <short-sha>`). Second fixture: the same edit committed, by a loop runner or
   before the run: refused the same way. Third fixture: the block names a
   stand-in `checks.py` of an older install (today's working-tree freeze only);
   the first fixture's edit is still refused.
3. **Approving commits the oracle and names the commit.** Its source check
   follows ADR-0022, so re-approval stays cheap after a slice advances. Today
   it refuses on any change to the slice file's bytes
   (`skills/spec-oracle/oracle_overlay.py:467-477`), and jig rewrites those on
   every transition
   (`docs/decisions/adr-0022-freeze-against-parsed-acs.md:27-35`). The code
   change, in `approve()` only: when the bytes no longer match `source_hash`,
   it re-extracts the source's ACs with the planner's `extract_acs`
   (`skills/spec-oracle/oracle_plan.py:138`, loaded as `_load_engine` loads
   `checks.py`, `oracle_overlay.py:436-443`) under the plan's `spec_id`, and
   compares each AC's `id` and whitespace-normalized `statement` (not
   `source_line`, which a frontmatter stamp can shift) with the plan's `checks`
   and `residual_judgment`, as a set. Equal: it goes on, leaving `source_hash`
   as planned (required mode binds it,
   `skills/quality-gate/required_runtime.py:437-438`). Different: it refuses as today ("re-plan before approving"),
   naming each AC added, removed or changed. `install` and `emit` check no
   source. A re-stamp path (re-commit an overlay whose `approved_content_hash`
   is unchanged, skipping the source) is not taken: it would also pass an AC
   changed since approval. **It anchors only the block it checked.** Today
   `approve` hashes `oracle.sh.fragment` (`oracle_overlay.py:498-506`) and
   runs negative controls through `run_check` (`:481-492`), never reading the
   block in `oracle.sh` that runs. So before any write the completing command
   reads the component's SEED block from the working tree's `oracle.sh`
   (after its own splice, for `install --enable-required` and 045-03's `emit
   --target`) and, unless it holds the same non-blank lines in order as
   `oracle.sh.fragment` (for an eval, the block `emit` rendered), a referenced
   engine path compared as AC9's placeholder only when it names `approve`'s
   own `checks.py` or the one in the component's anchor copy, exits non-zero
   with `oracle_block_not_fragment`, naming the component, with no commit and
   no ref; the message says to reinstall the component or revert the block.
   The rest of `oracle.sh` is 045-02 AC9's. After its existing checks
   (`oracle_overlay.py:446-522`), `approve` commits, on the current branch,
   exactly the **approval set**: the overlay's `checks.json`,
   `oracle.sh.fragment` and `plan.md`, a vendored `checks.py` and
   `required_runtime.py` when present (the files it hashes, `:497-516`, and
   their rendering), and `oracle.sh`. Files outside the overlay that it checks
   (the source spec, by its ACs as above; required mode's `assertion_closure`,
   by hash) are recorded in `checks.json`, not committed. It stages them by
   path, `git add -- <paths>` then `git commit -- <paths>` (a bare
   `git commit -- <paths>` refuses a never-committed overlay), and nothing
   else: other changes, staged or not, stay as they were, and the run output
   scoring writes beside them (`ledger.jsonl`, `oracle_overlay.py:88`; `runs/`,
   `skills/quality-gate/required_runtime.py:594`) is never staged. It stays
   untracked, as today, which the loops' dirty check skips
   (`skills/agent-loop/loop.py:2093-2094`), so no `.gitignore` is needed.
   The commit message names the component (and 045-02 AC9's
   `--accept-oracle-sh` when passed). `approve` then runs
   `git update-ref --create-reflog refs/servo/approved/<component> HEAD` (the
   component name, `oracle_overlay.py:123-133`) and prints the branch, ref and
   short sha, and the two commands that share it (ADR-0054 constraint 2):
   `git push origin '+refs/servo/*:refs/servo/*'` and
   `git fetch origin '+refs/servo/*:refs/servo/*'`; it pushes and fetches
   nothing itself. The commit is the user's (`approve` runs only on their
   instruction, `skills/spec-oracle/SKILL.md:91`): hooks and signing apply as
   configured, and `approve` passes no `--no-verify` and overrides no config.
   The ref names only what was committed: `approve` re-reads each file it
   hashed, and the block it checked, from the new commit, after hooks, and
   writes the ref only if all match. Otherwise, or when it cannot commit (a
   detached `HEAD`; a merge, rebase, cherry-pick or revert in progress; a
   listed path git ignores, which
   `git add --dry-run` refuses, a legacy `.servo/spec-oracles/` overlay among
   them, whose message says to move it to the spec dir: all checked before any
   write; a rejecting hook; signing it cannot satisfy), it exits non-zero,
   writes no ref and prints why (git's error, the ignored path, or the file a
   hook changed, which a re-run approves as left), so a component never drops
   to `no_approval_ref` unannounced. On the default branch the commit is local
   until pushed (ADR-0054 Consequences). Outside a git work tree it records the
   approval as today, writes no ref and says so in one stderr line. **For a
   `required_policy` plan the install completes it** (ADR-0054 constraint 2):
   only `install --enable-required` installs one (`oracle_overlay.py:262-267`),
   so `approve` commits the approval set as above but not `oracle.sh`, whose
   block is not spliced yet, writes no ref and prints that the install will.
   That install, once its checks pass (`validate_binding` of the approved
   binding by hash, `:319-322`, and its driver preflight, with the git checks
   above, all before any write), splices as today (`:392`), then commits the
   approval set and `oracle.sh` by the same rules and writes the ref as
   `approve` does; when none of those files differs from `HEAD` it commits
   nothing and points the ref at `HEAD`. A plain `install`, `uninstall`, the
   preset installs and a `--force` re-scaffold complete no approval: they
   commit nothing and write no ref (045-02 AC1). An anchor copy that is `draft`
   or `stale` → the gate exits 2, `spec_oracle_unapproved` or
   `spec_oracle_stale`; the message names the source and short sha and says how
   to fix it: re-run `approve` (in required mode, then the install), or for
   `configured`, set `SERVO_FREEZE_BASE` to a commit that carries the approval.
   Fixtures: an overlay never committed (plan, install, approve) gets one
   commit holding exactly the approval set; an `approve` with an unrelated file
   dirty and another staged makes one commit touching only the approval set and
   leaves both as they were; after a scored run, a re-approval commits
   `checks.json` and leaves `ledger.jsonl` (in required mode, `runs/` too)
   untracked, and the next fresh `loop.py` run is not refused `dirty_tree`; an
   overlay directory in `.gitignore`: non-zero, naming the path, `checks.json`
   unchanged, no commit, no ref; a second `approve` makes a new commit
   (`approved_at` moves) and re-points the ref, whose reflog then lists both; a
   ref pointed by hand at a commit whose copy is `draft` is refused; a
   `pre-commit` hook that rewrites and stages `oracle.sh.fragment`: `approve`
   exits non-zero naming it and writes no ref, and a second `approve` writes
   the ref; a hook that exits 1: non-zero, no new commit, no ref; a detached
   `HEAD`: refused before any write; stdout holds both share commands and the
   bare `origin` gains no `refs/servo/` ref. Block check: plan, install, then
   `|| true` appended to the block's `python3` line: `approve` exits non-zero
   with `oracle_block_not_fragment`, no commit, no ref, `checks.json`
   unchanged; the same edit also made to `oracle.sh.fragment`: refused by
   AC9's render check; the block unchanged: approves; a `pre-commit` hook that
   rewrites the block: no ref. Source check: an approved slice then moved
   jig-style (`status:` rewritten, `claimed_by:` stamped, a deviation log
   appended): `approve` succeeds with no re-plan, keeps the hand-added
   `command` fields in `checks.json` and re-points the ref; the same with one
   AC's text changed: refused naming that AC, no commit, no ref. Required
   mode, first enable (`skills/spec-oracle/examples/required-policy.md:163-171`):
   `approve` makes a commit without `oracle.sh` and no ref; `install
   --enable-required` makes one commit, whose `oracle.sh` holds the block and
   `runtime.DRIVER`, and the ref names it; the
   next fresh `loop.py` run is not refused `dirty_tree` and stamps the
   component `source: "approval"` (045-02 AC4 adds the regions). The removal
   flow (`required-policy.md:196-199`): after `approve` the ref still names the
   earlier install's commit and the gate refuses `spec_oracle_plan_modified`;
   after the install it names the new commit and the component scores. An
   install whose binding fails `validate_binding`: non-zero, no write, no
   commit, no ref. A plain reinstall that changes no byte: no commit, the ref
   unmoved.
4. **Explicit fallback.** With no anchor, today's working-tree comparison runs
   unchanged, stderr carries exactly one line (`spec-oracle: freeze anchored to
   worktree (<reason>)`), and the gate payload carries
   `freeze_anchor.components.<name>: {kind: "worktree", reason}` (an additive
   field under ADR-0002 clause 2; absent means unanchored). `reason` is one of
   `not_a_git_work_tree`, `no_approval_ref` (no ref, and no copy at a configured
   base), `no_base_copy` (045-02: a block naming no definition, with no skeleton
   ref or base to compare it at), `base_object_missing` (a ref naming a missing
   commit), `unrecognised_block` (AC9). An anchored component prints no notice
   line (a refusal still names its anchor, AC2) and stamps `{kind: "base", ref:
   <sha>, source: "configured" | "approval"}`, plus `reason:
   "approval_off_history"` when AC1 finds it. `checks.py`'s ledger rows carry
   none: only the gate ran the anchored check. Every stamp, refusals included,
   also carries `caller` (`loop`, `heartbeat`, `meta_judge`, `campaign` or
   `gate`), passed in by the caller; a call that passes none records `gate`.
   Fixture: an overlay approved before this slice (its record in `checks.json`,
   no ref) stamps `no_approval_ref` and prints its line; after `approve` (no
   re-plan though its slice has advanced: AC9), it stamps `source: "approval"`
   and prints nothing.
5. **Required mode reads the same anchor copy.** For a required-mode plan,
   the gate passes the anchor copy's `approved_required_binding` to
   `validate_binding` (`skills/quality-gate/required_runtime.py:457-485`) as
   the expected entry, so a working-tree binding edited after approval is
   refused (`approved binding modified`). The binding still pins the evaluator
   by path and hash (`:447`), so in required mode an upgrade or another
   install path stays a change, as today.
6. **Read-only and scoped.** Resolution and base reads use only read-only git
   (`rev-parse`, `for-each-ref`, `merge-base`, `cat-file`, `show`,
   `hash-object` without `-w`), each with `--no-replace-objects`; a test shows
   refs, `HEAD` and the index unchanged across a scored run (only AC3's
   approving commands write git). Fixture: a `git replace` of the approval copy's blob with
   a relaxed one leaves the copy read unchanged. `gate.py` without
   `--freeze-anchor` makes no git call and its payload is byte-identical to
   today's, and `checks.py` makes none (authoring stays frictionless,
   `docs/architecture.md:280`).
7. **Docs tell the truth.** The "Spec-oracle freeze & approval" threat model in
   `docs/architecture.md` (`:282`) describes the approval commit and its ref
   (AC3) and its commit rules (the approval set; run output stays untracked),
   the anchor (a configured base that holds the copy, else the approval commit;
   content refuses, history stamps), that the gate rather than the block's
   `checks.py` runs it on unattended scoring, the engine-path placeholder
   (AC9), the post-check (AC10), the fallback, the meta-judge's stamp-only mode
   (AC8), the approve-before-run workflow (in required mode, approve then
   install) and re-approval after a content change (not after a rebase or
   squash) with a re-plan only after an AC change, its approve list's step 1
   (`:276`) saying `approve` compares parsed ACs (AC3), that the ref is a
   deliberateness gate shared only on request (AC3's printed push and fetch),
   so a clone anchors only at a configured base that holds a component or at a
   ref it holds, and a `/goal` Routine with no local driver not at all
   (ADR-0054 constraint 6), and the residuals (the `oracle.sh` bypass until
   045-02 lands; untracked `.servo/` copies; an approval ref re-pointed before
   a loop starts or resumes, or at any time for a caller that reads it per
   call; a direct write under `.git/`, such as an overwritten object file;
   servo's plugin code edited or added to outside a loop run or before it
   starts (AC11); for a `checks.py` block, which runs without `-I`, a file
   planted beside a vendored one, bytecode in the install's `__pycache__` or a
   user site-packages hook; a file the post-check covers rewritten during the
   oracle run and restored before it), and the loop's plugin pin (AC11). The
   `agents/runner.md:96` bullet says edits are judged against the approval
   commit, and that `approve` and `install --enable-required` are the user's to
   run, never the runner's. `skills/spec-oracle/SKILL.md`'s approve step
   (`:91-94`) says it compares parsed ACs, so a re-plan follows only an AC
   change, refuses a block that differs from its fragment (AC3), commits,
   and prints the share commands, whose fetch teammates and
   schedulers run (nothing is pushed automatically); its required-mode line
   (`:206`) and `examples/required-policy.md` (`:163-171`, `:196-199`) that the
   install then commits and writes the ref, so it is no longer only "safe and
   reversible" (`SKILL.md:120`); heartbeat's Actions and Routine recipes
   (`skills/heartbeat/SKILL.md:521-559`) add the fetch at build time and say
   that without it their loops score worktree-anchored.
8. **Unattended callers ask for the anchor.** `loop.py`'s `_invoke_gate`
   (`loop.py:3776`, both drivers: `:4866`, `:5644`) and heartbeat's
   `_run_gate_json` (`skills/heartbeat/heartbeat.py:1707`, which campaign's
   advisory re-check reuses) pass `--freeze-anchor base`. The meta-judge
   script (`templates/meta-judge.sh.template:55`) passes `--freeze-anchor
   stamp`: the gate resolves and checks as under `base` but never refuses on
   anchor grounds. A refusal this spec defines (here, in 045-02 or 045-03) is
   recorded as `freeze_anchor.unenforced: {reason, region?, path?}` and the
   oracle scores as today, because the hook fails open on any gate env-error
   (`templates/meta-judge.sh.template:90-97`), so a refusal would only stop it
   blocking a turn below threshold. Only the loop drivers carry
   `SERVO_FREEZE_APPROVALS` (AC1); heartbeat, campaign and the meta-judge
   resolve the configured base, then the refs on each call, then the
   worktree. Fixtures: with an overlay approved on a branch, the meta-judge
   and heartbeat score it with no refusal (and nothing `unenforced`); in the
   meta-judge, AC2's first edit scores with `unenforced: {reason:
   "spec_oracle_plan_modified"}`, and a turn below threshold still blocks.
   The goal driver's in-transcript gate runs (`loop.py:5111`) are not the
   verdict and are unchanged; its final gate runs servo's own `gate.py`
   (`GATE_PATH`, `loop.py:411`), as the loop driver's does, instead of the
   untracked copy it vendors into the target at run start (`:5409`, `:5644`).
   `loop.py --freeze-base <ref>`, or an inherited `SERVO_FREEZE_BASE`, is
   resolved to a commit at run start; the loop exports that sha to the gate
   and records `freeze_anchor` in `state.json` (additive under ADR-0004).
   Fixture: under the goal driver, a runner that also edits the vendored
   `gate.py` to skip the check is still refused (AC2's first edit).
9. **The engine path is not oracle content.** A referenced block runs
   `python3 "<absolute plugin path>/checks.py"` (`oracle_overlay.py:85`,
   `:97`, `:148-149`), and that path holds the plugin version. `approve`, the
   working-tree freeze and the gate (AC2) hash `oracle.sh.fragment` with a
   referenced engine path replaced by a fixed placeholder (a vendored
   engine's target-relative path is hashed as written); a recorded hash that
   matches the raw bytes also passes, so approvals made before this slice
   still match. `approve` refuses a fragment that differs from what install
   renders for it (`render_fragment`, `oracle_overlay.py:135-155`) with its
   own `checks.py` or the vendored copy as engine ("reinstall first"), so an
   older engine never meets a placeholder hash and a fragment edited with its
   block never passes AC3's block check. A component approved before this slice
   needs no reinstall: it has no ref, so it scores worktree-anchored (AC4)
   with its raw approval still matching, until `approve` re-records it with
   the placeholder hash and gives it a ref. A `spec_oracle_` block whose
   `checks.json` path the gate cannot read is stamped `{kind: "worktree",
   reason: "unrecognised_block"}`, never as anchored (a legacy
   `.servo/spec-oracles/` overlay is ignored, so `approve` fails on it by
   name, AC3, and it reads `no_approval_ref`). Fixtures: an approved overlay
   reinstalled from a second plugin copy at another path scores with no
   `spec_oracle_artifact_modified`; one approved raw before this slice, whose
   slice has since moved jig-style (AC3's source fixture), scores
   worktree-anchored until re-approved, which needs no re-plan and gives it a
   ref, then anchored.
10. **Checked again after the oracle exits.** The change's tests run inside
    the oracle (`command` checks, `skills/spec-oracle/checks.py:300-319`), after
    AC2's check. So under `--freeze-anchor base`, once the oracle exits
    (whatever its exit code) and before it reports, the gate re-hashes the bytes
    of every file it read for AC2 or AC4's worktree check (each `checks.json`,
    recorded hash included; `oracle.sh.fragment`; a vendored `checks.py`) and
    of AC11's pinned directories, hashed before the oracle ran, and compares
    them with what it read then; 045-02 AC8 and 045-03 AC8 add `oracle.sh` and
    the eval runtime. Any difference exits 2 with `status: env_error`,
    `reason: oracle_modified_during_run`, `path` (target-relative, absolute
    outside the target) and `region` (the component the file belongs to, if
    any), with `caller` (AC4) and
    no composite or `freeze_anchor`, so nothing records the run as anchored. It
    runs for every caller AC8 lists (the meta-judge records it as `unenforced`)
    and for a bare `--freeze-anchor base` call.
    Fixtures, with two spec-oracle components approved one after the other,
    the newer first in `COMPONENTS` as install puts it (`oracle_overlay.py:305`):
    - a `command` check of the newer relaxes the older's `checks.json`,
      recomputes its `approved_content_hash` and leaves it: before this AC the
      relaxed check scores; after, `oracle_modified_during_run` naming the
      older's `checks.json`;
    - the same, with a later `command` check of the older restoring the
      original bytes: the relaxed check still scores. That is ADR-0054
      constraint 6's restore-in-flight residual, asserted so it stays
      documented;
    - a `command` check of the newer edits the `checks.py` the older's block
      names (AC11's scratch plugin copy) so every check passes, and leaves it:
      `oracle_modified_during_run` naming that `checks.py`.
11. **The loop pins servo's scoring code.** The runner can write servo's
    plugin install (`skills/agent-loop/loop.py:327-334`, `:2931`), and
    `_invoke_gate` starts `gate.py` afresh on every call (`:3805`). So right
    after recording `start_head`, both loop drivers hash every file, by path
    and bytes, in the **pinned directories** and keep the hashes in memory
    only. This is the one list of them; a slice that has `gate.py` load a
    module from another directory adds it here:
    - `gate.py`'s own directory, `skills/quality-gate/` (`GATE_PATH`,
      `loop.py:411`; it holds `required_runtime.py`, which
      `skills/quality-gate/gate.py:449` loads), and each other directory from
      which `gate.py` loads a module by path (this slice's resolver and
      comparison, 045-03's judge-code hash);
    - the directory of servo's own `skills/spec-oracle/checks.py`, and of each
      `checks.py` a SEED block of the working tree's `oracle.sh` names outside
      the target (a vendored one is anchored instead), a missing directory
      recorded as missing.

    `__pycache__` is left out. Before each `_invoke_gate` (`loop.py:3776`)
    runs the gate, the driver rehashes them. On any difference (a file
    changed, added or removed), or a block naming a `checks.py` outside them,
    `_invoke_gate` returns `status: env_error`, `reason:
    plugin_modified_during_run` and `path` without running the gate, and the
    run ends on that reason, as it does on an unpriced oracle
    (`loop.py:3794-3804`, `:4889-4899`). It runs the gate as `python3 -I -X
    pycache_prefix=<a path that cannot exist>`. A resumed run hashes afresh.
    The gate loads its closure before the oracle runs, and AC10's post-check
    covers these directories for every caller. Heartbeat, campaign re-checks,
    the meta-judge and a bare CI gate call get no pin of their own (ADR-0054
    constraint 6). Fixtures, each with servo's skills copied to a scratch
    plugin path the target's blocks name, and an approved overlay:
    - under each driver, a runner that edits that copy's `checks.py` so every
      check passes, `checks.json` untouched: before this AC the loop records a
      pass; after, it ends on `plugin_modified_during_run` naming `checks.py`,
      and the edited code never scores;
    - the same for `gate.py` (edited to skip the anchored check), for
      `required_runtime.py`, and for a `json.py` planted beside `gate.py` or
      beside `checks.py`;
    - a runner that plants a `checks.py` at a block's engine path where none
      existed at run start ends the same way;
    - a test traces imports (`python3 -v`) while `gate.py` and servo's
      `checks.py` score an anchored fixture and fails on any module loaded
      from outside the standard library and the pinned directories.

### Behavioral rules

| Rule | Operation/control | Actor | State/precondition | Outcome | Rationale | AC |
|------|-------------------|-------|--------------------|---------|-----------|----|
| BR-1 | anchored score | gate | the anchor has a copy; copy approved; working tree and `HEAD` match it | scores | the approved oracle is the one running | AC2 |
| BR-2 | anchored score | gate | the anchor has a copy; copy approved; working tree or `HEAD` differs | rc=2 `spec_oracle_plan_modified` / `spec_oracle_artifact_modified` | the change edited its own judge | AC2 |
| BR-3 | anchored score | gate | the anchor copy is `draft` / `stale` | rc=2 unapproved / stale at that commit | the anchor must hold an approval | AC3 |
| BR-4 | anchored score | gate | the approval commit is not an ancestor of `HEAD` (rebase, squash, amend) | scores on BR-1/BR-2's content check; stamp adds `reason: approval_off_history` | content, not history, decides; the ref keeps the commit readable | AC1, AC4 |
| BR-5 | anchored score | gate | no anchor (no copy at a configured base and no ref, or not a git work tree) | worktree check + reason stamp + one stderr line | never silent | AC4 |
| BR-6 | anchored score | gate | `SERVO_FREEZE_BASE` set but unresolvable | rc=2 `freeze_base_invalid` | an explicit choice that fails is an error | AC1 |
| BR-7 | `approve`; for a `required_policy` plan, `install --enable-required` | spec-oracle | a git work tree on a branch, no merge or rebase in progress, no path of the approval set ignored; the source's parsed ACs match the plan's, whatever its bytes; the block in `oracle.sh` equals the fragment; the install's binding validates by hash | commits the approval set and `oracle.sh` by path (never `ledger.jsonl` or `runs/`) as the user would (hooks, signing); points the ref at it only if the commit holds what it hashed and checked (a required plan's `approve` commits no `oracle.sh` and writes no ref) and prints the share commands, pushing nothing; else (an ignored path, a changed AC or `oracle_block_not_fragment` included, named) exits non-zero, no ref | the ref names only an approved, committed, installed copy whose block was checked; a lifecycle stamp is no AC change (ADR-0022); run output stays untracked, so no `dirty_tree` | AC3, AC9 |
| BR-14 | plain `install`, `uninstall`, a preset install, a `--force` re-scaffold | servo installers | after an approval | no commit, no ref; the gate compares what it wrote as any other edit (045-02 AC1) | only a command that completes an approval writes the ref | AC3 |
| BR-8 | anchored score | gate | `SERVO_FREEZE_APPROVALS` set; the ref was moved, or the runner committed an edit, during the run | anchor is the run-start approval commit; the edit is refused | no ref move or commit during the run is its own anchor | AC1, AC2 |
| BR-9 | anchored score | gate | the block names another install's `checks.py` (an older servo, another machine) | the gate's check runs regardless; a reinstall that changes only the engine path is not a change | the servo that installed a block does not decide the check | AC2, AC9 |
| BR-10 | post-check | gate | once the oracle exits, a file the gate checked before the oracle ran differs from what it read then | rc=2 `oracle_modified_during_run`, no score, no `freeze_anchor` | the change's tests rewrote a component's oracle mid-run; one restored before then is a stated residual | AC10 |
| BR-11 | stamp-only score | gate (meta-judge) | `--freeze-anchor stamp`; a refusal this spec defines would fire | no refusal; `freeze_anchor.unenforced` names it; the oracle scores as today | the hook fails open on any refusal, so refusing would only stop it blocking | AC8 |
| BR-12 | before each gate call | loop drivers | a pinned directory differs from its run-start hashes (a file changed, added or removed), or a block names a `checks.py` outside them | the gate is not run; the run ends on `plugin_modified_during_run` | servo's scoring code is in the run's write reach; the hashes are not | AC11 |
| BR-13 | anchored score | gate | a configured base lacks the component's `checks.json`; its approval ref is present | anchors at the approval commit, `source: approval` | a base with no copy says nothing about the component; never weaker than the worktree | AC1 |

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages regenerated (`build_host_packages.py`) and `--check`
      clean, since `gate.py`, `loop.py`, `heartbeat.py` and the meta-judge
      template change (AC1, AC8, AC11).
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed.
- [ ] Deviation log produced under this slice heading.
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md` updated if any decisions were
      deferred during implementation (expected: an entry for moving
      `ledger.jsonl` and `runs/` under `.servo/`, as ADR-0023 decided).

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
      the spec's Active-specs entry. If the spec is still in flight, leave
      the entry.

**Anti-horizontal-phasing check:** After this slice, an overlay approved with
`approve` can no longer be relaxed and re-hashed by a branch or a loop run
scored unattended (the meta-judge records it), committed or not, whichever
servo installed its block, even when a loop's runner re-points the ref or
rewrites history, or its tests make the edit mid-run and leave it; the
refusal names the commit it checked against. A loop run whose runner edits
servo's own scoring code ends before that code scores (AC11). An edit its
tests undo before the oracle exits still scores, and so do plugin code edited
outside a loop and a ref re-pointed outside a loop run (stated residuals).
Dropping `--enforce-freeze` from the block no longer skips it (the gate runs
the check), and an approval never commits a block that differs from its
fragment (AC3); the remaining bypass — editing the spliced block in
`oracle.sh` after approval to score without the engine — is stated in the
docs and closed by 045-02.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
