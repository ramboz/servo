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
weights or list, or the spliced score functions (including the
`--enforce-freeze` flag 045-01 relies on) that judge it, while an oracle
installed and approved on a branch still scores under a loop. Attended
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
- ⬜ 045-01 DONE (the anchor resolver exists and is loadable from `gate.py`'s
  portable closure).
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
     045-01's resolver finds for that definition;
   - the **skeleton** is everything else, including component regions with no
     such definition (scaffolded baseline blocks, presets, and, until 045-03,
     eval-authoring blocks). It is anchored at the first layer with a copy of
     `oracle.sh`.

   For each commit that anchors a region, the working tree's `oracle.sh` and
   that commit's copy must hold the same non-blank lines in the same order
   once the component regions anchored at other commits are removed from both.
   Otherwise the gate exits 2 with `status: env_error`, `reason:
   oracle_modified_vs_base`, without running the oracle; the payload's
   `freeze_anchor` names the commit and source compared with and adds
   `region` (the component's name when the differing lines are in a component
   region, else `"skeleton"`), and the message suggests `git diff <sha> --
   oracle.sh`. A component whose definition is committed at a layer whose
   `oracle.sh` lacks its block is refused there: commit the install with the
   approval.
2. **Matching oracle scores as today, with the anchor recorded.** When every
   region matches, the oracle runs unchanged and the JSON payload (v1 and v2)
   adds `freeze_anchor`: the skeleton's anchor, plus `components: {<name>:
   {ref, source, reason?}}` for each component anchored at another commit.
   This is an additive field under ADR-0002 clause 2; `schema_version` stays
   1, and absent means unanchored.
3. **Explicit fallback.** Below layer 2, for the skeleton or any component,
   the payload carries 045-01 AC4's stamp (`source: "start_commit"` with
   `reason`, or `kind: "worktree"` with `reason`) and stderr carries one line
   saying so, as it does for a `merge_base_is_head` stamp; with no copy of
   `oracle.sh` at any layer, the oracle runs as today, worktree-anchored.
4. **Unattended callers ask for the anchor.** `loop.py`'s `_invoke_gate`
   (`loop.py:3776`, both drivers: `:4866`, `:5644`), heartbeat's
   `_run_gate_json` (`skills/heartbeat/heartbeat.py:1707`, which campaign's
   advisory re-check reuses) and the meta-judge script
   (`templates/meta-judge.sh.template:55`) pass `--freeze-anchor base`. Only
   the loop drivers also carry `SERVO_FREEZE_START` (045-01 AC1); heartbeat,
   campaign and the meta-judge have no start commit and resolve the configured
   base, the merge-base of `HEAD` (stamped `merge_base_is_head` when it is
   `HEAD`), then the worktree. The goal driver's in-transcript gate runs,
   issued by the agent (`loop.py:5111`), are not the verdict and are
   unchanged; its final gate runs servo's own `gate.py` (`GATE_PATH`,
   `loop.py:411`), as the loop driver's does, instead of the untracked copy it
   vendors into the target at run start (`:5409`, `:5644`). `loop.py
   --freeze-base <ref>`, or an inherited `SERVO_FREEZE_BASE`, is resolved to a
   commit at run start; the loop exports that sha to the gate and records
   `freeze_anchor` in `state.json` (additive under ADR-0004).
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
   edits that block (dropping `--enforce-freeze`), moves its COMPONENTS entry
   out of the array, or adds a block halts on `oracle_modified_vs_base` naming
   the region. On the same branch, heartbeat and the meta-judge refuse with the
   component's region (no start commit; ADR-0054 Open questions); heartbeat
   copies the target's live `oracle.sh` into its dispatch worktree
   (`skills/heartbeat/heartbeat.py:1853-1856`), so it also refuses an
   uncommitted oracle edit. In the meta-judge, the refusal fails open like
   every gate env-error there (`skills/oracle-hook/SKILL.md:71`).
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
   commit is bash that can reach the whole file, and that the meta-judge runs
   the target's vendored `gate.py`.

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
freeze flag — stops with a named refusal instead of passing, a loop on a branch
that installed its own oracle still scores, and every gate payload says which
oracle it trusted.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
