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

**Goal:** `checks.py --enforce-freeze` reads the spec-oracle's approval record —
`approval_status`, `approved_content_hash`, `approved_artifacts`, and in
required mode `approved_required_binding` — from the anchor's copy of
`checks.json` instead of the working tree's: the configured base, else the
default-branch merge-base, else the run's start commit (ADR-0054 constraint 2).
A change that edits a check and rewrites its recorded hash in the same file is
then refused. Where no layer has a copy, the freeze runs against the working
tree as it does today and says so.

**DoR:**
- ⬜ [ADR-0054](../../decisions/adr-0054-base-anchored-freeze.md) Accepted.
- ⬜ Home for the anchor resolver agreed at arch review. It must be reachable
  from `checks.py` (referenced or vendored), `gate.py`'s portable closure
  (045-02) and the eval harness (045-03) through the existing dynamic-load
  pattern, never a static cross-skill import.
- ✅ Fixture: a scratch git repo with an approved overlay committed on `main`
  and a feature branch, built in the test (no network).

**Acceptance Criteria:**

1. **Anchor resolution.** Under `--enforce-freeze`, the anchor for the
   overlay's `checks.json` is the first layer whose commit has a copy at the
   same repo-relative path:
   1. `SERVO_FREEZE_BASE` when set; it must resolve to a commit, otherwise rc=2
      with reason `freeze_base_invalid` (a configured base that does not
      resolve is an error, not a fallback);
   2. unset, `git merge-base HEAD <default>`. `<name>` is the target of
      `refs/remotes/origin/HEAD` minus `origin/` when set, else `main`, else
      `master`; `<default>` is `refs/heads/<name>` when it exists, else
      `refs/remotes/origin/<name>`;
   3. `SERVO_FREEZE_START` when set; it must resolve to a commit, otherwise
      rc=2 `freeze_base_invalid`;
   4. otherwise no anchor.

   A configured base replaces layer 2, not layer 3. No network call is made.
   Both loop drivers set `SERVO_FREEZE_START` to their recorded `start_head`
   (`skills/agent-loop/loop.py:4501`, `:5452`) in the environment of every
   `_invoke_gate` call (`:3776`), from the in-memory state on a fresh run and
   the persisted one on a resume; a run with no `start_head` sets nothing.
   Fixtures cover each layer, a local `main` ahead of `origin/main` (local
   wins) and a checkout with only `origin/main` (remote used).
2. **The anchor copy's record is the expected value.** When a layer's commit
   has the overlay's `checks.json`, the freeze compares the working tree's plan
   content hash, `oracle.sh.fragment` and (when vendored) `checks.py` against
   the hashes recorded in *that copy*. Fixture: approve and commit on `main`;
   on the branch, relax a check and recompute `approved_content_hash` in the
   working tree. Before this slice the component exits 0; after, rc=2
   `spec_oracle_plan_modified`, with stderr naming the anchor
   (`base <short-sha> via merge_base`). Second fixture: the approved overlay is
   committed only on the branch; a loop run whose runner relaxes and re-hashes
   it ends rc=2 with stderr naming `base <short-sha> via start_commit`.
3. **Approval has to be committed.** An anchor copy that is `draft` or `stale`
   while the working tree says `approved` → rc=2 `spec_oracle_unapproved` or
   `spec_oracle_stale`. The message names the source and short sha and says
   how to fix it: for `merge_base`, commit the approval on `<default>` (in a
   checkout with only `origin/<name>`, push and fetch it) or set
   `SERVO_FREEZE_BASE` to a reviewed commit; for `start_commit`, commit the
   approval before starting the run; for `configured`, set `SERVO_FREEZE_BASE`
   to a commit that carries the approval.
