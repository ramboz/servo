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
`oracle.sh` exits, for every caller. Under a configured base (CI), the gate
compares the components the base holds with the base. Every gate result names
its anchor (ADR-0054 constraints 1, 3, 4, 6 and 7).

**Context (probed):** nothing pins `oracle.sh` today, and the freeze's expected
values sit in the files they protect (ADR-0054 Context, facts 1–2). Both loop
drivers already record `start_head` on a fresh run and route every gate call
through `_invoke_gate` (spec Assumptions). Scoring writes `ledger.jsonl` and
`runs/` beside the authored artifacts (`skills/spec-oracle/oracle_overlay.py:88`,
`skills/quality-gate/required_runtime.py:594`). `gate.py` runs `oracle.sh` as a
subprocess with an explicit environment (`skills/quality-gate/gate.py:185-206`)
and loads `required_runtime.py` by file path (`gate.py:487`).

**DoR:**
- ⬜ ADR-0054 Accepted.
- ⬜ **Closure trace.** For a fixture target with one component of each kind
  (spec-oracle overlay, eval-authoring, design-eval and content-fidelity
  presets, the baseline lint and test blocks, required-policy mode), run the
  gate under a Python audit hook or `strace -f -e trace=openat,execve` and list
  every file read. Every file outside project code and the standard library is
  in AC1's closure or plugin set. Record the list in the deviation log.
- ⬜ **Cost.** Time AC1's hashing on that fixture and on servo's own checkout;
  record it. No cache keyed on mtime or size (a runner can set both).
- ⬜ **Isolated gate.** The suite passes with `gate.py` launched `-I -X
  pycache_prefix=<missing path>`, vendored and in place.

**Acceptance Criteria:**

1. **One closure function.** A module vendored with the gate (beside
   `required_runtime.py`, `skills/agent-loop/loop.py:3758-3764`) exposes
   `oracle_closure(target)` and `plugin_files(target)`, both returning sorted
   paths. The closure is `oracle.sh`; every file under each directory a SEED
   block names (spec-oracle `<spec_dir>/oracle/<id>/`, eval `.servo/<name>/`);
   every file under `.servo/` outside the run-output directories (the same set
   as `skills/heartbeat/heartbeat.py:306-309`, a test keeping the two equal);
   and every file under the vendored gate directory. It leaves out
   `ledger.jsonl`, any `runs/` directory and any `__pycache__` by name. The
   plugin set is every file, `__pycache__` aside, under the directory of the
   `gate.py` that runs and of each absolute engine path a SEED block names
   (`skills/spec-oracle/oracle_overlay.py:85`), and under the `quality-gate/`
   directory that engine loads `required_runtime.py` from
   (`skills/spec-oracle/checks.py:96-103`).
   *Fixtures:* the six-kind target's closure equals a hand-written list; a file
   added under an overlay directory appears; a `ledger.jsonl` line and a
   `runs/x.json` do not.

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
   `.servo/_common/fidelity_eval.py`, delete an eval `config.json`, or edit the
   plugin's `checks.py`, each halt with the path named; a fixture that appends
   to `ledger.jsonl` does not halt; a fixture that edits and restores a file
   between two gate calls does not halt (the stated residual, asserted so a
   change to it is seen).

4. **The gate checks again once the oracle exits, for every caller.**
   `gate.py` hashes the closure and plugin set before it runs `oracle.sh` and
   again after it exits; a difference exits 2, `oracle_modified_during_run`,
   `at: during_oracle`, with no composite. It runs `oracle.sh` with
   `PYTHONPYCACHEPREFIX` set to a path that cannot exist, and the loop and
   heartbeat launch `gate.py` with `-I -X pycache_prefix=<that path>`, so no
   `__pycache__` is read. *Fixtures:* a component that rewrites a `checks.json`
   while scoring and leaves it exits 2; one that restores it before exit passes
   (residual, asserted); a planted `.pyc` with the source's mtime and size
   beside a vendored module is not run; the meta-judge still fails open on the
   refusal (`templates/meta-judge.sh.template:90-97`).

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
   working `oracle.sh` and compares the rest with the base's file. A difference
   exits 2, `oracle_modified_vs_base`, with `path` and `region`
   (`skeleton`, `block:<name>` or `components:<name>`). A component the base
   lacks scores as the branch has it. Untracked files have no base copy and are
   not compared here (AC4 covers them). *Fixtures:* a branch adding a new
   component scores with it stamped `branch`; a branch that changes `THRESHOLD`
   refuses `region: skeleton`; a branch that relaxes a base-held `checks.json`
   refuses with its path; a branch that removes a base-held block refuses; an
   unknown rev refuses `freeze_base_invalid`; a `git replace` of the base's
   `oracle.sh` blob does not change the comparison.

8. **Every gate result names its anchor.** The gate payload carries
   `freeze_anchor: {kind, commit, caller, components?, start_head?,
   uncommitted?, write_policy?, reason?}` (additive, ADR-0002). `kind` is
   `base` under a configured base (with `components`: `base` or `branch` each),
   else `run_start` when the loop passes its pin label, else `worktree` with
   `reason: no_pin`. The loop passes the label in `SERVO_RUN_PIN` (JSON:
   `caller`, `start_head`, `uncommitted`, `write_policy`), and also when a base
   is configured. Each `oracle_score_history` entry repeats the payload's
   `freeze_anchor` (additive, ADR-0004). Every refusal in this slice carries
   `reason`, `path`, `caller` and, for AC7, `region`. *Fixtures:* one payload
   per `kind`; the history entry matches the payload.

9. **The in-file tripwires stay.** `checks.py --enforce-freeze`,
   `validate_freeze` and required mode's binding run as today. *Fixture:* an
   honest edit of a frozen `checks.json` committed before a run is still
   refused by `--enforce-freeze`.

### Behavioral rules

- **BR-1.** The pin is taken once per run and never refreshed during it; only a
  fresh run pins again.
- **BR-2.** Nothing in this slice writes to git; it reads with `git ls-files`,
  `git hash-object`, `git cat-file` and `git show`, base reads with
  `--no-replace-objects`.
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
named instead of a score, on any branch and in any clone; and CI refuses a pull
request that changes a base-held component or the skeleton.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
