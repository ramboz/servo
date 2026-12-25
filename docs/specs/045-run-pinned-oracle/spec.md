---
status: DRAFT
skill: spec-oracle
use_cases: []
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on first use and link the term to docs/memory/glossary.md (or jig's lexicon). See docs/workflow.md "Self-defining vocabulary". -->

# Spec 045: Run-pinned oracle

> Implements [ADR-0054](../../decisions/adr-0054-run-pinned-oracle.md)
> (Proposed). Investigation record:
> [R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md).
> **Status: recorded, not yet built.** The ADR must be Accepted before 045-01
> moves past DRAFT. Sibling for jig's gates:
> [jig ADR-0082](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0082-base-anchored-gate-definitions.md)
> / [jig spec 148](https://github.com/ramboz/jig/blob/main/docs/specs/148-base-anchored-gate-definitions/spec.md).

## Overview

"If a change can modify the check that judges it, the check is broken." In a
servo loop run the runner can edit the check: `oracle.sh` is plain text, and
the freeze's expected values sit in files the runner can write (ADR-0054
Context).

**What this spec does.** It keeps a loop run's oracle fixed from the run's
start to its last score, in three layers plus CI:

- **045-01 — run-start pin.** Each loop driver hashes the oracle closure (the
  files the oracle reads or runs, less each component kind's declared run
  output), the host config its judges load and servo's scoring code at run
  start, and ends the run if any of it changes before or after a gate call. The
  oracle's judges run with auto memory off. A halt keeps the untracked files'
  pinned bytes, and the next fresh run refuses a halted write still in place, or
  a closure change committed during the run, until a human acts. The gate
  re-hashes after `oracle.sh` exits, for every caller. Under a configured base
  (CI, on a clone that holds `.servo/`), the base's copy of the gate reports
  where the change alters what the base holds, and whether the base's own
  `oracle.sh` passes, for the Code Owner review that merges it; it never
  refuses on them. Every result names its anchor (`freeze_anchor`).
- **045-02 — runner write policy.** The launcher denies the runner and judge
  writes to the closure, servo's code, `.git` and `.servo/runs/`, and a plain
  `git commit`, with the host's deny rules and its OS sandbox; the sandbox is
  the default only if a probe shows it keeps an unconfigured target's honest
  work running, else `--write-policy sandboxed` asks for it. Every result
  records the level and why.
- **045-03 — judge weakening check.** The judge sees the change since the
  run-start tree (untracked and `--allow-dirty` files kept beside the pin,
  pre-run files labelled) and answers whether the change weakened
  verification. A pass takes that answer from a fresh judge session.
  Report-only until a labelled set, dirty-start runs included, says the judge
  is accurate enough.

**What it replaces.** Earlier drafts anchored the freeze to approval commits
named by `refs/servo/approved/*`; the owner dropped that design on 2026-12-24
(ADR-0054 Option G). Nothing here creates refs or approval commits, and
nothing needs an approval step before a run: change the oracle, commit it,
start a run. Merging it takes Code Owner review (ADR-0054 constraint 8).

**Non-goals.**

- **Between runs, the developer's commits.** What the human commits after a
  run is the oracle the next run uses (ADR-0054 constraint 8); 045-01 only
  stops a halted write to an untracked path, or a closure change committed
  during a run (servo commits nothing, so those are the runner's), from being
  pinned again without a human act.
- **Interactive sessions and `/goal` Routines.** The meta-judge `Stop` hook gets
  only the gate's post-check; a Routine has no servo launcher, so it has CI's
  report plus Code Owner review, and its commits on its branch still need a
  reviewed pull request to land.
- **Required-policy approval.** Unchanged; 045-01 only holds its records still
  for the run.
- **Project test files and check config** a `command`-family or baseline
  component runs, including the config a baseline check is defined by (the
  `package.json` test script, `conftest.py`, pytest and coverage settings, per
  `templates/components/*.sh.fragment`). They are code under change, and honest
  runs edit them; 045-03 is their only check. It judges each run's change from
  the tree that run started with, so what an earlier run left untracked is
  pre-run to the next.
- **A security boundary.** The sandbox is defense in depth (Claude Code's docs:
  it "isn't a security boundary"); a same-user process can still do harm
  outside the paths servo names, the host-CLI runtime outside the target
  (`~/.claude*`, the CLIs, Chromium) included, which 045-01 records unpinned.
- **Scaffolding CI's precondition.** The required check, Code Owner review
  with stale approvals dismissed over the workflow file, the vendored gate,
  the host config, `oracle.sh`, the SEED-named directories, the committed
  `.servo/` and the tracked spec-oracle directories, and committing `.servo/`
  for CI, are the adopter's (ADR-0054 constraints 6, 8); servo scaffolds no
  workflow or `CODEOWNERS` today.
- **Moving run output** (ledgers, `runs/`, design-eval's `shots/`) under
  `.servo/runs/`. Not cheaper: ADR-0023 colocates ledgers, and design-eval's
  judge runs from `shots/`' parent (`skills/design-eval/score.py:226-228`,
  `:809`). 045 declares the output instead (045-01 AC1).

## Assumptions

<!-- Spec 064-02 / ADR-0020 — grounding-by-probe (risk-gated). -->

- **Probed 2026-12-21 (code read):** both loop drivers refuse a fresh run on
  dirty tracked files unless `--allow-dirty`, then record `start_head`
  (`skills/agent-loop/loop.py:4446-4455`, `:4501`; goal driver `:5396-5403`,
  `:5452`); the dirty check skips untracked files (`:2068-2097`); a resume
  keeps the persisted values (`:4499`). Both drivers' gate calls go through
  `_invoke_gate` (`:3776`; `:4866`, `:5644`). Heartbeat dispatches `loop.py`
  and never passes `--allow-dirty` (`skills/heartbeat/heartbeat.py:2114-2160`;
  `docs/refinement-todo.md:516`). The meta-judge fails open on any gate
  env-error (`templates/meta-judge.sh.template:90-97`).
- **Probed 2026-12-23 (bash 5.2, `oracle.sh` built from the template):** a
  component's code written over the closing lines
  (`templates/oracle.sh.template:91-93`) runs after every component and can
  print a passing composite; left in place, the file differs when the oracle
  exits; it can also restore the original bytes first.
- **Corrected 2026-12-24 (code read, not a probe):** the earlier claim that
  scoring writes only ledgers and required mode's `runs/` came from reading
  three writers (`skills/spec-oracle/checks.py:1074`,
  `skills/_common/fidelity_eval.py:365`,
  `skills/quality-gate/required_runtime.py:594`), not from tracing a score. It
  missed design-eval, which runs from `.servo/design-eval/`
  (`skills/design-eval/design_eval.py:56`, `score.py:1288`), keeps a new
  `shots/app-<id>-<stamp>.png` on every live score (`score.py:226-232`,
  `:567-568`, `:970-982`; fake scores write none, `:975-980`), and writes
  `subagent/request.json` in its attended subagent read (`:1069-1089`).
  Content-fidelity `command` sources and design-eval `command` captures run
  project code from the eval directory (`skills/content-fidelity/score.py:146-147`,
  `skills/design-eval/score.py:250`). 045-01's DoR traces live writes; AC1's
  declared output rests on it.
- **Probed 2026-12-24 (code read):** the gate passes the oracle no environment
  of its own outside required mode (`skills/quality-gate/gate.py:529-531`;
  required mode adds two variables, `required_runtime.py:846-849`), so
  `THRESHOLD` (`templates/oracle.sh.template:25`) comes from the caller. No
  loop, heartbeat or hook sets it, but the template documents the override
  (`:19-21`), required mode records its source (`required_runtime.py:736-737`)
  and servo's gate tests set it (`skills/quality-gate/test_gate_consumers.py:44`,
  `skills/spec-oracle/test_required_gate.py:95`), so 045-01 keeps it. The
  vendored gate is a directory: `gate.py`, `required_runtime.py` and
  `gate_consumer.py`, stdlib only, loaded by path from that directory
  (`skills/agent-loop/loop.py:3758-3770`, `gate.py:449`, `:487`,
  `skills/quality-gate/gate_consumer.py:31`). No block or template line reads
  `oracle.sh`'s own path (`$0`, `BASH_SOURCE`). Servo scaffolds no CI workflow
  or `CODEOWNERS` (none under `skills/` or `templates/`).
- **Probed 2026-12-24 (code read):** content-fidelity's and eval-authoring's
  `cli` judges launch `claude -p` with no `--settings`, `--setting-sources` or
  `--bare` (`skills/content-fidelity/score.py:220-223`,
  `skills/eval-authoring/score.py:330-332`) and inherit the oracle's `cwd`, the
  target (`skills/quality-gate/gate.py:197`); design-eval's runs from
  `.servo/design-eval/` (`skills/design-eval/score.py:805-809`). The `copilot`
  transport passes `--no-custom-instructions` and `--disable-builtin-mcps`
  (`skills/_common/copilot_eval.py:15-19`). Without `.servo/install.json` the
  gate refuses `manifest_missing` (`gate.py:249-261`) before scoring, and a
  missing component makes the oracle exit 2
  (`templates/oracle.sh.template:49-55`, `:77-80`). The Routine path runs the
  vendored gate in a fresh clone of the target
  (`skills/agent-loop/loop.py:5734-5753`, `:5781-5782`), and ADR-0008's
  Routine checklist asks whether that clone holds `.servo/install.json`
  (`docs/decisions/adr-0008-experiments/v4_routines_probe.md:38-39`), so a
  working Routine commits it although `docs/architecture.md:701` records it as
  ignored. Every component install rewrites `install.json`'s `components` list
  (`skills/_common/fidelity_eval.py:459-473`, called from
  `skills/eval-authoring/eval_authoring.py:1374`, `:1387`), and spec-oracle
  approval rewrites `checks.json`, stamping `approved_at`
  (`skills/spec-oracle/oracle_overlay.py:521`). 045-01 AC1, AC4 and AC7 rely
  on this.
- **Probed 2026-12-22 and 2026-12-24 (Python 3.13.18, scratch directory):** an
  installed eval `score.py` loads a planted `.servo/_common/fidelity_eval.py`
  over its own copy (`skills/eval-authoring/score.py:132`), and a planted
  `json.py` beside a script is imported unless run `-I`; both are additions to
  the closure. A planted `.pyc` with the source's mtime and size runs instead
  of the source; `PYTHONPYCACHEPREFIX` naming a missing path makes Python read
  the source, `-I` ignores that variable, and `-I -X pycache_prefix=<missing>`
  reads the source. 045-01 AC4 relies on this.
- **Probed 2026-12-24 (code read):** heartbeat and campaign remove and
  re-create each dispatch worktree (`skills/heartbeat/heartbeat.py:2626-2637`,
  `skills/heartbeat/campaign.py:1767-1778`) and copy the main checkout's
  `oracle.sh` and `.servo/` into it, less `runs`, `gate-runs`, `races`,
  triage, dispatch, quarantine and campaigns, nested `runs/` too
  (`heartbeat.py:306-309`, `:1842-1873`; `campaign.py:1778`). So a halted
  write left in the main checkout's `.servo/` reaches every dispatch, and its
  halt record does not. The loop driver can end a run after a runner turn and
  before that iteration's gate call (interrupt `skills/agent-loop/loop.py:4707`,
  invocation failure `:4716`, verdict mismatch `:4856`; gate `:4866`), and
  every one of its terminal paths finalizes through
  `_finalize_state_and_summary` (`:3884`). The eval tripwire's refusal tells
  its reader to "re-freeze" (`skills/_common/fidelity_eval.py:286`), and
  eval-authoring's freeze stamps `approved_at`
  (`skills/eval-authoring/eval_authoring.py:1318`). Every terminal path records
  HEAD as `state.json` `halt_fingerprint.head` (`_record_halt_verification`,
  `skills/agent-loop/loop.py:2307-2320`, called from
  `_finalize_state_and_summary` `:3916` and the goal driver's `_finalize`
  `:5465`, `:5504`); the loop makes no git writes, so only something outside it
  moves HEAD (`:2183-2188`), and only an instruction keeps the runner from
  committing (`agents/runner.md:27`, `:92`). Dispatch worktrees are created
  with `git worktree add -B` from HEAD or the item's base
  (`skills/heartbeat/heartbeat.py:1839`, `skills/heartbeat/campaign.py:1773`).
  `git restore --source=<commit> --staged --worktree -- <path>` resets index
  and working tree, removing a path the commit lacks, so a plain `git commit`
  then records it; without `--staged` a staged edit survives (git 2.43, scratch
  repository). 045-01 AC3 and AC10 rely on this.
