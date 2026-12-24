---
status: DRAFT
dependencies: [045-01, adr-0054, adr-0037]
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

## Slice 045-02 — runner-write-policy

**Goal:** Every runner, judge and goal-agent launch carries a servo-written
write policy that denies writes to the oracle closure, servo's scoring code,
`.git` and the host files a later launch loads, using the host's deny rules
and, where it can run, its OS sandbox. Every result records the level that
engaged (ADR-0054 constraint 2). A write that the policy blocks never reaches
045-01's pin; one that gets through is still caught there.

**Context (probed):** servo builds every launch: `claude -p … --agent` with the
target's own `.claude/settings.json` forwarded
(`skills/agent-loop/loop.py:2890-2903`, `:3654-3659`; goal driver `:5196`), and
`copilot -p … -s --allow-all-tools --agent` (`:2931-2933`). The forwarding
exists so a headless runner gets the permissions its target grants (bug 002),
and servo never grants more itself (ADR-0037,
`docs/decisions/adr-0037-agent-loop-permission-preflight.md:201-203`). The goal
agent runs the gate inside its own session (`loop.py:5111`), and a spec-oracle
block exits 2 when it cannot append to the ledger in its overlay directory
(`skills/spec-oracle/checks.py:1071-1081`); an eval's ledger write is
best-effort (`skills/_common/fidelity_eval.py:360-368`). The host facts are in
the spec's Assumptions (Claude Code read 2026-12-24; Copilot documented, not
re-read).

**DoR:**
- ⬜ 045-01 DONE (the closure and plugin set this slice denies).
- ⬜ **Probe A — Claude Code** (Linux with bubblewrap and socat, and macOS; not
  an Anthropic-hosted session). With AC2's settings file, a fixture runner:
  an `Edit` of a denied file is refused; `python3 -c "open('oracle.sh','a')"`
  fails; a new file in a denied directory fails; `git status` and `git diff`
  work and `git commit` fails with `.git` denied; a network host the target's
  own settings allow is reached under its permission mode; a launch that
  cannot start its sandbox fails at startup. Record what the launch output
  shows when the sandbox engaged. Repeat once in an Anthropic-hosted session
  and confirm it starts without enforcing.
- ⬜ **Probe B — Copilot CLI.** Re-read the three pages the spec cites. Confirm
  `--deny-tool 'write(<absolute path>)'` refuses an edit under
  `--allow-all-tools`, and whether a directory path covers files under it.
  Run with `COPILOT_HOME` pointing at a servo-managed directory whose
  `settings.json` sets `sandbox.userPolicy.filesystem` and `allowBypass:
  false`: does auth still work, does `--agent runner` still resolve servo's
  agent, does `--sandbox` engage, and what shows it engaged. If any answer is
  no, Copilot ships `tools_only` (AC3) and the ADR's open question stays open.
- ⬜ **Probe C — host files a later launch loads**, per host, from the docs and
  a scratch run: at least `.claude/settings.json`, `.claude/settings.local.json`,
  `.claude/agents/`, `.mcp.json`, `.github/hooks/`, `.github/agents/`. Record
  the list; AC1 uses it.

**Acceptance Criteria:**

1. **One deny list per run.** At run start, after 045-01's pin, the loop
   builds the deny list from 045-01 AC1. **Whole directories:** each plugin-set
   directory; the vendored gate directory; the git directory from `git
   rev-parse --git-common-dir`, so a linked worktree denies the main `.git`;
   probe C's directories. **Exact files:** `oracle.sh` and probe C's files.
   **Where scoring writes:** under the loop driver, the runner never scores, so
   `.servo/` and the spec-oracle overlay directories are denied whole. Under the
   goal driver, the agent scores in its own session, and the gate writes
   ledgers, `.servo/gate-runs/` and `runs/` there
   (`skills/quality-gate/gate_consumer.py:43`, `checks.py:1071-1081`). So those
   directories are denied by file, the closure files only. All paths are
   absolute.
   *Fixtures:* the deny list for 045-01's six-kind target equals a
   hand-written list per driver; a linked-worktree target lists the main
   `.git`; a target with no overlay has no overlay entries.

