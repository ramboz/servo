"""servo run ledger: one append-only JSONL record of unattended runs, across runs,
worktrees and sessions. It backs two rules no host enforces on its own:

- a cumulative spend ceiling (`.servo/spend.json`) across separate runs, and
- the repeat-failure stop: a goal whose last run ended in plateau or cap is not
  relaunched until a pin changes or the owner overrides.

Servo supervises nothing. Entries come from four moments it already owns:
`ready check` appends `judge` before its one paid call and `settle` after it,
`ready launch` appends `launch` (the run id and the reservation, i.e. the printed
cap), the Stop hook appends `observe` every turn of a launched run (its decision
and the spend the host has logged so far), and `reconcile` appends `settle` once
the host's own final total is readable. Unknown spend is never zero: a run counts
at its full reservation until settled (or at what was observed, if more).

The default path is `<git common dir>/servo/ledger.jsonl`, shared by every
worktree of a clone and never committed; `SERVO_LEDGER` overrides it.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# The unattended signal, read by any plugin's Stop hook (jig too). A proposal the owner
# may rename: change it here only.
UNATTENDED_ENV = "PEGBOARD_UNATTENDED"
RUN_ID_ENV = "PEGBOARD_RUN_ID"
LEDGER_ENV = "SERVO_LEDGER"
# A Claude transcript is read as final only this long after the last allowed stop, so
# the cost of the final turn, logged after the hook, is in it.
SETTLE_QUIET_SECONDS = 60
GATE_TIMEOUT_ENV = "SERVO_GATE_TIMEOUT"
GATE_TIMEOUT_DEFAULT = 25  # fits the 30s hook timeout that older inits registered
FAILED_ENDS = ("plateau", "cap")
NANO = 1e9


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gate_timeout(target: Path) -> float:
    """Seconds the Stop hook gives one gate run: the environment, then the repo's own
    `gate_timeout_seconds` in `.servo/install.json`, then 25. 0 means no limit."""
    try:
        repo = json.loads((Path(target) / ".servo/install.json").read_text())
    except (OSError, ValueError):
        repo = None
    for value in (os.environ.get(GATE_TIMEOUT_ENV),
                  repo.get("gate_timeout_seconds") if isinstance(repo, dict) else None):
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            continue
        if 0 <= seconds < float("inf"):
            return int(seconds) if seconds == int(seconds) else seconds
    return GATE_TIMEOUT_DEFAULT


def ledger_path(target: Path) -> Path:
    override = os.environ.get(LEDGER_ENV)
    if override:
        return Path(override)
    try:
        out = subprocess.run(["git", "-C", str(target), "rev-parse", "--git-common-dir"],
                             capture_output=True, text=True)
    except OSError:
        out = None
    if out is not None and out.returncode == 0 and out.stdout.strip():
        common = Path(out.stdout.strip())
        common = common if common.is_absolute() else Path(target) / common
        return common / "servo" / "ledger.jsonl"
    return Path(target) / ".servo" / "ledger.jsonl"


def append(path: Path, entry: dict) -> None:
    """One whole line per write, in append mode: concurrent writers never interleave."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": now_iso(), **entry}, sort_keys=True) + "\n"
    fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, line.encode())
    finally:
        os.close(fd)


def read(path: Path) -> list:
    try:
        text = path.read_text()
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # a torn line never voids the rest
        if isinstance(entry, dict):
            out.append(entry)
    return out


def _num(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def runs(entries: list) -> dict:
    """run_id -> the launch fields plus what the hook and settlement added. A `judge` entry
    is the readiness judge's one paid call: it is charged like a run, but never launched."""
    out = {}
    for e in entries:
        rid, kind = e.get("run_id"), e.get("kind")
        if kind in ("launch", "judge") and rid:
            out[rid] = {**e, "observed": None, "settled": None, "end": None, "logs": [],
                        "last_stop": None}
            continue
        run = out.get(rid)
        if run is None:
            continue
        if kind == "observe":
            spent = _num(e.get("spent"))
            if spent is not None:
                run["observed"] = max(run["observed"] or 0.0, spent)
            if e.get("log") and e["log"] not in run["logs"]:
                run["logs"].append(e["log"])
            if e.get("decision") not in (None, "block"):
                run["end"], run["last_stop"] = e["decision"], e.get("at")
        elif kind == "settle" and _num(e.get("spent")) is not None:
            run["settled"] = _num(e["spent"])
    return out


def charge(run: dict) -> float:
    """What a run counts against the ceiling. Unknown spend counts as the full reservation."""
    if run.get("settled") is not None:
        return run["settled"]
    return max(_num(run.get("reserved")) or 0.0, run.get("observed") or 0.0)


def _since(window_days):
    days = _num(window_days)
    if not days:
        return None
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def remaining(entries: list, ceiling: dict, unit: str, goal: str):
    """Budget left in `unit` under the project ceiling and the goal's own, or None if
    neither declares one. Runs launched before the rolling window do not count."""
    since = _since(ceiling.get("window_days"))
    live = [r for r in runs(entries).values()
            if r.get("unit") == unit and (since is None or str(r.get("at", "")) >= since)]
    left = []
    project = _num(ceiling.get(unit))
    if project is not None:
        left.append(project - sum(charge(r) for r in live))
    goal_cap = _num(((ceiling.get("goals") or {}).get(goal) or {}).get(unit))
    if goal_cap is not None:
        left.append(goal_cap - sum(charge(r) for r in live if r.get("goal") == goal))
    return min(left) if left else None


# ---------------------------------------------------------------- reading host logs

def host_log(event: dict):
    """The host's own session log for a Stop-hook event: Claude passes its transcript;
    Copilot's is found from the session id under $COPILOT_HOME."""
    path = event.get("transcript_path") or event.get("transcriptPath")
    if path:
        return str(path)
    sid = event.get("sessionId") or event.get("session_id")
    if not sid:
        return None
    home = Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot")
    log = home / "session-state" / str(sid) / "events.jsonl"
    return str(log) if log.is_file() else None


def stop_id(event: dict, tail_bytes: int = 65536):
    """The host's own id for this stop, or None. Copilot logs one `hook.start` for each
    agentStop and then runs every registered copy of the hook (W18: the one in
    `.claude/settings.json` and the one in `.github/hooks/`), so the copies can tell they
    answer the same stop. Claude Code logs no such event: None, and every run gates."""
    log = host_log(event)
    if not log:
        return None
    try:
        with open(log, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - tail_bytes))
            tail = fh.read().decode(errors="replace")
    except OSError:
        return None
    for line in reversed(tail.splitlines()):
        if "agentStop" not in line:
            continue
        try:
            entry = json.loads(line)
            data = entry.get("data") or {}
        except (ValueError, AttributeError):
            continue
        if data.get("hookType") != "agentStop":
            continue
        # Only a stop still open names this one: the newest agentStop event must be its
        # start. An ended or missing one would replay an old decision and skip the gate.
        if entry.get("type") == "hook.start" and data.get("hookInvocationId"):
            return str(data["hookInvocationId"])
        return None
    return None