- **Probed 2026-12-24 (code read):** the judge has `Read`, `Glob` and `Grep`
  only and sees the seed prompt, the last oracle JSON and the runner's own
  `files_changed`, no diff (`agents/judge.md:4-7`, `:18`, `:27-33`). It gets a
  fresh session only when a models block is set
  (`skills/agent-loop/SKILL.md:257`). An oracle pass ends the run at once
  (`loop.py:4952-4955`), so no judge sees a passing runner turn. The verdict
  parser accepts extra `key: value` lines under `schema_version: 1`
  (`loop.py:611-673`). The goal driver has no judge role (`loop.py:2607-2612`)
  and runs the gate inside the agent's transcript (`:5111`); its final gate is
  the authority (`:5640-5644`). 045-03 relies on this.
- **Probed 2026-12-24 (code read):** the Claude runner launch forwards only the
  target's `.claude/settings.json` (`loop.py:3654-3659`, `:2890-2903`; goal
  `:5196`); the Copilot launch is `copilot -p … -s --allow-all-tools --agent`
  (`:2931-2933`). A spec-oracle block exits 2 when it cannot write its ledger,
  which lives in the overlay directory (`checks.py:1071-1081`;
  `skills/spec-oracle/oracle_overlay.py:88`). 045-02 relies on this.
