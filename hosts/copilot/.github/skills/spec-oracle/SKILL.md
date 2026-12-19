---
name: spec-oracle
description: >-
  Compile a spec or slice into a reviewable, project-owned **evidence overlay**: map each acceptance criterion to a deterministic check family, write a `plan.md` + `checks.json` under the spec's own `oracle/<id>/` directory, compile the checks into an installable `oracle.sh` component, and freeze it behind an explicit approval so an unattended loop can optimize against the spec's promises instead of a hand-waved single judge. Fire this skill when the user wants to: - "generate an oracle for this spec" / "spec oracle for <spec>" - "turn this spec/slice into checks" / "compile acceptance criteria into checks" - "evaluate / specify an oracle for a spec" / "what would servo judge for this spec?" - "plan the evidence for <spec>" / "install the spec overlay" / "approve the spec oracle" Do NOT fire on: - "run the oracle" / "score this code" / "what's the oracle score?" — that's `/servo-v1:quality-gate`. This skill *builds and installs* the overlay; quality-gate *runs* it. - "iterate (full description in skill body)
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

> **Full description** (Copilot's skill loader caps a frontmatter `description` at 1024 characters; the summary above is shortened — this is the complete original text, preserved so no routing/trigger guidance is lost):
>
> Compile a spec or slice into a reviewable, project-owned **evidence overlay**: map each acceptance criterion to a deterministic check family, write a `plan.md` + `checks.json` under the spec's own `oracle/<id>/` directory, compile the checks into an installable `oracle.sh` component, and freeze it behind an explicit approval so an unattended loop can optimize against the spec's promises instead of a hand-waved single judge. Fire this skill when the user wants to: - "generate an oracle for this spec" / "spec oracle for <spec>" - "turn this spec/slice into checks" / "compile acceptance criteria into checks" - "evaluate / specify an oracle for a spec" / "what would servo judge for this spec?" - "plan the evidence for <spec>" / "install the spec overlay" / "approve the spec oracle" Do NOT fire on: - "run the oracle" / "score this code" / "what's the oracle score?" — that's `/servo-v1:quality-gate`. This skill *builds and installs* the overlay; quality-gate *runs* it. - "iterate on this" / "run an agent loop" / "let claude fix it" — that's `/servo-v1:ready`. This skill produces the target the loop optimizes against; it does not iterate. - "set up servo" / "scaffold the oracle" / "install servo" — that's `/servo-v1:init`, which produces the baseline `oracle.sh` this overlay composes onto. When in doubt, ask which servo skill the user means rather than invent a trigger match.


# /servo-v1:spec-oracle

Compile a spec/slice into a **spec-specific evidence oracle**: acceptance-criteria
mapping, deterministic checks, negative controls, an installable oracle component,
and an evidence ledger — so `/servo-v1:ready` can optimize against the spec
without pretending one generic LLM judge understands every product promise.

The helpers live at `$SERVO_ROOT/skills/spec-oracle/`:

| Helper | Role | Spec |
|---|---|---|
| `oracle_plan.py` | Read a spec/slice → `plan.md` + `checks.json` (AC → check-family map) | 006-01 |
| `checks.py` | Stdlib check engine: run a `checks.json` → JSONL evidence + composite score | 006-02 |
| `oracle_overlay.py` | Compile a checked plan into an installable `oracle.sh` component | 006-03 |
| `oracle_overlay.py approve` | Freeze the overlay (negative controls + hashes) before unattended use | 006-04 |

## When to use this skill

Use when the user wants to **turn a spec into a trustworthy scoring target**.
Scaffolding the baseline oracle is `/servo-v1:init`; *running* any oracle is
`/servo-v1:quality-gate`; *iterating* against it is `/servo-v1:ready`. This skill
is the compiler in between: spec → reviewable plan → installed, frozen overlay.

## Q&A before planning

Before generating anything, confirm:

1. **Target path** — the repo the overlay installs into (where `oracle.sh` lives).
2. **Spec / slice path** — the Markdown spec or slice file whose Acceptance
   Criteria become checks. Numbered items (`1.` or `1)`) under any heading or bold
   label naming acceptance criteria count. A jig slice file
   (`docs/specs/NNN-name/slice-MM-x.md`, v2 or v3) gets the id `NNN-MM`, so each slice
   has its own oracle dir; any other file keeps its directory name.
3. **Baseline commands** — the existing test/lint/build commands the overlay
   should reuse for `command`-family checks (so it composes with, not replaces,
   the baseline oracle).
4. **Stop point** — whether to **stop after plan generation** (the user reviews
   `plan.md` and elaborates checks by hand) or **proceed to install an approved
   overlay**. Installation and approval are separate, explicit steps — see below.

## Workflow

```bash
# 1. Plan — read the spec, classify ACs, write a reviewable plan beside it.
#    Read-only over the target; writes only under the spec's own oracle dir.
python3 "$SERVO_ROOT/skills/spec-oracle/oracle_plan.py" <target> <spec-path>
#    → <spec-path's directory>/oracle/<spec-id>/{plan.md,checks.json}
#    Criterion N of a slice gets a filled-in pytest command when tests named
#    test_acN or test_acN_* exist and their file names that slice (see below).

# 2. Review plan.md with the user. Deterministic checks are listed with what each
#    runs; "to fill in" marks one that cannot run yet. Residual
#    judgment (taste / positioning / "good enough") is surfaced explicitly with
#    a reason and a suggested human-review path. Elaborate executable fields
#    (command, path, expected, ...) into checks.json, not into plan.md: approve
#    writes plan.md again from checks.json, so that both say the same.

# 3. Install the overlay as an ordinary oracle.sh component (does not approve).
#    <spec-dir> is the spec's own directory (the parent of <spec-path>).
python3 "$SERVO_ROOT/skills/spec-oracle/oracle_overlay.py" install <target> <spec-dir> <spec-id>
#    In a repo with the servo-gate workflow (`init` adds it), checks.py is copied beside
#    the plan, because CI has no servo plugin. Elsewhere the fragment points at this
#    machine's plugin. --vendor-engine or --no-vendor-engine overrides that. Once approved,
#    install keeps the mode and the copy that were approved. To change the mode, or take a
#    newer plugin's engine, run generate, approve and install again.

# 4. Approve — ONLY on explicit user instruction. Runs each check's negative
#    control where one is defined (proving it can fail), records source +
#    artifact hashes, and flips approval_status to approved.
#    Refuses a check the engine could never run: an unknown family, or a missing
#    `path` (file_presence, text_invariant) or `command`. Elaborate checks first.
python3 "$SERVO_ROOT/skills/spec-oracle/oracle_overlay.py" approve <target> <spec-dir> <spec-id>

# 5. Run it — the overlay is now a normal component; score it with the gate or
#    let the loop optimize against it.
python3 "$SERVO_ROOT/skills/quality-gate/gate.py" <target> --json

# Remove the component without deleting the plan/check artifacts:
python3 "$SERVO_ROOT/skills/spec-oracle/oracle_overlay.py" uninstall <target> <spec-id>
```

**Artifact location.** The durable artifacts (`plan.md`, `checks.json`,
`oracle.sh.fragment`) live under the spec's own directory tree
(`docs/specs/<spec>/oracle/<slice-id>/`), not `<target>/.servo/` —
[ADR-0023](../../docs/decisions/adr-0023-colocate-durable-spec-oracle-artifacts.md)
(slice 019-02). `.servo/` only ever holds run-scoped state. A target with a
pre-019-02 `.servo/spec-oracles/<id>/` install keeps working via a soft
read-fallback — no explicit migration step is required.

## No silent approval

**This skill never marks an overlay `approved` on its own.** Approval is a
deliberate, separate step (`oracle_overlay.py approve`) that requires an explicit
user instruction or a reviewed approval artifact. Until approved, the installed
component runs with `--enforce-freeze` and **refuses to score** (`rc=2`,
`spec_oracle_unapproved`), so `/servo-v1:ready` cannot consume a draft overlay.
Approval is also where falsifiability is proven: a check whose negative control
does not fail blocks approval. Generating or installing a plan is safe and
reversible; approving it is the trust boundary — treat it like one.

## Check families

Each AC is classified into one family (or surfaced as residual judgment):

`command` · `file_presence` · `text_invariant` · `generated_artifact_command` ·
`residual_judgment` (explicitly not deterministic — carries a reason + suggested
review). JSON, archive, Markdown-link and reference-scan checks are written as
`command` checks.

**Criteria that already have tests.** This works for slices with an id such as `007-02`, with
criteria numbered 1, 2, 3 and no other numbered lines between them. Criterion numbers repeat
from slice to slice, so the planner uses a Python test file only for the one slice it names: in
its file name (`test_007_02_limits.py`), or else in its text, such as a docstring with `007-02`
or the slice's path, if it names no other slice. A note says when it leaves tests out because the
numbering is different, or because the file names no slice, or this slice and others. The
planned check is `python3 -m pytest -q <file>::<test> …`; change it in `checks.json` if the
project runs its tests another way. A test proves a criterion only as well as it was written, and
pytest counts a skipped test as a success, so read the tests before you approve.

## Shared AC grammar

`oracle_plan.py`'s `extract_acs` + `_classify_family` is the one AC-parsing and
classification pipeline in servo; other skills reuse it rather than parsing ACs.

## Worked examples

Two committed fixtures under `examples/` show typical AC shapes; classify them with
`classify_only` from `oracle_plan.py`.

- `046-scaffold-fidelity.md`: scaffold target command (`generated_artifact_command`),
  version string (`text_invariant`), taste AC (`residual_judgment`).
- `047-install-contract.md`: file presence and verifier `command` checks.

Validator / doc / install-contract specs land mostly in deterministic families —
exactly the spec shapes servo dogfoods first. Product-taste ACs ("reads well")
stay visible as residual judgment instead of being auto-passed.

## Freeze & approval semantics

### Opt-in required evidence

An approved deterministic command may veto the gate independently of its
diagnostic score. Add `required_policy: {"schema_version": 1, "enabled": true}`
and boolean `required: true` entries with explicit `evaluator_artifacts`.
Then **generate → review → approve → install --enable-required**. Neither
generation nor installation approves. Ordinary installs keep scalar semantics.

See [the installed command/generated-artifact walkthrough](examples/required-policy.md)
for exact CLI operations, closed assertion dependencies, policy revision,
carrier schemas, immutable run paths and refusal controls. With enabled policy,
missing/invalid evidence is exit 2, contradictions are exit 1 even at
`THRESHOLD=0` or weight zero. Read the preserved **overall gate** verdict,
never component pass alone. A disabled/reapproved overlay must be explicitly
installed before its still-required membership can be removed.

The installed component runs `checks.py --enforce-freeze` and refuses (`rc=2`)
unless the overlay is approved and unmodified. The distinct refusal `reason`s:

| `reason` | Meaning |
|---|---|
| `spec_oracle_unapproved` | `approval_status` is not `approved` (draft) |
| `spec_oracle_stale` | `approval_status` is explicitly marked `stale` — re-plan |
| `spec_oracle_artifact_modified` | generated `checks.py` / `oracle.sh.fragment` was edited |
| `spec_oracle_plan_modified` | the approved checks in `checks.json` were relaxed |

These are tripwires against honest drift; a frozen overlay must be re-planned and
re-approved (not hand-edited) to change. See `docs/architecture.md`
("Spec-oracle freeze & approval") for the full threat model.
