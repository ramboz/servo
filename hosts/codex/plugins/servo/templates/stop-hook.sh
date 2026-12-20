#!/bin/sh
# servo stop hook: the only continuation driver for an unattended run. It gates only
# runs `ready launch` started (the unattended signal in ledger.py); attended: no-op.
# Register as the agent host's Stop hook (timeout >= SERVO_GATE_TIMEOUT + 5s).
# Gate exit: 0 pass -> allow stop; 1 below threshold -> block (keep working);
# 2 env error -> allow stop (fail open: never trap a session on a broken oracle).
# Brakes: block at most until K flat turns (plateau) or N turns (cap).
# One JSON line per turn to .servo/runs/<session>.jsonl and the run ledger.
set -u
INPUT=$(cat)
TARGET="${CLAUDE_PROJECT_DIR:-$PWD}"
GATE="${SERVO_GATE_PY:-$(dirname "$0")/gate.py}"  # beside the hook: any worktree
export TARGET GATE INPUT PYTHONDONTWRITEBYTECODE=1
export SERVO_STOP_K="${SERVO_STOP_K:-3}" SERVO_STOP_N="${SERVO_STOP_N:-20}"
export SERVO_GATE_TIMEOUT="${SERVO_GATE_TIMEOUT:-25}"
exec python3 - <<'PY'
import json, os, re, subprocess, sys, uuid
try:
    import fcntl
except ImportError:  # no POSIX locks (Windows): copies then may not see each other
    fcntl = None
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
    event = None
event = event if isinstance(event, dict) else {}
if event.get("parentAgentId") or event.get("parent_agent_id"):
    sys.exit(0)  # Copilot also fires agentStop for a subagent: not the run's own stop
sid = event.get("sessionId") or event.get("session_id")  # Copilot native / Claude
session = re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid or "default"))
log = target / ".servo/runs" / (session + ".jsonl")
log.parent.mkdir(parents=True, exist_ok=True)
_ = (log.parent / ".gitignore").exists() or (log.parent / ".gitignore").write_text("*\n")  # bug 010
# Copilot runs every registration (.claude/settings.json, .github/hooks) for one stop and
# logs that stop once: a second copy repeats the first one's decision, nothing more (W18).
stop = ledger.stop_id(event) if ledger and hasattr(ledger, "stop_id") else None
out = log.open("a")
if fcntl:
    fcntl.flock(out, fcntl.LOCK_EX)  # copies that run at once take turns
history = []
for line in log.read_text().splitlines():
    try:
        history.append(json.loads(line))
    except ValueError:
        pass

if stop and history and history[-1].get("stop") == stop:
    last = history[-1]
    turn, composite, decision = last.get("turn"), last.get("composite"), last.get("decision")
else:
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
    flat = K > 1 and turn >= K and (set(recent) == {None} or (  # never scored: no progress
        None not in recent and max(recent) - min(recent) < 1e-9))
    if code != 1:
        decision = "pass" if code == 0 else "env_error"
    elif turn >= N:
        decision = "cap"
    elif flat:
        decision = "plateau"
    else:
        decision = "block"
    entry = {"turn": turn, "exit": code, "composite": composite, "decision": decision}
    out.write(json.dumps({**entry, "stop": stop} if stop else entry) + "\n")
    out.flush()
    try:  # a launched run: record its decision and host-logged spend (never fatal)
        ledger and ledger.observe(target, event, decision)
    except Exception:
        pass
out.close()
if decision == "block":
    print(json.dumps({"decision": "block", "reason": (
        "servo gate: composite {} is below threshold (turn {}/{}). Fix the "
        "failing components, then stop again.").format(composite, turn, N)}))
PY