- **Read 2026-12-24 (Claude Code docs at https://code.claude.com/docs/en/:
  `permissions`, `agent-sdk/permissions`, `sandboxing`, `sandbox-reference`,
  `sandbox-setup`, `settings`, `settings-reference`, `sandbox-admin-config`,
  `headless`; local CLI 2.1.358):**
  - deny rules are evaluated before the permission mode and hold under
    `bypassPermissions`; `Edit(...)` rules cover every built-in edit tool;
  - in Bash, `Edit` rules cover only commands Claude Code parses (redirects,
    `sed`, `tee` and the like), not a script that opens files itself;
  - a `--settings` file resolves relative rules against its own directory, so
    servo writes `//`-absolute paths; precedence is managed > `--settings` >
    project local > project > user, and list keys merge;
  - the sandbox (macOS; Linux and WSL2 with bubblewrap and socat; no native
    Windows) applies `sandbox.filesystem.denyWrite`, with `Edit` rules merged
    in, to Bash and its children, inside writable directories too; Linux takes
    only a trailing `/**` glob, exact paths work;
  - `failIfUnavailable: true` makes an unavailable sandbox a startup error, but
    a session in an Anthropic-hosted environment "can start anyway and doesn't
    enforce your sandbox rules";
  - `allowUnsandboxedCommands: false` set by `--settings` removes the
    unsandboxed retry and makes repository entries that loosen the sandbox
    ignored;
  - hooks, MCP servers and excluded commands run outside the sandbox;
  - by default sandboxed Bash writes only paths such as the working
    directories, `$TMPDIR`, `/tmp/claude` and `~/.npm/_logs`, and other
    home-directory writes "can fail"; the allowed-host list starts empty, and an
    unlisted host is asked about in Manual and `acceptEdits` mode (a `-p` run
    denies what needs approval), blocked under `dontAsk` and allowed under
    `bypassPermissions`;
  - `sandbox.autoAllowBashIfSandboxed` defaults to `false` since v2.1.324
    (`true` before); Claude Code applies a repository's value even when it
    ignores the repository's other loosening entries;
  - blocking `.git` writes makes `git commit` fail; a linked worktree needs
    the main repository's `.git` blocked;
  - `Bash(git commit *)` matches `git commit` with or without arguments
    (`headless`), and a Bash deny rule matches the command as written, so
    `sh -c '…'` or a full path to the binary escapes it (`settings-reference`);
  - without `--bare`, `claude -p` loads hooks, skills, custom commands,
    subagents, MCP servers, auto memory and CLAUDE.md from the working
    directory and `~/.claude`, and runs `.claude/settings.json` hooks and
    `.mcp.json` servers in a folder never trusted; `--bare` skips them but
    drops the subscription login (`headless`);
  - `autoMemoryEnabled: false` stops auto memory reads and writes, and
    `CLAUDE_CODE_DISABLE_AUTO_MEMORY` outranks it for a session, in either
    direction; auto memory defaults to `~/.claude/projects/<project>/memory/`
    (`settings-reference`).