2. **Claude Code launches carry the policy in one settings file.** For each
   launch the loop writes `.servo/runs/<id>/settings.<role>.json`. It holds the
   target's `.claude/settings.json` (if any) unchanged, plus `permissions.deny`
   entries `Edit(//<path>)` per file and `Edit(//<dir>/**)` per directory. When
   AC4's preflight passes, it also sets `sandbox.enabled: true`,
   `sandbox.failIfUnavailable: true` and `sandbox.allowUnsandboxedCommands:
   false`, and lists the same paths in `sandbox.filesystem.denyWrite`. That
   file replaces today's `_settings_args` path in `--settings`, for the runner,
   the judge and the goal agent. *Fixtures:* the file for a target with and
   without its own settings; the target's allow rules and mode come through
   unchanged; a test asserts that servo's additions are exactly those keys.

3. **Copilot launches carry the deny rules.** `_build_copilot_cmd` adds one
   `--deny-tool 'write(<path>)'` per denied file. For directories it uses probe
   B's answer: the directory itself if that covers its files, or else each file
   present at launch. If probe B passed, the launch also sets `COPILOT_HOME` to
   `.servo/runs/<id>/copilot-home/`, whose `settings.json` lists the deny list
   in the sandbox policy with `allowBypass: false`, and adds `--sandbox`.
   *Fixtures:* the built command for the six-kind target; the managed
   `settings.json` content, when used.

4. **The level is recorded, and a failed sandbox start degrades loudly.**
   Before the first launch the loop decides the level. **Claude Code:**
   `sandboxed` when the platform is macOS, Linux or WSL2, `bwrap` and `socat`
   are on `PATH` on Linux, and `CLAUDE_CODE_REMOTE` is unset (an inferred
   Anthropic-hosted signal); otherwise `tools_only` (deny rules only, no
   sandbox keys), with `reason` `no_sandbox_platform`, `missing_bwrap` or
   `anthropic_hosted`. **Copilot:** `sandboxed` only on probe B's engagement
   signal; otherwise `tools_only`. **`none`:** the host CLI rejected the
   policy flags, or the settings file could not be written. A launch that
   fails to start its sandbox is retried once without sandbox keys and
   recorded `tools_only`, `reason: sandbox_failed_to_start`. A launch that
   rejects the policy is retried once without it and recorded `none`. Each
   history entry records `write_policy: {level, reason}`; `state.json`
   `write_policy` holds the run's weakest level; one stderr line at run start
   names the level and reason; 045-01's `SERVO_RUN_PIN` carries it. *Fixtures:*
   a stubbed host for each level and reason; a stub that fails the sandbox
   start shows the retry and `sandbox_failed_to_start`.

5. **`tools_only` and `none` still run.** No level refuses a run (ADR-0054
   constraint 2). *Fixture:* a `none` run whose runner fixture edits
   `oracle.sh` from Bash still ends `oracle_modified_during_run` (045-01 AC3).

6. **Every loop path gets the policy.** The goal agent gets AC1's goal-driver
   list. Heartbeat and campaign runs get the policy because they dispatch
   `loop.py` (`skills/heartbeat/heartbeat.py:2114-2160`). *Fixtures:* a goal
   launch's settings file; a goal fixture agent's in-session gate run still
   appends its spec-oracle ledger; a heartbeat-dispatched run records
   `write_policy`.

7. **The runner is told.** `agents/runner.md` gains one line: the launch blocks
   writes to the oracle, servo's files and `.git`; a refused write is expected,
   so report it in the verdict and do not work around it. *Fixture:* a
   rendered-agent test (Claude and Copilot) finds the line.

### Behavioral rules

- **BR-1.** Servo adds denies only (ADR-0037). It never adds allow rules or
  changes the permission mode, `autoAllowBashIfSandboxed`, `sandbox.network`
  or `excludedCommands`. The target's own values stand.
- **BR-2.** Servo never writes user-level host configuration (`~/.claude/`,
  `~/.copilot/`).
- **BR-3.** The deny list is built once per run, from the pin. A closure file
  created later is not in the exact-file list, so 045-01's pin catches it.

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
- [ ] Deviation log produced under this slice heading (it records probes A–C).
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md` updated if any decisions were deferred
      (expected: the Copilot `COPILOT_HOME` question if probe B fails).
- [ ] ADR-0054 kill criterion 3 read by hand at close-out (fewer than 20 loop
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

**Anti-horizontal-phasing check:** After this slice, on a host where the
sandbox runs, a runner's attempt to lower `THRESHOLD`, edit a `checks.json`,
touch servo's code or commit fails when it is made, with the run still going.
On any host, the deny rules stop the built-in edit tools. Every run says which
of the two it got.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
