---
status: DRAFT
dependencies: [045-01, 045-02, adr-0054, adr-0005, adr-0024]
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

## Slice 045-03 — eval-freeze-approval-anchor

**Goal:** The shared eval freeze (`validate_freeze`,
`skills/_common/fidelity_eval.py:275-299`) reads `approval_status`,
`approved_content_hash` and the frozen `hashes` for an eval-authoring component
from the anchor copy (045-01's anchor) of its tracked definition
(`<spec_dir>/eval/<spec-id>/<eval>/config.json`), so a run cannot re-freeze the
installed copy under `.servo/<component>/` with a lower threshold or a weaker
rubric, and the component's `oracle.sh` block pins the installed runtime that
runs that check, so a run cannot swap the code instead, before the oracle runs
or, left in place, during it (AC8). Preset evals with no
tracked definition are stamped worktree-anchored on every ledger record.

**Context (probed):** `emit_target` freezes the tracked spec-dir copy
(`skills/eval-authoring/eval_authoring.py:1404-1446`), then `install_component`
copies it into the git-ignored `.servo/<component>/config.json` without
recording where it came from (`:1375-1381`). The spliced fragment calls
`.servo/<component>/score.py` (`:1322-1333`), a copy beside a copied
`fidelity_eval.py` (`:1377-1380`); that `score.py` loads
`.servo/_common/fidelity_eval.py` instead when one exists
(`skills/eval-authoring/score.py:132`). None of these files is tracked, so
anchoring the definition alone leaves the code that checks it editable. The
design-eval and content-fidelity presets author and freeze their config only
under `.servo/` (`skills/design-eval/design_eval.py:82`, `:237`;
`skills/content-fidelity/content_fidelity.py:69-70`), so they have no base copy.

**DoR:**
- ⬜ 045-01 DONE (resolver, fallback semantics).
- ⬜ 045-02 DONE. The tracked-definition path is named in the `oracle.sh`
  fragment (AC1), and only 045-02's region check keeps a run from redirecting
  it: a redirected path makes the block differ from its approval commit's.
- ⬜ The judge-code hash (AC6) is one function with spec 048-02's (ADR-0053
  constraint 3), in the shared harness and loadable from `gate.py`'s portable
  closure like 045-01's resolver, so its directory is one of 045-01 AC11's
  pinned directories; its file list covers every file the installed runtime
  loads. Whichever of 045-03 and 048-02 lands first ships it (048 is parked,
  2026-12-24, so 045-03 does).

**Acceptance Criteria:**

