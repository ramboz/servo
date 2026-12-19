![Servo](./servo.jpg)

> A Claude Code and Codex evaluation layer that turns engineering intent into executable evidence.

**servo** (noun): a feedback system that measures an outcome against a target
and adjusts until they converge.

## Why Servo

AI agents can produce code faster than teams can define and repeatedly judge
“done.” Projects end up rebuilding the same machinery: acceptance checks,
scoring, retry loops, budget limits, and evidence collection.

Servo makes the target executable first. It compiles approved intent and the
signals already present in a project into evaluation that humans, CI, or agents
can run consistently. Autonomous execution is optional; the evaluation remains
the source of truth.

## What it does

Goal or criteria → reviewed evaluation → `oracle.sh` → guarded execution → evidence

- Turn a goal into reviewed, human-approved evaluation criteria.
- Decide whether work is suitable for unattended evaluation.
- Compile project signals and acceptance criteria into an executable oracle.
- Author frozen deterministic and model-judged evaluation components.
- Run quality gates, or launch a capped unattended run with `/servo-v1:ready`.
- Keep a spend ceiling across runs and refuse to relaunch a goal that stalled.
  Servo schedules and supervises nothing: the host (or a dispatcher) runs the
  command `ready launch` prints.

## Principles Servo encodes

- **Evaluation before execution.** Define and approve success before optimizing
  an implementation toward it.
- **Humans own intent.** Servo may propose criteria, but it never silently turns
  generated criteria into product truth.
- **Project-owned evidence.** The project controls its `oracle.sh`, durable
  evaluation artifacts, and evaluation policy.
- **Guardrails are executable.** Missing prerequisites, budget exhaustion, and
  inconclusive evidence produce explicit outcomes instead of optimistic passes.
- **Runtimes are interchangeable.** Humans, CI, Claude Code, Codex, GitHub
  Copilot CLI, or Servo’s Stop hook can consume the same evaluation.

See the [product vision](https://github.com/ramboz/servo/blob/main/docs/product-vision.md)
for the full product framing and
[architecture](https://github.com/ramboz/servo/blob/main/docs/architecture.md)
for implementation contracts.

## Start here

Install the plugin for your host, then open a fresh session in the project you
want to evaluate.

### Install

This is the `v1-poc` line, installed as `servo-v1` so it can sit next to the
main `servo` plugin. See [docs/v1-field-trial.md](https://github.com/ramboz/servo/blob/v1-poc/docs/v1-field-trial.md) for the
full side-by-side walkthrough.

**Claude Code plugin**

```text
/plugin marketplace add ramboz/servo#v1-poc
/plugin install servo-v1@servo-v1
```

**GitHub Copilot CLI plugin** (clone the release tag, then add it as a local marketplace)

```bash
git clone -b v1.0.0-beta.3 https://github.com/ramboz/servo.git ~/servo-v1
copilot plugin marketplace add ~/servo-v1
copilot plugin install servo-v1@servo-v1
```

Copilot scaffolding and quality gates work without Claude or Jig. Unattended
Copilot runs are available: `ready launch --host copilot` prints `copilot -p
--autopilot --max-ai-credits C` (a soft cap: at least 30 credits plus the measured
overrun), and `init` registers servo's Stop hook as `agentStop`. In the v1 bench it
fired every turn and blocked (risk R2 in `docs/research/servo-v1-poc-plan.md`).

## Extension points

> Bring your own criteria and signals; Servo provides the evaluation harness.

- Add project-specific `score_<name>` components to the generated oracle.
- Drive evaluation from a human workflow, CI, or another execution runtime.
- Use [Jig](https://github.com/ramboz/jig) as an optional upstream workflow;
  neither plugin requires the other.

## Verifying a host install

Claude, Codex, and Copilot packages are generated and verified independently;
one host’s successful install does not prove another. Maintainer verification
and release-archive procedures live in
[CONTRIBUTING.md](https://github.com/ramboz/servo/blob/main/CONTRIBUTING.md).

### From source (contributors)

Use the local host packages and the CI-equivalent gate documented in
[CONTRIBUTING.md](https://github.com/ramboz/servo/blob/main/CONTRIBUTING.md).

## Getting started

After installing, open the target project in a fresh session and say:

> Set up Servo for this project

That invokes `/servo-v1:init`, which inspects the project and creates a
reviewable `oracle.sh`, `.servo/install.json`, and refinement notes.

## Native Copilot evaluation

Native authoring is explicit (`from-goal --backend copilot --model <id>`) and
produces proposed criteria, not automatic approval. New frozen native judges
require `--transport copilot`, a non-auto model and deliberate
`--decoding-mode native-default` consent with an exact CLI version. Numeric
decoding controls and native score injection are rejected; existing approved
API/Claude configurations are not migrated automatically.

Generic native evals grade real, component-relative output files supplied by the
producer; file-v1 is constraint-free, not a system command runner. Native judges
have unknown USD cost: standalone attended scoring works, but registered
unpriced components refuse USD-bounded unattended runs. See the
[current decisions](https://github.com/ramboz/servo/blob/main/docs/decisions/README.md).

## Required evidence beside quality (explicit opt-in)

Scalar projects keep gate JSON v1 and existing threshold behavior. Projects
can generate, independently review, approve and explicitly install required
command assertions with `oracle_overlay.py install … --enable-required`.
Required contradictions veto even perfect quality, zero weight or
`THRESHOLD=0`; unavailable evidence refuses with exit 2. The opt-in v2 gate
preserves immutable run-bound component and declared-output references.
Only the overall gate verdict is authority, never a component pass alone.
See the [required-policy walkthrough](skills/spec-oracle/examples/required-policy.md).

The [bounded reusable static observer](skills/judge/examples/static-source-contract.md)
compares a project-owned approved source inventory against an independently
selected closed static snapshot. Manifests define roles, bindings, resources
and environment; no component implementation or model judge is bundled.
It is static measurement, not visual quality, backend authenticity or
application completion. The actual clean six-helper producer closure is
byte-pinned against its reviewed source cut. Changed helper bytes refuse and
require a new approval epoch; approvals are never silently migrated.

Supported Stop-hook and report paths retain the
native overall payload and exact artifact hashes. Pure readers never recapture
or rescore. Repair implementation after FAIL, acquisition/bindings after
UNKNOWN, and obtain new reviewed approvals for policy changes. Customized
hooks require explicit migration.

## Repository structure (for contributors)

Canonical source at the repository root generates committed, drift-guarded
packages under `hosts/claude`, `hosts/codex`, and `hosts/copilot`. See the
[architecture](https://github.com/ramboz/servo/blob/main/docs/architecture.md)
for contracts and package topology.

## Contributing

Servo uses squash merges, conventional PR titles, a CI-equivalent local gate,
and release-please. See
[CONTRIBUTING.md](https://github.com/ramboz/servo/blob/main/CONTRIBUTING.md).

## Status

The project-owned evaluation workflow is available for Claude Code, Codex and
GitHub Copilot CLI; unattended runs on Claude and Copilot go through `/servo-v1:ready`. Live capability status and
sequencing are maintained in the
[status board](https://github.com/ramboz/servo/blob/main/docs/specs/README.md).

## License

[MIT](https://github.com/ramboz/servo/blob/main/LICENSE)
