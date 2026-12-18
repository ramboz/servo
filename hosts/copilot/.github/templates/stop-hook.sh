#!/bin/sh
# servo stop hook: the only continuation driver for an unattended run. It gates only
# runs `ready launch` started (the unattended signal in ledger.py); attended: no-op.
# Register as the agent host's Stop hook (timeout >= SERVO_GATE_TIMEOUT + 5s).
# Gate exit: 0 pass -> allow stop; 1 below threshold -> block (keep working);
# 2 env error -> allow stop (fail open: never trap a session on a broken oracle).
# Brakes: K flat turns (plateau) or N turns (cap). Logs: .servo/runs/, run ledger.
# Arg: the host it is registered for (claude|copilot); see the stand-down below.
set -u
INPUT=$(cat)
TARGET="${CLAUDE_PROJECT_DIR:-$PWD}"
GATE="${SERVO_GATE_PY:-$(dirname "$0")/gate.py}"  # beside the hook: any worktree
export TARGET GATE INPUT PYTHONDONTWRITEBYTECODE=1 SERVO_HOOK_HOST="${1:-}"
export SERVO_STOP_K="${SERVO_STOP_K:-3}" SERVO_STOP_N="${SERVO_STOP_N:-20}"
export SERVO_GATE_TIMEOUT="${SERVO_GATE_TIMEOUT:-25}"
exec python3 - <<'PY'
import json, os, re, subprocess, sys, uuid
from pathlib import Path

target = Path(os.environ["TARGET"])
try:  # ledger.py, vendored beside the gate, owns the signal's name
    sys.path.insert(0, str(Path(os.environ["GATE"]).parent))
    import ledger
    if os.environ.get(ledger.UNATTENDED_ENV) != "1":
        sys.exit(0)  # a human is attending: never gate or block
except ImportError:
    ledger = None  # an init from before the ledger: keep gating every session
K, N = int(os.environ["SERVO_STOP_K"]), int(os.environ["SERVO_STOP_N"])
try:
    event = json.loads(os.environ["INPUT"] or "{}")
except ValueError:
    event = {}
event = event if isinstance(event, dict) else {}
if os.environ["SERVO_HOOK_HOST"] == "claude" and not event.get("transcript_path"):
    sys.exit(0)  # Copilot also runs Claude's entry: its own agentStop copy acts instead
sid = event.get("session_id") or event.get("sessionId") or "default"  # Copilot: camelCase
session = re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid))
log = target / ".servo/runs" / (session + ".jsonl")
log.parent.mkdir(parents=True, exist_ok=True)
history = []
if log.exists():
    for line in log.read_text().splitlines():
        try:
            history.append(json.loads(line))
        except ValueError:
            pass
run_id = str(uuid.uuid4())
env = {**os.environ, "SERVO_GATE_RUN_ID": run_id,
       "SERVO_GATE_RESULT_DIR": str(target / ".servo/gate-runs" / run_id)}
code, composite = 2, None
try:
    done = subprocess.run(
        [sys.executable, os.environ["GATE"], str(target), "--json",
         "--timeout", os.environ["SERVO_GATE_TIMEOUT"]],
        capture_output=True, text=True, env=env)
    code = done.returncode
    composite = json.loads(done.stdout).get("composite")
except (OSError, ValueError):
    code = 2

turn = len(history) + 1
recent = [h.get("composite") for h in history[-(K - 1):]] + [composite]
flat = (K > 1 and turn >= K and None not in recent
        and max(recent) - min(recent) < 1e-9)
if code != 1:
    decision = "pass" if code == 0 else "env_error"
elif turn >= N:
    decision = "cap"
elif flat:
    decision = "plateau"
else:
    decision = "block"

with log.open("a") as out:
    out.write(json.dumps({"turn": turn, "exit": code, "composite": composite,
                          "decision": decision}) + "\n")
try:  # a launched run: record its decision and host-logged spend (never fatal)
    ledger and ledger.observe(target, event, decision)
except Exception:
    pass
if decision == "block":
    print(json.dumps({"decision": "block", "reason": (
        "servo gate: composite {} is below threshold (turn {}/{}). Fix the "
        "failing components, then stop again.").format(composite, turn, N)}))
PY
