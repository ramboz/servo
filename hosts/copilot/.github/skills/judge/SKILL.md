---
name: judge
description: >-
  Author a frozen, model-judged fidelity eval component for a project: one
  skill with a modality parameter — `visual` (built UI vs design mockup
  screenshots), `text` (generated text vs a reference) or `rubric` (generated
  output vs an authored rubric, no reference). Pins the judge model, n-sampled
  lower-bound scoring and the definition, freezes it, and installs a
  `score_judge_fidelity` component into the project's `oracle.sh`. Keeps the
  deterministic static CSS contract comparison. Do NOT use for ordinary
  deterministic checks (use init / spec-oracle) or to gate on a score you
  authored yourself without an independent reviewer.
---

> **`$SERVO_ROOT`** — servo's runtime root (this plugin's own directory).
> Copilot exposes no plugin-root environment variable, and servo's Copilot
> package ships no hook to publish one. In a fresh shell, resolve it with
> the locator:
> `SERVO_ROOT="$(p="$PWD"; while :; do f="$p/.github/scripts/servo_root.py"; if [ -f "$f" ]; then python3 "$f"; exit $?; fi; [ "$p" = / ] && break; p="$(dirname "$p")"; done; for f in "${COPILOT_HOME:-$HOME/.copilot}"/installed-plugins/*/*/.github/scripts/servo_root.py; do [ -f "$f" ] && python3 "$f" && exit 0; done; printf '%s\n' 'servo_root: no servo runtime found. Install the plugin or invoke its .github/scripts/servo_root.py directly.' >&2; exit 1)"`
> The result is the runtime `.github` directory; the package's `.plugin/plugin.json`
> is one parent higher. For a live local-marketplace or `--plugin-dir` package,
> invoke `python3 "/absolute/package/.github/scripts/servo_root.py"` directly.
> That fallback uses the known package path, not live-install config discovery.


# /servo-v1:judge — frozen model-judged fidelity evals

"Does the built UI match the design?", "does this generated text match what we
meant?" and "does this output meet our rubric?" are **non-deterministic**: they
need a judge, and the judge's score wobbles run to run. This skill turns each
into a **frozen eval component** (ADR-0005 / ADR-0006) that drops into the
existing `oracle.sh` + 0/1/2 contract unchanged, so an unattended run can
iterate toward it and the quality gate can attest the result.

**Ownership.** servo owns the *mechanism* (gather/capture + judge + freeze +
the runtime `score.py`); the *project* owns the *policy* (cases, rubric or
scoring policy, judge model, `n`/`k`/`δ`, threshold). servo scores, it does not
prove. A missing key, unreachable judge, failed capture or failed gather is
`env_error` (rc 2), never a silent `0.0`. A changed definition, reference,
source or rubric refuses as **stale** (rc 2) until re-frozen.

## The modality parameter

One runtime (`score.py`), one CLI (`judge.py`), one freeze harness
(`skills/_common/fidelity_eval.py`, ADR-0024). The modality is a frozen config
field (`modality`, default `visual`) chosen at `init`:

| Modality | Judged | Cases key | Pinned into the freeze | Rubric |
|---|---|---|---|---|
| `visual` | app screenshot vs reference screenshot | `screens` | model/decoding, n/k/δ, threshold, `reference` + `setup` file bytes, viewport, `dimensions`, `ignore`, `catalogue` | structured policy (no free text) |
| `text` | generated text vs reference text | `cases` | model/decoding, n/k/δ, threshold, `reference` file bytes, `source` descriptor, inline `rubric` | inline `rubric` |
| `rubric` | generated text alone | `cases` | model/decoding, n/k/δ, threshold, `source` descriptor, `category`, inline `rubric` | inline `rubric` (required, non-empty) |

For `text` and `rubric`, a case's `source` is either
`{"type":"file","path":…}` or `{"type":"command","run":[argv…]}` and is gathered
**once per case** per run; the judge is then sampled `n` times against that one
snapshot. In `rubric` modality `category: skip_case` marks a deliberately
unscored case (out of the denominator, but its category is hashed, so
reclassifying it re-freezes). An empty rubric refuses.

## Prerequisites

- A servo-scaffolded target (`oracle.sh` + `.servo/install.json` — run
  `/servo-v1:init` first).
- `visual` only: **Playwright** in the project (`npx playwright install
  chromium`); servo ships no browser. The scoring run preflights `node` and
  the Playwright library on the machine that runs the oracle and fails with the
  exact install command (`env_error`, never `0.0`). Mockups must be renderable
  in a browser.