4. **Explicit fallback.** Below layer 2, stderr carries exactly one line and
   every ledger row of that run carries the stamp:
   - start commit: `spec-oracle: freeze anchored to start commit <short-sha> (<reason>)`;
     `freeze_anchor: {kind: "base", ref: <sha>, source: "start_commit", reason}`;
   - no anchor (no layer has a copy): today's working-tree comparison runs
     unchanged; `spec-oracle: freeze anchored to worktree (<reason>)`;
     `freeze_anchor: {kind: "worktree", reason}`.

   `reason` says why layer 2 was not used, one of `not_a_git_work_tree`,
   `no_default_branch`, `base_object_missing`, `no_base_copy` (a configured
   base with no copy also reads `no_base_copy`). A run anchored at layer 1 or
   2 prints no notice line (a refusal still names its anchor, AC2); its rows
   carry
   `freeze_anchor: {kind: "base", ref: <sha>, source: "configured" | "merge_base"}`,
   and a `merge_base` stamp adds `default_ref` (for example `refs/heads/main`).
5. **Required mode reads the same anchor copy.** For a required-mode plan,
   `validate_binding` (`skills/quality-gate/required_runtime.py:457-485`)
   receives the anchor copy's `approved_required_binding` as the expected entry,
   so a working-tree binding edited after approval is refused
   (`approved binding modified`).
6. **Read-only and scoped.** Resolution and base reads use only read-only git
   (`rev-parse`, `merge-base`, `cat-file`, `show`); a test shows refs, `HEAD`
   and the index unchanged across a scored run. `checks.py` without
   `--enforce-freeze` makes no git call and its output is byte-identical to
   today's (authoring stays frictionless, `docs/architecture.md:280`).
7. **Docs tell the truth.** The "Spec-oracle freeze & approval" threat model in
   `docs/architecture.md` (`:282`) describes the layered anchor, the fallback,
   the commit-before-run workflow (local default branch; push and fetch where
   only `origin/<name>` exists), and the residuals (the `oracle.sh` bypass until
   045-02 lands; untracked `.servo/` copies; a resumed run's `start_head` read
   from `state.json`). The `agents/runner.md:96` bullet says edits are judged
   against the committed copy.

### Behavioral rules

| Rule | Operation/control | Actor | State/precondition | Outcome | Rationale | AC |
|------|-------------------|-------|--------------------|---------|-----------|----|
| BR-1 | enforced score | oracle component | a layer has a copy; copy approved; working tree matches it | scores | the committed, approved oracle is the one running | AC2 |
| BR-2 | enforced score | oracle component | a layer has a copy; copy approved; working tree differs | rc=2 `spec_oracle_plan_modified` / `spec_oracle_artifact_modified` | the change edited its own judge | AC2 |
| BR-3 | enforced score | oracle component | a layer has a copy; copy `draft` / `stale` | rc=2 unapproved / stale at that commit | approval must be committed | AC3 |
| BR-4 | enforced score | oracle component | layers 1–2 give no copy (none resolves, or no copy at the path); start commit has one | anchored at the start commit + `start_commit` stamp with reason + one stderr line | branch-committed oracle, guarded against in-run edits, visibly weaker | AC1, AC4 |
| BR-5 | enforced score | oracle component | no layer has a copy, or none resolves | worktree check + reason stamp | never silent | AC4 |
| BR-6 | enforced score | oracle component | `SERVO_FREEZE_BASE` or `SERVO_FREEZE_START` set but unresolvable | rc=2 `freeze_base_invalid` | an explicit choice that fails is an error | AC1 |
| BR-7 | enforced score | oracle component | merge-base copy and start-commit copy both exist and differ | merge-base copy is the expected value | the base is authoritative when present | AC1, AC2 |

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages regenerated (`build_host_packages.py`) and `--check`
      clean, since `loop.py` changes (AC1).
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
run, and one committed only on the branch can no longer be by a loop run; the
refusal names the commit it checked against. The remaining bypass — editing
the spliced block in `oracle.sh` to drop `--enforce-freeze` — is stated in the
docs and closed by 045-02.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