1. **The installed component names its tracked definition in an anchored place,
   and `emit --target` names the approval commit.** `install_component` puts
   the target-relative path of the tracked frozen definition into the
   component's spliced `oracle.sh` fragment (for example as an argument to
   `score.py`), not only into the git-ignored `.servo/<component>/` copy, so
   under 045-02 a run cannot point it elsewhere and the region is compared at
   the component's anchor. `emit` is the eval's human-approval gate
   (`eval_authoring.py:75-80`); with `--target` it now also does what 045-01
   AC3's `approve` does, under the same commit rules, once `install_component`
   has spliced `oracle.sh` (`eval_authoring.py:1444-1446`; `emit` without
   `--target` installs nothing, so it commits nothing and writes no ref): the
   spliced block must equal the one it rendered (`_install_fragment`,
   `:1322-1336`; 045-01 AC3's block check), and 045-02 AC9 shows any other
   `oracle.sh` change. It commits, by path, the definition's approval set
   (`config.json`, the one file `emit` hashes since the rubric and cases are
   inline,
   `skills/eval-authoring/score.py:110-117`; plus `rubric.md`, `dataset.md`
   and `oracle.sh`) and points
   `refs/servo/approved/<component>` at the commit, so a reinstall is a
   re-approval, and prints the same share commands. It checks no source spec
   (`:1404-1446`), so 045-01 AC3's parsed-AC rule has no counterpart here.
   The `ledger.jsonl` that `audit` appends there
   (`eval_authoring.py:1775`) is never staged; the installed copies and their
   scoring ledger sit under the ignored `.servo/<component>/` (`score.py:622`,
   `:662`). A component installed
   before this slice records `freeze_anchor: {kind: "worktree", reason:
   "no_source_definition"}` until it is reinstalled; until then its block
   names no definition and is compared with the skeleton (045-02 AC1).
   Fixtures: a component emitted on a branch scores under a loop and under
   heartbeat, named at `source: "approval"` in the gate's
   `freeze_anchor.components`; a second `emit --target` makes a new commit and
   re-points the ref; a definition never committed gets one commit holding
   exactly its approval set; an `emit --target` after an `audit` leaves
   `ledger.jsonl` untracked, and the next fresh `loop.py` run is not refused
   `dirty_tree`; a definition directory in `.gitignore` fails by name before
   `emit` writes `config.json`, with no commit and no ref.
2. **The anchor copy's record is the expected value.** When the anchor commit
   has the tracked definition, `validate_freeze` takes `approval_status`,
   `approved_content_hash` and `hashes` from that copy and checks the
   installed config and artifacts against them; a mismatch raises `StaleError`
   (exit 2) naming the anchor. Fixture: re-freeze
   `.servo/<component>/config.json` with a lowered `threshold` and
   self-consistent hashes. Before this slice it scores; after, exit 2.
3. **Same anchor and fallback rules as 045-01.** An anchor copy that is not
   approved → exit 2 with 045-01 AC3's message; an approval commit outside
   `HEAD`'s history → stamped `approval_off_history`, not refused (045-01 AC1);
   no anchor → today's working-tree check plus 045-01 AC4's worktree stamp and
   one stderr line.
4. **Presets are stamped, not changed.** design-eval and content-fidelity
   scoring records carry `freeze_anchor: {kind: "worktree", reason:
   "untracked_definition"}` on every ledger record and print one stderr line per
   score; their freeze behaviour is otherwise unchanged.
5. **One implementation, in the shared harness.** The anchor lookup lives in
   `skills/_common/fidelity_eval.py` (ADR-0024) and all three `score.py`
   callers (`eval-authoring/score.py:170`, `design-eval/score.py:139`,
   `content-fidelity/score.py:114`) go through it; the installed runtime copy of
   the harness carries it, and AC6 pins that copy.
6. **The block pins the installed runtime.** The fragment `install_component`
   writes also carries the judge-code hash of the runtime files it copies
   (`score.py`, `fidelity_eval.py`, and `copilot_eval.py` when copied) and runs
   `score.py` with `python3 -I` and no cached bytecode read (for example
   `-X pycache_prefix` at a path that cannot exist). Under `--freeze-anchor
   base`, before running the oracle, `gate.py` rehashes those files at the
   paths the installed loader resolves (`.servo/_common/fidelity_eval.py`
   first when it exists) and, on a mismatch with the block's hash, exits 2
   with `status: env_error`, `reason: eval_runtime_modified` and
   `freeze_anchor.region` naming the component, without running the oracle. A
   block with no hash (installed before this slice) is not checked and keeps
   AC1's `no_source_definition` stamp. Fixtures, under a loop, after an
   `emit --target`: a one-line edit to `.servo/<component>/score.py`
   and a planted `.servo/_common/fidelity_eval.py` each halt on
   `eval_runtime_modified`; a planted `.servo/<component>/json.py` and a
   planted `.pyc` carrying the source's mtime and size change no score.
7. **Docs name the residual.** `docs/architecture.md` (the `<spec_dir>/eval/`
   entry and the threat model) lists which eval definitions are base-anchored
   (eval-authoring) and which are not (presets), that an eval-authoring
   component's installed runtime is pinned through its block (AC6) on
   unattended scoring, re-checked after the oracle exits (AC8, with its
   restore residual), and that preset runtimes stay outside the anchor.
8. **Checked again after the oracle exits.** With 045-01 AC10's post-check,
   the gate re-resolves the loader's paths and re-hashes the files AC6 hashed;
   a different file or hash refuses as 045-01 AC10 does, naming the file and,
   as `region`, the component. The installed config needs none:
   `validate_freeze` checks it against the anchor copy when the eval runs
   (AC2). Fixtures, under a loop, with a spec-oracle component installed after
   the eval (so run before it) and both approved, whose `command`
   either replaces `.servo/<component>/score.py` with one that skips
   `validate_freeze` or plants `.servo/_common/fidelity_eval.py`: left in place
   → `oracle_modified_during_run`, where before this AC each scores; the
   replacing `score.py` restoring the original before it exits → scores
   (ADR-0054 constraint 6's residual, asserted so it stays documented). A
   `json.py` or `.pyc` planted the same way changes no score: AC6's `-I` and
   bytecode rule act when Python loads.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages regenerated (`build_host_packages.py`) and `--check`
      clean.
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed.
- [ ] Deviation log produced under this slice heading.
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md` updated if any decisions were
      deferred during implementation (expected: an entry for giving preset
      definitions a tracked home, per ADR-0054 Open questions).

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

**Anti-horizontal-phasing check:** After this slice, a judged eval authored
through `/servo:eval-authoring` and approved with `emit --target`, on any
branch, cannot be quietly re-frozen by a run, nor its scoring
code swapped unless the run restores it before the oracle exits, and a preset
eval's results say plainly that their definition was not base-anchored.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
