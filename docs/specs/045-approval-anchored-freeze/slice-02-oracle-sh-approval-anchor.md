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

## Slice 045-02 — oracle-sh-approval-anchor

**Goal:** Unattended scoring refuses when the working tree's or `HEAD`'s
`oracle.sh` differs from its anchor copies (045-01's anchor: a configured base
that holds a copy, else each component's approval commit, and the skeleton's own
ref), compared region by region (ADR-0054 constraint 5), so a run cannot change
the threshold default, the component weights or list, or the spliced score
functions (including the engine each spec-oracle block runs) that judge it,
before the oracle runs or, left in place, during it (AC8), while an oracle
installed and approved on a branch scores at its approval commit. A loop also
refuses any change to `oracle.sh` during its run, and approving anchors no other
`oracle.sh` change the user was not shown (AC9). Attended `gate.py` runs are
unchanged: the developer owns `oracle.sh` (`docs/product-vision.md:176`).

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
- ⬜ [ADR-0054](../../decisions/adr-0054-approval-anchored-freeze.md) Accepted
  (constraint 5: anchoring applies to unattended scoring only).

**Acceptance Criteria:**

1. **Anchored gate refuses a modified oracle, region by region.** `gate.py
   <target> --freeze-anchor base` resolves anchors with 045-01's resolver (one
   implementation) and splits `oracle.sh` into regions, matching blocks and
   entries as install and uninstall do (`oracle_overlay.py:279-305`,
   `:416-420`):
   - a **component region** is one `# SEED:start <name>` … `# SEED:end <name>`
     block plus its `"<name>:<weight>"` COMPONENTS entry. When the block names
     a tracked definition (a spec-oracle block's `checks.json`,
     `oracle_overlay.py:79-92`; an eval-authoring block's, from 045-03 AC1)
     and the component has an anchor, the region is compared at that anchor,
     whose `oracle.sh` holds the block (045-01 AC3's approving command commits
     it; in required mode the install, so the required driver is there too);
   - the **skeleton** is everything else (`THRESHOLD`, the driver), compared at
     a configured base that holds `oracle.sh`, so a component that falls back
     to its approval commit (045-01 AC1) never moves it, else at the commit
     `refs/servo/approved/_skeleton` names, whatever `HEAD`'s history (no
     component name starts with `_`: `skills/spec-oracle/oracle_overlay.py:63`,
     `:133`; `skills/eval-authoring/eval_authoring.py:646`, `:1287`). Only AC9
     moves that ref; the loops read it with the others (045-01 AC1's map
     carries it as `_skeleton`). A block that names no definition (scaffolded
     baseline blocks, presets, and, until 045-03, eval-authoring blocks), or a
     component with no anchor whose block the skeleton's anchor holds, is
     compared with the skeleton, so a definition-less block the skeleton's
     anchor lacks is a skeleton difference, refused, never unheld;
   - any other component region is **unheld**: it is left out of every
     comparison and scores, stamped (AC3). With no skeleton ref and no
     configured base that holds `oracle.sh`, the skeleton is unheld too, with
     its definition-less blocks.

   Each region of the working tree's `oracle.sh` and of `HEAD`'s must hold
   the same non-blank lines in the same order as at its anchor. A spec-oracle
   block's referenced engine path (045-01 AC9) compares as a fixed
   placeholder when the working tree's names servo's own `checks.py` (the
   spec-oracle sibling of the running `gate.py`; a vendored gate has none) or
   the same path as the anchor copy; any other path is a difference, so a run
   cannot point a block at a script of its own. Otherwise the gate exits 2
   with `status: env_error`, `reason: oracle_modified_vs_base`, without
   running the oracle; the payload's `freeze_anchor` names the commit and
   source compared with and adds `region` (the component's name when the
   differing lines are in a component region, else `"skeleton"`), and the
   message prints `git diff <sha> -- oracle.sh` and offers two actions:
   restore the hunks (`git restore --source=<sha> -p oracle.sh`, hunk by hunk,
   since other regions may be newer than `<sha>`), which for the skeleton, it
   says plainly, reverts to the last accepted skeleton, the ref's; or, for a
   wanted change, re-approve with the diff reviewed (AC9; for the skeleton,
   with `--accept-oracle-sh`). It never suggests a bare re-approval. So an
   anchor copy that exists and differs is refused, and an unheld component is
   not (ADR-0054 constraint 5).

   **Commands that complete no approval write no ref** (045-01 AC3), so the gate
   compares what they leave as any edit: a plain reinstall that changes no byte
   scores as before, and one that changes the region (a new `--weight`) is
   refused until re-approved (AC9); an `uninstall`, any skill's, leaves no
   region of the component in the copy it edits, so nothing of it is compared
   there (removing a definition-less block is a skeleton difference); a preset
   install adds a definition-less block, refused until an approval accepts it
   (AC9), or stamped `no_base_copy` in a clone with no skeleton ref; a `--force`
   re-scaffold (refused in required mode,
   `skills/scaffold-init/scaffold.py:548-555`) is the same: a held region it
   changes is refused until re-approved (AC9).

   **A loop pins `oracle.sh` from run start.** Beside 045-01 AC11's
   directories, each loop driver hashes `oracle.sh` at run start, in memory;
   before each `_invoke_gate`, a difference ends the run with
   `oracle_modified_during_run`, `path: "oracle.sh"`, without running the
   gate. No step of a run changes it (the loop only checks it exists,
   `skills/agent-loop/loop.py:1872`), so a component the run adds ends it.
