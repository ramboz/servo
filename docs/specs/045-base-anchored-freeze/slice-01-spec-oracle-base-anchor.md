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

## Slice 045-01 — spec-oracle-base-anchor

**Goal:** On unattended scoring, servo's own `gate.py` checks each spec-oracle
component, before running the oracle, against the approval record —
`approval_status`, `approved_content_hash`, `approved_artifacts`, and in
required mode `approved_required_binding` — in the anchor's copy of its
`checks.json` instead of the working tree's: the configured base, else the
default-branch merge-base (computed from the run's start commit when there is
one), else the run's start commit (ADR-0054 constraints 2 and 5). The check
does not run in the `checks.py` the block names: that path is the plugin
install's, keyed by version, so it would be whichever servo installed the
block. A change that edits a check and rewrites its recorded hash in the same
file is then refused, also when its tests make the edit mid-run and leave it
(AC10). Where no layer has a copy, the gate checks the working tree as
`checks.py` does today and says so. A loop run also pins servo's own scoring
code from its start, so a runner cannot edit the checker instead (AC11).

**DoR:**
- ⬜ [ADR-0054](../../decisions/adr-0054-base-anchored-freeze.md) Accepted.
- ⬜ Home for the anchor resolver and the anchored spec-oracle comparison
  agreed at arch review. Both must be in `gate.py`'s portable closure (copied
  with it, like `required_runtime.py`, `skills/agent-loop/loop.py:3758-3764`),
  the comparison shared with `checks.py`'s working-tree freeze and the resolver
  with the eval harness (045-03) through the existing dynamic-load pattern,
  never a static cross-skill import.
- ✅ Fixture: a scratch git repo with an approved overlay committed on `main`,
  a feature branch and a local bare `origin`, built in the test (no network).

**Acceptance Criteria:**

1. **Anchor resolution.** Under `gate.py --freeze-anchor base` (AC8), the
   anchor for each spec-oracle block's `checks.json` (the path the block names,
   `skills/spec-oracle/oracle_overlay.py:86`) is the first layer whose commit
   has a copy at the same repo-relative path:
   1. `SERVO_FREEZE_BASE` when set; it must resolve to a commit, otherwise rc=2
      with reason `freeze_base_invalid` (a configured base that does not
      resolve is an error, not a fallback);
   2. unset, the commit in `SERVO_FREEZE_MERGE_BASE` when set, else the later
      of `git merge-base <from> refs/heads/<name>` and `git merge-base <from>
      refs/remotes/origin/<name>`, over whichever refs exist, where `<from>`
      is `SERVO_FREEZE_START` when set, else `HEAD`. `<name>` is the target
      of `refs/remotes/origin/HEAD` minus `origin/` when set, else `main`,
      else `master`. "Later" is decided by `merge-base --is-ancestor`; on a
      tie the local ref wins. When neither merge-base is an ancestor of the
      other, layer 2 gives no commit, with reason `default_ref_diverged`;
   3. `SERVO_FREEZE_START` when set;
   4. otherwise no anchor.

   `SERVO_FREEZE_START`, when set, must resolve to a commit, otherwise rc=2
   `freeze_base_invalid`. A configured base replaces layer 2, not layer 3. No
   network call is made. Both loop drivers set `SERVO_FREEZE_START` to their
   recorded `start_head` (`skills/agent-loop/loop.py:4501`, `:5452`) in the
   environment of every `_invoke_gate` call (`:3776`), from the in-memory state
   on a fresh run and the persisted one on a resume; a run with no `start_head`
   sets nothing. Right after recording `start_head` they also resolve layer 2
   once, record it in `state.json` beside it, and pass it the same way as
   `SERVO_FREEZE_MERGE_BASE` (the commit, `default_ref` and
   `local_behind_remote`, or the reason none resolved, which the stamp then
   carries). The stamp's `default_ref` is the ref whose merge-base won (for
   example `refs/heads/main`); `local_behind_remote` is `true` when
   `refs/remotes/origin/<name>` is not an ancestor of `refs/heads/<name>`,
   `false` when it is, and `null` when either ref is missing. Fixtures cover
   each layer, and:
   - local `main` behind `origin/main` and holding an older approval of the
     overlay, the current one landed on `origin/main`, the branch cut from
     `origin/main`: anchors at the merge-base with `origin/main`, so the
     current approval scores and a revert to the older copy is refused;
     `local_behind_remote: true`;
   - local `main` ahead of `origin/main` by an unpushed approval the branch
     was cut from: anchors at the local merge-base, `local_behind_remote:
     false`;
   - local `main` with an unpushed commit and `origin/main` moved on
     separately, the branch having merged both: layer 3 with reason
     `default_ref_diverged` under a loop, the worktree with that reason
     without a start commit;
   - a checkout with only `origin/main` (remote used, `local_behind_remote:
     null`);
   - a commit made on `main` after the start commit (layer 2 still resolves to
     the start commit);
   - a rollback: during the run, `main` and `origin/main` are moved back to an
     ancestor holding an older, weaker approval and the working tree is made
     to match it; the gate still anchors at the run-start merge-base and
     refuses.