- A judge transport for live scoring (freeze and install need none):
  - `"api"` (default) — Anthropic Messages API, `ANTHROPIC_API_KEY`.
  - `"cli"` — headless `claude -p` on a Claude subscription, no API key
    (`claude` on `PATH`, or `SERVO_JUDGE_CLAUDE_BIN`). Decoding flags are not
    exposed, so `temperature`/`max_tokens` are ignored (still hashed).
  - `"copilot"` — native Copilot CLI judge, see *Native Copilot judging*.

The attended `subagent` advisory transport and the `manual`, `android` and `ios`
capture providers of the earlier visual-only skill are **not** part of v1. Non-web
stacks use the `command` capture provider.

## Flow

1. **`init`** — `python3 judge.py init <target> [--modality visual|text|rubric]`
   scaffolds `<target>/.servo/judge/` with the runtime (`score.py`,
   `fidelity_eval.py`, `copilot_eval.py`; plus `capture.mjs`,
   `capture_lib.mjs` and `setups/`, `shots/` for visual) and a `config.json`
   skeleton from `templates/config.{example,text.example,rubric.example}.json`.
   An existing config is never overwritten or converted.

2. **Author `config.json`** (the policy) — see below per modality.

3. **`capture-refs`** (visual) — `python3 judge.py capture-refs <target>`
   renders each `referenceSource` to its `reference` PNG. Eyeball them.

4. **`freeze`** — `python3 judge.py freeze <target>` pins and sha256-hashes the
   definition and every pinned file, and sets `approval_status: approved`. Any
   later edit refuses at score time as stale. Visual freeze has the
   ADR-0033 exclusion gate (below); text/rubric freeze requires a non-empty
   rubric. Every freeze refuses an empty case set and a path-shaped reference
   that is missing or escapes the eval dir (inline prose is allowed). A rubric
   freeze additionally needs the curation gate (below).

   `install` refuses unless the config is `approval_status: approved`.
   A target holds **one** judged eval (`.servo/judge`, component
   `judge_fidelity`); a second modality needs a second target.

5. **`install`** — `python3 judge.py install <target> [--weight W]` splices
   `score_judge_fidelity` into `oracle.sh` (running
   `python3 .servo/judge/score.py "$PWD"`), registers it in COMPONENTS and
   `.servo/install.json`, and copies the runtime into the target.
   `uninstall` reverses it.

6. **Run** — `/servo-v1:quality-gate` (or `/servo-v1:ready`) includes the component in
   the weighted composite: validate the freeze → capture/gather → judge `n`× →
   conservative lower bound (`mean − k·stderr`) per case → weighted composite.
   Each run appends sampled and aggregated scores, hashes and provenance to
   `ledger.jsonl` (with a `modality` field). Pair with
   `/servo-v1:ready --plateau-noise-floor <δ>` (ADR-0005 clause 4) so a wobbling
   eval cannot fake progress or a plateau.

## Authoring: visual

Per screen: `id`, `weight`, `reference` (PNG path) + `referenceSource`
`{file, selector, crop}` (mockup artifact, element selector, crop insets that
strip device chrome), and `setup` — a `setups/<id>.mjs` exporting
`default(page, config)` that seeds **deterministic** state (pin the clock,
seed entries) and navigates to the screen. Globally: `app_url`, `viewport`,
`samples` (`n`,`k`,`delta`), `threshold`, `judge` (a **vision-capable**
`model`, `transport`, `temperature`/`max_tokens` for `api`), and the
**structured scoring policy** (ADR-0033):

- `schema_version: 2`.
- `dimensions: [{id, description, weight?}]` — the aspects that ARE scored
  (layout, palette, typography, …). The judge instruction is **assembled from
  this list**, so what is scored is a function of the approved structure.
  `weight` is advisory guidance to the judge, not a mechanical multiplier.
- `ignore: [{id, reason}]` — aspects explicitly **excluded**, each a discrete,
  hashed, reason-bearing item, never prose buried in a sentence.
- `catalogue: [{id, description}]` — the itemised divergence list. Every item
  must be a `dimension` or an `ignore`; freeze refuses an undispositioned item.
