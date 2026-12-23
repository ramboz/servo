---
name: init
description: >-
  Compile a target project's signals into an executable oracle — the first Servo Compile step of servo's Evaluation-Driven Development engine. Probes the target for signals (tests, lint, CI, language) and drops a tailored `oracle.sh`, `.servo/install.json` manifest, and `.servo/refinement-todo.md` deferred-decisions list. Fire this skill when the user wants to: - "set up servo" or "set up servo on this project" - "scaffold oracle for this project" or "scaffold an oracle" - "install agent loop infrastructure" - "install servo here" - "bring this repo under servo's closed-loop control" Do NOT fire on: - bare "oracle" or "score this code" — those refer to *running* an already-scaffolded oracle.sh, which is the runtime skill (`/servo-v1:quality-gate`), not this scaffolder. - "review my code" / "run my tests" / "lint this" — out of scope. - "set up jig" / "scaffold jig" — that's jig's `/jig:init`, a sibling plugin, not this one. When in doubt, ask the user which servo skill they (full description in skill body)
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
> Compile a target project's signals into an executable oracle — the first Servo Compile step of servo's Evaluation-Driven Development engine. Probes the target for signals (tests, lint, CI, language) and drops a tailored `oracle.sh`, `.servo/install.json` manifest, and `.servo/refinement-todo.md` deferred-decisions list. Fire this skill when the user wants to: - "set up servo" or "set up servo on this project" - "scaffold oracle for this project" or "scaffold an oracle" - "install agent loop infrastructure" - "install servo here" - "bring this repo under servo's closed-loop control" Do NOT fire on: - bare "oracle" or "score this code" — those refer to *running* an already-scaffolded oracle.sh, which is the runtime skill (`/servo-v1:quality-gate`), not this scaffolder. - "review my code" / "run my tests" / "lint this" — out of scope. - "set up jig" / "scaffold jig" — that's jig's `/jig:init`, a sibling plugin, not this one. When in doubt, ask the user which servo skill they mean rather than invent a trigger match.


# /servo-v1:init

Compile a target project's signals into a runnable Tier-0 oracle — the first **Servo Compile** step (servo is an Evaluation-Driven Development engine; see [docs/product-vision.md](../../docs/product-vision.md)). End state: the project gains a runnable `oracle.sh`, a machine-readable install manifest, and an explicit list of deferred decisions for the dev to resolve.

## When to use this skill

Use when the user is asking to **install servo on a project for the first time** (or re-install with `--force`). The helper is at `$SERVO_ROOT/skills/init/init.py`.

This skill is the *scaffolder*. It writes the oracle, vendors the gate and the Stop hook, registers the hook with the hosts, and writes the `servo-gate` CI check. It does not run or launch anything: `/servo-v1:ready` decides and prints a capped launch command, and the host runs it.

## Q&A flow

Ask the following three questions in order. Each is **independently skippable** — if the user says "skip", says "I don't know", or doesn't give a clear answer, omit the corresponding flag and let the helper fall back to filesystem inference. **Never invent answers.** Skipping every question is a legitimate, supported path (see "Pure inference" below).

### 1. Project type

> "Is this project a service, a library, a plugin, or are you unsure?"

Informational: the helper has no `--project-type` flag. Filesystem signals decide the components.

### 2. Stop hook registration

> "Register servo's Stop hook for this project with Claude Code and Copilot? It runs the gate when a session stops and keeps an unattended run working while the score is below threshold (at most 3 flat turns or 20 turns). It gates only runs that `/servo-v1:ready` launched; in a session a person is attending it does nothing. yes / no"

- **yes** / **skip** → default: the helper merges a `Stop` entry into `.claude/settings.json` (other settings kept) and writes `.github/hooks/servo-stop.json` (`agentStop`). Tell the user to commit both, so worktrees and fresh clones get them.
- **no** → pass `--no-register-hooks`. `.servo/stop-hook.sh` is still written; without registration a launched run has no continuation driver and no spend or repeat-failure record.

### 3. Existing servo install

If `<target>/.servo/install.json` already exists, ask:

> "An existing servo install was detected (`.servo/install.json` present). Proceed with `--force` (overwrite the oracle, rewrite the manifest, rewrite the refinement-todo) — or abort?"

