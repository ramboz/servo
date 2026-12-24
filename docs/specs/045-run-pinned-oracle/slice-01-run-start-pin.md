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
driver hashes the oracle closure, the host config its judges load and servo's
scoring code at run start and ends the run when any of it changes around a gate
call. The gate re-hashes once `oracle.sh` exits, for every caller. Under a
configured base (CI), the base's copy of the gate compares the components the
base holds with the base, and they must pass on their own. Every gate result
names its anchor. A halted write to a file `start_head` does not track, or a
closure change committed during the run, is not pinned again by the next fresh
run without a human act (ADR-0054 constraints 1, 3, 4, 6, 7 and 8).

**Context (probed):** nothing pins `oracle.sh` today, and the freeze's expected
values sit in the files they protect (ADR-0054 Context, facts 1–2). Both loop
drivers already record `start_head` on a fresh run and route every gate call
through `_invoke_gate` (spec Assumptions). Scoring writes run output beside the
authored artifacts: ledgers and `runs/`
(`skills/spec-oracle/oracle_overlay.py:88`,
`skills/quality-gate/required_runtime.py:594`) and design-eval's screenshots
(`skills/design-eval/score.py:226-232`), which an earlier list missed (spec
Assumptions, corrected 2026-12-24). `gate.py` runs `oracle.sh` as a subprocess
and, outside required mode, passes it no environment of its own
(`skills/quality-gate/gate.py:529-531`), so the oracle inherits the caller's,
`THRESHOLD` included (`templates/oracle.sh.template:25`). It loads
`required_runtime.py` by file path (`gate.py:487`); the vendored gate is a
directory of stdlib-only files (spec Assumptions). The judged kinds' `cli`
judges run `claude -p` with no servo settings in the target or
`.servo/design-eval/`, so they load the host config there and auto memory, and a
clone holds the `.servo/install.json` the gate requires only if the target
commits it (spec Assumptions). `.servo/` has no committed copy outside CI and Routine targets,
and heartbeat and campaign copy it, less `runs/`, into each fresh dispatch
worktree (`skills/heartbeat/heartbeat.py:306-309`, `:1862-1873`; spec
Assumptions). Every run end already records HEAD as `state.json`
`halt_fingerprint.head`; this slice reads it as `head_at_end` and adds no field.
The loop makes no git writes, so a `head_at_end` other than `start_head` means
commits made during the run (spec Assumptions).