2. **Matching oracle scores as today, with the anchor recorded.** When every
   region matches, the oracle runs unchanged and the payload's
   `freeze_anchor` (045-01 AC4; v1 and v2) adds the skeleton's anchor, and
   `components: {<name>: {kind, ref?, source?, reason?}}` names every
   component whose block names a definition, and every unheld one.
   `schema_version` stays 1.
3. **Explicit fallback.** An unheld component (AC1) carries 045-01 AC4's
   worktree stamp under `freeze_anchor.components` (`reason: "no_approval_ref"`
   when its block names a definition, else `"no_base_copy"`, only beside an
   unheld skeleton), and an unheld skeleton carries it (`no_base_copy`) as the
   payload's own `freeze_anchor`; stderr carries one line for each. With no copy
   of `oracle.sh` at any anchor, the oracle runs as today, worktree-anchored.
4. **Unattended callers get the region check.** The callers 045-01 AC8 lists
   run it through the same `--freeze-anchor` flag (the meta-judge's `stamp`),
   with the same anchors. Fixtures, each with one component approved before
   the slice's own:
   - the slice's spec-oracle installed and approved on a branch: a loop run,
     heartbeat and the meta-judge score, each component under
     `freeze_anchor.components` at its own approval commit, and 045-01 AC2's
     branch fixture still ends at 045-01's refusal;
   - a loop runner that lowers the `THRESHOLD` default, edits that block
     (dropping `--enforce-freeze`, or pointing its engine at another script),
     moves its COMPONENTS entry out of the array or adds a block ends on the
     pin's `oracle_modified_during_run`, also under the goal driver with the
     runner editing the vendored `gate.py` to skip the region check;
   - the same edits made before the run, committed or not, and under
     heartbeat (whose dispatch worktree gets the target's live `oracle.sh`,
     `skills/heartbeat/heartbeat.py:1853-1856`): `oracle_modified_vs_base`
     naming the region (`skeleton` for `THRESHOLD`, whose message says that
     restoring reverts to the last accepted skeleton; an added block naming a
     definition with no ref is stamped `no_approval_ref` instead); the
     meta-judge records them as `unenforced` (045-01 AC8);
   - `THRESHOLD` raised and then any component re-approved with
     `--accept-oracle-sh` (AC9), its slice transitioned since planning (no
     re-plan, 045-01 AC3): scores; the same re-approval without the flag:
     refused `oracle_sh_unreviewed` with the `THRESHOLD` hunk printed, no
     commit, no ref, and the gate still refuses `region: "skeleton"`; B's
     approved block edited, then A re-approved, with or without the flag:
     refused the same way naming B, so re-approving A never adopts an edit to
     B; a reinstall by a plugin copy at another path, scored by that copy's
     `gate.py`, is not refused; a plain reinstall with a new `--weight` is
     refused, naming the component, until re-approved with the flag; an
     approved component uninstalled and committed: the others score;
   - a required-mode component, first enable, beside a plain one approved
     before: after `approve` then `install --enable-required`, the skeleton
     ref names the install's commit, and its region and the skeleton, now
     ending in `runtime.DRIVER`, score there, the plain component at its own;
     after the removal flow's second install, its region scores at that
     install's commit, the skeleton ref unmoved; under a base configured to a
     commit before the first enable, the skeleton is refused there (`region:
     "skeleton"`), as a `THRESHOLD` change is;
   - in one clone, branches X and Y forked from `main`, each approving its own
     component: X's approval accepts a raised `THRESHOLD` with the flag, moving
     the skeleton ref to X's commit; Y is then refused `region: "skeleton"`,
     and its approval without the flag `oracle_sh_unreviewed`, until it merges
     X (then approves with no flag, the ref unmoved) or accepts the
     difference; with Y approved before X or after merging it, `main` with both
     merged scores, each component at its own commit and the skeleton at X's;
     with Y's acceptance instead, the ref names Y's commit and the merged
     `main` is refused `region: "skeleton"`, restoring offered as a revert to
     Y's skeleton;
   - a preset block installed on a branch and merged into `main`, never
     accepted: refused `region: "skeleton"` on both, not stamped
     `no_base_copy`; once an approval accepts it with the flag, it scores;
   - a clone holding only 045-01's refs: the skeleton and its blocks stamped
     `no_base_copy`; its first approval shows the skeleton against `HEAD`'s
     copy and writes the skeleton ref at its commit, after which they score
     anchored; a second approval with no skeleton difference leaves the ref;
   - two components approved on a branch that is squash-merged into `main`,
     then on a new branch `THRESHOLD` raised and a third component approved
     with the flag: scores, the first two stamped `approval_off_history`
     (045-01 AC1);
   - a base configured to a commit before a component approved on the branch,
     its refs fetched, whose approval also lowered `THRESHOLD`, with the flag:
     the component's region scores at its approval commit, and the skeleton is
     refused at the base (`region: "skeleton"`).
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
   "until 045-02" residual and says that an unheld component is bash that can
   reach the whole file, that approving shows any other `oracle.sh` change and
   anchors it only under `--accept-oracle-sh` (AC9), so a skeleton change
   counts once a re-approval accepts it and moves the skeleton ref, refusing
   other branches until they merge it, that a loop pins `oracle.sh` from run
   start, that the meta-judge only stamps and runs the target's vendored
   `gate.py`, and that an `oracle.sh` rewritten mid-run and restored before the
   post-check (AC8) still scores.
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
9. **Approving shows the rest of `oracle.sh`.** 045-01 AC3 checks the
   component's own block; this AC covers whatever else its commit would anchor
   (ADR-0054 constraint 2). Before any write, each command that completes an
   approval (045-01 AC3; 045-03 AC1) splits the working tree's `oracle.sh`,
   after its own splice, as AC1 does, and compares each region with the copy the
   gate would compare it with now: another anchored component's region at that
   component's anchor; the skeleton, with the blocks AC1 compares with it, at
   the skeleton's anchor, else, with no skeleton ref, at `HEAD`'s copy (none
   there: all of it differs); its own COMPONENTS entry at its own anchor, when
   it has one (a first approval prints the weight it adds). An unheld component
   (AC1) is left to its own approval (045-01 AC3's block check); this commit may
   hold its block, but it scores `no_approval_ref` until then (AC3). Required
   mode exempts nothing, but splits the check: a required plan's `approve` binds
   the working tree's `THRESHOLD`
   (`skills/spec-oracle/oracle_overlay.py:517-519`) and servo's driver
   (`driver_hash`, `skills/quality-gate/required_runtime.py:452-453`), so before
   it writes `checks.json` it runs this check on the skeleton (`THRESHOLD` and
   the driver) and, on first enable, prints the `THRESHOLD` it binds once; the
   install that completes the approval checks the rest of the file, the skeleton
   being pinned by that binding and the install's driver prefix hash
   (`oracle_overlay.py:328-367`), its own swap to `runtime.DRIVER` included, so
   it accepts that swap and the bound `THRESHOLD` as skeleton differences. On
   any difference the command prints `git diff <anchor> -- oracle.sh` for those
   hunks and exits non-zero with `oracle_sh_unreviewed`, naming each region,
   with no commit and no ref, unless the user passes `--accept-oracle-sh`; it
   then commits as 045-01 AC3 says, and the commit message names the flag
   (ADR-0054 kill criterion 2 counts it). A differing region of another anchored
   component refuses even with the flag: only that component's own approval
   re-anchors it (AC1). **Only this moves the skeleton ref.** Beside the
   component's ref, under 045-01 AC3's rules, the command runs `git update-ref
   --create-reflog refs/servo/approved/_skeleton HEAD` when the clone has no
   skeleton ref or it accepted a skeleton difference (with the flag, or in
   required mode as above); any other approval leaves the ref where it is.
   Fixtures (AC4 has the `THRESHOLD` and other-component ones):
   - plan, install and approve with nothing else changed: no diff, no flag
     needed, and a second component installed and approved likewise;
   - a baseline block's command given `|| true` before a first approval,
     uncommitted: refused, the hunk shown against `HEAD`; with the flag,
     committed and anchored;
   - a component's own entry re-weighted by hand, then re-approved: refused
     without the flag, the entry's hunk shown;
   - required mode, first enable: the driver swap needs no flag; a baseline
     block edited before the install is refused as above; a lowered
     `THRESHOLD` before `approve`: `approve` refuses `oracle_sh_unreviewed`
     with the hunk printed and `checks.json` unchanged, and with the flag
     binds it, prints it, and the install needs no second flag for it.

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
edits its own `oracle.sh` — to lower the bar, re-weight a component, add one,
or drop the freeze flag — stops with a named refusal instead of passing, as
does any caller scoring an `oracle.sh` changed since its approvals and left in
place; a branch that installed and approved its own oracle scores; an
approval anchors no `oracle.sh` change it did not show; and every gate
payload says which oracle it trusted.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
