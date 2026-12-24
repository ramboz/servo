---
status: DRAFT
dependencies: [045-01, adr-0054, adr-0002, adr-0004]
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

## Slice 045-02 — oracle-sh-base-anchor

**Goal:** Unattended scoring refuses when the working tree's `oracle.sh` differs
from its anchor copies (045-01's layers), compared region by region (ADR-0054
constraint 5), so a run cannot change the threshold default, the component
weights or list, or the spliced score functions (including the engine each
spec-oracle block runs) that judge it, before the oracle runs or, left in
place, during it (AC8), while an oracle
installed and approved on a branch still scores: anchored at the start commit
under a loop, stamped worktree-anchored elsewhere. Attended
`gate.py` runs are unchanged: the developer owns `oracle.sh`
(`docs/product-vision.md:176`).

**Context (probed):** on the ordinary path, nothing pins `oracle.sh`. The
`THRESHOLD` default (`templates/oracle.sh.template:25`) and `COMPONENTS` weights
(`:28-30`) are plain text; the loop checks only that the file exists
(`skills/agent-loop/loop.py:1872`) and that the tree is clean at start
(`loop.py:4447`). Required-policy mode does pin `oracle.sh` and the threshold
default (`skills/quality-gate/required_runtime.py:480-482`, `:740-745`); this
slice gives the ordinary path a base-anchored equivalent and leaves required
mode's pins as they are. The file is shared: spec-oracle `install` and
eval-authoring `emit --target` splice a SEED block and a COMPONENTS entry into
it (`skills/spec-oracle/oracle_overlay.py:277-309`,
`skills/eval-authoring/eval_authoring.py:1383-1386`), as do the presets
(`skills/design-eval/design_eval.py:321-323`,
`skills/content-fidelity/content_fidelity.py:175-177`); the rest comes from
scaffolding (`skills/scaffold-init/scaffold.py:440-455`). Required mode's
driver check already compares the file with SEED blocks, COMPONENTS entries
and blank lines left out (`oracle_overlay.py:342-356`).

**DoR:**
- ⬜ 045-01 DONE (the resolver, `--freeze-anchor base` and the unattended
  callers that pass it exist).
- ⬜ [ADR-0054](../../decisions/adr-0054-base-anchored-freeze.md) Accepted
  (constraint 5: anchoring applies to unattended scoring only).

**Acceptance Criteria:**

1. **Anchored gate refuses a modified oracle, region by region.** `gate.py
   <target> --freeze-anchor base` resolves anchors with 045-01's resolver (one
   implementation, same layers) and, when some layer has a copy of
   `oracle.sh`, splits the file into regions, matching blocks and entries as
   install and uninstall do (`oracle_overlay.py:279-305`, `:416-420`):
   - a **component region** is one `# SEED:start <name>` … `# SEED:end <name>`
     block plus its `"<name>:<weight>"` COMPONENTS entry. When the block names
     a tracked definition (a spec-oracle block's `checks.json`,
     `oracle_overlay.py:79-92`; an eval-authoring block's, from 045-03 AC1)
     that some layer's commit holds, the region is anchored at the commit
     045-01's resolver finds for that definition; otherwise (no layer holds
     it, or the block names none: scaffolded baseline blocks, presets, and,
     until 045-03, eval-authoring blocks), at the first layer whose
     `oracle.sh` has a block of that name;
   - a component region no layer holds by either route is **unheld**: it is
     left out of every comparison and scores, stamped (AC3). Under a start
     commit whose tree has an `oracle.sh`, it is refused instead
     (`oracle_modified_vs_base` with its region): the run began from that tree
     (ADR-0054 fact 6), so the run added it;
   - the **skeleton** is everything else (`THRESHOLD`, the driver). It is
     anchored at the first layer with a copy of `oracle.sh`.

   For each commit that anchors a region, the working tree's `oracle.sh` and
   that commit's copy must hold the same non-blank lines in the same order
   once the component regions anchored at other commits are removed from both.
   A spec-oracle block's referenced engine path (045-01 AC9) compares as a
   fixed placeholder when the working tree's names servo's own `checks.py`
   (the spec-oracle sibling of the running `gate.py`; a vendored gate has
   none) or the same path as the anchor copy; any other path is a
   difference, so a run cannot point a block at a script of its own.
   Otherwise the gate exits 2 with `status: env_error`, `reason:
   oracle_modified_vs_base`, without running the oracle; the payload's
   `freeze_anchor` names the commit and source compared with and adds
   `region` (the component's name when the differing lines are in a component
   region, else `"skeleton"`), and the message suggests `git diff <sha> --
   oracle.sh`. A component whose definition is committed at a layer whose
   `oracle.sh` lacks its block is refused there: commit the install with the
   approval. So an anchor copy that exists and differs is refused, and an
   unheld component is not (ADR-0054 constraint 5).
2. **Matching oracle scores as today, with the anchor recorded.** When every
   region matches, the oracle runs unchanged and the payload's
   `freeze_anchor` (045-01 AC4; v1 and v2) adds the skeleton's anchor, and
   `components: {<name>: {ref, source, reason?}}` also names each other
   component anchored at another commit. `schema_version` stays 1.
