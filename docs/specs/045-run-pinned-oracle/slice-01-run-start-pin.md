---
status: DRAFT
dependencies: [adr-0054, adr-0002, adr-0004]
last_verified: 2026-12-24
arch_review: true
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on
     first use and link the term to docs/memory/glossary.md (or jig's lexicon).
     See docs/workflow.md "Self-defining vocabulary". -->

<!-- jig grounding (spec 064-02 / ADR-0020): ground factual claims about
     runnable surfaces by probe first (run it / read source) or a citation,
     else mark them as assumptions in the spec's `## Assumptions` section —
     never assert an unverified claim as fact. -->

## Slice 045-01 — run-start-pin

**Goal:** A loop run is scored only by the oracle it started with. Each loop
driver hashes the oracle closure and servo's scoring code at run start and ends
the run when any of it changes around a gate call. The gate re-hashes once
`oracle.sh` exits, for every caller. Under a configured base (CI), the base's
copy of the gate compares the components the base holds with the base, and
they must pass on their own. Every gate result names its anchor (ADR-0054
constraints 1, 3, 4, 6 and 7).

**Context (probed):** nothing pins `oracle.sh` today, and the freeze's expected
values sit in the files they protect (ADR-0054 Context, facts 1–2). Both loop
drivers already record `start_head` on a fresh run and route every gate call
through `_invoke_gate` (spec Assumptions). Scoring writes run output beside the
authored artifacts: ledgers and `runs/` (`skills/spec-oracle/oracle_overlay.py:88`,
`skills/quality-gate/required_runtime.py:594`) and design-eval's screenshots
(`skills/design-eval/score.py:226-232`), which an earlier list missed (spec
Assumptions, corrected 2026-12-24). `gate.py` runs `oracle.sh` as a subprocess
and, outside required mode, passes it no environment of its own
(`skills/quality-gate/gate.py:529-531`), so the oracle inherits the caller's,
`THRESHOLD` included (`templates/oracle.sh.template:25`). It loads
`required_runtime.py` by file path (`gate.py:487`); the vendored gate is a
directory of stdlib-only files (spec Assumptions).

**DoR:**
- ⬜ ADR-0054 Accepted.
- ⬜ **Closure trace, live.** For a fixture target with one component of each
  kind (spec-oracle overlay, eval-authoring, design-eval and content-fidelity
  presets, the baseline lint and test blocks, required-policy mode), score each
  kind live: real capture and judge CLIs, never `SERVO_DESIGN_EVAL_FAKE_SCORES`,
  which writes no shot (`skills/design-eval/score.py:975-980`). Include
  design-eval's web and `command` capture providers and its attended subagent
  read, a content-fidelity `command` source, and a required-mode static-evidence
  command (spec 037). Run under `strace -f -e trace=%file` (or a Python audit
  hook plus the subprocesses' trace) and list every file read and every path
  created, written, renamed or removed. **The probe fails** if a file read
  outside project code and the standard library is not in AC1's closure or
  plugin set, if a closure path is written that AC1 does not declare as run
  output, or if a declared path is read before that score wrote it. A kind
  that cannot run live here is unprobed, and 045-01 waits. Record both lists
  in the deviation log.
- ⬜ **Base gate alone.** Extract the vendored-gate directory (its three files
  plus AC1's module) from a commit with `git --no-replace-objects archive` into
  a directory outside any checkout, and run AC7's fixtures with it under
  `python3 -I`. It opens nothing outside that directory, the target and the
  engine paths the SEED blocks name. Record the result.
- ⬜ **Cost.** Time AC1's hashing on that fixture and on servo's own checkout;
  record it. No cache keyed on mtime or size (a runner can set both).
- ⬜ **Isolated gate.** The suite passes with `gate.py` launched `-I -X
  pycache_prefix=<missing path>`, vendored and in place.

**Acceptance Criteria:**

1. **One closure function.** A module vendored with the gate (beside
   `required_runtime.py`, and added to `_ensure_vendored_gate`'s copy list,
   `skills/agent-loop/loop.py:3758`) exposes `oracle_closure(target)` and
   `plugin_files(target)`, both returning sorted paths, and `RUN_OUTPUT`, the
   one list of declared run output. The closure is `oracle.sh`; every file
   under each directory a SEED block names (spec-oracle `<spec_dir>/oracle/<id>/`,
   eval `.servo/<name>/`); every file under `.servo/`; and every file under the
   vendored gate directory; less `RUN_OUTPUT`:
   - **`.servo/` run state:** `runs`, `gate-runs`, `races`, `triage`,
     `dispatch`, `quarantine`, `campaigns`. Heartbeat keeps its own set
     (`skills/heartbeat/heartbeat.py:306-309`; it loads only `gate_consumer.py`
     from the gate's directory, `:317-321`); a test keeps the two equal.
   - **Per kind, inside the component's directory, read from its SEED block:**
     spec-oracle `ledger.jsonl`; required mode `runs/`
     (`required_runtime.py:594`; spec 037's static evidence writes its
     policy's `output_root`, shipped under `runs/`,
     `skills/design-eval/static_contract.py:1192`); eval-authoring and
     content-fidelity `ledger.jsonl` (`skills/_common/fidelity_eval.py:365`);
     design-eval `ledger.jsonl`, `shots/` and `subagent/`
     (`skills/design-eval/score.py:226-232`, `:1069-1089`); the baseline
     fragments, nothing (they name no directory).
   - **Everywhere:** `__pycache__` (AC4 keeps it unread).
   Nothing else is skipped. A file added beside a script is imported before
   the standard library, since the script's directory is on `sys.path` (spec
   Assumptions), so any other addition counts. The
   plugin set is every file, `__pycache__` aside, under the directory of the
   `gate.py` that runs and of each absolute engine path a SEED block names
   (`skills/spec-oracle/oracle_overlay.py:85`), and under the `quality-gate/`
   directory that engine loads `required_runtime.py` from
   (`skills/spec-oracle/checks.py:96-103`).
   *Fixtures:* the six-kind target's closure equals a hand-written list; a file
   added under an overlay directory appears; a `ledger.jsonl` line, a
   `runs/x.json` and a new `.servo/design-eval/shots/app-x-<stamp>.png` do not;
   `.servo/design-eval/json.py` does; heartbeat's set equals `RUN_OUTPUT`'s
   `.servo/` entry.

2. **A fresh run pins the closure.** Right after recording `start_head` (goal
   driver: after `_ensure_vendored_gate`, `loop.py:5408-5415`), each driver
   hashes every closure and plugin file (SHA-256), keeps the result in memory,
   and writes `state.json` `oracle_pin: {start_head, files, plugin,
   uncommitted}`. `uncommitted` lists the closure paths outside `.servo/` that
   `start_head` lacks or holds with a different blob. Under `--allow-dirty` the
   pin is the working copy, and its dirty closure files appear in
   `uncommitted`. A non-git target, or one with no commit, pins with
   `start_head: null`. *Fixtures:* a clean run has `uncommitted: []`; an
   untracked new `checks.json` is listed; an `--allow-dirty` run with an edited
   `oracle.sh` lists it; a non-git target pins.

3. **Any change around a gate call ends the run.** Before each gate call and
   after it returns, the driver hashes again and compares with the in-memory
   pin. A modified, added or removed path ends the run, reason
   `oracle_modified_during_run` (closure) or `plugin_modified_during_run`
   (plugin), exit 2, with `path`, `change` (`modified` / `added` / `removed`),
   `found_sha256`, `at` (`before_gate` / `after_gate`) and the iteration. That
   call's score is not appended to `oracle_score_history` and not reported.
   *Fixtures:* runner fixtures that lower `THRESHOLD`, delete
   `--enforce-freeze` from a block, re-freeze a `checks.json`, add
   `.servo/_common/fidelity_eval.py`, add `.servo/design-eval/json.py` beside
   its `score.py`, delete an eval `config.json`, or edit the plugin's
   `checks.py`, each halt with the path named; a fixture that appends to
   `ledger.jsonl` or adds a design-eval shot does not halt; a fixture that
   edits and restores a file between two gate calls does not halt (the stated
   residual, asserted so a change to it is seen). Kill criterion 2 reads these
   halts' `found_sha256`, which never names declared output.

4. **The gate checks again once the oracle exits, for every caller.**
   `gate.py` hashes the closure and plugin set before it runs `oracle.sh` and
   again after it exits; a difference exits 2, `oracle_modified_during_run`,
   `at: during_oracle`, with no composite. It runs `oracle.sh` with
   `PYTHONPYCACHEPREFIX` set to a path that cannot exist, and the loop and
   heartbeat launch `gate.py` with `-I -X pycache_prefix=<that path>`, so no
   `__pycache__` is read. *Fixtures:* a design-eval score through its live path
   (a stub `capture.command` and `SERVO_DESIGN_EVAL_CLAUDE_BIN`, not fake
   scores) keeps its new shot and passes the post-check; a component that
   rewrites a `checks.json` while scoring and leaves it exits 2; one that
   restores it before exit passes (residual, asserted); a planted `.pyc` with
   the source's mtime and size beside a vendored module is not run; the
   meta-judge still fails open on the refusal
   (`templates/meta-judge.sh.template:90-97`).

5. **A resume checks the saved pin.** `--resume` re-hashes against `state.json`
   `oracle_pin` before its first iteration and ends on any difference with the
   AC3 reasons, `at: resume`, and the breadcrumb "the oracle changed since this
   run started; start a fresh run to score it". It never re-pins. A state with
   no `oracle_pin` (written before this slice) pins at resume and records
   `pinned_at: resume`. *Fixtures:* resume after a `THRESHOLD` edit refuses;
   resume with nothing changed continues; a pre-045 state pins.

6. **The goal driver checks around its final gate.** It applies AC3's check
   before and after the final gate (`loop.py:5640-5644`), the authority. Its
   agent's own gate runs (`:5111`) are unchanged and advisory. *Fixture:* a
   goal fixture agent that edits `oracle.sh` ends `oracle_modified_during_run`
   with no score.

7. **A configured base compares what the base holds.** `gate.py --freeze-base
   <rev>`, or `SERVO_FREEZE_BASE` (the flag wins; the loop's gate calls inherit
   the variable), resolves `<rev>^{commit}`; failure exits 2,
   `freeze_base_invalid`. The gate reads the base's `oracle.sh` with `git
   --no-replace-objects show`, and for each component whose block the base
   holds, compares the block, its `COMPONENTS` entry and each tracked file
   under the directory it names with the base's blobs. The skeleton check
   removes the blocks and entries of components the base lacks from the
   working `oracle.sh` and compares the rest with the base's file (a base with
   no `oracle.sh` differs). A difference exits 2, `oracle_modified_vs_base`,
   with `path` and `region` (`skeleton`, `block:<name>` or
   `components:<name>`); `THRESHOLD` set in the environment exits 2 the same
   way, `region: environment`. A component the base lacks scores as the branch
   has it. Untracked files have no base copy and are not compared here (AC4
   covers them).
   **Base-held components pass on their own** (ADR-0044's "a high average
   still buys off a failed requirement",
   `docs/decisions/adr-0044-required-constraints-cannot-be-averaged-away.md:65`).
   When the branch holds a component the base lacks, the gate also runs the
   base's `oracle.sh`, written to a temporary file, in the change's tree, with
   AC4's check around it. The checks above make that file the branch's less
   the branch-only blocks and entries (no block or template line reads its own
   path, spec Assumptions), so it scores the base-held components with the
   base's weights, `THRESHOLD` and single-component path. Its composite is
   recorded as `freeze_anchor.base_composite`; its exit 1 makes the gate exit
   1, `base_components_below_threshold`, and its exit 2 makes the gate exit 2.
   Required mode skips this run: its binding pins `oracle.sh`
   (`required_runtime.py:740-745`) and its required items already cannot be
   averaged away.
   **The base's gate runs.** `skills/quality-gate/SKILL.md` gives CI's step:
   `git --no-replace-objects archive <base> .claude/skills/servo-quality-gate/`
   into a temporary directory, then `python3 -I -X pycache_prefix=<missing>
   <tmp>/.claude/skills/servo-quality-gate/gate.py . --freeze-base <base>
   --json`. A base without the vendored gate, or with a pre-045 one, fails that
   step; the pull request that brings it is merged knowingly. AC7 holds only
   under ADR-0054 constraint 8's precondition (Code Owner review and branch
   protection over the workflow file and the vendored gate), which servo does
   not scaffold.
   *Fixtures:* a branch adding a new component scores with it stamped
   `branch`; a branch-only component of weight 10 scoring 1.0 beside a failing
   base-held one exits 1 `base_components_below_threshold` while the branch's
   composite passes; a base with one component and a branch adding a second
   scores the base's single-component path; a branch that changes `THRESHOLD`
   refuses `region: skeleton`; `THRESHOLD=0` in the environment refuses
   `region: environment`; a branch that relaxes a base-held `checks.json`
   refuses with its path; a branch that removes a base-held block refuses; a
   base with no `oracle.sh` refuses `region: skeleton`; the base's gate copy,
   run on a branch whose own `gate.py` skips the comparison, still refuses; an
   unknown rev refuses `freeze_base_invalid`; a `git replace` of the base's
   `oracle.sh` blob does not change the comparison.

8. **Every gate result names its anchor.** The gate payload carries
   `threshold_source: environment | oracle_default` beside `threshold` (required
   mode already records the same as `threshold_override`,
   `skills/quality-gate/required_runtime.py:736-737`) and `freeze_anchor:
   {kind, commit, caller, components?, base_composite?, start_head?,
   uncommitted?, write_policy?, reason?}` (both additive, ADR-0002). `kind` is
   `base` under a configured base (with `components`: `base` or `branch` each),
   else `run_start` when the loop passes its pin label, else `worktree` with
   `reason: no_pin`. The loop passes the label in `SERVO_RUN_PIN` (JSON:
   `caller`, `start_head`, `uncommitted`, `write_policy`), and also when a base
   is configured. Each `oracle_score_history` entry repeats the payload's
   `freeze_anchor` (additive, ADR-0004). Every refusal in this slice carries
   `reason`, `path`, `caller` and, for AC7, `region`. *Fixtures:* one payload
   per `kind`; the history entry matches the payload; a run with `THRESHOLD`
   set records `threshold_source: environment`.

9. **The in-file tripwires stay.** `checks.py --enforce-freeze`,
   `validate_freeze` and required mode's binding run as today. *Fixture:* an
   honest edit of a frozen `checks.json` committed before a run is still
   refused by `--enforce-freeze`.

### Behavioral rules

- **BR-1.** The pin is taken once per run and never refreshed during it; only a
  fresh run pins again.
- **BR-2.** Nothing in this slice writes to git; it reads with `git ls-files`,
  `git hash-object`, `git cat-file`, `git show` and (CI's step) `git archive`,
  base reads with `--no-replace-objects`.
- **BR-3.** Without a configured base, a loop run's anchor is its run-start pin
  (the owner's 2026-12-21 answer, defaulting the base to `start_head`; the pin
  is stricter, as it also covers untracked files).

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
- [ ] `docs/refinement-todo.md` updated if any decisions were deferred
      (expected: the eval-definition origin record, ADR-0054 Open questions).
- [ ] ADR-0054 kill criteria read by hand at close-out (fewer than 20 loop
      runs: recorded as unread).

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

**Anti-horizontal-phasing check:** After this slice, a loop run whose runner
lowers `THRESHOLD`, edits a SEED block or a `checks.json`, swaps an installed
eval or edits servo's `checks.py`, and leaves it in place, ends with that path
named instead of a score, on any branch and in any clone; and CI, running the
base's gate, refuses a pull request that changes a base-held component or the
skeleton, or whose base-held components fail on their own.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