2. **The anchor copy's record is the expected value.** When a layer's commit
   has the overlay's `checks.json`, the gate compares the working tree's plan
   content hash, `oracle.sh.fragment` (AC9) and (when vendored) `checks.py`
   against the hashes recorded in *that copy*; a mismatch exits 2 with
   `status: env_error` and the reason `freeze_violation` gives today
   (`skills/spec-oracle/checks.py:929-970`), naming the component, without
   running the oracle. Fixture: approve and commit on `main`; on the branch,
   relax a check and recompute `approved_content_hash` in the working tree.
   Before this slice the gate passes; after, `spec_oracle_plan_modified`, with
   stderr naming the anchor (`base <short-sha> via merge_base`). Second
   fixture: the approved overlay is committed only on the branch; a loop run
   whose runner relaxes and re-hashes it ends on that refusal with stderr
   naming `base <short-sha> via start_commit`. Third fixture: on `main` itself,
   a loop run whose runner relaxes, re-hashes and commits the overlay ends on
   it with stderr naming `base <short-sha> via merge_base`, where the sha is
   the run's start commit, not the runner's. Fourth fixture: the block names a
   stand-in `checks.py` of an older install (today's working-tree freeze only);
   the first fixture's edit is still refused.
3. **Approval has to be committed.** An anchor copy that is `draft` or `stale`
   while the working tree says `approved` → the gate exits 2,
   `spec_oracle_unapproved` or `spec_oracle_stale`. The message names the
   source and short sha and says how to fix it: for `merge_base`, commit the
   approval on the default branch and branch from it (in a checkout with only
   `origin/<name>`, push and fetch it; with `local_behind_remote: true`,
   update the local branch first) or set
   `SERVO_FREEZE_BASE` to a reviewed commit; for `start_commit`, commit the
   approval before starting the run; for `configured`, set `SERVO_FREEZE_BASE`
   to a commit that carries the approval.
4. **Explicit fallback.** Below layer 2, and at layer 2 when it is `HEAD`
   itself with no `SERVO_FREEZE_START`, stderr carries exactly one line and
   the gate payload carries the stamp under `freeze_anchor.components.<name>`
   (an additive field under ADR-0002 clause 2; absent means unanchored).
   `checks.py`'s ledger rows carry none: only the gate ran the anchored check.
   The stamps:
   - start commit: `spec-oracle: freeze anchored to start commit <short-sha> (<reason>)`;
     `freeze_anchor: {kind: "base", ref: <sha>, source: "start_commit", reason}`;
   - no anchor (no layer has a copy): today's working-tree comparison runs
     unchanged; `spec-oracle: freeze anchored to worktree (<reason>)`;
     `freeze_anchor: {kind: "worktree", reason}`;
   - merge-base equal to `HEAD`, with no `SERVO_FREEZE_START`:
     `spec-oracle: freeze anchored to HEAD <short-sha> (merge_base_is_head)`;
     `freeze_anchor: {kind: "base", ref: <sha>, source: "merge_base", default_ref, reason: "merge_base_is_head"}`.

   On a `start_commit` or worktree stamp, `reason` says why layer 2 was not
   used, one of `not_a_git_work_tree`, `no_default_branch`,
   `base_object_missing`, `default_ref_diverged` (AC1), `no_base_copy` (a
   configured base with no copy also reads `no_base_copy`),
   `unrecognised_block` (AC9). Any other run anchored at layer 1 or 2 prints no
   notice line (a refusal still names its anchor, AC2); its stamp is
   `freeze_anchor: {kind: "base", ref: <sha>, source: "configured" | "merge_base"}`
   with no `reason`. Every stamp adds AC1's `default_ref` and
   `local_behind_remote` (`null` under a configured base or with no default
   ref), so a `start_commit` or worktree row can be told apart when a stale
   local branch caused it. Every stamp, refusals included, also carries `caller`
   (`loop`, `heartbeat`, `meta_judge`, `campaign` or `gate`), passed in by the
   caller; a call that passes none records `gate`. Fixture: on `main`, with `SERVO_FREEZE_START` unset, an
   enforced score stamps `merge_base_is_head` and prints its line; with it set
   to the same commit, it stamps plain `merge_base` and prints nothing.
5. **Required mode reads the same anchor copy.** For a required-mode plan,
   the gate passes the anchor copy's `approved_required_binding` to
   `validate_binding` (`skills/quality-gate/required_runtime.py:457-485`) as
   the expected entry, so a working-tree binding edited after approval is
   refused (`approved binding modified`). The binding still pins the evaluator
   by path and hash (`:447`), so in required mode an upgrade or another
   install path stays a change, as today.
6. **Read-only and scoped.** Resolution and base reads use only read-only git
   (`rev-parse`, `merge-base`, `cat-file`, `show`), each with
   `--no-replace-objects` and `GIT_GRAFT_FILE` set to a path that does not
   exist; a test shows refs, `HEAD` and the index unchanged across a scored
   run. Fixtures: a `git replace` of the anchor copy's blob with a relaxed one,
   and a `.git/info/grafts` line re-parenting the start commit onto a later
   commit, leave the resolved commit and the copy read unchanged. `gate.py`
   without `--freeze-anchor` makes no git call and its payload is
   byte-identical to today's, and `checks.py` makes none (authoring stays
   frictionless, `docs/architecture.md:280`).
