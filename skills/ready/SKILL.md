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

Deterministic checks: executable `oracle.sh`, at least one approved
component (a spec-oracle that `oracle.sh` runs, whose `checks.json` was approved with
`oracle_overlay.py approve`; its hash is pinned), a finite cap, a clean git tree (tracked files), a valid mutation
perimeter. Judged check: one fresh `claude -p` call (no tools, run from a temp
dir outside the target) scores precision, scope, stop conditions, safety surface and
contradiction. The judge is given the deterministic context (approved components as
the stop condition, cap, perimeter, `--host`) and judges the objective given it, so a
short goal whose stop condition is the oracle is not penalized. A missing, failed or
malformed judge reply is a concern, never `ready` (ADR-0029). Tests override the
binary with `SERVO_READY_CLAUDE_BIN`.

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
an oracle slower than the host hook timeout, `--bg`, and Codex (unless
`--allow-codex`).

Claude: `claude -p … --max-budget-usd B`. Copilot: `copilot -p … --autopilot
--max-autopilot-continues N --max-ai-credits C`. The Stop hook
(`.servo/stop-hook.sh`) is the only continuation driver.
