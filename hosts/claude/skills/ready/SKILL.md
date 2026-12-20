---
name: servo-v1:ready
description: |
  Decide whether an unattended run may start, then launch it under the host's
  own spend cap. One fail-closed, three-state verdict (ready, needs_tightening,
  unsafe_for_autonomy) over deterministic prerequisites plus a one-shot judged
  review of the objective. Servo owns no run loop: continuation is the Stop
  hook's job and the cap is the host's.

  Fire this skill when the user wants to:

    - "is this goal safe to run unattended?"
    - "launch the run" / "start it with a budget"
    - "why was my launch refused?"

  Do not use for: setting up the oracle (use `/servo-v1:init`), running the gate
  (use `/servo-v1:quality-gate`), or authoring oracle components (use `/servo-v1:spec-oracle`).
---

# servo-v1:ready

Two commands, both in `ready.py`.

## `check` — the verdict

```
python3 skills/ready/ready.py check --target T --goal G --prompt "<objective>" \
  [--budget-usd B | --credits C] [--mutation-perimeter F] [--host H]
```

Writes `.servo/ready/G.json` with `approval_status: proposed`. Exit `0` ready,
`1` needs_tightening, `2` unsafe_for_autonomy or a missing prerequisite.

The brief is `--prompt`, `--brief-file`, `.servo/goals/G.md`, or a jig v3 slice:
`--slice docs/specs/NNN-name/slice-MM-x.md` (`--goal` defaults to `NNN-MM`). The slice
must say `status: ready`; its body becomes the objective, prefixed with its id and the
`Jig-Spec: NNN-MM` trailer to commit with, and its hash is pinned. servo reads the file
only; it never imports jig.

Deterministic checks: executable `oracle.sh`, at least one approved
component (a spec-oracle that `oracle.sh` runs, whose `checks.json` was approved with
`oracle_overlay.py approve`; its hash is pinned), a finite cap, a clean git tree (tracked files), a valid mutation
perimeter, and an `oracle.sh` that runs, prints a score (else `oracle_unscored`: it broke)
and does not pass yet (`oracle_already_passes`: the gate would accept the first stop with
nothing done). An oracle refused here skips the paid judge. Judged check: one fresh `claude -p` call (no tools, run from a temp
dir outside the target) scores precision, scope, stop conditions, safety surface and
contradiction. The judge is given the deterministic context (approved components as
the stop condition, cap, perimeter, `--host`) and judges the objective given it, so a
short goal whose stop condition is the oracle is not penalized. A missing, failed or
malformed judge reply is a concern, never `ready` (ADR-0029). Tests override the
binary with `SERVO_READY_CLAUDE_BIN`.

The mutation perimeter is a JSON object (bug 008). `allow` is a non-empty list of
path globs, relative to the target, that the run may edit. `deny` is an optional list of
globs it may never edit. `commands` is an optional list of the plain commands it may run,
such as its tests (`"python3 -m pytest"`). It may run each one exactly as written, with
no extra arguments, since extra flags could run other code (`make test --eval=…`). List
each variant it needs.
These are refused as `mutation_perimeter_invalid`:
- any other key;
- an absolute, `~` or `..` glob;
- an entry that is not one line of printable ASCII, single-spaced (a newline would start
  a second command no check sees);
- a command that does not start with a known test runner (`TEST_RUNNERS` in `ready.py`:
  `pytest`, `python3 -m pytest`, `python3 -m unittest`, `npm test`, `npm run test`,
  `yarn test`, `go test`, `cargo test`, `make test`, `mvn test`, `jest`, `vitest`, …). An
  allowlist, since a list of refused programs kept missing ones that run code from stdin
  (`. /dev/stdin`, `python3 -m code`). You approve each command's arguments at `approve`;
- a command with shell syntax, quotes or wildcards, or an argument naming stdin or a
  `/dev/` or `/proc/` path.

`check` records the perimeter in the artifact and pins its hash, so editing it after
approval refuses the launch (`frozen_hash_mismatch`). The hash is part of the goal's
fingerprint, so a changed perimeter counts as new evidence for the repeat-failure stop.

A human then runs `ready.py approve --target T --goal G`. Nothing auto-approves.

## `launch` — one capped command

```
python3 skills/ready/ready.py launch --target T --goal G --host claude|copilot|codex \
  [--budget-usd B] [--credits C] [--jig <abs>/bin/jig]
```

Prints exactly one host command (exit `0`) or a named refusal on stderr (exit `2`).
The command grants the worker its tools from the approved perimeter. A headless worker
with no granted tools can do nothing, and a folder's own settings are ignored where the
host does not trust it.

