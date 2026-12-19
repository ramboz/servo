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
`1` needs_tightening, `2` unsafe_for_autonomy or a missing prerequisite. `init` makes git
ignore this file, so a new worktree or clone does not have it: run `check` and `approve`
where the run will start, or commit the approved file with `git add -f`.

The brief is `--prompt`, `--brief-file`, `.servo/goals/G.md`, or a jig v3 slice:
`--slice docs/specs/NNN-name/slice-MM-x.md` (`--goal` defaults to `NNN-MM`). The slice
must say `status: ready`; its body becomes the objective, prefixed with its id, the advice to
follow jig's `build` skill and the `Jig-Spec: NNN-MM` trailer to commit with, and its hash is
pinned. servo reads the file only; it never imports jig. A Claude worker has the skill only if
the project's `.claude/settings.json` enables the jig plugin.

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
binary with `SERVO_READY_CLAUDE_BIN`. `check` prints what the call cost and records it in the
run ledger, so it counts towards the ceiling. The call is capped at $1; a cost the host did
not report counts as that $1 until `spend record` settles it.

A human then runs `ready.py approve --target T --goal G`. Nothing auto-approves.

## `launch` — one capped command

```
python3 skills/ready/ready.py launch --target T --goal G --host claude|copilot|codex \
  [--budget-usd B] [--credits C]
```

Prints exactly one host command (exit `0`) or a named refusal on stderr (exit `2`).
Refusals: no oracle, a missing approved component, an unapproved ready artifact,
a dirty tree, a frozen-hash mismatch on `oracle.sh` or a judged component, no
cap (Copilot needs `--credits` of at least 30 plus the 1.005 soft-cap overrun),
an oracle slower than the limit the Stop hook gives it, a registered hook timeout too short
for that limit (`hook_timeout_too_short`), hook files from an older servo
(`stale_stop_hook`), an oracle that no longer works or already passes (`launch` runs it once
more; a judged component makes its model calls again), `--bg`, Codex (unless
`--allow-codex`), `spend_ceiling_exhausted`, `spend_ceiling_changed`, `bad_spend_ceiling`
and `repeat_failure`. For Claude also `no_launch_policy`, `bad_launch_policy` and
`no_timeout_command`; `launch_policy_changed` for every host (see "What a Claude worker may do").

Claude: `env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=<id> timeout … claude -p … --max-budget-usd B …`.
Copilot: the same `env` prefix, `copilot -p … --autopilot --max-autopilot-continues N
--max-ai-credits C --usage-output-file <ledger dir>/usage/<id>.json`. Any plugin's
Stop hook can read `PEGBOARD_UNATTENDED=1` to know no human is attending (the names
are a proposal, kept in `ledger.py`). The Stop hook (`.servo/stop-hook.sh`) is the
only continuation driver, and it gates only runs carrying that signal: in a session a
person is attending it runs nothing and allows the stop.

**What a Claude worker may do.** The printed command is complete: run it exactly as printed.
The owner commits `.servo/launch.json` (`init` writes this one if there is none):

```json
{"allowed_commands": ["python3", "git add", "git commit", "git status", "git diff", "git log"],
 "timeout_minutes": 40}
```

- *Permissions:* file edits are accepted, and so are shell commands that start with an entry.
  Claude itself also allows simple commands that read, and `mkdir`, `touch`, `rm`, `rmdir`,
  `mv`, `cp` and `sed` on files inside the target.
  Entries are plain words, such as `npm test`. `git push` is always denied. `launch` adds a
  short note after the approved objective that tells the worker these rules. This keeps a run
  on track; it is no sandbox, because an allowed `python3` can run anything. Claude also
  refuses edits under `.claude/`, except in `.claude/worktrees/`.
- *Time limit:* after `timeout_minutes` (a week at most) the run is interrupted, and killed 60 seconds later if
  it is still there. The exit code is 124 for an interrupted run and 137 for a killed one. It
  needs `timeout` or `gtimeout` (GNU coreutils). stdout is one JSON object
  (`--output-format json`) with `total_cost_usd`.
- *Dispatchers:* the printed command spans several lines, because the objective does. Give all
  of stdout to a shell. To stop a run early, send TERM or INT, never KILL: `timeout` cannot
  pass KILL on, so Claude would keep running, with no time limit.
- *Isolation:* the worker loads the project's settings, plugins and instructions, and none of
  the user's: no personal plugins, MCP servers, claude.ai connectors, auto-memory, `CLAUDE.md`
  or rules. `--strict-mcp-config` also leaves out MCP servers from the project's `.mcp.json` and
  its plugins. So enable a plugin the worker needs in the project's `.claude/settings.json`.
  Settings kept only in the user's own file do not reach it, such as a cloud provider's
  credentials: put those in the environment of the dispatcher.
- *Approval:* the file is pinned at `check`. Adding, changing or removing it afterwards
  refuses `launch_policy_changed` until `check` and `approve` run again. It is not new
  evidence for the repeat-failure stop.

**Gate time limit.** The Stop hook gives each gate run 25 seconds, or what the repo sets as
`"gate_timeout_seconds"` in `.servo/install.json` (`SERVO_GATE_TIMEOUT` overrides both). A
gate that runs out of time blocks the stop, like a failing score, and the plateau and turn
brakes still end the run. Any other environment error still allows the stop. The host's
own hook timeout must be at least 10 seconds longer, or its cut-off would let the run stop
unchecked: `init` registers 600, and `launch` refuses a shorter one. A target set up before
this has 30 there and needs two changes: set 600 in `.claude/settings.json` (`timeout`) and
`.github/hooks/servo-stop.json` (`timeoutSec`), and copy the plugin's
`templates/stop-hook.sh` and `skills/ready/ledger.py` over the copies in `.servo/`. `launch`
refuses the old copies (`stale_stop_hook`). A check with its own `timeout` in `checks.json`
still reports an environment error when it runs out.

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
ceiling, the charged and remaining budget, every run and every judge call as JSON.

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