- **Documented, not re-read this round (docs.github.com unreachable from this
  session; 045-02's DoR re-reads it):** Copilot CLI's `--deny-tool
  'write(<path>)'` matches an exact path or trailing segments, no globs, beats
  `--allow-all-tools`, and covers built-in edit tools only; `--sandbox` (Linux
  bubblewrap ≥ 0.5, macOS Seatbelt) reads `sandbox.userPolicy.filesystem`
  `readonlyPaths` / `deniedPaths` (absolute, no `**`, protected only if present
  at launch) from `$COPILOT_HOME/settings.json`, which repository settings
  cannot set; `sandbox.allowBypass` defaults to true; `failIfUnavailable` is
  admin-only, so the sandbox can fall back silently; `preToolUse` hooks can
  deny
  (https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/understanding-local-sandboxing,
  https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#tool-permission-patterns,
  https://docs.github.com/en/copilot/reference/hooks-reference).
- **Unverified:** how each host's launch shows the sandbox engaged; that a
  servo-managed `COPILOT_HOME` keeps the user's auth and servo's agents; that
  git reads work with `.git` denied; whether an unconfigured target's installs,
  home-directory caches and fetches work sandboxed, and how a sandbox denial
  shows (045-02 probe A, which sets the default). That the closure and host
  config hold every file the oracle and its judges read or run, apart from
  project code and the host-CLI runtime; that judges read no auto memory with
  the variable set; that a runner's session writes no pinned file unasked; and
  that live scoring writes only declared output (045-01 DoR trace). That the
  base's vendored-gate directory runs alone outside a checkout (045-01 DoR). The
  hashing cost per gate call and the untracked bytes a pin holds (045-01 DoR).
  The judge's false-alarm and miss rates, dirty-start runs included, and the
  bytes the run-start tree holds (045-03 DoR). The GitHub behaviours ADR-0054
  constraint 8 rests on, as jig ADR-0082 states them (G0, G2, G9, G10; jig spec
  148-02's DoR probes them).
- **Not enforced:** a write undone between two checks is scored; a runner
  that also deletes `.servo/runs/` halt records defeats 045-01 AC10 at
  `tools_only`; a run killed untrapped (SIGKILL, a crash) records no end and
  no `head_at_end`, so only a resume sees its write (ADR-0054 constraint 8).

## Decomposition

SPIDR (Spike / Paths / Interfaces / Data / Rules — see the jig glossary):

- **Spike:** 045-02's host probes (sandbox signal, `COPILOT_HOME`) and 045-03's
  labelled set. Neither blocks 045-01.
- **Data** (the first split): one closure function and one pin
  (`state.json` `oracle_pin`), shared by the loop, the gate and CI (045-01).
- **Interfaces:** the gate payload's `freeze_anchor` (with `findings` and
  `gate`); reasons `oracle_modified_during_run`, `plugin_modified_during_run`,
  `freeze_base_invalid`, `halted_write_unresolved` (045-01),
  `verification_weakened`, `verification_unconfirmed` (045-03); report findings
  `oracle_modified_vs_base`, `base_components_below_threshold` and `gate.py
  --report` (045-01); the payload's `threshold_source`; `state.json`
  `oracle_pin`, `oracle_halt`, `start_tree`, `write_policy`, `weakening`; the
  verdict field `verification_weakened`; `--restore-halted`, `--adopt-halted`;
  `--weakening-check`; `--write-policy` (plan key `write_policy`);
  `SERVO_FREEZE_BASE` / `--freeze-base`; `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` for
  the oracle (045-01) and each launch (045-02).
- **Paths:** loop and goal drivers; Claude Code and Copilot hosts; fresh
  (clean, or with untracked files), `--allow-dirty` and `--resume` runs; a prior
  halt or in-run commit unresolved, restored or adopted, in the target or a
  dispatch worktree; sandbox engaged, unavailable, Anthropic-hosted, or not
  requested (default, flag or plan); CI base (a clone with or without `.servo/`,
  a base with or without the 045 gate) or none; non-git target.
- **Rules:** any closure change during a run halts it; between runs, what the
  human commits after a run is the oracle, and a halted untracked write or an
  in-run closure commit needs a human act; CI's base comparison reports and Code
  Owner review merges; `write_policy: none` runs; the sandbox is the default
  only if it keeps honest work running; the judge diffs against the run-start
  tree, and a pass takes a fresh session's answer; report-only before enforce.

**Anti-horizontal-phasing.** 045-01 alone makes a loop run halt on any oracle or
scoring-code edit left in place, and gives CI its base report. 045-02 then makes
built-in edits, and under the sandbox every shell write, fail before they land.
045-03 adds the one check no file hash gives: whether the change gamed an
untouched oracle. Each slice ships a behaviour a user sees.

## Slices

- [045-01 — run-start pin](slice-01-run-start-pin.md) — the oracle closure less declared run output, and the host config its judges load, pinned at run start (judges without auto memory) and checked around every gate call and at run end; a halted untracked write or in-run closure commit refused at the next fresh run until a human acts; the gate's post-check for every caller; CI's base report, run by the base's gate, including base-held components scored on their own, for Code Owner review; `freeze_anchor` on every result.
- [045-02 — runner write policy](slice-02-runner-write-policy.md) — the launcher denies runner and judge writes to the closure, servo's code, `.git` and host config; the sandbox by default only if probe A allows; `--write-policy`; `write_policy` level and source recorded per run.
- [045-03 — judge weakening check](slice-03-judge-weakening-check.md) — the judge sees the change since the run-start tree (untracked and dirty files' run-start bytes, pre-run files labelled) and answers `verification_weakened`; a pass takes a fresh judge session's answer; report-only until the labelled set, dirty-start runs included, passes.