7. **Docs tell the truth.** The "Spec-oracle freeze & approval" threat model in
   `docs/architecture.md` (`:282`) describes the layered anchor (layer 2
   computed from the start commit when there is one), that the gate rather
   than the block's `checks.py` runs it on unattended scoring, the engine-path
   placeholder (AC9), the post-check (AC10), the fallback and the
   `merge_base_is_head` stamp, the meta-judge's stamp-only mode (AC8), the
   two-ref default branch and
   `default_ref_diverged`, the commit-before-run workflow (on either default
   ref, in a commit the branch contains; push and fetch where only
   `origin/<name>` exists), and the residuals
   (the `oracle.sh` bypass until 045-02 lands; untracked `.servo/` copies; a
   resumed run's `start_head` and layer-2 commit read from `state.json`; for
   callers with no start commit, a default ref moved back to an older
   ancestor; a direct write under `.git/`, such as an overwritten object
   file; servo's plugin code edited or added to outside a loop run or before
   it starts (AC11); for a `checks.py` block, which runs without `-I`, a file
   planted beside a vendored one, bytecode in the install's `__pycache__` or
   a user site-packages hook; a file the post-check covers rewritten during
   the oracle run and restored before it), and the loop's plugin pin (AC11).
   The `agents/runner.md:96` bullet says edits are judged against the
   committed copy.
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
   blocking a turn below threshold. It stays stamp-only until it has a start
   commit (ADR-0054 Open questions). Only the loop drivers also carry
   `SERVO_FREEZE_START` (AC1); heartbeat, campaign and the meta-judge resolve
   the configured base, then layer 2 from `HEAD` by AC1's two-ref rule
   (stamped `merge_base_is_head` when it is `HEAD`), then the worktree.
   Fixtures: with local `main` behind `origin/main` and an overlay approved on
   `origin/main` only, the meta-judge and heartbeat on a branch cut from
   `origin/main` score with no refusal (and nothing `unenforced`); in the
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
   still match. `approve` refuses a fragment whose engine is neither its own
   `checks.py` nor the vendored copy ("reinstall first"), so an older engine
   never meets a placeholder hash. A component installed before this slice
   needs no reinstall: the gate reads the same block and record and stamps it
   like any other; its raw approval stops matching at its first reinstall that
   changes the path, which then needs a re-approval, landed where the
   component is. A `spec_oracle_` block whose `checks.json` path the gate
   cannot read is stamped `{kind: "worktree", reason: "unrecognised_block"}`,
   never as anchored (a legacy `.servo/spec-oracles/` overlay is untracked and
   reads `no_base_copy`). Fixtures: an overlay approved and committed on `main`,
   reinstalled on the branch from a second plugin copy at another path,
   scores with no `spec_oracle_artifact_modified`; the same overlay with an
   approval recorded raw before this slice is refused until re-approved.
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
    Fixtures, with two approved spec-oracle components committed on `main`, the
    newer first in `COMPONENTS` as install puts it (`oracle_overlay.py:305`):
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
    plugin path the target's blocks name, and an overlay approved and
    committed on `main`:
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
| BR-1 | anchored score | gate | a layer has a copy; copy approved; working tree matches it | scores | the committed, approved oracle is the one running | AC2 |
| BR-2 | anchored score | gate | a layer has a copy; copy approved; working tree differs | rc=2 `spec_oracle_plan_modified` / `spec_oracle_artifact_modified` | the change edited its own judge | AC2 |
| BR-3 | anchored score | gate | a layer has a copy; copy `draft` / `stale` | rc=2 unapproved / stale at that commit | approval must be committed | AC3 |
| BR-4 | anchored score | gate | layers 1–2 give no copy (none resolves, or no copy at the path); start commit has one | anchored at the start commit + `start_commit` stamp with reason + one stderr line | branch-committed oracle, guarded against in-run edits, visibly weaker | AC1, AC4 |
| BR-5 | anchored score | gate | no layer has a copy, or none resolves | worktree check + reason stamp | never silent | AC4 |
| BR-6 | anchored score | gate | `SERVO_FREEZE_BASE` or `SERVO_FREEZE_START` set but unresolvable | rc=2 `freeze_base_invalid` | an explicit choice that fails is an error | AC1 |
| BR-7 | anchored score | gate | merge-base copy and start-commit copy both exist and differ | merge-base copy is the expected value | the base is authoritative when present; computed from the start commit, it predates the run | AC1, AC2 |
| BR-8 | anchored score | gate | `SERVO_FREEZE_START` set; the runner committed an edit during the run (on any branch, `main` included) | anchor is the start commit or an ancestor; the committed edit is refused like an uncommitted one | no commit made during the run is its own anchor | AC1, AC2 |
| BR-9 | anchored score | gate | no `SERVO_FREEZE_START`; merge-base of `HEAD` and `<default>` is `HEAD` | anchored there + `merge_base_is_head` stamp + one stderr line | a commit made in the scored session would be its own anchor, so it is not a full layer-2 anchor | AC4 |
| BR-10 | anchored score | gate | `SERVO_FREEZE_MERGE_BASE` set; the default ref was moved during the run | layer 2 is the run-start merge-base, not the moved ref's | no ref move during the run picks a weaker ancestor | AC1 |
| BR-11 | anchored score | gate | the block names another install's `checks.py` (an older servo, another machine) | the gate's check runs regardless; a reinstall that changes only the engine path is not a change | the servo that installed a block does not decide the check | AC2, AC9 |
| BR-12 | layer 2 | gate / loop | both `refs/heads/<name>` and `refs/remotes/origin/<name>` exist; one merge-base is an ancestor of the other | the later merge-base is layer 2 (local on a tie); stamp carries `default_ref` and `local_behind_remote` | a stale local branch does not hold the anchor back; an unpushed local approval still counts | AC1, AC4 |
| BR-13 | layer 2 | gate / loop | neither merge-base is an ancestor of the other | layer 2 not used; layer 3 or worktree with reason `default_ref_diverged` | no guess between diverged default refs | AC1, AC4 |
| BR-14 | post-check | gate | once the oracle exits, a file the gate checked before the oracle ran differs from what it read then | rc=2 `oracle_modified_during_run`, no score, no `freeze_anchor` | the change's tests rewrote a component's oracle mid-run; one restored before then is a stated residual | AC10 |
| BR-15 | stamp-only score | gate (meta-judge) | `--freeze-anchor stamp`; a refusal this spec defines would fire | no refusal; `freeze_anchor.unenforced` names it; the oracle scores as today | the hook fails open on any refusal, so refusing would only stop it blocking | AC8 |
| BR-16 | before each gate call | loop drivers | a pinned directory differs from its run-start hashes (a file changed, added or removed), or a block names a `checks.py` outside them | the gate is not run; the run ends on `plugin_modified_during_run` | servo's scoring code is in the run's write reach; the hashes are not | AC11 |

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
      deferred during implementation.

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

**Anti-horizontal-phasing check:** After this slice, an overlay approved on the
default branch can no longer be relaxed and re-hashed by a branch or a loop
run scored unattended (the meta-judge records it), whichever servo installed
its block, and one committed
only on the branch can no longer be by a loop run, even
when the runner commits the edit, moves `main` back, or the loop runs on `main`
itself, or its tests make the edit mid-run and leave it; the refusal names the
commit it checked against. A loop run whose runner edits servo's own scoring
code ends before that code scores (AC11). An edit its tests undo before the
oracle exits still scores, and so does plugin code edited outside a loop
(stated residuals). Dropping
`--enforce-freeze` from the block no longer skips it (the gate runs the check);
the remaining bypass — editing the spliced block in `oracle.sh` to score
without the engine — is stated in the docs and closed by 045-02.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