- **Claude:** `--permission-mode dontAsk` plus `--settings` with `permissions`, so
  nothing prompts and any tool call not allowed is denied.
  - **Allowed:** `Edit`/`Write` on the `allow` globs; `Read`, `Glob`, `Grep`;
    subagents (`Agent`/`Task`, for jig's unattended review); the perimeter's
    `commands` and `./oracle.sh`, exactly; `git add|commit|status|rev-parse|ls-files`
    with arguments; and `git diff`, `git log` and `git branch --show-current` exactly
    (`--output=` would write a file); and `ls`, `pwd` and `mkdir`. `rm`, `mv` and `cp` are
    not granted. A probe (2026-12-20) showed the Edit/Write denies bind them, but the
    `allow` globs do not bound them. `Read`, `Glob` and `Grep` are not limited to the
    folder.
  - **Denied:** `Edit`/`Write` on the `deny` globs, `oracle.sh`, `.servo/**`,
    `.claude/**`, `.github/**`, `.git/**` (nested ones too), the perimeter file, each approved component's
    directory and each judged config; and `git push`.
  - The denies bind the Edit and Write tools only. A granted command (the tests,
    `./oracle.sh`) runs code the worker wrote. So, as on Copilot, the launch pins and the
    gate's own hash checks remain the defence against a rewritten oracle.
  - jig's checker, only with `launch --jig <abs>/bin/jig` (the enabled plugin's own):
    `check --turn` and `status` exactly, `teeth -- <command>` for each perimeter command,
    and `tag` with arguments, each as `<path> …` and `python3 <path> …`. Not `base` or
    `adopt`, which change what jig checks against. The resolved path must be plain
    characters, a file and outside the target (refusal `jig_invalid`). `jig teeth` needs
    a command naming the test file. If `core.hooksPath` points into an `allow` glob,
    `git commit` runs hooks the worker wrote. Without
    `--jig`, the worker hands off under jig's unattended Stop hook. The system prompt
    tells it to amend trailers with `git commit --amend --no-edit --trailer`, since
    `git -c` is not granted.
  - A system prompt (`--append-system-prompt`) tells the worker these limits, and that
    nobody can approve a tool.
  - The grant applies in a folder Claude has never trusted, and project settings, so
    servo's Stop hook, still load (probe, 2026-12-19). jig's plugin loaded with
    `--plugin-dir` fired its Stop hook there too (probes 5-6); a project-enabled one was
    not probed.
- **Copilot:** `--allow-tool write`, `shell(<command>)` for the same commands, git
  subcommands except `git diff` and `git log` (its rules may match by prefix, and
  `--output=` writes a file), and jig commands (`shell(<jig> tag)`), and `--deny-tool 'shell(git push)'`. Copilot has no per-path write rule,
  so `deny` and the protected paths rest on the launch pins and the gate's own hash
  checks there. Copilot's `shell(...)` rules may match by prefix, so a granted command
  may take extra arguments there. Not probed yet.
- **Limits on both hosts:** if the host's matcher ignores output redirection, any granted
  command (a test runner, `./oracle.sh`, a git command) may write its own output to a
  file. On a case-insensitive filesystem (default macOS), whether a deny such
  as `Edit(oracle.sh)` also covers `Oracle.sh` depends on the host and was not probed.
  A program a granted interpreter runs (`python3 src/x.py`) is code the worker can write,
  like a `conftest.py`. The pins and the gate's hash checks cover all of these.

Refusals: no oracle, an approval with no perimeter (`no_perimeter`, e.g. one from
before bug 008), an invalid perimeter, a missing approved component, an unapproved ready artifact,
a dirty tree, a frozen-hash mismatch on `oracle.sh` or a judged component, no
cap (Copilot needs `--credits` of at least 30 plus the 1.005 soft-cap overrun),
an oracle slower than the host hook timeout, an oracle that no longer works or already
passes (`launch` runs it once more; a judged component makes its model calls again), `--bg`, Codex (unless
`--allow-codex`), `spend_ceiling_exhausted`, `spend_ceiling_changed`, `bad_spend_ceiling`
and `repeat_failure`.

Claude: `env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=<id> claude -p … --max-budget-usd B`.
Copilot: the same `env` prefix, `copilot -p … --autopilot --max-autopilot-continues N
--max-ai-credits C --usage-output-file <ledger dir>/usage/<id>.json`. Any plugin's
Stop hook can read `PEGBOARD_UNATTENDED=1` to know no human is attending (the names
are a proposal, kept in `ledger.py`). The Stop hook (`.servo/stop-hook.sh`) is the
only continuation driver, and it gates only runs carrying that signal: in a session a
person is attending it runs nothing and allows the stop.

## Across runs — the run ledger

`launch` appends each run's reservation (the printed cap; on Copilot plus the
overrun) to `<git common dir>/servo/ledger.jsonl`, shared by every worktree
(`SERVO_LEDGER` overrides). The Stop hook adds the run's decision and the spend the
host has logged so far. A run settles at the host's own final total: Copilot's usage
file or `session.shutdown`; Claude's transcript `cost-state` once the run allowed its
stop and the transcript has been quiet for 60s. Servo keeps no price table.

**Unknown spend counts as the full reservation** (or the observed spend, if more)
until it settles. Settle by hand with `ready.py spend record --target T --run R
--usd X` (e.g. `total_cost_usd` from `claude -p --output-format json`, or 0 for a
command that never ran). `ready.py spend status --target T [--goal G]` prints the
ceiling, the charged and remaining budget and every run as JSON.

Ceiling, optional, in `.servo/spend.json` (commit it):
`{"usd": 20, "credits": 1000, "window_days": 7, "goals": {"<goal>": {"usd": 5}}}`.
`launch` lowers the per-run cap to what remains and refuses when nothing usable
remains (Copilot keeps its 31.005-credit floor). The ceiling is pinned at `check`: adding,
changing or removing it afterwards refuses `spend_ceiling_changed` until `check` and
`approve` run again (a run cannot raise its own budget). It is not new evidence for
the repeat-failure stop.

**Repeat-failure stop.** If a goal's last ended run stopped on plateau or cap,
`check` reports `repeat_failure` and `launch` refuses while the goal text, approved
criteria and oracle (the pins) are unchanged: new evidence is required. To relaunch
unchanged, the owner records `ready.py override --target T --goal G --reason "…"`,
then re-runs `check` and `approve`.