**DoR:**
- ⬜ ADR-0054 Accepted.
- ⬜ **Closure trace, live.** For a fixture target with one component of each
  kind (spec-oracle overlay, eval-authoring, design-eval and content-fidelity
  presets, the baseline lint and test blocks, required-policy mode), score each
  kind live: real capture and judge CLIs, never `SERVO_DESIGN_EVAL_FAKE_SCORES`,
  which writes no shot (`skills/design-eval/score.py:975-980`). Include
  design-eval's web and `command` capture providers and its attended subagent
  read, a content-fidelity `command` source, a required-mode static-evidence
  command (spec 037), each judged kind's `cli` and `copilot` transports, and
  one live runner turn per host on a stub task. Run under `strace -f -e
  trace=%file` (or a Python audit hook plus the subprocesses' trace) and list
  every file read and every path created, written, renamed or removed. Sort
  the reads into project code, the standard library, AC1's closure, host
  config and plugin set, and the **host-CLI runtime**: the `claude` and
  `copilot` binaries and installs, `~/.claude*` and `~/.copilot*` other than
  auto memory, Chromium and `node_modules/playwright`. The runtime is recorded
  and fails nothing (ADR-0054 constraint 8). **The probe fails** if a read fits
  none of these; if a judge's session reads a target file under `.claude/` or
  `.github/`, a `.mcp.json`, a `CLAUDE.md` or `CLAUDE.local.md` or a file one
  imports, that AC1's host config lacks; if a judge reads auto memory
  (`~/.claude/projects/*/memory/`); if a closure or host-config path is
  written that AC1 does not declare as run output (the runner turn included);
  or if a declared path is read before that score wrote it. A kind that cannot
  run live here is unprobed, and 045-01 waits. Record the lists in the
  deviation log.
- ⬜ **Base gate alone.** Extract the vendored-gate directory (its three files
  plus AC1's module) from a commit with `git --no-replace-objects archive` into
  a directory outside any checkout, and run AC7's fixtures with it under
  `python3 -I`. It opens nothing outside that directory, the target and the
  engine paths the SEED blocks name. **Fresh clone:** run AC7's CI step on a
  `git clone` of the fixture target, once with `.servo/` committed less run
  output (it compares and scores), and once without (it exits 2
  `manifest_missing`, `skills/quality-gate/gate.py:249-261`, never 0). Record
  the results.
- ⬜ **Cost.** Time AC1's hashing on that fixture and on servo's own checkout,
  and the bytes AC2 holds; record both. No cache keyed on mtime or size (a
  runner can set both).
- ⬜ **Isolated gate.** The suite passes with `gate.py` launched `-I -X
  pycache_prefix=<missing path>`, vendored and in place.

**Acceptance Criteria:**

1. **One closure function.** A module vendored with the gate (beside
   `required_runtime.py`, and added to `_ensure_vendored_gate`'s copy list,
   `skills/agent-loop/loop.py:3758`) exposes `oracle_closure(target)`,
   `host_config(target)` and `plugin_files(target)`, each returning sorted
   paths, and `RUN_OUTPUT`, the one list of declared run output. The closure
   is `oracle.sh`; every file under each directory a SEED block names
   (spec-oracle `<spec_dir>/oracle/<id>/`, eval `.servo/<name>/`); every file
   under `.servo/`; and every file under the vendored gate directory; less
   `RUN_OUTPUT`:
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
   **The host config** (`host_config(target)`, the pin's third set) is every
   target file a host session loads at launch: `.claude/settings.json`,
   `.claude/settings.local.json`, every file under `.claude/agents/`,
   `.claude/skills/`, `.claude/commands/` and `.claude/hooks/`, `.mcp.json`,
   `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, each file one of these
   imports with `@`, and Copilot's `.github/hooks/` and `.github/agents/`
   (spec Assumptions; 045-02 probe C adds what a host loads beyond these). The
   judged kinds' `cli` judges load it: content-fidelity's and eval-authoring's
   in the gate's `cwd`, the target, and design-eval's from
   `.servo/design-eval/`, whose counterparts are closure files already. Below,
   "the closure" includes the host config: it is pinned, checked and halted on
   (`oracle_modified_during_run`) as closure files are.
   *Fixtures:* the six-kind target's closure equals a hand-written list; a file
   added under an overlay directory appears; a `ledger.jsonl` line, a
   `runs/x.json` and a new `.servo/design-eval/shots/app-x-<stamp>.png` do not;
   `.servo/design-eval/json.py` does; heartbeat's set equals `RUN_OUTPUT`'s
   `.servo/` entry; the host config equals a hand-written list, a `CLAUDE.md`
   importing `@docs/x.md` lists both, and a new `.claude/agents/x.md`
   appears.

2. **A fresh run pins the closure.** Right after recording `start_head` (goal
   driver: after `_ensure_vendored_gate`, `loop.py:5408-5415`), each driver
   hashes every closure and plugin file (SHA-256) and keeps the result in
   memory, with the bytes of each pinned file `start_head` does not track (the
   untracked closure files and the plugin set) up to 1 MB; a larger one is
   kept by hash only. It writes `state.json` `oracle_pin: {start_head, files,
   plugin, uncommitted, hash_only, adopted}` (hashes, never bytes).
   `uncommitted` lists the closure paths outside `.servo/` that `start_head`
   lacks or holds with a different blob. Under `--allow-dirty` the pin is the
   working copy, and its dirty closure files appear in `uncommitted`. A non-git
   target, or one with no commit, pins with `start_head: null` (every file
   untracked). *Fixtures:* a clean run has `uncommitted: []`; an untracked new
   `checks.json` is listed; an `--allow-dirty` run with an edited `oracle.sh`
   lists it; a 2 MB file under `.servo/` is in `hash_only`; a non-git target
   pins.

3. **Any change around a gate call ends the run.** Before each gate call and
   after it returns, the driver hashes again and compares with the in-memory
   pin. A modified, added or removed path ends the run, reason
   `oracle_modified_during_run` (closure) or `plugin_modified_during_run`
   (plugin), exit 2, with `path`, `change` (`modified` / `added` / `removed`),
   `found_sha256` (null when removed), `at` (`before_gate` / `after_gate`) and
   the iteration. That call's score is not appended to `oracle_score_history`
   and not reported.
   **The halt record.** The driver writes `state.json` `oracle_halt: {at,
   iteration, paths: [{path, change, tracked, pinned_sha256, found_sha256}]}`
   (`tracked`: `start_head` tracks the path) and, for each modified or removed
   path that is not tracked, the pinned bytes to `.servo/runs/<id>/pre-images/`
   (target files by relative path, plugin files by absolute path under
   `plugin/`; a `hash_only` file is named, with no bytes). `.servo/runs/` is
   declared output, so this adds nothing to the closure. The message names the
   paths, AC10's `--restore-halted <id>` and `--adopt-halted <id>`, and for
   tracked ones **the restore line**,
   `git restore --source=<start_head> --staged --worktree -- <path>` naming
   this run's `start_head` (a plain `git restore` reads the index, which an
   in-run commit or `git add` may have changed).
   **Every other run end checks too.** After the pin, each terminal path (in
   the loop driver all finalize through `_finalize_state_and_summary`,
   `loop.py:3884`; in the goal driver, each end) hashes once more and writes
   the same record, `at: run_end`, keeping its terminal reason, since a turn
   can end the run before its gate call (interrupt `:4707`, invocation failure
   or timeout `:4716`, verdict mismatch `:4856`; gate `:4866`). A run killed
   untrapped (SIGKILL, a crash) writes none; only a resume sees its write.
   **Commits made during the run.** Every run end, halts included, also compares
   `start_head` with `head_at_end`. When they differ, each closure path (AC1's
   rule, with the SEED directories of both commits' `oracle.sh`) that
   `git diff --name-only <start_head> <head_at_end>` lists joins the record as
   `change: committed`, with `pinned_sha256` and `found_sha256` the SHA-256 of
   the bytes each commit holds (null when absent); a run with no other
   difference writes the record with these paths alone, keeping its terminal
   reason. The pin hashes working-tree bytes, so a committed change still on
   disk has already halted the run at its next check. A run ends unhalted with a
   `committed` path only when the runner wrote the pinned bytes back after
   committing; that leaves the file dirty against HEAD, which the next fresh
   run's dirty brake refuses, and a plain `git restore` would bring the runner's
   bytes back, so AC10 holds the path.
   *Fixtures:* runner fixtures that lower `THRESHOLD`, delete `--enforce-freeze`
   from a block, re-freeze a `checks.json`, add
   `.servo/_common/fidelity_eval.py`, add `.servo/design-eval/json.py` beside
   its `score.py`, delete an eval `config.json`, write `.claude/settings.json`
   or `CLAUDE.md` from Bash, or edit the plugin's `checks.py`, each halt with
   the path named; a fixture that appends to `ledger.jsonl` or adds a
   design-eval shot does not halt; a fixture that edits and restores a file
   between two gate calls does not halt (the stated residual, asserted so a
   change to it is seen); a halt on an edited `.servo/<eval>/config.json` writes
   its pre-image, and on an added file none; a stub runner that writes
   `.servo/<eval>/config.json` and then times out ends
   `claude_invocation_failed` with an `at: run_end` record and the pre-image; a
   halt on a tracked `oracle.sh` names the restore line with its `start_head`.
   Kill criterion 2 reads these records' `found_sha256`, which never names
   declared output.

4. **The gate checks again once the oracle exits, for every caller.**
   `gate.py` hashes the closure and plugin set before it runs `oracle.sh` and
   again after it exits; a difference exits 2, `oracle_modified_during_run`,
   `at: during_oracle`, with no composite. It runs `oracle.sh` with
   `PYTHONPYCACHEPREFIX` set to a path that cannot exist, and the loop and
   heartbeat launch `gate.py` with `-I -X pycache_prefix=<that path>`, so no
   `__pycache__` is read. It also sets `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`
   there, over the caller's value, so no judge the oracle launches reads auto
   memory: it lives outside the target, the runner's session writes it unasked,
   and the variable outranks every `autoMemoryEnabled` setting (spec
   Assumptions). It is a deny (ADR-0037). *Fixtures:* a design-eval score
   through its live path (a stub `capture.command` and
   `SERVO_DESIGN_EVAL_CLAUDE_BIN`, not fake scores) keeps its new shot and
   passes the post-check; a component that rewrites a `checks.json` while
   scoring and leaves it exits 2; one that restores it before exit passes
   (residual, asserted); a planted `.pyc` with the source's mtime and size
   beside a vendored module is not run; the meta-judge still fails open on the
   refusal (`templates/meta-judge.sh.template:90-97`); a stub `claude` judge on
   that live path sees `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` when the caller set
   `0`; a component that writes `CLAUDE.md` while scoring exits 2.

5. **A resume checks the saved pin.** `--resume` re-hashes against `state.json`
   `oracle_pin` before its first iteration and ends on any difference with the
   AC3 reasons, `at: resume`, writing AC3's record unless the run already holds
   one (no new pre-images: the saved pin keeps hashes only), and the breadcrumb
   "the oracle changed since this run started: restore it with `loop.py
   <target> --restore-halted <id>`, or adopt it with `--adopt-halted <id>` on a
   fresh run". It never re-pins. A state with no `oracle_pin` (written before
   this slice) pins at resume and records `pinned_at: resume`. *Fixtures:*
   resume after a `THRESHOLD` edit refuses with that breadcrumb; resume after a
   `.servo/` edit refuses, and the next fresh run refuses
   `halted_write_unresolved` (AC10); resume with nothing changed continues; a
   pre-045 state pins.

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
   holds, compares the block, its `COMPONENTS` entry and each tracked closure
   file (AC1, declared run output aside) under the directory it names with the
   base's blobs. The skeleton check removes the blocks and entries of components
   the base lacks from the working `oracle.sh` and compares the rest with the
   base's file (a base with no `oracle.sh` differs). A difference exits 2,
   `oracle_modified_vs_base`, with `path` and `region` (`skeleton`,
   `block:<name>` or `components:<name>`); `THRESHOLD` set in the environment
   exits 2 the same way, `region: environment`. A component the base lacks
   scores as the branch has it. Untracked files have no base copy and are not
   compared here (AC4 covers them).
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
   step; the pull request that brings it is merged knowingly. **CI's clone must
   hold what the oracle runs:** without `.servo/install.json` the gate exits 2
   `manifest_missing` (`skills/quality-gate/gate.py:249-261`), and a missing
   component exits the oracle 2 (`templates/oracle.sh.template:49-55`,
   `:77-80`). So `SKILL.md` tells a CI target to commit `.servo/` less run
   output, as a Routine target must (spec Assumptions), and to install
   spec-oracle blocks with `--vendor-engine` (`docs/architecture.md:262`); AC7
   then compares those `.servo/` copies like any tracked closure file. The
   host config CI's judges load is the change's and is not compared. AC7 holds
   only under ADR-0054 constraint 8's precondition (Code Owner review and
   branch protection over the workflow file, the vendored gate and that host
   config), which servo does not scaffold.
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
   `oracle.sh` blob does not change the comparison; a clone without `.servo/`
   exits 2 `manifest_missing`; with `.servo/` committed, a branch that edits a
   base-held `.servo/<eval>/config.json` refuses with its path, and a line the
   branch appends to a spec-oracle `ledger.jsonl` does not.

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

10. **A halted write is not pinned again without a human act.** What the
    developer commits after a run is theirs (ADR-0054 constraint 8); this AC
    covers the paths a commit never reaches and AC3's `committed` paths.
    - **The check.** Before AC2's pin, a fresh run of either driver reads every
      `oracle_halt` in `<target>/.servo/runs/*/state.json` and, when the target
      is a linked worktree, in the main worktree's `.servo/runs/` (the first
      entry of `git worktree list --porcelain`): heartbeat and campaign
      re-create each dispatch worktree and copy `.servo/` into it without
      `runs/` (spec Assumptions), so the main checkout's leftover reaches the
      worktree and its halt record does not. A halt path is unresolved while all
      three hold: its change is `committed`, or the new `start_head` does not
      track it; it still hashes to `found_sha256` (for `removed` or a null
      `found_sha256`, it is still absent); and no run's `oracle_pin.adopted`
      names that halt. On the clean tree the dirty brake requires, a `committed`
      path's bytes are the new `start_head`'s. Any unresolved path refuses the
      run, exit 2, `halted_write_unresolved`, naming the path, the halted run
      and the commands below. Heartbeat records that refusal as it records any
      loop refusal (`terminal_reason`, ADR-0039).
    - **What resolves it.** Any change to the path: the restore below; a servo
      command that rewrites the file (eval-authoring's freeze stamps
      `approved_at`, `skills/eval-authoring/eval_authoring.py:1318`, and its
      install copies the frozen config, `:1375-1381`; re-vendoring rewrites a
      changed gate file, `skills/agent-loop/loop.py:3755-3770`; spec-oracle
      approval stamps `approved_at`,
      `skills/spec-oracle/oracle_overlay.py:521`); or a hand edit. For a
      `committed` path, which the dirty brake keeps equal to HEAD, the change is
      a later commit: a `git revert`, a re-approval, or AC3's restore line and a
      commit; a commit that leaves the path alone does not. The check compares
      hashes only, so it needs no list of servo commands. A command that
      reproduces the halted bytes exactly leaves the path unresolved, and the
      message says to adopt it. A tracked path the halted run did not commit is
      outside the check: the developer's commit after the run adopts it, and the
      dirty brake refuses it uncommitted. In a dispatch worktree the runner's
      commits stay on its branch, which the next provisioning resets
      (`git worktree add -B`, `skills/heartbeat/heartbeat.py:1839`,
      `skills/heartbeat/campaign.py:1773`); merging that branch is the
      developer's commit, and AC7 checks it in CI.
    - **Restore: `loop.py <target> --restore-halted <id>`**, which starts no
      run. For each untracked path halt `<id>` named that still hashes to
      `found_sha256`, it writes the pre-image back (`modified`, `removed`) or
      deletes the file (`added`), then checks the result hashes to
      `pinned_sha256`. It skips and names a path changed since the halt, a
      `hash_only` path, and a tracked or `committed` one, for which it prints
      AC3's restore line with the halted run's `start_head` (it also removes a
      path `start_head` lacks); exit 2 if any remain, else 0. A verb, not a
      printed shell line, because it is the leaner of the two once the edges
      count: one halt can mix all three change kinds and paths inside and
      outside the target, and only the record's hashes can keep a restore from
      overwriting an edit made since, which a `cp` and `rm` line cannot check.
    - **Adopt: `--adopt-halted <id>`** (repeatable) on a fresh run skips that
      halt's refusal, records `oracle_pin.adopted: [{run_id, paths}]` and
      prints each adopted path. A dispatch worktree's refusal is cleared in
      the main checkout: a restore, a servo command, or a run there with
      `--adopt-halted`.
    - Kill criterion 2 reads, for (a), `adopted` and any commit outside the
      halted run's `start_head..head_at_end` that keeps a tracked halt path's
      `found_sha256` (an in-run commit is never an adoption); for (b), any pin
      holding a checked path's `found_sha256`, `committed` ones included, that
      no adoption names.
    *Fixtures:* a runner fixture edits `.servo/<eval>/config.json` and run N
    halts; run N+1 refuses `halted_write_unresolved` naming the path and both
    commands; `--restore-halted N` brings back the pinned bytes, and run N+1
    then pins the original hash; with `--adopt-halted N` instead, run N+1 runs
    and records the adoption, and run N+2 does not refuse; a planted
    `.servo/_common/fidelity_eval.py` halts run N and refuses run N+1, and the
    restore deletes it; a re-freeze through eval-authoring's `emit` resolves the
    halt; a dispatch worktree provisioned from a main checkout with an
    unresolved halt refuses; an `oracle.sh` edit a halt named, then committed
    after the run, does not refuse; a runner fixture that lowers `THRESHOLD` and
    runs `git commit` halts run N with `oracle.sh` `committed`, and run N+1
    refuses; AC3's restore line for `oracle.sh` and a plain `git commit` resolve
    it, as does `--adopt-halted N`, while a later commit touching only other
    files does not; a runner that commits a `THRESHOLD` edit and writes the
    pinned bytes back ends unhalted with a `committed` record, and after a plain
    `git restore -- oracle.sh`, run N+1 refuses; a runner commit touching only
    non-closure source records no path, and run N+1 runs; the restore skips and
    names a path edited since the halt; a `hash_only` path is named, not
    restored; with the halted run's record deleted, run N+1 pins the leftover
    (the stated residual, asserted).

### Behavioral rules

- **BR-1.** The pin is taken once per run and never refreshed during it; only a
  fresh run pins again, after AC10's check.
- **BR-2.** Nothing in this slice writes to git; it reads with `git ls-files`,
  `git hash-object`, `git cat-file`, `git show`, `git diff --name-only`,
  `git worktree list` and (CI's step) `git archive`, base reads with
  `--no-replace-objects`.
  `--restore-halted` writes only untracked paths a halt named, each only while
  it still holds its `found_sha256`.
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
      (none expected).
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
eval, edits a hook or CLAUDE.md a judge loads or edits servo's `checks.py`, and
leaves it in place, ends with that path named instead of a score, on any branch
and in any clone; the next fresh run refuses a `.servo/` leftover, or an oracle
edit the runner committed, until a human acts, heartbeat dispatches included;
and CI, running the base's gate, refuses a pull request that changes a base-held
component or the skeleton, or whose base-held components fail on their own.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