3. **Explicit fallback.** Below layer 2, for the skeleton or any component,
   the payload carries 045-01 AC4's stamp (`source: "start_commit"` with
   `reason`, or `kind: "worktree"` with `reason`) and stderr carries one line
   saying so, as it does for a `merge_base_is_head` stamp; an unheld
   component (AC1) carries `{kind: "worktree", reason: "no_base_copy"}` under
   `freeze_anchor.components`. With no copy of `oracle.sh` at any layer, the
   oracle runs as today, worktree-anchored.
4. **Unattended callers get the region check.** The callers 045-01 AC8 lists
   run it through the same `--freeze-anchor` flag (the meta-judge's `stamp`),
   with the same anchors.
   Fixture: a loop whose runner lowers the `THRESHOLD` default in `oracle.sh`
   halts on an `oracle_modified_vs_base` env-error instead of recording a pass,
   once with `oracle.sh` at the merge-base, once only at the start commit, once
   on `main` with the runner committing the edit, and once under the goal
   driver with the runner also editing the vendored `gate.py` to skip the
   region check. Branch fixture: the merge-base `oracle.sh` predates the
   slice's spec-oracle block, and the install and approval are committed on
   the branch. A loop run scores, with
   that component under `freeze_anchor.components` at `start_commit`, and
   045-01 AC2's branch fixture still ends at 045-01's refusal. A runner that
   edits that block (dropping `--enforce-freeze`, or pointing its engine at
   another script), moves its COMPONENTS entry out of the array, or adds a
   block (naming a new, uncommitted definition) halts on
   `oracle_modified_vs_base` naming the region; a reinstall by a plugin copy at
   another path, scored by that copy's `gate.py`, does not. On the same branch,
   with no start commit, heartbeat's preflight and the meta-judge score, with
   that component stamped `{kind: "worktree", reason: "no_base_copy"}`, whether
   its install is committed or not. A branch edit to a component landed on
   `main` is still refused by heartbeat with its region, and recorded as
   `unenforced` by the meta-judge (045-01 AC8);
   heartbeat copies the target's live `oracle.sh` into its dispatch worktree
   (`skills/heartbeat/heartbeat.py:1853-1856`), so it also refuses an
   uncommitted edit to a landed region. Stale-local
   fixture: a skeleton change and a new component landed on `origin/main`
   while local `main` lags; on a branch cut from `origin/main`, a loop run,
   heartbeat and the meta-judge score with no `oracle_modified_vs_base`,
   refused or `unenforced` (045-01 AC1's two-ref layer 2).
5. **Attended default unchanged.** `gate.py <target>` without the flag produces
   the same payload and exit code as today and makes no git call.
6. **Threshold source is visible.** When anchored, the payload records
   `threshold_source: "oracle_default" | "environment"`, so a pass reached
   through a caller's `THRESHOLD=` environment override can be told apart. The
   override itself is the caller's decision and outside the anchor; required
   mode already records it as `threshold_override`
   (`required_runtime.py:736-737`).
7. **Docs.** `docs/architecture.md` (the quality-gate JSON contract and the
   agent-loop guardrails table) documents `--freeze-anchor`, the region rule,
   `oracle_modified_vs_base` with its `region`, `freeze_anchor` (with
   `components`) and `threshold_source`; the threat-model paragraph drops the
   "until 045-02" residual and says that a component anchored at the start
   commit, or unheld, is bash that can reach the whole file, that the
   meta-judge only stamps and runs the target's vendored `gate.py`, and that an
   `oracle.sh` rewritten mid-run
   and restored before the post-check (AC8) still scores.
8. **Checked again after the oracle exits.** Under `--freeze-anchor base`, the
   gate hashes `oracle.sh` before running it and, with 045-01 AC10's
   post-check, again once it exits; any difference refuses as 045-01 AC10
   does, with `path: "oracle.sh"`. bash reads the file's closing lines
   (`templates/oracle.sh.template:91-93`) only after the components have run,
   so code a component writes over them in place runs as the oracle's own;
   left in place, this refuses it. Fixtures, with a component whose `command`
   overwrites those lines in place to print `oracle: composite=1.0000` and
   exit 0, under a `THRESHOLD` the real score misses: left in place →
   `oracle_modified_during_run`, where before this AC the run passes; with the
   substituted lines restoring the original bytes before they exit → the
   forged pass scores (ADR-0054 constraint 6's residual, asserted so it stays
   documented).

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages regenerated (`build_host_packages.py`) and `--check`
      clean, since `gate.py`, `loop.py` and the meta-judge template ship in
      every host copy.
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

**Anti-horizontal-phasing check:** After this slice, an unattended loop that
edits its own `oracle.sh` — to lower the bar, re-weight a component, or drop the
freeze flag, before the oracle runs or mid-run without undoing it — stops with
a named refusal instead of passing, a branch
that installed its own oracle still scores (stamped worktree-anchored where
there is no start commit), and every gate payload says which oracle it
trusted.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
