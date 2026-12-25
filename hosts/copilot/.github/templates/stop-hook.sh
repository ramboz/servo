#!/bin/sh
# servo stop hook: the only continuation driver for an unattended run. It gates only
# runs `ready launch` started (the unattended signal in ledger.py); attended: no-op.
# Register as the agent host's Stop hook (timeout >= ledger.gate_timeout() + 10s).
# An approved file changed (bug 012), or one that a Copilot worker may not edit (bug 024) ->
# block, gate not run. Else the gate's exit: 0 pass ->
# allow stop; 1 below threshold, or timeout -> block (keep working); 2 env error -> allow
# stop (never trap a session on a broken oracle). Brakes: K flat turns (plateau), N turns (cap).
# One JSON line per turn to .servo/runs/<session>.jsonl and the run ledger.
set -u
INPUT=$(cat)
TARGET="${CLAUDE_PROJECT_DIR:-$PWD}"
GATE="${SERVO_GATE_PY:-$(dirname "$0")/gate.py}"  # beside the hook: any worktree
export TARGET GATE INPUT PYTHONDONTWRITEBYTECODE=1
export SERVO_STOP_K="${SERVO_STOP_K:-3}" SERVO_STOP_N="${SERVO_STOP_N:-20}"
# -I: import nothing from the repo, where the worker may write
exec python3 -I -B - <<'PY'
import hashlib, json, os, re, subprocess, sys, time, types, uuid
try:
    import fcntl
except ImportError:  # Windows: copies then may not see each other
    fcntl = None
from pathlib import Path

target = Path(os.environ["TARGET"])
# The files that decide the score, as approved: {path: state}, from `ready launch` (bug 012).
APPROVED = json.loads(os.environ.get("SERVO_APPROVED_PINS") or "{}")
book = Path(os.environ["GATE"]).with_name("ledger.py")  # vendored beside the gate
code = book.read_bytes() if book.is_file() else b""
sha = "sha256:" + hashlib.sha256(code).hexdigest()
ledger, changed = None, lambda: [".servo/ledger.py"]
if not APPROVED or str(APPROVED.get(".servo/ledger.py")).startswith(sha):
    changed = lambda: (ledger.changed(target, APPROVED) or (
        ledger.strayed(target) if os.environ.get("SERVO_LAUNCH_FILES") else [])) if APPROVED else []
    if code:  # else an init from before the ledger: keep gating every session
        ledger = types.ModuleType("ledger")  # from these bytes: a cached copy can be forged
        exec(compile(code, str(book), "exec", dont_inherit=True), vars(ledger))
        if os.environ.get(ledger.UNATTENDED_ENV) != "1":
            sys.exit(0)  # a human is attending: never gate or block
K, N = int(os.environ["SERVO_STOP_K"]), int(os.environ["SERVO_STOP_N"])
try:
    event = json.loads(os.environ["INPUT"] or "{}")
except ValueError:
    event = None
event = event if isinstance(event, dict) else {}
if event.get("parentAgentId") or event.get("parent_agent_id"):
    sys.exit(0)  # Copilot also fires agentStop for a subagent: not the run's own stop
sid = event.get("sessionId") or event.get("session_id")  # Copilot native / Claude
log = target / ".servo/runs" / (re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid or "default")) + ".jsonl")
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
    turn, composite, decision, late, edited = map(
        history[-1].get, ("turn", "composite", "decision", "timeout", "changed"))
else:
    run_id = str(uuid.uuid4())
    code, composite, edited = 2, None, changed()
    limit = (ledger.gate_timeout(target) if hasattr(ledger, "gate_timeout") else
             float(os.environ.get("SERVO_GATE_TIMEOUT") or 25))
    env = {"SERVO_CHECK_TIMEOUT": str(limit),  # one check must not give up before the gate does
           **os.environ, "SERVO_GATE_RUN_ID": run_id,
           "SERVO_GATE_RESULT_DIR": str(target / ".servo/gate-runs" / run_id)}
    start = time.monotonic()
    try:
        argv = [sys.executable, "-I", "-B", os.environ["GATE"], str(target), "--json",
                "--timeout", str(limit)]
        if not edited:
            done = subprocess.run(argv, capture_output=True, text=True, env=env)
            code = done.returncode
            composite = json.loads(done.stdout).get("composite")
    except (OSError, ValueError):
        code = 2
    late = limit if code == 2 and limit and time.monotonic() - start >= limit else None
    edited = edited or changed()  # what the oracle runs can write files too
    if edited:
        code, composite, late = 1, None, None
    unapproved = code == 0 and ledger and not APPROVED  # nothing to compare with: no pass
    turn = len(history) + 1
    recent = [h.get("composite") for h in history[-(K - 1):]] + [composite]
    flat = K > 1 and turn >= K and (set(recent) == {None} or (  # never scored: no progress
        None not in recent and max(recent) - min(recent) < 1e-9))
    if code != 1 and not late:
        decision = "pass" if code == 0 and not unapproved else "env_error"
    elif turn >= N:
        decision = "cap"
    elif flat:
        decision = "plateau"
    else:
        decision = "block"
    entry = {"turn": turn, "exit": code, "composite": composite, "decision": decision,
             **({"timeout": late} if late else {}), **({"stop": stop} if stop else {}),
             **({"changed": edited} if edited else {}), **({"unapproved": True} if unapproved else {})}
    print(json.dumps(entry), file=out, flush=True)  # kept even if the host cuts the rest off
    try:  # a launched run: record its decision and host-logged spend (never fatal)
        ledger and ledger.observe(target, event, decision)
    except Exception:
        pass
out.close()
if decision == "block":
    why, fix = ((f"oracle.sh did not finish in {late:g}s: nothing is checked", "any slow step")
                if late else (f"composite {composite} is below threshold", "the failing parts"))
    if edited:
        why, fix = (f"{', '.join(edited)} differs from the approved version, so nothing is checked",
                    "that by putting the approved content back, where you may")
    print(json.dumps({"decision": "block", "reason":
                      f"servo gate: {why} (turn {turn}/{N}). Fix {fix}, then stop again."
                      + getattr(ledger, "time_note", str)()}))  # an older ledger adds nothing
PY
