# Decisions

> Architectural Decision Records. Nygard convention: immutable after acceptance.
> New decisions supersede old ones — never edit an accepted ADR.
> Filenames follow `adr-NNNN-<kebab-slug>.md`; titles use the form
> `# ADR-NNNN: <Title>`.

## Index

- [ADR-0001: (untitled)](adr-0001-reuse-jig-test-detector.md) — Servo's slice 001-03 needs to classify a target project's test framework so the scaffolded `oracle.sh` includes the right `score_<framework>` block. (Accepted)
- [ADR-0002: (untitled)](adr-0002-gate-caller-contract.md) — Spec 002 (`/servo:quality-gate`) ships `gate.py`, the runtime wrapper around the scaffolded `oracle.sh`. (Accepted)
- [ADR-0003: (untitled)](adr-0003-fresh-subagent-roster.md) — Servo is a Claude Code plugin and a sibling to [jig](https://github.com/ramboz/jig). (Accepted)
- [ADR-0004: (untitled)](adr-0004-session-state-file-format.md) — Spec 003 (`/servo:agent-loop`) ships `loop.py`, a headless iteration driver that subprocesses `claude -p --output-format json` against a target under hard guardrails (iteration cap, cumulative cost ceiling, context-fill refusal gate, stuck-loop detection). (Accepted)
- [ADR-0005: Eval as a frozen oracle component](adr-0005-eval-oracle-component.md) — servo's oracle is deterministic by construction. (Accepted)
- [ADR-0006: (untitled)](adr-0006-meta-judge-output-contract.md) — Spec 004 (`/servo:oracle-hook`) installs a Claude Code `Stop` hook — the "meta-judge" — that scores every assistant turn against the scaffolded oracle (via `gate.py`, ADR-0002) and feeds a retry hint back when the work is below threshold. (Accepted)
- [ADR-0007: (untitled)](adr-0007-align-release-with-jig.md) — Servo releases are entirely manual: a maintainer hand-edits the version in `.claude-plugin/plugin.json`, runs `python3 scripts/build_release_zip.py` to build and smoke-test `dist/servo-v<version>.zip`, and stops there. (Accepted)
- [ADR-0008: (untitled)](adr-0008-loop-on-autonomy-primitives.md) — Servo's agent-loop (spec 003, DONE) is a hand-rolled headless iteration driver. (Accepted)
- [ADR-0009: Design-fidelity as a first-class eval recipe (`/servo:design-eval`)](adr-0009-design-fidelity-eval-recipe.md) — [ADR-0005](adr-0005-eval-oracle-component.md) settled *under what contract* a non-deterministic eval may enter servo's oracle: a frozen `score_<name>` component with a hashed definition, confidence-lower-bound scoring, a plateau noise floor, and `env_error`-never-a-silent-zero honesty. (Accepted)
- [ADR-0010: (untitled)](adr-0010-triage-inbox-schema.md) — Spec 011 (`/servo:heartbeat`) is the scheduled front-end of the servo loop. (Accepted)
- [ADR-0011: Host-native phase hints stay advisory under servo's oracle authority](adr-0011-host-native-phase-hints.md) — Servo orchestrates autonomous coding loops by keeping deterministic authority outside the LLM host: `gate.py` invokes the project-owned `oracle.sh`, loop state is written under `.servo/runs/`, and heartbeat triage state is written under `.servo/triage/`. (2026-07-01, Accepted)
- [ADR-0012: Heartbeat uses one whole-pass cost ceiling](adr-0012-heartbeat-whole-pass-cost-ceiling.md) — Spec 011 turns servo into a scheduled front-end: `heartbeat.py run` discovers project signals, dispatches actionable findings into isolated loop worktrees, and records outcomes back to the triage inbox. (Accepted)
- [ADR-0013: Servo availability breadcrumb](adr-0013-servo-available-breadcrumb.md) — Jig wants to nudge a user toward `/servo:scaffold-init` when servo is available on the machine but the current project has not yet been servo-scaffolded. (Accepted)
- [ADR-0014: Servo as an evaluation compiler — the EDD Compile/Run split](adr-0014-evaluation-compiler.md) — Servo's documentation has, until now, centered the **autonomous execution loop**: the README calls servo the "autonomous sibling" that scaffolds "closed-loop, unattended agent operations," and the product vision leads with headless iteration against an oracle. (2026-06-27, Accepted)
- [ADR-0015: EDD suitability analysis is a fail-closed gate, not a score](adr-0015-edd-suitability-gate.md) — [ADR-0014](adr-0014-evaluation-compiler.md) makes Servo Compile a first-class phase: spec → executable evaluation. (2026-06-27, Accepted)
- [ADR-0016: The execution plan is the Compile→Run handoff artifact](adr-0016-execution-plan-artifact.md) — [ADR-0014](adr-0014-evaluation-compiler.md) names the outputs of Servo Compile as an *evidence model*, an *evaluation model*, an *oracle*, and an *execution plan*. (2026-06-30, Accepted)
- [ADR-0017: Conformance scores + trend ledger — servo decorates the jig conformance graph](adr-0017-conformance-scores-ledger.md) — When an LLM builds a UI incrementally from a canonical design, the work must be **locally scoped but globally convergent**: each slice implements a portion, yet the app must converge toward the final design rather than drift into a pile of individually-correct, collectively-inconsistent screens. (Proposed)
- [ADR-0018: EDD suitability gates Compile, not the heartbeat](adr-0018-suitability-gates-compile-not-heartbeat.md) — [ADR-0015](adr-0015-edd-suitability-gate.md) defined the EDD **suitability verdict** — a closed three-state gate (`suitable` / `needs_evidence` / `unsuitable`), fail-closed, with a `missing_evidence` list — and asserted it gates the pipeline at **two** call sites: the Servo Compile precondition **and** the heartbeat's per-finding dispatch boundary ("a finding that is `unsuitable` / `needs_evidence` is recorded `skipped` rather than spawning a loop"). (2026-06-28, Accepted)
- [ADR-0019: Eval authoring stays entirely servo-owned](adr-0019-eval-authoring-servo-owned.md) — [Spec 008 (eval-authoring)](../specs/008-eval-authoring/spec.md) is the human-in-the-loop bridge [ADR-0005](adr-0005-eval-oracle-component.md) anticipated: given a spec's `residual_judgment` AC (from [spec 006](../specs/006-spec-oracle/spec.md)'s classifier), triage which ones are eval-able, shape a rubric, collect a statistical reference set, set the frozen `n`/`δ`/threshold/judge-model, and emit a definition `/servo:spec-oracle` compiles into a frozen `score_<name>` component. (2026-07-01, Accepted)
- [ADR-0020: Minimum supported Python is 3.9](adr-0020-python-39-floor.md) — Servo is distributed as a Claude Code / Codex plugin, not a pip package. (2026-07-01, Accepted)
- [ADR-0021: Servo is oracle-first; the agent-loop is one optional consumer](adr-0021-oracle-first-agent-loop-optional-consumer.md) — The agent-loop ([spec 003](../specs/003-agent-loop/spec.md), [ADR-0008](adr-0008-loop-on-autonomy-primitives.md)) drives edits by shelling out to `claude -p`. (2026-07-02, Accepted)
- [ADR-0022: Freeze the spec-oracle against parsed ACs, not the raw spec file](adr-0022-freeze-against-parsed-acs.md) — `checks.py --enforce-freeze` ([spec 006-04](../specs/006-spec-oracle/spec.md)) freezes a spec-oracle and refuses to score (`spec_oracle_stale`) when the source spec has changed since approval. (2026-07-02, Accepted)
- [ADR-0023: Co-locate durable spec-oracle artifacts with the spec; keep only ephemeral state under .servo/](adr-0023-colocate-durable-spec-oracle-artifacts.md) — A spec-oracle's durable artifacts (`plan.md`, `checks.json`) live under `<target>/.servo/spec-oracles/<spec-id>/`, spatially disconnected from the spec they evaluate (`docs/specs/<spec>/slice-NN.md`). (2026-07-02, Accepted)
- [ADR-0024: Extract the frozen-eval harness into a shared module for the second eval kind](adr-0024-extract-frozen-eval-harness.md) — (no description) (2026-07-03, Accepted)
- [ADR-0025: Runner records load-bearing assumptions; judge verifies them](adr-0025-runner-records-judge-verifies-assumptions.md) — servo's agent-loop is **headless**. (2026-07-12, Accepted)
- [ADR-0026: Eval authoring generalizes to one kind-agnostic authoring surface](adr-0026-generic-eval-authoring-surface.md) — (no description) (Accepted)
- [ADR-0027: Goal→eval is assisted authoring, gated by independent review and human curation](adr-0027-goal-to-eval-assisted-authoring.md) — Servo's eval pipeline is **spec/AC-centric**. (Accepted)
- [ADR-0028: Commit generated Claude and Codex plugin packages](adr-0028-committed-dual-host-plugin-packages.md) — Servo's canonical repository is also its Claude install payload, while its release pipeline publishes one Claude-shaped archive and has no Codex plugin manifest or native Codex marketplace bundle. (2026-07-12, Accepted)
- [ADR-0029: Autonomy-readiness pre-flight gate](adr-0029-autonomy-readiness-gate.md) — Servo's Compile phase already asks *"can this spec be evaluated?"* — the `edd-suitability` gate ([ADR-0015](adr-0015-edd-suitability-gate.md), [ADR-0018](adr-0018-suitability-gates-compile-not-heartbeat.md)) emits a three-state verdict and gates Compile. (2026-08-06, Accepted)
- [ADR-0030: Durable cross-run quarantine and a lifecycle-aware coordinator](adr-0030-durable-quarantine-and-lifecycle-coordinator.md) — Two gaps block servo's heartbeat from being a safe, bounded, long-horizon coordinator. (2026-08-06, Accepted)
- [ADR-0031: design-eval browser acquisition — runtime preflight, unfrozen capture transport, browser identity in the ledger](adr-0031-design-eval-browser-acquisition.md) — `/servo:design-eval` ([ADR-0009](adr-0009-design-fidelity-eval-recipe.md), spec 012) scores UI fidelity by screenshotting the running app and comparing it to a frozen mockup reference. (2026-08-19, Accepted)
- [ADR-0032: Pluggable capture providers for design-eval (platform-agnostic app capture)](adr-0032-design-eval-capture-providers.md) — `/servo:design-eval` ([ADR-0009](adr-0009-design-fidelity-eval-recipe.md), spec 012) can only score a **web** UI. (2026-08-21, Accepted)
- [ADR-0033: Structured scoring policy (dimensions + explicit ignore-list) supersedes free-text rubric](adr-0033-design-eval-structured-scoring-policy.md) — A v0.9.0 `/servo:design-eval` field report: an agent scored an in-game UI at a frozen, n-sampled composite of **0.7998 against a 0.80 threshold** — "essentially passing" — for a UI that diverged from its mockup on at least nine visible points (background, font, glyphs, contrast, form isolation, left-pane dots, filter, map/localisation strip, button alignment). (2026-08-27, Accepted)
- [ADR-0034: In-harness subagent judge transport for design-eval](adr-0034-design-eval-subagent-judge-transport.md) — design-eval's vision judge is reachable through only two frozen transports, and a common Claude Desktop setup can run neither — so a score cannot be produced where Claude Code actually runs. (2026-08-27, Accepted)
- [ADR-0035: Manual human-supplied capture provider for design-eval](adr-0035-design-eval-manual-capture-provider.md) — [ADR-0032](adr-0032-design-eval-capture-providers.md) made app capture a pluggable provider (`_CAPTURE_PROVIDERS` in `score.py:497-502`: `web`, `command`, `android`, `ios`) and **explicitly deferred** the human-supplied path: *"This ADR covers only capture for targets servo can drive. (2026-08-27, Accepted)
- [ADR-0036: Approved frozen eval components satisfy the suitability signal](adr-0036-frozen-evals-satisfy-suitability-signal.md) — `suitability.py decide()` calls a spec `suitable` only when **both** legs hold: at least one evaluable AC, **and** a compilable signal — `has_signal = any(bool(signals.get(k)) for k in _SIGNAL_KEYS)` with `_SIGNAL_KEYS = ("tests", "ci")` (`suitability.py:71`), read from `<target>/.servo/install.json`'s `signals` object. (2026-09-01, Accepted)
- [ADR-0037: Agent-loop diagnoses a missing headless edit-permission wall — post-hoc terminal relabel, best-effort goal-driver advisory](adr-0037-agent-loop-permission-preflight.md) — `/servo:agent-loop` (`loop.py`) subprocesses `claude -p --agent runner` with **no** `--dangerously-skip-permissions` and no `acceptEdits` / allow-list. (2026-09-01, Accepted)
- [ADR-0038: GitHub Copilot CLI as a third committed host](adr-0038-copilot-third-host.md) — servo ships today as committed Claude + Codex packages under the source-derived, one-package-per-host model of [ADR-0028](adr-0028-committed-dual-host-plugin-packages.md). (2026-09-18, Accepted)
- [ADR-0039: Heartbeat outcome diagnostics are optional, descriptive extensions](adr-0039-heartbeat-handoff-contract.md) — Heartbeat needs to preserve the stop diagnosis already emitted by its drivers. (2026-10-12, Accepted)
- [ADR-0040: Freeze explicit native-default decoding for Copilot judges](adr-0040-copilot-frozen-native-decoding.md) — Copilot judges need an explicit frozen policy for controls the CLI cannot set. (2026-10-12, Accepted)
- [ADR-0041: Unpriced oracle components refuse USD-bounded execution](adr-0041-unpriced-oracles-refuse-usd-execution.md) — Native judged components must not silently bypass a caller's USD budget. (2026-10-12, Accepted)
- [ADR-0042: Native generic evals read explicit frozen candidate file paths](adr-0042-native-generic-candidate-files.md) — Generic native scoring needs real candidate output, not an injected score. (2026-10-12, Accepted)
- [ADR-0043: Copilot capability boundaries preserve Servo guarantees](adr-0043-copilot-capability-boundaries.md) — Installing Servo must not silently remove its execution safeguards. (2026-10-12, Accepted)
- [ADR-0044: Required constraints cannot be averaged away](adr-0044-required-constraints-cannot-be-averaged-away.md) — Servo's oracle reduces a build to a single **composite quality score** — a weighted average of its component scores — and gates completion on that score clearing a `THRESHOLD` (`skills/quality-gate/gate.py`; `skills/spec-oracle/examples/required-policy.md`). (2026-11-17, Accepted)
- [ADR-0046: Component-agnostic static evidence with native required verdicts](adr-0046-component-agnostic-static-evidence.md) — Reusable design evidence must not ship a component-specific evaluator. (2026-10-22, Accepted)
- [ADR-0047: Per-node model tiering and the plateau escalation ladder](adr-0047-per-node-model-tiering-and-escalation-ladder.md) — servo's loop runs one node at a time: a `runner` that edits and a read-only `judge`, alternating through `claude -p`, scored by `gate.py` after every iteration. (2026-11-10, Accepted)
- [ADR-0048: Copilot AI-credit budget contract for the native loop](adr-0048-copilot-credit-budget-contract.md) — servo refuses its native loop on GitHub Copilot CLI (ADR-0043). (2026-11-11, Accepted)
- [ADR-0049: Campaigns: bounded dispatch over a planned work list](adr-0049-campaign-orchestration.md) — In a recorded two-day multi-session campaign on Copilot CLI, a coordinator spawned 15 worker sessions to remediate a two-repo audit. (2026-11-11, Accepted)
- [ADR-0050: a reviewed eval is a signal, not an evaluability basis](adr-0050-eval-is-signal-not-evaluability.md) — Servo's suitability gate (`/servo:edd-suitability`, ADR-0015) calls a spec `suitable` only when **both** legs hold: `has_signal` — an executable gate the oracle can run at all — **and** `n_evaluable >= 1` — at least one acceptance criterion of **that spec** backed by a **deterministic** check, not a stochastic judge. (2026-11-19, Accepted)
- [ADR-0051: v1 repeat-failure stop replaces quarantine](adr-0051-v1-repeat-failure-stop.md) — On the v1 line, the run ledger plus the ready artifact replace ADR-0030's quarantine (specs 024/025): a goal whose last run ended in plateau or cap is not relaunched until a pin changes or the owner overrides. Provisional number. (2026-12-17, Proposed)

## Pending

Candidates below are not reservations and have no promised number. Allocate
through `adr.py new`; its default reserves on `origin/main`, while `--no-push`
creates a provisional local reservation. Check fetched sibling refs before
publishing provisional identifiers rather than deriving a "next free" number
from this narrative. Current record statuses are the derived Index above.

- **A future ADR — Why `oracle.sh` stays project-owned plain bash.** Crystallizes if anyone proposes a Python or Node oracle alternative.

## Format

Each ADR carries a frontmatter block (`status`, `date`, `deciders`,
`supersedes`, `superseded-by`) plus body sections: Context, Decision,
Consequences (positive / negative / neutral), Alternatives considered,
Verification, References.

## When to write an ADR

- Hard-to-reverse decisions (file formats, contracts, public-API shapes)
- Decisions that affect multiple modules or downstream callers
- When a contract changes in a breaking way
- When the architect agent (`jig:architect` per ADR-0003) produces a proposal that is accepted