- A `schema_version: 1` config (free-text `rubric`) refuses with a re-author
  message. Today the judge returns one holistic score under the structured
  instruction (ADR-0033's fallback shape).

`capture` (optional) selects the capture provider; the
`SERVO_JUDGE_CAPTURE_TRANSPORT` env var overrides it (env → `capture.transport`
→ `"web"`). It is **environmental, not frozen**: switching never re-freezes;
the provider that ran is recorded in the ledger. An unknown provider is
`env_error`.

- `"web"` (default) — Playwright via `capture.mjs`.
- `"command"` — escape hatch for any non-web stack: `capture.command` is an
  argv list invoked per screen as `<argv…> --screen <id> --out <path>` (cwd =
  the eval dir, 180 s timeout). The command must drive the app into that
  screen's state and write a frame-normalized PNG to `--out`; seeding and
  chrome cropping are its job. Non-zero exit, timeout, missing binary or no
  PNG → `env_error`. The argv is recorded as `capture_command`; with no
  `##servo-capture:` attestation line its provenance is `not_attested`.

## Authoring: text and rubric

```json
{ "modality": "text", "rubric": "<what a faithful output is>",
  "judge": {"model": "…", "transport": "api"},
  "samples": {"n": 4, "k": 1.0, "delta": 0.03}, "threshold": 0.8,
  "cases": [{"id": "welcome-email", "reference": "refs/welcome-email.txt",
             "source": {"type": "command", "run": ["node", "scripts/render.mjs"]},
             "weight": 1.0}] }
```

Write the rubric as a concrete, checkable description of fidelity (content,
tone, style, required facts), not a bare "is it good". For `rubric` modality
omit `reference`; the rubric alone is the standard. A `command` source is a
moving target by design: its **descriptor** is frozen, its output is not, and
it is gathered once per run. Keep generation deterministic where you can,
otherwise widen `k`/`δ`. Add `category: skip_case` only for a case you
knowingly do not score, and say why in the PR.

**Curation gate (rubric).** A rubric eval scores only criteria a model can
judge. Each case carries `statement` and `reason`; freeze treats a case as
`eval-able` only when `reason` is "no deterministic check family matched the
criterion text" **and** the statement has no taste language (tone, elegant,
feel…). Anything else, including a missing or unknown reason, is
`human-residual`: mark it `skip_case` for a human, or freeze refuses. Freeze
needs `--reviewer` and `--author`, distinct and never `self`
(`approval_provenance: reviewed`); `--acknowledge-exclusions` is not a review.
`reason` and `statement` are pinned, so editing them makes the eval stale.
Scores must be numbers in [0,1]: an unparseable, out-of-range or missing
judge reply, a non-numeric weight, zero total weight, or a failing text source
is an env error (exit 2), never a score. Config paths cannot escape the eval
dir (symlinks included). The old `transport: "subagent"` is gone and exits 2.

## Freeze, exclusions and the independent reviewer (visual, ADR-0033/0050)

Freeze **surfaces the exclusion list and refuses without acknowledgement**: it
prints `SCORES N … / EXCLUDES M …` and will not stamp `approved` unless you
pass one of:

- **`--reviewer <id>`** — a party distinct from the author who vetted the
  exclusions → `approval_provenance: reviewed` (the prevention path). It is
  **enforced**: it needs a recorded re-enumeration verdict that names a
  reviewer distinct from the author, is `verdict: pass`, attests a non-empty
  `catalogue`, and still matches the current policy + reference fingerprint (a
  reference swap, disposition re-file or catalogue edit stales it). Otherwise
  freeze refuses `reviewed`. `freeze --author <id>` cross-checks the record.
- **`--acknowledge-exclusions`** / `SERVO_JUDGE_ACK_EXCLUSIONS=1` — a human
  owner accepting them → `self_approved`, **auditability only**. Every scoring
  run then prints a loud `SELF-APPROVED …` advisory. The env var is never
  silently upgraded to `reviewed`.

Related commands:

- `python3 judge.py catalogue <target>` — prints each catalogue item's
  disposition (`SCORED` / `IGNORED` / `UNDISPOSITIONED`) with **no score**, for
  triage before any scalar.
- `python3 judge.py record-reenumeration <target> --reviewer <id> --author <id>
  --verdict pass|fail [--note …]` — records the independent reviewer's verdict
  (both ids required; `reviewer != author` is rejected at the source). The
  reviewer actually re-reading the reference for an uncatalogued divergence is
  out-of-band human or distinct-agent work; servo records and enforces the
  verdict, it does not fake it.

**Residual.** The verdict record is a local, author-writable file with no
attestation; distinctness rests on truthful `--reviewer`/`--author` inputs. The
real defense against a thin catalogue (the *omission* path) is an independent
re-enumerating reviewer.

**Exclusions are dangerous, not free.** Each `ignore` removes a divergence from
the score, which is how a policy can be built *backwards* from a desired pass:
widen the ignore-list until only what already matches is scored, then let
freeze, hash and n-sampling lend it the look of rigor. Structure makes this
**auditable**, not impossible. Keep exclusions minimal, give each a real
`reason`, and require an independent reviewer for anything gating.

## Native Copilot judging

Create a **new** definition with an explicit native decoding policy:

```bash
python3 "$SERVO_ROOT/skills/judge/judge.py" init <target> \
  [--modality visual|text|rubric] \
  --transport copilot --model <pinned-model> --decoding-mode native-default
```