- **proceed** → invoke with `--force`.
- **abort** → exit cleanly without calling the helper.

If `.servo/install.json` is absent, skip this question silently.

## Pure inference

If the user skips **every** question, invoke the helper with no flags:

```bash
python3 "$SERVO_ROOT/skills/init/init.py" <target>
```

This is the **pure inference** path — equivalent to running the helper directly. The output is fully driven by what's on disk in `<target>`: detected test framework, lint configs, CI files, language. Skipping all is not a degraded mode; it's the documented baseline.

## Refusal handling

If the helper exits with `error: oracle.sh already present` (return code 1), **the install was refused — not failed**. The helper detected an existing scaffold and refused to clobber it.

When this happens:

1. **Surface the helper's stderr message to the user verbatim.** Do not paraphrase or summarize away the `--force` hint.
2. Ask the user whether to re-scaffold with `--force`. This overwrites `oracle.sh`, rewrites `.servo/install.json`, and rewrites `.servo/refinement-todo.md`. It does **not** delete the rest of `.servo/` (per slice 001-01's `--force` contract).
3. **Do NOT silently retry with `--force`.** Re-running automatically would destroy in-progress work without consent.

If the helper exits with return code 2 (environment error — target missing, target not a directory, template missing), surface the message verbatim and stop. `--force` will not help.

## How to invoke

```bash
# Pure inference — all questions skipped:
python3 "$SERVO_ROOT/skills/init/init.py" <target>

# After question 2 = no:
python3 "$SERVO_ROOT/skills/init/init.py" <target> --no-register-hooks

# After question 3 = proceed (existing install present):
python3 "$SERVO_ROOT/skills/init/init.py" <target> --force

# Audit only (no scaffolding) — useful for previewing detection results:
python3 "$SERVO_ROOT/skills/init/init.py" detect <target>
```

`<target>` must be an existing directory. The helper does not create parent directories.

## After the install

When the helper exits 0, these have landed in the target:

- `<target>/oracle.sh` — runnable, executable. The user can `bash oracle.sh` to score now.
- `<target>/.servo/install.json` — the manifest (`hooks_registered` lists what was registered).
- `<target>/.servo/refinement-todo.md` — explicit list of deferred decisions: at minimum a `Threshold` entry, plus `Weights` and `Ambiguous test runner` when applicable.
- `<target>/.servo/gate.py`, `ledger.py`, `stop-hook.sh` and `patch-hook.sh` — the vendored gate, run ledger, Stop hook, and the hook that refuses a Copilot worker's patch when it moves a file.
- `<target>/.servo/launch.json` — which test commands an unattended worker may run, and how long a Claude worker may run. An existing one is left alone. Ask the user to add their test command.
- `<target>/.servo/.gitignore` — keeps what a run writes (`ready/`, `runs/`, `gate-runs/`, the judge's ledger and screenshots) out of git. Commit the rest of `.servo/`.
- `<target>/.github/workflows/servo-gate.yml` — the required CI check.
- Unless `--no-register-hooks`: `.claude/settings.json` (`Stop`) and `.github/hooks/servo-stop.json` (`agentStop`, and `preToolUse` for `apply_patch`). Copilot runs both for each stop; the second copy repeats the first one's decision, so the gate runs once per stop.

Tell the user where these landed and invite them to scan the refinement-todo before their next commit.

## Examples

**Pure inference**, no questions asked:

```
user: set up servo on this project
assistant: [asks Q1–Q3 in order, user skips each]
        → python3 .../init.py /path/to/repo
        → "servo: installed tier-0 at /path/to/repo"
```

**Existing install, proceed**:

```
user: set up servo here
assistant: [asks Q3: existing install detected — proceed or abort?]
user: proceed
assistant: → python3 .../init.py /path/to/repo --force
```

**Existing install, helper refuses (user didn't get question 3)**:

```
assistant: → python3 .../init.py /path/to/repo
       stderr: error: oracle.sh already present at .../oracle.sh; re-run with --force to overwrite
assistant: [surfaces the message verbatim to the user, asks whether to --force, does NOT silently retry]
```