def observed_spend(log):
    """(spent so far, final?) from a host log, or (None, False). Claude: the running
    `cost-state.totalCostUSD`. Copilot: credits, final once `session.shutdown` is logged.
    Host-recorded totals only: servo keeps no price table."""
    try:
        lines = Path(log).read_text(errors="replace").splitlines()
    except (OSError, TypeError):
        return None, False
    usd = credits_total = credits_sum = None
    final = False
    for line in lines:
        if "cost-state" not in line and "Aiu" not in line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        kind, data = e.get("type"), e.get("data") or {}
        if kind == "cost-state" and _num(e.get("totalCostUSD")) is not None:
            usd = max(usd or 0.0, _num(e["totalCostUSD"]))
        elif kind in ("session.shutdown", "session.usage_checkpoint"):
            nano = _num(data.get("totalNanoAiu"))
            if nano is not None:
                credits_total = max(credits_total or 0.0, nano / NANO)
                final = final or kind == "session.shutdown"
        elif kind == "session.usage_record":
            nano = _num(((data.get("usage") or {}).get("copilotUsage") or {}).get("totalNanoAiu"))
            if nano is not None:
                credits_sum = (credits_sum or 0.0) + nano / NANO
    if usd is not None:
        return usd, False
    vals = [v for v in (credits_total, credits_sum) if v is not None]
    return (max(vals), final) if vals else (None, False)


def observe(target: Path, event: dict, decision: str) -> None:
    """Called by the Stop hook every turn. Writes only for a run `ready launch` started."""
    rid = os.environ.get(RUN_ID_ENV)
    if not rid:
        return
    log = host_log(event)
    spent, _ = observed_spend(log) if log else (None, False)
    append(ledger_path(target), {
        "kind": "observe", "run_id": rid, "decision": decision, "log": log, "spent": spent,
        "session_id": event.get("session_id") or event.get("sessionId")})


def _final_spend(run: dict, now: float):
    usage = run.get("usage_file")
    if usage:
        try:
            nano = _num(json.loads(Path(usage).read_text()).get("totalNanoAiu"))
        except (OSError, ValueError, AttributeError):
            nano = None
        if nano is not None:
            return nano / NANO, "copilot_usage_file"
    for log in run["logs"]:
        spent, final = observed_spend(log)
        if spent is None:
            continue
        if run.get("host") == "copilot" and final:
            return spent, "copilot_session_log"
        if run.get("host") == "claude" and run["end"]:
            try:
                quiet = now - os.path.getmtime(log) >= SETTLE_QUIET_SECONDS
            except OSError:
                quiet = False
            if quiet:
                return spent, "claude_transcript"
    return None, None


def reconcile(path: Path, now=None) -> list:
    """Settle every run whose host has logged a final total; return the entries."""
    now = time.time() if now is None else now
    entries = read(path)
    for rid, run in runs(entries).items():
        if run["settled"] is not None or not run.get("unit"):
            continue
        spent, source = _final_spend(run, now)
        if spent is not None:
            entry = {"kind": "settle", "run_id": rid, "spent": spent, "source": source}
            append(path, entry)
            entries.append(entry)
    return entries


def repeat_failure(entries: list, goal: str, fingerprint: str):
    """The goal's most recently ended run, if it ended in plateau or cap under these same
    pins and the owner has not overridden that failure since. A changed pin (new evidence)
    releases it too."""
    launched, last, overridden_at = {}, None, -1
    for i, e in enumerate(entries):
        kind, rid = e.get("kind"), e.get("run_id")
        if kind == "launch" and e.get("goal") == goal:
            launched[rid] = e
        elif kind == "observe" and rid in launched and e.get("decision") not in (None, "block"):
            last = (i, rid, e["decision"])
        elif kind == "override" and e.get("goal") == goal and e.get("fingerprint") == fingerprint:
            overridden_at = i
    if last is None or last[2] not in FAILED_ENDS or overridden_at > last[0]:
        return None
    if launched[last[1]].get("fingerprint") != fingerprint:
        return None
    return {"run_id": last[1], "decision": last[2]}