This commands the model, captures the exact CLI `runtime_version`, and omits
API-only `temperature`/`max_tokens`. Native freeze and scoring reject those
numeric controls, absent consent, an `auto` model, or a changed CLI version;
review and re-freeze deliberately after a change. `native-default` accepts the
provider's default decoding; pinning the CLI is a compatibility bound, not a
guarantee that server defaults are stable.

The native judge supplies images (visual) or text as input with a nonempty
read-only tool whitelist, explicit write/shell denials, fresh calls and no
permission escalation. `SERVO_JUDGE_COPILOT_BIN` or `SERVO_COPILOT_BIN` selects
an executable. Missing prerequisites and native failures are `env_error`, never
a fallback provider or fabricated score. Injected fake scores are refused under
this transport.

Native spend is unknown in USD (`cost_usd: null`, not zero). Install records
`judge_fidelity` in `.servo/install.json` `unpriced_components`; freeze and
uninstall keep it in sync. Guarded USD-budget callers must reject incompatible
unpriced oracle work before invoking it.

## Honesty rules (all modalities)

- Fail closed: stale, unapproved or malformed definitions, missing judge
  prerequisites and gather/capture failures exit 2; a failure never scores 0.
- `SERVO_JUDGE_FAKE_SCORES` (JSON `{case-id: [scores…]}`) is the test/offline
  hook. It is loud (`FAKE SCORES` advisory), recorded as `not_captured` /
  synthetic in the ledger, refused under `copilot`, and never a gating score.
- The score is a lower bound, `mean − k·stderr`; advisories flag a composite
  within noise (`δ`) of the threshold.
- Sample at `temperature > 0` for `api`: at `0` the `n` calls are near-identical,
  `stderr ≈ 0`, the bound collapses to the mean and you pay `n`× for no
  anti-flap (ADR-0005 clause 3).
- Keep `n` × cases bounded; it counts against the loop's cost ceiling. Start the
  threshold below the first frozen composite and raise it as quality improves.
  Tune `k`/`δ` together, wider when the judge is noisy.
- Score design/content *intent*, not dynamic content.

## Ledger and provenance

Each `ledger.jsonl` row records the `modality`, sampled and aggregated scores,
the frozen hashes and a `provenance` token. For `visual`, per screen:
`engine`, `engine_version`, `capture_transport`, `shot` (path to the exact PNG
judged, retained per run under `shots/`, `null` when fake) and `provenance`
(`attested`, `not_attested`, `not_captured`); top-level `capture_provider`
(`web`/`command`/`null`) and `capture_command`. It is observability, not a
gate: nothing there is hashed or can raise stale. Keep the transport names
straight: top-level `transport` is the **judge** transport; `capture_provider`
the capture provider; per-screen `capture_transport` the browser transport.

## Files (in `<target>/.servo/judge/`)

| File | Role |
|---|---|
| `config.json` | the frozen definition (modality, cases, policy, model, n/k/δ, threshold, hashes) |
| `score.py` | runtime: freeze-validate → capture/gather → judge → aggregate → composite |
| `fidelity_eval.py` | shared frozen-eval harness (hash/aggregate/ledger/splice), ADR-0024 |
| `copilot_eval.py` | lazy read-only native Copilot invocation and decoding validation |
| `static_*.py`, `evidence_*.py` | static CSS contract producer (above) |
| `capture.mjs`, `capture_lib.mjs` | visual only: Playwright render/screenshot and pure helpers |
| `setups/<id>.mjs`, `refs/` | visual setups and frozen reference screenshots; `refs/` also holds text references |
| `shots/`, `ledger.jsonl` | judged screenshots and the run ledger; kept out of git (`shots/.gitignore`, and `ledger.jsonl` in the judge's `.gitignore`, bug 011). An older install: re-run `init` and commit the new `.gitignore` |

## Static CSS source contract

The deterministic, model-free comparison for the static CSS contract
(`static-css-subset/1`): literal text, typed font-family lists, explicit
per-property normalizers, UNKNOWN for anything unsupported. It makes no
whole-view, font-face, occlusion or lifecycle claim and never passes the gate
by itself. See [static-source-contract.md](examples/static-source-contract.md)
and the static profile in `docs/architecture.md` (ADR-0046/0050).

`static_contract.py` runs `prepare` → `approve` → `evaluate` →
`verify-current`. `static_snapshot.py` snapshots the producer;
`evidence_runtime.py` closes the runtime/inventory; `evidence_io.py` does the
strict evidence reads and atomic replace from a sealed producer. `evaluate`
emits `spec/oracle/static/checks.json` as a `family: command` required check.
Playwright and runtime-gated tests skip when the browser is unavailable.
