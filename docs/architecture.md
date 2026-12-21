---
status: ACTIVE
last_verified: 2026-07-12
---

# Architecture: servo

> Status: Active — evolves as capabilities land.

## Phase boundaries

The product rationale and conceptual Compile/Run model live in
[product vision](product-vision.md#two-phases-servo-compile-and-servo-run).
Architecturally, the boundary is the durable execution plan: Compile produces
approved evaluation artifacts and a plan; Run consumes them without weakening
their oracle, budget, or termination controls
([ADR-0014](decisions/adr-0014-evaluation-compiler.md),
[ADR-0016](decisions/adr-0016-execution-plan-artifact.md)).

Every skill belongs to a phase:

| Phase | Skill | Role |
|---|---|---|
| **Compile** | `/servo:autonomy-readiness` (023, 023-01 done) | Autonomy-readiness gate — the first Compile step, **upstream of** `edd-suitability`: scores a long-horizon goal's scope + initial prompt and refuses to hand a bad premise (or an identity-collapsed setup) to an unattended run ([ADR-0029](decisions/adr-0029-autonomy-readiness-gate.md)) |
| **Compile** | `/servo:edd-suitability` (015, done) | EDD suitability gate + missing-evidence — asks "is this evaluable?" once the premise is ready ([ADR-0015](decisions/adr-0015-edd-suitability-gate.md)) |
| **Compile** | `/servo:scaffold-init` (001) | Oracle synthesis from detected signals |
| **Compile** | `/servo:spec-oracle` (006) | Compile a spec/slice into an AC-mapped evidence overlay |
| **Compile** | `/servo:judge` (012) | Compile UI-vs-mockup intent into a frozen eval component |
| **Compile** | `/servo:eval-authoring` (008, DONE) | Human-in-the-loop authoring of a frozen, text-judged eval component (goal→criteria, triage, rubric, reference-set, freeze+install, judge-audit) |
| **Compile + Run** | `/servo:execution-planner` (016, active work done) | Emit and consume the Compile→Run plan; validate edits and clamp values without loosening brakes. Prompt rendering alone is deferred. A plan may carry a human-added top-level `models` block (`{runner, judge}` role placement, spec 038-02), hashed into the recompile-preserve check and persisted into `state.json` as `models`. ([ADR-0016](decisions/adr-0016-execution-plan-artifact.md)) |
| **Compile** | `/servo:heartbeat` *discovery* (011) | Read-only discovery + dispatch planning over project signals |
| **Run** | `/servo:quality-gate` (002) | Execute the compiled oracle; normalized exit codes |
| **Run** | `/servo:agent-loop` (003) | The portable execution loop (an interchangeable runtime) |
| **Run** | `/servo:oracle-hook` (004) | Per-`Stop` evaluation + structured retry hint |
| **Run** | `/servo:variant-race` (005, future) | Best-of-N execution against the oracle |
| **Run** | `/servo:heartbeat` *dispatch* (011) | Oracle-gated dispatch of each finding into a worktree loop |

Future capability sequencing belongs in [the roadmap](specs/ROADMAP.md); this
document records only implemented boundaries and contracts.

## Shape

Servo is a Claude Code / Codex / GitHub Copilot CLI plugin with a canonical
source tree and three committed, generated host packages:

```
servo/
├── .claude-plugin/
│   ├── marketplace.json
│   └── plugin.json
├── .codex-plugin/
│   └── plugin.json
├── .agents/plugins/
│   └── marketplace.json   (Codex remote-install pointer)
├── .github/plugin/
│   └── marketplace.json   (Copilot remote-install pointer → ./hosts/copilot)
├── hosts/                  (committed, generated; never hand-edited)
│   ├── claude/             (flat Claude plugin)
│   ├── codex/              (Codex marketplace + nested plugin)
│   └── copilot/            (Copilot .github/ plugin + legacy .plugin/ manifest)
├── skills/
│   └── <skill-name>/
│       ├── SKILL.md
│       └── <helper>.py
├── agents/                 (runner/judge prompts)
├── hooks/                  (plugin hook assets when present)
├── templates/              (per-project artifacts copied into target)
├── scripts/                (verification, install helpers)
├── docs/
│   ├── product-vision.md
│   ├── architecture.md
│   ├── decisions/          (ADRs)
│   └── specs/
│       └── <NNN>-<name>/spec.md
├── README.md
└── LICENSE
```

## Install surfaces

Servo has two distinct layers:

| Layer | What is installed | Destination | Owner |
|---|---|---|---|
| **Servo plugin install** | Skills, agents, templates, descriptors | Claude Code, Codex, or GitHub Copilot CLI plugin store | Servo |
| **Project oracle install** | `oracle.sh`, `.servo/install.json`, refinement notes | Target project root | Project |

The public path is deliberately sequential: install the Servo plugin from the
remote marketplace, start a fresh session in the target project, then invoke
`/servo:scaffold-init`. The latter is covered by
[Install manifest](#install-manifest) below. Plugin delivery has one canonical
source tree and three committed generated packages:

- `hosts/claude/` is a flat runtime-only Claude plugin. The root
  `.claude-plugin/marketplace.json` points here, so remote installation does not
  ship tests, source docs, or CI files.
- `hosts/codex/` is a Codex marketplace bundle with its plugin at
  `plugins/servo/`. The root `.agents/plugins/marketplace.json` enables the
  remote `codex plugin marketplace add ramboz/servo` flow. Codex skill docs rewrite only the plugin-root environment
  variable to `${PLUGIN_ROOT}`; real Claude-only behavior such as `claude -p`,
  `/goal`, and Claude `Stop` hooks remains named as such.
- `hosts/copilot/` is the committed GitHub Copilot CLI plugin: a legacy
  `.plugin/plugin.json` manifest plus Copilot's `.github/` config tree
  (`skills/`, `agents/*.agent.md`, `scripts/servo_root.py`, and unrendered
  `templates/`; **no `.github/hooks/`** — servo's Copilot package is hook-free,
  [ADR-0038](decisions/adr-0038-copilot-third-host.md)). The repo-root
  `.github/plugin/marketplace.json` (`source: ./hosts/copilot`) is the
  marketplace entry point. Install either from the marketplace (`copilot plugin
  marketplace add ramboz/servo` then `copilot plugin install servo@servo`) or
  straight from the repo subdirectory (`copilot plugin install
  ramboz/servo:hosts/copilot`). Copilot exposes **no plugin-root env var**, so
  plugin-mode skill bodies name `$SERVO_ROOT` — resolved by the shipped
  `.github/scripts/servo_root.py` fresh-shell locator — instead of
  `${CLAUDE_PLUGIN_ROOT}` (bug 036).
- The **agent-loop driver runs natively on Copilot** under an AI-credit brake
  (spec 041-02 / [ADR-0048](decisions/adr-0048-copilot-credit-budget-contract.md)):
  `--host copilot --credit-ceiling N --max-iterations M` enforces a budget in
  Copilot's own unit (never USD-converted), hard between invocations and
  fail-closed on missing/partial telemetry. Without the credit ceiling the
  ADR-0043 refusal stands. The budget contract and its probe evidence live in
  ADR-0048 and spec 041; see the agent-loop `SKILL.md` for the operator surface.

`scripts/build_host_packages.py` regenerates all three packages and its
`--check` mode is a read-only CI drift guard. Release archives and the legacy
project-local Claude runtime vendor remain supported maintainer/compatibility
surfaces, but they are not alternate steps in the public install flow.
`scripts/build_release_zip.py --host ...` archives the committed packages into:
`servo-claude-v<version>.zip` (flat plugin),
`servo-codex-v<version>.zip` (extract-then-add marketplace; no Codex zip-drop),
and `servo-copilot-v<version>.zip` (flat, repo-subdirectory-shaped Copilot
plugin), each smoke-tested by its host-specific validator.
`scripts/scaffold_runtime.py` remains the explicit legacy Claude project-local
vendor surface. `scripts/verify_install_surfaces.sh` runs focused install tests.
`scripts/ci_check.py` is the canonical local CI entry point and mirrors the
workflow's suite, manifest, pinned Ruff, install, and drift gates. Runtime
install/scaffold paths refresh the
best-effort servo availability breadcrumb at
`${XDG_STATE_HOME:-$HOME/.local/state}/servo/available.json`, per
[ADR-0013](decisions/adr-0013-servo-available-breadcrumb.md), so sibling tools
can cheaply detect that servo has been observed on the machine.

## Shared frozen-eval harness (`skills/_common/`)

Non-deterministic eval skills (`judge`, and its sibling
`content-fidelity`) share a modality-agnostic runtime module,
`skills/_common/fidelity_eval.py` ([ADR-0024](decisions/adr-0024-extract-frozen-eval-harness.md)):
freeze validation, definition/artifact hashing, n-sample lower-bound
aggregation, JSON-from-model-reply extraction, HTTP retry, the ledger writer,
and the oracle.sh install/uninstall/manifest-registration splice — all
parameterized (case-array key, per-case file fields, extra pinned top-level
fields, component name) so a caller supplies its own shape without the
module knowing what "screens" or "viewport" mean. Each skill keeps its own
capture mechanism (Playwright screenshot vs. reading/generating text) and
judge payload (vision content blocks vs. text-only prompt) — those stay
forked, per skill, alongside that skill's own `SKILL.md` prerequisites.

**Deployment note:** unlike spec-oracle's `checks.py` (referenced by an
absolute plugin-install path, never copied — see below), judge's and
content-fidelity's runtime files are `shutil.copyfile`d into the target's
`.servo/<skill>/` at install time, so `fidelity_eval.py` is copied alongside
each skill's own `score.py`. A skill's `score.py` resolves the shared module
via a two-candidate probe (a source-layout sibling one directory up, or a
copied-flat sibling in the same directory) — sound for either deployment
shape, but the copied module has no re-sync signal once installed (a
pre-existing property of this copy-based deployment, tracked in
`docs/refinement-todo.md`).

## Project vs servo-core split

This is the load-bearing distinction. Servo ships **templates and orchestration**; the project owns **content and policy**.

| Project owns | Servo owns |
|---|---|
| `oracle.sh` content, weights, threshold | Template + signal-detection logic |
| Custom signal functions | `# SEED:` annotation convention |
| Domain-specific lint configs | Normalized exit codes |
| Spec-specific acceptance criteria policy, waivers, and residual judgment | AC classification helpers, check primitives, evidence schema |
| Prompt templates for loops | Loop driver, guardrail defaults |
| Cap + ceiling overrides | Defaults (max-iterations=5, cost-ceiling=$2, context-fill-threshold=0.75) |
| Hook event choice, retry phrasing | Hook script template, settings.json mutation + backup |
| Variation strategy, variant count | Worktree management, subagent spawning, scoring |
| The schedule (the Routine), what counts as an "actionable" finding, the heartbeat cost ceiling | Read-only discovery, the triage-inbox state spine, oracle-gated dispatch orchestration, whole-heartbeat ceiling enforcement |

## Tier model

Servo uses three risk-based scaffolding tiers:

- **Tier 0** — `oracle.sh` only. Always installs. Composite score of whatever signals are detected.
- **Tier 1** — Tier 0 + agent-loop driver stub. Offered when the project has signals dense enough to make iteration meaningful (tests + lint + types, or similar).
- **Tier 2** — Tier 1 + hook installer + race driver + heartbeat. **Offered explicitly only.** These are higher-risk surfaces (mutates `settings.json`, races real worktrees, lets a *schedule* spawn loops) and should never auto-install.

## Signal detection

**Status:** implemented in slice 001-03 (`scaffold.py:detect_signals`).

Probe the target for:

- **Test framework** (pytest / vitest / jest / cargo / go) — prefer jig's `tdd.py detect` via subprocess if `${CLAUDE_PLUGIN_ROOT}/jig/skills/tdd-loop/tdd.py` exists, fall back to built-in detectors otherwise. Decision recorded in [ADR-0001](decisions/adr-0001-reuse-jig-test-detector.md).
- **Lint configs** — eslint (`.eslintrc*`, `eslint.config.{js,mjs}`, `package.json#eslintConfig`); ruff (`[tool.ruff]` in `pyproject.toml`, `ruff.toml`, `.ruff.toml`).
- **CI** — `.github/workflows/`, `.gitlab-ci.yml`, `.circleci/config.yml`.
- **Language** — coarse heuristic from highest-signal file (`pyproject.toml`/`*.py` → python, `package.json`/`*.ts`/`*.js` → javascript, `Cargo.toml` → rust, `go.mod` → go).
- **`oracle.sh` already at target root** → refuse install without `--force` (slice 001-01).
- **`.servo/install.json`** (Servo's install-state manifest).

Detected components drive which `score_<name>` fragments are spliced into the generated `oracle.sh`. Fragments live under `templates/components/<name>.sh.fragment`. A no-signal target gets a comment-only oracle that exits 2 with `no signals detected — populate # SEED: blocks manually`.

Custom components follow the same convention: place a `score_<name>` function
between matching `# SEED:start <name>` and `# SEED:end <name>` markers, then add
the component to the oracle's component roster.

**Audit subcommand:** `scaffold.py detect <target>` prints the full detection payload as JSON (signals + components + per-component weights + which detector ran) without writing anything to disk. Useful for debugging or wizard-mode previews.

## Install manifest

After install, the target gets `.servo/install.json` with:

```json
{
  "servo_version": "0.1.0",
  "timestamp": "<ISO8601>",
  "installed_tier": "tier-0" | "tier-1" | "tier-2",
  "offered_tiers": [...],
  "signals": { "tests": true, "lint": false, "ci": false, "language": "python" },
  "components": ["pytest", "coverage"]
}
```

Later runtime skills consult this manifest to know what was installed.

## Subagents

Servo ships two fresh agents — `runner.md` and `judge.md` — rather than reusing jig's `implementer.md` / `reviewer.md`. Reason: jig's subagent prompts assume **supervised** TDD (narration, clarifying questions, deferring ambiguous calls to the user). Servo's loops are **unattended** (every iteration costs money, no human watching, loop driver needs machine-parseable signals to decide whether to iterate again). The prompts diverge enough at the output-schema level that copy-and-rewrite is cleaner than parameterize-and-share. Architectural calls are *not* fresh — they reuse `jig:architect` directly per the filesystem-only-coupling pattern from ADR-0001, since ADRs are human-read documents in both projects and any format wrapping is post-hoc. Documented in [ADR-0003](decisions/adr-0003-fresh-subagent-roster.md).

| Servo agent | Jig analog | Why different |
|---|---|---|
| `runner` | `implementer` | Terse, no soliloquy, exit-non-zero on blocker |
| `judge` | `reviewer` | Machine-parseable verdict (PASS/FAIL/INCONCLUSIVE + score) |
| _(delegated)_ | `architect` | Reused via `claude --agent jig:architect`; output post-processed into servo's ADR shape |

Current state: both runner and judge are live prompts. The runner is a
focused, no-git implementer that emits `schema_version: 1`
CHANGES_MADE/NO_CHANGES/BLOCKED verdicts; the judge is a read-only reviewer
that emits PASS/FAIL/INCONCLUSIVE + score verdicts. Spec 021 tightens both
prompts for headless operation: investigation is diff/oracle anchored and
narrow-first, and load-bearing runner assumptions are surfaced for judge-side
verification rather than becoming silent interpretation.

## Runtime artifacts

Runtime and spec-overlay skills produce these at the *target* project
(not in servo's plugin repo):

- `<target>/.servo/runs/<run-id>/state.json` — agent-loop per-run scoreboard (slice 003-04, [ADR-0004](decisions/adr-0004-session-state-file-format.md)). Atomically rewritten after every iteration via `.tmp + os.replace`. Schema: `state_schema_version`, `run_id`, `started_at`, `last_updated_at`, `target_path`, `prompt`, `current_session_id` (the Claude Code session id `claude -p --resume` consumes), `models` (the resolved role placement block `{runner, judge}` plus an optional `escalation` ladder, or `null`; spec 038-02/038-03, absent in older state = none; when it sets any field the judge runs in a fresh session and never moves `current_session_id`; under the split, `last_context_fill_ratio` and the summary's `context_fill_ratio` alternate between the runner's session and a fresh judge session, and the context-fill gate still protects the runner because every runner turn is followed by a pre-judge check on the runner's own ratio), `iteration_count`, `max_iterations`, `cost_ceiling_usd`, `cumulative_cost_usd`, `cumulative_input_tokens`, `cumulative_output_tokens`, `context_fill_threshold`, `last_context_fill_ratio`, `oracle_score_history` (each entry also carries, since spec 038-01, `agent`, `session_id`, `cost_usd`, `cost_basis`, `usage`, `model_usage`, `model`, `requested`; `cost_usd` is per-invocation, and `cumulative_cost_usd` is the sum of the per-invocation costs (an early-halt iteration such as `verdict_schema_mismatch` adds cost without a history entry); a goal-driver state gains the same `session_id`/`usage`/`model_usage`/`model`/`requested`/`cost_basis` keys flat), `last_terminal_reason`, `claude_version`, `escalation_rung` / `escalation_events` (`[{rung, at_iteration, baseline_composite, runner}]`) / `escalation_history_start` (the index of the rung's first runner history entry, `null` until it exists; the rung baseline is `escalation_events[-1].baseline_composite`), written only when a `models.escalation` ladder is configured (spec 038-03, [ADR-0047](decisions/adr-0047-per-node-model-tiering-and-escalation-ladder.md); each history entry and per-iteration line then also carries `rung`, and the summary carries `escalation_rung` + `escalation_rungs`), `current_session_usage_snapshot` (`{session_id, total_cost_usd, model_usage}`: the running totals last reported for `current_session_id`, used to price a resumed iteration as a delta; absent in older state, which falls back to the reported total — spec 038-01), `runner_ever_edited`, `edit_signal_computed`, `terminal_breadcrumb` (the last three added by spec 031 / [ADR-0037](decisions/adr-0037-agent-loop-permission-preflight.md) — all additive with documented `False`/absent defaults, no `state_schema_version` bump per [ADR-0004](decisions/adr-0004-session-state-file-format.md)). Run-id shape: `YYYYMMDDTHHMMSS-XXXX` (15-char timestamp + 4-hex suffix); collision retry is bounded at 3 attempts. A `--background` detached run (slice 003-08) carries `detached: true` and writes the detached child's stdout/stderr to a sibling `background.log`; the parent pre-allocates the run-id and seeds `state.json`, the child rewrites it as it progresses.
- `<target>/.servo/hooks/meta-judge.sh` — the **meta-judge** `Stop` hook (spec 004, [ADR-0006](decisions/adr-0006-meta-judge-output-contract.md)). `/servo:oracle-hook install` copies it from `templates/meta-judge.sh.template` and registers a `hooks.Stop[]` entry in `<target>/.claude/settings.json` that points at it via `$CLAUDE_PROJECT_DIR`. **Install model:** `settings.json` is backed up to `settings.json.servo-bak` before the first mutation; the merge is non-clobbering (other top-level keys, hook events, and Stop entries survive); `uninstall` removes only servo's marker-matched entry and **leaves the script on disk** (it may be customized); `status` reports `installed` / `not_installed` / `inconsistent`; the closed exit contract is `0` ok / `2` env-error (no exit 1). **Decision table (per turn-stop):** `stop_hook_active` true (or indeterminate stdin) → silent; oracle `pass` → silent; oracle `below_threshold` → **block** with a composite/threshold (+`missing`) hint; oracle `env_error` / uninvocable gate → **fail open** with a `systemMessage` to the user (never a block, so it can't trap a live session) — nudging at most once per stop sequence. Block (v1 default) vs `additionalContext` soft-context is a project-owned knob; the project owns the script after install. The interactive inverse of `/servo:agent-loop`'s fail-closed brakes.
- `<target>/.claude/skills/servo-quality-gate/gate.py` — a **vendored, clone-portable copy** of servo's `gate.py`, written by the agent-loop driver's preflight (slice 003-07, [ADR-0008](decisions/adr-0008-loop-on-autonomy-primitives.md) V4). The goal/Routine driver runs the oracle through this relative path (and the meta-judge install — [`hook.py:_resolve_gate_py`](../skills/oracle-hook/hook.py) — already prefers it), so the oracle resolves *relative to `$CLAUDE_PROJECT_DIR`* after a clone instead of baking servo's absolute install path (which would fail open in a clone). Vendoring is idempotent — a byte-identical copy is left untouched; a stale or absent copy is (re)written. The loop (external-driver) path keeps using servo's own in-repo `gate.py`. (Untracked in the target by design — see the dirty-tree note below.)
- `<target>/.servo/races/<race-id>/` — per-variant scores and metadata from `/servo:variant-race`.
- `<target>/.servo/triage/inbox.jsonl` (+ a generated `inbox.md` view) — the **triage inbox** from `/servo:heartbeat` (spec 011): the scheduled-discovery state spine, schema governed by [ADR-0010](decisions/adr-0010-triage-inbox-schema.md) (reciprocal to [ADR-0004](decisions/adr-0004-session-state-file-format.md)). One JSONL record per finding, `schema_version: 3` (spec 025), in three volatility classes: **immutable** (`finding_id` — a stable `sha256(...)[:16]` fingerprint, `source`, `provenance` `first_party`/`contributor`, `discovered_at` first-seen), **sticky** (`status` `open`/`tried`/`passed`/`skipped`/`quarantined`, `attempts`, `outcome`), **volatile** (`title`, `detail`, `evidence`, `last_seen_at`, `actionable`, `actionable_reason`, `priority`). Re-running `discover` **merges** by `finding_id` (preserve immutable+sticky, refresh volatile) rather than overwriting, so the next heartbeat resumes; a uniform retention rule evicts unseen `open` findings while retaining lifecycle-bearing (`tried`/`passed`/`skipped`/`quarantined`) ones. A `fcntl.flock` on a separate persistent `.inbox.lock` guards a double-fired Routine. Discovery writes the triage artifacts atomically and reconciles quarantine records for evidence-gated re-admission (spec 024); the read-only `heartbeat.py status` verb reads the inbox back (human or `--json`); oracle-gated dispatch (011-03) records each candidate's `outcome` back to it.
  A `triage` phase hint (see [Host-native phase hints](#host-native-phase-hints-spec-013))
  may help summarize candidates before dispatch; it never replaces the
  `actionable AND open` + oracle-preflight gate below.
- `<target>/.servo/dispatch/<finding_id>/` — per-candidate **dispatch worktree** from `/servo:heartbeat dispatch` (slice 011-03), beside `runs/` / `races/` / `triage/` under the git-ignored `.servo/`. This is the heartbeat's **one execution edge**: for each `actionable AND open` finding, `dispatch` runs a `gate.py <target> --json` oracle preflight (refuse-without-oracle refuses the whole pass, ADR-0002 taxonomy — Guardrail #3), then creates a **fresh linked git worktree** of the target at HEAD on a dedicated branch `servo/heartbeat/<finding_id>`, **provisions** the oracle into it (copies `oracle.sh` + all of `.servo/` *except* the volatile/recursive dirs `runs`/`races`/`triage`/`dispatch` — because `.servo/` is git-ignored the HEAD checkout carries neither the manifest nor any `.servo/`-resident oracle sidecars), **verifies** the provisioned worktree with `gate.py <worktree> --json` (an `exit 2` records a per-candidate env-error and skips — never scores a broken oracle), and dispatches `loop.py <worktree>` (spec 003) with an **untrusted-data-framed** prompt (discovered text is labelled, delimited DATA, never instructions — Guardrail #4; `loop.py` does not sanitize `--prompt`, so the dispatcher owns the framing). The loop's edits land only inside the worktree — the target's own working tree is **never** mutated. **Heartbeat composes the loop; the loop stays trigger-agnostic** (the spec-003 boundary): `loop.py` is invoked per candidate exactly as a human would invoke it, and the dispatch target is kept pluggable so `race.py` (spec 005) can slot in later. The outcome (`{run_id, oracle_status, oracle_composite, cost_usd, dispatched_at}` — the ADR-0010-reserved shape; `attempts += 1`; `status = passed` iff the loop's `final_oracle_status == pass`, else `tried`) is recorded back to `triage/inbox.jsonl` through 011-02's locked (`fcntl.flock`) atomic (`.tmp` + `os.replace`) merge. Dispatch is **serial** in v1 and forwards a **per-loop** `--cost-ceiling` (not a whole-pass ceiling — that is 011-04's `run` verb); the worktree is **retained** (v1) so a human can inspect/land the result (GC/retention is a deferred follow-up — see `docs/refinement-todo.md`). Closed `{0,2}` exit: `2` only on a pass-level env error (target missing/not-a-dir, refuse-without-oracle, unreadable/unsupported-schema inbox); `0` otherwise, including below-threshold loops (recorded `tried`) and per-candidate env-errors.
- `<spec_dir>/oracle/<spec-id>/` — spec-specific evidence overlay from `/servo:spec-oracle` (specs 006-01..03, co-located with the spec by [ADR-0023](decisions/adr-0023-colocate-durable-spec-oracle-artifacts.md), slice 019-02). **Resolved relative to the spec's own directory** (`docs/specs/<spec>/oracle/<slice-id>/`), not the target's `.servo/` — a spec and its oracle travel together in git/review. Contents: `plan.md` (human-reviewable AC→check map) and `checks.json` (machine plan) from the planner (006-01); `oracle.sh.fragment` (the generated `# SEED:start spec_oracle_<id>` / `# SEED:end spec_oracle_<id>` block) from the overlay compiler (006-03); and append-only `ledger.jsonl` (one JSONL evidence record per AC per run, stamped with a run `ts`). The check engine (`checks.py`) is **referenced**, not copied — the fragment invokes the shared, plugin-sibling `checks.py` at its resolved install path — unless the target has the servo-gate workflow that `init` scaffolds (CI has no plugin to point at) or `--vendor-engine` is passed: then `generate` copies `checks.py` and `gate.py` alongside the plan, and `install` keeps the approved copies. `--no-vendor-engine` opts out. Install splices the fragment into `<target>/oracle.sh` as an ordinary component — a `score_spec_oracle_<id>` function plus a `COMPONENTS` entry — so `gate.py` / `loop.py` score it with **no special-casing**: the component returns the composite check score, or rc=2 if any check env-errors. The overlay is project-owned and reviewable before `/servo:agent-loop` consumes it; uninstall removes the component but keeps the artifacts and never touches `.servo/`. Before the loop may score it the overlay must be **approved**, and the installed component runs the engine with `--enforce-freeze` — see *Spec-oracle freeze & approval* below. **Migration:** a target with a pre-019-02 `<target>/.servo/spec-oracles/<spec-id>/` install keeps working via a soft read-fallback (`oracle_overlay.py::oracle_dir_for_spec`) — no explicit migrate step is required; the new spec-relative location takes precedence once it has its own `checks.json` (e.g. after a re-plan).

- `<spec_dir>/eval/<spec-id>/` — spec-specific **eval-authoring** artifacts from `/servo:eval-authoring` (spec 008, co-located with the spec by [ADR-0023](decisions/adr-0023-colocate-durable-spec-oracle-artifacts.md), the sibling of `oracle/<spec-id>/`). **Resolved relative to the spec's own directory**, never CWD or the target's `.servo/`. Contents: `triage.json`/`triage.md` (008-01, the eval-able vs human-residual classification of the plan's `residual_judgment` bucket); then, per authored eval, an `<eval-name>/` subdir holding `config.json` (the `fidelity_eval.py`-shaped frozen definition — judge/samples/threshold/rubric/cases + post-`emit` `hashes`/`approved_content_hash`/`approval_status`), `rubric.md` + `dataset.md` (human-reviewable renderings, 008-02/03), and append-only `ledger.jsonl` (scoring + `kind:judge_audit` records, 008-06). The goal→criteria front-end (008-05) writes a spec-shaped `criteria.md`/`criteria.json` under `<spec_dir>/<goal-slug>/` that `/servo:spec-oracle`'s plan step consumes unchanged. `emit --target <dir>` freezes then **self-installs** the component (`score.py` + `fidelity_eval.py` + `config.json` copied into `<dir>/.servo/<component>/`, a `score_<component>` function spliced into `<dir>/oracle.sh`) via the shared ADR-0024 harness — exactly as the `design-eval`/`content-fidelity` presets do; there is **no** spec-006 "eval-family compile step" (see [spec 008](specs/008-eval-authoring/spec.md) Goal 5). `gate.py` scores the installed component with no special-casing.

- `<target>/.servo/campaigns/<id>/` — the **campaign** plan + ledger from `/servo:heartbeat`'s `campaign` CLI (spec 042-01, [ADR-0049](decisions/adr-0049-campaign-orchestration.md)): a `plan.json` (servo's own schema, `schema_version: 1` — a list of independent, oracle-gated `items`, each with `id` / `title` / `prompt` / `oracle_ref` / `budget{unit, ceiling}` / a spec-038 `models` block) and an append-only, `flock`-guarded, atomically-written `ledger.jsonl` of spec-040 typed outcomes, each tagged `tier` (`servo`/`wrapped`/`advisory`) and a **derived** `self_reported`. The ledger lock is a **blocking** `LOCK_EX` (unlike the inbox's non-blocking lock — a recorded outcome is unique data that must never be dropped on contention), reusing the inbox's `.tmp` + `os.replace` atomic-write discipline. `campaign init` validates fail-closed and writes nothing on any rejection; `campaign record` appends one outcome, refusing an unknown item, a malformed line, or a cost in the **wrong unit** (a null `cost_usd` on a USD item, a *positive* `cost_usd` on a credit item — `0.0` is accepted either way, since USD and Copilot refusal halts both emit it) with rc=2 and the ledger unchanged; read-only `campaign status` prints each item's latest outcome, the totals (`enforced_cost_usd` = Σ `cost_usd` over `servo` + verified `wrapped` entries only; a `self_reported`/advisory cost is never enforced spend) and the open items. This is servo's **third dispatch surface**, after heartbeat `dispatch` and `run` (ADR-0049 Consequences). **042-02 adds servo-driven serial dispatch** (`campaign next`), the enforced Claude Code baseline: an episodic coordinator (no daemon, no resident context) that, under a non-blocking coordinator lock, reconciles stale reservations, dispatches at most one *ready* item (`max_parallel` 1, plan order) in its own worktree under `loop.py` with the item's budget + `models` block, records the loop's own spec-040 `--outcome-line` (tier `servo`; cost sourced from the run's `state.json`, not re-derived), batches ladder-ceiling (`plateau`) escalations by `escalation_scope`, appends a `coordinator_decision` ledger entry, and exits. It adds two runtime sub-artifacts under `.servo/campaigns/<id>/`: per-item worktrees (`worktrees/<item>`, cut at the item's base sha) and per-item reservations (`reservations/<item>.json`, held only while the item's `loop.py` run is live — a child pid + its start time; a reservation neither live nor recorded is released and re-queued at its base sha, recovering a killed worker's budget, while a finished-but-unrecorded run is promoted rather than re-run). **042-03 adds host-driven advisory dispatch.** `campaign brief <id> [<item>]` emits a per-item kickoff brief — the item's `prompt`/`oracle_ref`/`budget`/`models` as untrusted DATA (the same delimited framing as the dispatch prompt), the item's base sha, the instruction to `campaign record --tier advisory` before any commit, and the runaway-limit disclosure — for a host coordinator to hand to a worker it spawns itself. `campaign record --tier advisory --worktree <path>` then re-runs the item's oracle on the worker's worktree via heartbeat's canonical `_run_gate_json` before accepting a claimed `passed`: an unconfirmed pass is downgraded to `blocked`/`error` (never `passed`), servo's own verdict is recorded in an additive `oracle_recheck` ledger field, and `outcome.result` is overwritten with it (every other field stays `self_reported`, so advisory cost is never enforced spend). The re-check writes only the oracle's own git-ignored `<worktree>/.servo/gate-runs/` bookkeeping — servo spawns/messages no worker session (AC5). It bounds an honest worker's false/hallucinated claim, not an adversarial worktree the worker controls; worktree-provenance binding (base sha + content fingerprint + record-before-commit) is the verified-wrapped tier (042-04, below). The runaway-limit disclosure also surfaces in `campaign status` once advisory is in play. servo **never merges** and does no git op beyond worktree isolation. **042-04 adds host-driven verified-wrapped dispatch**, closing the parity bundle. `campaign brief --tier wrapped` tells the worker to run its item under `loop.py` (so the per-node brakes bind the loop subprocess) and to `campaign record --tier wrapped` before any commit, and **persists the emitted base sha** under `.servo/campaigns/<id>/briefs/<item>.json` (servo's own trusted value, never a worker-supplied one). `campaign record --tier wrapped --worktree <path>` is then "verified, not declared": it accepts the item as `wrapped` **iff** a `loop.py` `state.json` for the forwarded `run_id` exists in the worktree, the worktree's recomputed **content fingerprint** equals the one the loop recorded at halt, and the loop's recorded `start_head` equals the brief's base sha with `allow_dirty` false — then it **re-renders** `result`/`rung`/`iterations`/`cost` from that run's own `state.json` (the forwarded line locates the run only; its field values are never trusted). The content fingerprint (recorded by `loop.py` at halt: HEAD sha + a hash of `git diff HEAD --full-index` + a hash of untracked non-ignored file contents, bookkeeping excluded, all from read-only git) is the real binding — a post-halt edit to a file the loop already changed alters the hash, unlike a `git status` porcelain set, and a commit-before-record moves HEAD and fails. **Any** verification failure downgrades to advisory (`self_reported`), so unverified spend is never enforced. Verified `wrapped` cost **is** enforced spend, but the brake binds the `loop.py` subprocess only: the worker session's own spend and any post-halt edits stay outside every ceiling, a boundary `campaign status` states once wrapped is in play. `loop.py` recomputes nothing — campaign's verifier calls `loop.py`'s **own** `_content_fingerprint` via the dynamic loader, so there is one implementation and the halt record and the verifier's recompute are byte-identical. **Threat-model scope:** verification reads the fingerprint, start HEAD and rendered outcome from the worker-controlled `<worktree>/.servo/runs/<run_id>/state.json` over a public hash (no servo-held secret), so it binds the loop's recorded state to the worktree content for a **compliant** worker (catching honest non-compliance — post-halt edits, commit-before-record, dirty/off-base starts — and taking the loop's metered cost over the worker's declaration), but it is **not** an adversarial anchor: a worker controlling its worktree can forge a self-consistent `state.json` and pass (the same residual advisory has). Host-driven mode has no servo-side secret to prevent this; the anchor exists only in servo-driven mode (042-02), and ADR-0049 A5's ~80%-verify kill criterion covers honest non-compliance, not forgery. **042-05 adds bounded parallel dispatch** (deferred out of the parity release; `max_parallel` defaults to 1, and A2 — parallel worktree workers not contending on shared resources like ports, caches or build dirs — stays **unverified**, so the default is not raised). A plan may set `max_parallel > 1` and a plan-level **`aggregate_budget{unit, ceiling}`**; `campaign next` then launches up to the free slots (`max_parallel` minus the live reservations) of *ready* items **at once**, each in its own worktree (Popen all, then join all), under the held non-blocking coordinator lock — still an episodic command that exits, never a daemon. Before each dispatch it enforces the **aggregate** ceiling: Σ recorded enforced spend (`servo` + verified `wrapped`) + Σ the *reserved per-item ceilings of the live workers* (a live worker reserves its full ceiling; on finish its reservation is released and its actual spend joins the recorded total) + this item's ceiling ≤ the aggregate ceiling; a dispatch that would breach it is **refused and the item stays queued** (selection stops in plan order — no skipping a too-big high-priority item for a cheaper later one). Each reservation now carries its item's `ceiling` + `unit` so the live-worker sum is computable, and reconciliation is per-file, so a killed worker among several releases only its own budget. Bounded parallelism is **single-unit USD**: recorded credit spend is `cost_usd: null` (never summed to USD), so a credit `aggregate_budget` or any credit item under `max_parallel > 1` is rejected **fail-closed** at `init` (and re-checked at `next`) — a credit campaign runs serial until summable credit-spend recording exists. `max_parallel` 1/unset is byte-for-byte the 042-02 serial path. **Scope of the aggregate brake:** it is a **servo-driven, USD-only** cap — **host-driven** mode (advisory/wrapped, the only parallel mode on the *motivating* Copilot host) has **no campaign-level aggregate ceiling**, because servo does not run the dispatch there; the per-worker `loop.py` ceilings (and verified-wrapped's per-worker bounding, 042-04) remain the only brakes, so 042-05 adds nothing to the Copilot aggregate story — ADR-0049 bounds the recorded Copilot runaway through 042-04's per-worker verified-wrapped, not through this aggregate ceiling. The parallel coordinator also **blocks for the whole wave** — it joins its workers in plan order under the held lock, so freed slots and budget are reused on the *next* wake, not mid-wave — and records a *richer* `coordinator_decision` than the serial path (a list of dispatched items plus the aggregate accounting, distinct from serial's singular `dispatched`/`dispatch_error`). State lives **only** here; servo never reads jig files (a jig reframe manifest is converted into a servo plan by jig or a human, never read by servo). The `models` block is validated with loop.py's exact 038 validator, reached via a dynamic `spec_from_file_location` load (the dependency-free skill invariant — never a static cross-skill import); a credit item's actual spend is in AI credits, enforced by the loop's own credit brake (041-02); the verified-wrapped tier (042-04) reads its `state.json` by `run_id` but records `cost_usd: null`, since the USD totals never mix units. **042-06 adds the read-only wave integration-review brief.** `campaign review <id>` emits **one** fresh-context brief over the wave (the items with a recorded outcome) for a human to hand to a reviewer before the wave's PRs publish — the cross-PR check a per-item oracle cannot do. Per item it names the recorded outcome, the worktree path, the base sha, the diff range (`base..HEAD`) and the changed-file list (`git diff --name-status`, paths + change-type) as **scope**; it carries no diff body and forms no verdict, and servo **produces** the brief but never spawns or runs a reviewer (ADR-0049 A3 — a cross-wave verdict is not oracle-gated, so servo cannot own it). It is strictly **read-only** (records nothing, merges nothing, read-only git only — proven by a byte-snapshot of campaign state plus unchanged target/worktree HEADs). The changed-file list surfaces same-path overlap (a duplicated/conflicting edit) only; cross-item API/contract drift across disjoint files the reviewer finds by reading the diffs (the brief says so and is honest it is a worktree index, not an integration analysis). A servo-driven item's worktree is the `worktrees/<item>` convention; a host-driven item's is the path `campaign record` persisted on its ledger entry (`entry["worktree"]`, best-effort — the host owns the worktree's lifecycle, and an advisory item ran no `loop.py` so has no recorded base sha), which lets the motivating host-driven (Copilot) case carry diffs where the worktree survives. A3 (an emitted brief is the useful shape) stays **unverified**, now with an ADR-0049 kill criterion, and the slice is deferred out of the parity release.

Heartbeat's sticky `outcome` also preserves optional `terminal_reason` and `terminal_breadcrumb` diagnostics emitted by either driver ([ADR-0039](decisions/adr-0039-heartbeat-handoff-contract.md), [spec 033](specs/033-heartbeat-handoff-recovery/spec.md)). The base outcome fields and inbox schema version stay unchanged. The composite comes from the portable loop's last history entry or the goal driver's direct `oracle_composite`, including zero; a goal cap is not a plateau. Human `heartbeat.py status` displays recorded outcomes immediately, and the next discovery refresh includes them in `inbox.md`. The machine `status --json` summary remains counts and candidates. Diagnostics do not change dispatch eligibility, budgets, or quarantine/re-admission rules. The one exception is spec 038-03: `outcome` also passes through the loop summary's integer `escalation_rung` / `escalation_rungs`, and a run that escalated (`escalation_rung >= 1`), did not pass and ended on `max_iterations_reached` / `cost_ceiling_reached` / `context_full` / `claude_invocation_failed` / `verdict_schema_mismatch` is quarantined like an `oracle_plateau` (same `failure_signature`), since it plateaued before its ladder was cut short; `heartbeat.py run|dispatch --models` forwards a role/ladder block verbatim to each loop (it never passes `--driver`; loop.py's `auto` routing sends a block with a non-empty `escalation` list to the loop driver, since the goal driver has no plateau signal), and the human `status` / `inbox.md` view shows `escalation: rung N of M` whenever the summary carried the ladder keys (including `rung 0`), and a loop `models_invalid` is a pass-level refusal (rc=2, finding left `open`).

These paths are reserved now (in `.gitignore`) so later specs don't have to renegotiate them. Which driver writes the vendored `gate.py` (and when the loop runs at all) is decided by the agent-loop's **host-scope routing** — see the routing matrix under [Agent-loop guardrails](#host-scope-routing-spec-003-07).

## Spec-oracle freeze & approval (slice 006-04)

A generated spec-oracle is **draft** until explicitly approved. `/servo:spec-oracle approve` (`oracle_overlay.py approve`):

1. verifies the source spec still hashes to the value recorded at plan time — else it refuses (re-plan, don't approve). The frontmatter `status:` is left out of that hash, so a finished slice can be approved again ([bug 014](bugs/014-a-finished-slice-cannot-be-approved-again.md));
2. runs each check's **negative control** — a spec-override that must turn the check *failing* — and refuses approval if any check cannot be made to fail (a check that can't fail would let the loop self-grade);
3. records `approval_status: approved`, sha256 hashes of `checks.py` + `oracle.sh.fragment` (`approved_artifacts`), and a content hash of the checks themselves (`approved_content_hash`).

The installed component runs `checks.py --enforce-freeze`, which refuses with **rc=2** (a distinct `reason` each) on: not-approved (`spec_oracle_unapproved`), explicitly marked stale (`spec_oracle_stale` — an `approval_status: "stale"` marker, hand-set or by a future re-plan step; not a live source-spec hash compare, per [ADR-0022](decisions/adr-0022-freeze-against-parsed-acs.md) — the freeze is against the *parsed AC set* only, so a living-document consumer's status/prose edits never trip it), modified generated artifact (`spec_oracle_artifact_modified`), or relaxed checks (`spec_oracle_plan_modified`, computed over the canonicalized — order-independent, whitespace-normalized — AC set). Bare `checks.py` (planning / inspection) does **not** enforce — only the installed overlay does, so authoring stays frictionless.

**Threat model.** The hashes are *tripwires for honest drift*: an iteration that incidentally edits the engine or relaxes/removes a check is caught and the oracle refuses rather than passing silently. They are not a sandbox — a runner that writes arbitrary files could rewrite both an artifact and its recorded hash. The defense against a *deliberately* self-rewriting runner is the `runner.md` constraint (it is told not to edit approved spec-oracle artifacts, and that doing so is self-grading) plus the human approval flow, consistent with [ADR-0001](decisions/adr-0001-reuse-jig-test-detector.md)'s filesystem-only trust model. v1 leniency: a check with no negative control is approved without a falsifiability proof — the planner does not yet auto-generate controls (see [refinement-todo](refinement-todo.md)).

## Quality-gate JSON contract

Spec 002 shipped `/servo:quality-gate` — the runtime wrapper around `<target>/oracle.sh` that specs 003 / 004 / 005 will all consume. The contract callers can rely on:

**Exit codes** — closed `{0, 1, 2}` set per [ADR-0002](decisions/adr-0002-gate-caller-contract.md). Unexpected oracle exits (signal kill, bash 126/127, app bug returning 99) remap to gate exit 2 with `reason=unexpected_exit code=<N>`.

**Default JSON payload** (`gate.py <target> --json`) — one line, keys always present unless noted:

```json
{
  "schema_version": 1,
  "exit_code": 0,
  "status": "pass" | "below_threshold" | "env_error",
  "composite": 0.95 | null,
  "threshold": 0.5 | null,
  "missing": [],
  "reason": "..." (optional, only on env_error),
  "code": 99 (optional, only on reason=unexpected_exit),
  "timeout_seconds": 1.0 (optional, only on reason=timeout),
  "raw": {"stdout": "...", "stderr": "..."} (optional, only with --verbose)
}
```

**Closed `reason` taxonomy** (surfaced when `status="env_error"`):

| `reason` | When |
|---|---|
| `target_missing` | Target path doesn't exist |
| `target_not_directory` | Target exists but isn't a directory |
| `manifest_missing` | `<target>/.servo/install.json` absent |
| `manifest_malformed` | Manifest exists but isn't valid JSON |
| `manifest_invalid_key` | Manifest valid JSON but missing required key (`installed_tier` or `components`) |
| `unpriced_oracle_components` | Explicit USD-budget context cannot consume registered unpriced components |
| `unpriced_components_invalid` | Explicit USD-budget context has malformed/incompatible accounting metadata |
| `oracle_missing` | `<target>/oracle.sh` absent (but manifest is present) |
| `oracle_not_executable` | `oracle.sh` exists but lacks the executable bit |
| `invocation_failed` | OS-level error invoking the oracle (rare) |
| `timeout` | Oracle exceeded `--timeout` (or env-var / 300s default) |
| `unexpected_exit` | Oracle exited with a code outside `{0, 1, 2}` |
| `unparseable_oracle_output` | Oracle exited 0 but produced no `composite=X threshold=Y` line |

**Audit JSON** (`gate.py audit <target> --json`) — emits the install manifest verbatim (no `schema_version` field; the manifest has its own schema versioning via `servo_version`). One-line JSON for shape consistency with the invocation `--json`.

**Timeout machinery** — default 300s (5 min), overridable via `--timeout <seconds>` flag or `SERVO_GATE_TIMEOUT` env var. Flag wins on conflict. `--timeout 0` disables the bound. Kill sequence: `SIGTERM` → 5s grace → `SIGKILL`, applied to the oracle's process group (`os.killpg`) so any backgrounded subprocesses are killed too.

**Legacy no-opt-in path** - the v1 gate writes nothing to disk. Per-iteration /
per-variant persistence is the caller's responsibility (specs 003 / 005).
The required-evidence path below has explicit immutable run artifacts.

## Required evidence and reusable static observations (spec 037)

Required constraints and weighted quality answer different questions. A
project opts in through ordinary `checks.json.required_policy` and overlay
installation with `--enable-required`; projects without that opt-in keep the
v1 path above. Required FAIL vetoes success even when quality passes or its
threshold is zero. Unknown, stale, incomplete or unavailable required evidence
refuses with exit 2. A deterministic measurement fraction is diagnostic, not
visual/model quality (`skills/quality-gate/required_runtime.py:704-723`).

The generic layer is `skills/quality-gate/required_runtime.py`, used by
`gate.py` and the ordinary `skills/spec-oracle/{checks,oracle_overlay}.py`
pipeline. It freezes the check inventory, command/argument/refusal contract,
policy and evaluator artifacts; declared result artifacts add a closed
file/hash inventory and gate-run ownership. The gate publishes native
overall status, required inventory, quality composite/threshold and component
references beneath
`<target>/.servo/gate-runs/<uuid>/`. It does not dispatch by component name or
recompute a domain-specific verdict.

`gate_consumer.request -> gate.py -> gate_consumer.accept/read` is the shared
consumer seam. Live acceptance claims one invocation; later reads preserve
that immutable native result and validate current pins and declared output
references. Loop/checkpoint/resume, hooks, planner and heartbeat/triage use
native overall authority rather than treating a high score as completion.
Pure readback is read/hash-only, not a new subprocess, capture, comparison
or score (`skills/quality-gate/gate_consumer.py:175-221`).
These required-evidence changes do not lift Copilot's separate
autonomy/cost/continuation limitations recorded below.

### Bounded static design profile

`skills/judge/static_contract.py` consumes an approved
`vellum-confirmed-source/0.2` package under `static-css-subset/1`.
Manifest data determines constraint IDs, roles, CSS-only application bindings,
the resource inventory and capture environment. Vellum owns source
interpretation, approval and live original-source freshness. Its actual clean
producer closure is pinned and copied as six real modules:
`confirmed_source.py`, `capture_confirmed.py`, `design_input.py`,
`redline_intake.py`, `resolve_redline.py`, `validate_redline.py`.
Changed helper bytes require a new approval epoch, not rebinding an old
approval to new code.

Static preparation copies exactly four evaluator helpers into
`<target>/tools/static/`: `static_contract.py`, `static_snapshot.py`,
`evidence_io.py` and `evidence_runtime.py`. The latter two contain only the
used strict I/O/hash/no-follow/path/inventory primitives and
startup/native-link/invocation/summary primitives respectively.
The supported runtime remains the bounded macOS native-link profile and an
explicit existing isolated Playwright/browser installation. Runtime files,
browser membership, package origins and native resolutions are enumerated
and hashed (`skills/judge/static_contract.py:657-805`). This is not
arbitrary-platform or arbitrary-framework support.

`static_snapshot.py` builds a closed, explicit resource copy and checks the
selected source/build/output against a separate current delivery directory.
The observer uses the existing finite color/scalar/family/text/visibility and
settlement rules. Unsupported acquisition remains unknown rather than
guessing success. This checks bounded static measurements, not pixels,
actual font-face identity, backend authenticity, interactions, whole-view
quality or application completion.

The public path is prepare -> independent exact-policy review/approve ->
ordinary overlay generate/approve/install with the final driver sealed ->
native gate evaluate -> accept/read. Policy lives at
`spec/oracle/static/app-policy.json`; each gate-owned acquisition publishes
`spec/oracle/static/runs/<uuid>/observed/evidence.json` plus closed observation
artifacts. Producer `verify-current` additionally checks the selected current
source/build/delivery and preserves the old summary without reacquiring or
rescoring. It remains read-only, not subprocess-free: existing bounded local
OS/interpreter metadata and fixed source-Git HEAD queries are retained through
the pinned helpers. The native `gate_consumer.read` boundary remains strictly
subprocess-free. Generic native readback alone is not a claim that a particular
static snapshot remains selected.

The prospective boundary decision is
[ADR-0046](decisions/adr-0046-component-agnostic-static-evidence.md).
The reusable walkthrough is
[`static-source-contract.md`](../skills/judge/examples/static-source-contract.md).
Test-only non-card approvals validate the product path, not a real application
or an old pilot run. The existing general frozen-quality engine remains
separate and unchanged.

## Agent-loop guardrails

> **Servo Run stage.** The agent-loop is the portable execution loop — one stage
> of Servo Run (see [product vision](product-vision.md#two-phases-servo-compile-and-servo-run)). It
> optimizes an implementation against the *already-compiled* evaluation; it does
> not decide what to evaluate. The guardrails below are what make that runtime
> safe to fire-and-forget. A host-native `plan`/`run` phase hint may shape the
> prompt before/during a loop, but never these guardrails — see
> [Host-native phase hints](#host-native-phase-hints-spec-013).

Spec 003 ships `/servo:agent-loop` — the headless iteration driver that subprocesses `claude -p --output-format json` against a target under hard guardrails. Each guardrail fails-closed (halt) rather than fails-open (keep burning budget); a user can fire-and-forget a loop and trust it will stop on its own. The September Copilot prototype (032-05) is now refused at its public launch boundary under [ADR-0043](decisions/adr-0043-copilot-capability-boundaries.md), rather than dropping monetary/context safeguards; see the [current capability inventory](#copilot-host-execution-primitive-inventory-mapped-or-residual).

| Guardrail | Mechanism | Default | Disable | Terminal reason |
|---|---|---|---|---|
| Iteration cap | Counted `for` loop | 5 | (no disable) | `max_iterations_reached` |
| Cumulative cost ceiling | Sum of `total_cost_usd` per iteration | $2.00 | `--cost-ceiling 0` | `cost_ceiling_reached` |
| Per-iteration budget | `claude -p --max-budget-usd <remaining>` | derived from ceiling | n/a | `cost_ceiling_reached` |
| Context-fill refusal | `(usage.input + cache_read + cache_create) / modelUsage.<model>.contextWindow` ≥ threshold | 0.75 | `--context-fill-threshold 0` | `context_full` |
| Oracle pass | `gate.py --json` exit 0 | always | n/a | `oracle_passed` |
| Stuck-loop / plateau (spec 003-05) | No improvement over M iterations | M=3 | `--plateau-window 0` | `oracle_plateau` |
| Refuse-on-dirty-tree (spec 003-07) | `git status --porcelain` — any tracked-file change | on | `--allow-dirty` | `dirty_tree` |

The **refuse-on-dirty-tree** preflight (slice 003-07, [ADR-0008](decisions/adr-0008-loop-on-autonomy-primitives.md) V4) guards both drivers: a scheduled / unattended run against a git target with uncommitted changes to *tracked* files refuses (rc=2 / `dirty_tree`, the breadcrumb names the paths) rather than scoring leftover state as a spurious immediate pass. Untracked files don't count (so servo's own `.servo/` + the vendored `gate.py` never self-trip it), a non-git target skips the check, and `--allow-dirty` opts out. Loop-mode **resume** skips the check — a resumed loop's tree is legitimately dirty from the prior iterations' agent mutations.

The **edit-permission-wall diagnosis** (spec 031 / [ADR-0037](decisions/adr-0037-agent-loop-permission-preflight.md)) is a **post-hoc terminal-reason relabel**, not a new brake. A headless `claude -p --agent runner` in a default-permission context has its `Edit`/`Write` silently denied — it runs, costs money, and lands zero edits — yet the loop halts with a *misleading* `oracle_plateau` / `max_iterations_reached` and no fix hint. servo now tracks, per **runner** iteration only (judges are read-only, so they never count), whether the runner landed anything on disk — an **untracked-inclusive** per-invoke git delta (`_tree_snapshot`, snapshotted immediately before/after the runner invoke, before the gate call and `.servo/` write, with servo/tooling bookkeeping filtered) — into a persisted `runner_ever_edited` flag (any edit *proves* permission and disarms the diagnosis for the run) and a persisted `edit_signal_computed` flag (was the delta ever computable). At the halt the existing brakes already produce, if the runner never edited, the signal was computable, and the oracle is below threshold, the terminal reason is relabeled to `edit_permission_unavailable` (rc=2, distinct from a clean rc=0 halt) with a `terminal_breadcrumb` naming the fix (a worktree `.claude/settings.local.json` grant, or a Routine with Bash + Edit/Write granted). Because it only relabels a halt that already happened, it can never fire earlier than today and so can never lose a capable run; the oracle-below-threshold conjunct confines every signal blind-spot to already-failing runs. **Both drivers** are covered: the loop driver relabels at its `oracle_plateau`/`max_iterations_reached` halt (031-01); the goal driver computes one whole-run delta around its single `_invoke_claude_goal` and relabels at its `iteration_cap_reached`/`oracle_below_threshold` terminal (031-02) — both through one shared `_relabel_terminal_reason` helper. Cost-ceiling halts are deliberately never relabeled (running out of budget is not a permission wall). Heartbeat dispatch is unaffected: it classifies a candidate's outcome by the loop's `final_oracle_status` (still `below_threshold` for a walled run) and its summary-parseability, neither of which the relabel changes; a walled run's `edit_permission_unavailable` (rather than `oracle_plateau`) simply no longer trips the plateau→quarantine string-match (ADR-0030), which is correct — a permission wall is not a genuine plateau.

The **context-fill refusal gate** is the **hard cousin** of jig's soft `jig-context-check.sh` warning. Jig's heuristic counts MCP-server entries to estimate tool-description overhead; servo's gate reads the actual per-iteration `usage` + `modelUsage.<model>.contextWindow` and refuses iteration N+1 when the prior iteration's context-fill ratio is at-or-above the threshold. Failures to compute the ratio (missing `usage`, malformed `modelUsage`, missing `contextWindow`) fail-open for *this specific gate* — the iteration cap and cost ceiling still apply.

Each iteration emits one JSON line to stdout (carrying `iteration`, `agent`, `session_id`, `cost_usd`, `cost_basis`, `usage`, `model_usage`, `model`, `requested`, `cumulative_cost_usd`, `context_fill_ratio`, `oracle_exit_code`, `oracle_status`, `oracle_composite`); a final summary line carries `terminal_reason`, `iterations_completed`, `cumulative_cost_usd`, `cost_ceiling_usd`, `context_fill_threshold`, `context_fill_ratio`, `final_oracle_status`, `run_id` (and `terminal_breadcrumb` when the terminal reason is `edit_permission_unavailable` — added conditionally so other halts keep byte-identical shape, spec 031). The `schema_version: 1` first key on every line mirrors gate.py's ADR-0002 contract.

### Host-scope routing (spec 003-07)

Since the ADR-0008 rebase the driver has three modes. `--driver auto` (the **default**) runs a deterministic host-support probe and picks the path; `loop` and `goal` force a specific path. The probe is auditable without running anything via `loop.py <target> --explain-routing`, and is productionized from [`adr-0008-experiments/v3_audit_env.py`](decisions/adr-0008-experiments/v3_audit_env.py). Two facts decide eligibility:

- **`/goal` available** — `claude --version` ≥ 2.1.139 (the release that shipped `/goal`). A non-Claude host (e.g. Codex) or an older binary fails this.
- **hooks permitted** — the settings hierarchy (user → project → project-local → managed) carries neither `disableAllHooks` (truthy at any layer) nor `allowManagedHooksOnly` (truthy in the managed tier). Either switch disables **both** `/goal` and servo's project meta-judge (ADR-0008 V3), so only the no-hooks loop driver survives.

| `--driver` | `/goal` available **and** hooks permitted | Otherwise |
|---|---|---|
| `auto` (default) | → goal driver | → loop driver (fail-safe downgrade; reason logged to stderr) |
| `goal` (explicit) | → goal driver | **refuses** rc=2 / `goal_unavailable` (names the forcing factor) |
| `loop` (explicit) | → loop driver | → loop driver |

Exception (spec 038-03): `auto` whose `models` block carries a non-empty
`escalation` ladder routes to the loop driver, with one stderr line, because
the goal driver has no plateau signal. `--background` still needs the goal
driver; it prints the ladder-ignored note. `--explain-routing` still reports the
host-only verdict and does not reflect a ladder. The same is true of a plan's
driver.

The downgrade is **fail-safe** (the always-works external driver), and the refusal is **fail-closed** (an explicit `--driver goal` never silently degrades) — both consistent with spec 003's "brakes wired in from day one" posture. The loop driver remains the **portable cross-host layer** ([ADR-0008](decisions/adr-0008-loop-on-autonomy-primitives.md) Assumption 7), demoted from default to one of two first-class paths.

### Execution matrix by host (spec 003-08)

The host-scope *routing* above picks **which driver** runs. This matrix records the
complementary contract — **what enforces the oracle** in each execution context.
Servo's deterministic guardrail + oracle layer is the constant; the mechanism that
carries it depends on how the host runs the agent:

| Host / execution context | Continuation owner | servo's authority mechanism | Spec |
|---|---|---|---|
| **Claude Code, interactive** | human (+ optional `/goal`) | meta-judge `Stop` hook (backstop) + `gate.py` | 004 / [ADR-0006](decisions/adr-0006-meta-judge-output-contract.md) |
| **Claude Code, headless `claude -p`** | `/goal` (goal driver) | hard caps on the outer call + a **final `gate.py`** run | 003-06 |
| **Routine / continuous invocation** | `/goal` (one continuous session) | **`gate.py`** — loop-body run each turn + (local driver) a final run; meta-judge **moot** (no per-turn `Stop`) | 003-08 |
| **Hook-restricted / non-Claude host** (e.g. Codex) | external `loop.py` driver | servo's hand-rolled loop — every brake servo-side, no hooks, no `/goal` | 003-01..05 |

Two load-bearing [ADR-0008](decisions/adr-0008-loop-on-autonomy-primitives.md) V4
findings fix the bottom two rows:

- **In a Routine the meta-judge is moot.** A Routine runs the task as a *single
  continuous agent invocation* — no per-turn `Stop` event — so the project
  meta-judge `Stop` hook never fires there, *independent of the cloud's hook
  policy*. The deterministic authority is `gate.py` (the loop-body run each turn +,
  for the local goal driver, a final authoritative run), never the `Stop` hook.
  The meta-judge stays the **interactive-only** backstop.
- **Scheduled reruns need a clean baseline.** A scheduled run reusing a persistent
  tree can inherit a dirty working tree from a prior run → a spurious immediate
  pass. Each scheduled run must start from a **clean committed baseline** — a
  **fresh clone**, or `git reset --hard` to the committed state — and servo's
  **refuse-on-dirty-tree** brake (003-07) enforces this fail-closed (`--background`
  runs the check *before* detaching). Routines are **vendored-`gate.py`-portable**
  (003-07): the oracle resolves relative to `$CLAUDE_PROJECT_DIR` after the cloud
  clone.

**Detached + scheduled surfaces (003-08).** `loop.py --background` launches the goal
driver in a new OS session (`start_new_session`) — the headless analog of the
*interactive* `/background` agent-view action (there is **no** headless
`--background` flag on `claude -p`, verified on 2.1.175). The run-id + `state.json`
are the inspect/await surface; the detached child's output goes to
`<target>/.servo/runs/<run-id>/background.log`. **Routines** themselves are created
from the web/desktop app, not the CLI (no `routine` / `schedule` subcommand);
`loop.py --emit-routine-prompt` makes a target Routine-ready (vendors `gate.py`) and
emits the paste-ready `/goal` prompt with a portable relative gate command.

## Host-native phase hints (spec 013)

> **Advisory only — parked, docs-first.** [ADR-0011](decisions/adr-0011-host-native-phase-hints.md)
> (Accepted) settles the contract; [spec 013](specs/013-host-phase-aware-loops/spec.md)
> is where any runtime code lands, and its first slice (013-01) is this section.
> No runtime behavior changes yet.

Host tools (Claude Code, Codex) are gaining native planning / implementation
modes. Servo may consume them, but only as **advisory adapter hints** layered
on top of its existing authority surfaces — never as a replacement for them.

**The vocabulary is small and host-neutral:** `plan`, `run`, `evaluate`, and
`triage`. These name *intent* a host adapter can render into its own local
concept; they are not a new servo lifecycle, state machine, or CLI verb family.

**Authority is unchanged.** Regardless of which phase hint a host reports:

- `gate.py` + the project-owned `oracle.sh` remain the only pass / fail /
  env-error authority (see [Quality-gate JSON contract](#quality-gate-json-contract)).
- `<target>/.servo/runs/<run-id>/state.json` (agent-loop, [ADR-0004](decisions/adr-0004-session-state-file-format.md)),
  `<target>/.servo/triage/inbox.jsonl` (heartbeat, [ADR-0010](decisions/adr-0010-triage-inbox-schema.md)),
  and any frozen eval ledger ([ADR-0005](decisions/adr-0005-eval-oracle-component.md))
  remain the durable, canonical record — a host's reported mode is never
  serialized into these as workflow truth.
- Design-eval's fidelity score still comes only from the frozen
  `score_design_fidelity` component ([ADR-0009](decisions/adr-0009-design-fidelity-eval-recipe.md)),
  never a host "evaluate mode" transcript.
- Heartbeat dispatch still requires `actionable AND open`, the oracle
  preflight, and cost ceilings ([ADR-0010](decisions/adr-0010-triage-inbox-schema.md),
  [ADR-0012](decisions/adr-0012-heartbeat-whole-pass-cost-ceiling.md)) — a
  `triage` hint may help summarize candidates, never substitute for the gate.

**Status: 013-01 (this section) is the only implemented slice; 013-02/03 stay
`DEFERRED`** behind a real adapter-hint consumer — see [spec 013](specs/013-host-phase-aware-loops/spec.md).

**Missing or unsupported host-mode surfaces degrade gracefully.** If a host
can't select or observe a native phase, servo keeps running with the existing
prompt and loop behavior. That is a no-op, never an `env_error` — the same
posture as the context-fill gate's fail-open-on-unreadable-signal design
(see [Agent-loop guardrails](#agent-loop-guardrails)).

**Current host surfaces (re-verified 2026-07-01, per ADR-0011's verification
requirement — re-check before any code consumes them):**

| Host | Surface | Maps to |
|---|---|---|
| Claude Code | Plan Mode (Shift+Tab twice) — drafts a plan, no edits/commands/commits until approved | `plan` |
| Claude Code | Routines (`/schedule`, cloud-scheduled/webhook/repo-event) — already servo's ADR-0008/ADR-0012 scheduling primitive | `run` / `triage` |
| Codex CLI | `read-only` approval mode — browses and proposes, no changes until approved | `plan` |
| Codex CLI | `auto` approval mode (default) — reads/edits/runs inside the working dir | `run` |

Neither host exposes a distinct "evaluate" or "triage" mode — those intents
stay servo-side (`gate.py`, heartbeat), which is exactly ADR-0011's point:
the vocabulary belongs to servo, hosts only render it.

**See also:** [Agent-loop guardrails](#agent-loop-guardrails) (`run`),
[heartbeat triage inbox](#runtime-artifacts) (`triage`), and
[spec 012 design-eval](specs/012-design-eval/spec.md) (`evaluate`).

## Copilot host hook inventory (mapped-or-unmappable)

> Spec 032 (Copilot as a third committed host,
> [ADR-0038](decisions/adr-0038-copilot-third-host.md)); the target-side hook
> mapping is slice 032-04.

servo's Copilot plugin package is **hook-free** — the committed `hosts/copilot/`
ships no `.github/hooks/` (ADR-0038 invariant). servo's one hook, the oracle
`Stop` (the meta-judge), is installed **target-side** by
`/servo:oracle-hook install --host copilot`, which writes a Copilot `agentStop`
hook into the *consuming repo's* `.github/hooks/servo-oracle.json` and installs a
ported `copilot_hook_adapter.py` (jig's stdin-reshaping half only) plus the
`meta-judge.sh` into the target's `.servo/hooks/`.

Per the ADR-0038 honesty invariant, every servo hook is **mapped or recorded as
an explicit residual — enumerated over the source set, never silently dropped or
mechanically renamed**. This inventory is enumerated in `skills/oracle-hook/hook.py`
(`CLAUDE_TO_COPILOT_HOOK_EVENTS` + `COPILOT_HOOK_RESIDUAL`) and pinned by a test,
so a future added hook forces a new row here rather than degrading silently:

| servo hook (Claude event) | Copilot event | Output vocabulary | Status |
|---|---|---|---|
| `Stop` (meta-judge) | `agentStop` | Canonical `{"decision":"block","reason":…}` body forwarded by adapter | **static payload mapping; advisory** |

**Payload-mapping inventory — Residual set: empty** for the adapter's event map,
not for live runtime capabilities. No servo hook in this single-hook inventory
is dropped. Only
the *input payload* differs (Copilot camelCase `sessionId`/`cwd`/`transcriptPath`
plus snake_case `stop_hook_active`; Claude snake_case). The adapter reshapes it:
it exports `CLAUDE_PROJECT_DIR` from the payload's `cwd` (Copilot exposes no such
env var — the load-bearing bit for the meta-judge's oracle lookup) and forwards
`stop_hook_active`, so the meta-judge's runaway guard and `gate.py` scoring work
unchanged in deterministic adapter fixtures. This does **not** prove that the
forwarded decision re-drives a native turn; that continuation contract remains
unavailable. No permissions-floor `preToolUse` hook is installed by this adapter.
The Claude loop's ADR-0037 post-hoc zero-edit diagnosis remains separate from
hook payload mapping and from a native permission grant.

**Live-firing residual.** A repo `agentStop` hook firing under headless
`copilot -p` is not reliably observable (jig 113-08). The install is therefore
verified *statically* — the emitted-JSON shape + the adapter unit test
(`skills/oracle-hook/test_copilot_hook_adapter.py`) — and live firing is recorded
as a residual in [refinement-todo](refinement-todo.md).

## Native evaluation and monetary compatibility (spec 034)

Native authoring commands explicitly select `--backend copilot`; they preserve
fresh expansion/review and human per-AC approval. Frozen scoring selects new
`judge.transport: copilot` definitions with a commanded non-auto model, deliberate
`decoding_mode: native-default` and exact `runtime_version`
([ADR-0040](decisions/adr-0040-copilot-frozen-native-decoding.md)). The four-field
native judge schema rejects numeric/unknown controls and native score/actual
injection. Existing API/Claude-CLI hashes/meanings are not migrated. Exact CLI
version is a compatibility bound, not a guarantee of stable server-side defaults.

Generic native cases require `candidate_policy: component-file-utf8-v1` and
component-contained `candidate_file`. The producer publishes real UTF-8 output
there; path/policy are frozen, moving bytes are not. Scoring snapshots each case
once for its sample batch and records path/policy/SHA256. Constraint actual-value
extraction remains unsupported and refuses before judging
([ADR-0042](decisions/adr-0042-native-generic-candidate-files.md)).
Content/vision retain their existing acquisition/capture/reference/statistical
policies; native invocation usage is preserved without a guessed USD conversion.

Optional `.servo/install.json.unpriced_components` lists names also registered
in `components`. Native install and already-installed native re-freeze mark
before activation; reverse updates clear after successful non-native approval.
Removal clears only its component and omits an empty marker. Native ledger
`cost_usd` is null. USD-bounded loop/goal/background/Routine and heartbeat callers
refuse known unpriced components before dispatch and at oracle gateways
([ADR-0041](decisions/adr-0041-unpriced-oracles-refuse-usd-execution.md)).

Actual Goal/Routine gate commands carry `--usd-budget-context`: the vendored
self-contained gate checks its already-loaded manifest before invoking oracle.sh.
Default standalone attended gate/scoring keeps the same 0/1/2 behavior. Heartbeat
persists a real invoked child's outcome/known Claude spend before an accounting
halt; a true pre-dispatch refusal leaves findings open without synthetic outcomes.
The gate's narrow loaded-manifest validator remains inline for clone portability,
rather than importing a third runtime dependency solely to satisfy extraction.
This is project-owned accounting, not a security/exhaustive-cost boundary over
arbitrary oracle code, and does not repair historical API-eval accounting.

Executed source/package/installed native proofs and fixture consent are separated
in [native evidence](specs/034-copilot-installed-runtime/native-evidence.md).

## Copilot host execution-primitive inventory (mapped-or-residual)

Current support is governed by [ADR-0043](decisions/adr-0043-copilot-capability-boundaries.md)
and spec 034, not the September invocation prototype. Executed
[Copilot 1.0.96-2 help/limits](specs/034-copilot-installed-runtime/copilot-contract.txt)
documents a minimum-30 AI-credit **soft** cap observed after a response.
No conversion to USD or owner-authorized weakening of the monetary contract
has been adopted.

| Surface | Current Copilot support |
|---------|-------------------------|
| Installed scaffold / project-owned quality gate | Supported without Claude or Jig; oracle 0/1/2 authority unchanged. |
| Native loop / goal / background / Routine / resume | Refused before dispatch/target writes (`native_capability_unavailable`). Soft credits cannot replace hard monetary/context safeguards. |
| Refusal output | Schema 2, explicit backend, `env_error`, unavailable spend/context `null`; no fabricated zero-cost native run. |
| Planner / heartbeat native execution | Incomplete, deferred with native autonomy; existing Claude clamps and whole-pass authority unchanged. |
| Independent native authoring / frozen judging | Explicit native consumers in 034-04/05/06; actual installed/model/image proofs distinct from package discovery. New configurations freeze native defaults/runtime, not unsupported numeric controls. Generic file-v1 is constraint-free. |
| Target-side `agentStop` | Advisory static adapter; actual per-turn continuation remains unproved (034-07). |

Public `main()` and direct `run_loop(host="copilot")` both refuse unsupported
autonomy (`skills/agent-loop/loop.py:1164`, `_refuse_copilot_capability`;
`skills/agent-loop/loop.py:2473`, `run_loop`).
No blanket permission grant or fallback Claude call occurs through those launch
paths. September adapter parsing fixtures remain historical prototype coverage,
not proof of a supported native loop.

New Claude version-1 state records additive backend identity. Explicit
non-Claude metadata/native version-2 state refuses through Claude even with
`--resume-anyway`. Unmarked legacy version-1 state retains the historical Claude
interpretation for compatibility: the September prototype did not persist host
identity, so its origin cannot always be recovered. Known native prototype state
must not be blindly resumed or converted.

The native scaffold uses the executing runtime rather than an unrelated Claude
environment root (`skills/scaffold-init/scaffold.py:60`, `plugin_root`) and reads
the package's parent `.plugin/plugin.json` for availability metadata
(`skills/scaffold-init/scaffold.py:103`, `_plugin_manifest_version`). Actual
local marketplace install/clean-consumer execution and static zip checks are
distinguished in [delivery evidence](specs/034-copilot-installed-runtime/delivery-evidence.md).

## Decision records

Relevant decisions are linked beside the contracts they govern. The canonical
status and complete inventory live in the
[decision index](decisions/README.md); architecture does not duplicate it.

## Open questions (not yet ADR-worthy)

- **`.servo/install.json` checked in vs ignored** — currently `.gitignore`d; revisit when team-shared servo installs become a use case.
- **Scaffold-init interaction with jig-scaffolded projects** — likely fine (no path collisions) but worth an explicit slice-level test in 001-03 or 001-05.
- **Why `oracle.sh` remains project-owned plain bash** — revisit only if a
  Python or Node oracle is proposed; current drivers are zero runtime
  dependency, inspectability, and easy project ownership.
