"""servo run ledger: one append-only JSONL record of unattended runs, across runs,
worktrees and sessions. It backs two rules no host enforces on its own:

- a cumulative spend ceiling (`.servo/spend.json`) across separate runs, and
- the repeat-failure stop: a goal whose last run ended in plateau or cap is not
  relaunched until a pin changes or the owner overrides.

Servo supervises nothing. Entries come from four moments it already owns:
`ready check` appends `judge` before its one paid call and `settle` after it,
`ready launch` appends `launch` (the run id and the reservation, i.e. the printed
cap; `ready start` appends `settle` at 0 when it refuses to run the command), the Stop
hook appends `observe` every turn of a launched run (its decision and the spend the host
has logged so far), and `reconcile` appends `settle` once the host's own final total is
readable. Unknown spend is never zero: a run counts
at its full reservation until settled (or at what was observed, if more).

The default path is `<git common dir>/servo/ledger.jsonl`, shared by every
worktree of a clone and never committed; `SERVO_LEDGER` overrides it.

It also holds what `launch` and the Stop hook must agree on: the gate's time limit, the
approved state of the files that decide the score (bug 012), and the state at launch of the
files that a Copilot worker may not edit (bug 024).
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

# The unattended signal, read by any plugin's Stop hook (jig too). A proposal the owner
# may rename: change it here only.
UNATTENDED_ENV = "PEGBOARD_UNATTENDED"
RUN_ID_ENV = "PEGBOARD_RUN_ID"
LEDGER_ENV = "SERVO_LEDGER"
FILES_ENV = "SERVO_LAUNCH_FILES"  # the hash of the record that `record_files` wrote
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


# In the folders that no worker may edit (`.servo/`, each approved component's), every file
# counts as code but these. A judge's own freeze covers the data that it reads.
DATA = (".md", ".txt", ".json", ".jsonl", ".log", ".png", ".jpg", ".jpeg", ".gif", ".svg",
        ".html", ".css", ".pdf", ".csv", ".yml", ".yaml", ".toml")
# What a run writes there itself (see `changed` for the first), and installed packages.
NOT_CODE = {"__pycache__", "runs", "gate-runs", "ready", "shots", "node_modules", "venv", ".venv"}


def _is_code(name: str) -> bool:
    name = name.lower()  # as a Mac's file system compares names
    return name == "package.json" or not name.startswith(".") and not name.endswith(DATA)


def _there(path) -> bool:
    """Whether anything is at the path. `lexists` also says no when it is not allowed to look,
    though the file may still open (an ACL on macOS)."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        pass
    return True


def _state(root: Path, rel: str):
    """A file's hash, and where it really is if a link leads there: Python looks for imports
    beside the real file. None only for a missing file: one that cannot be read, or whose link
    cannot, says so, since a check may still load it."""
    path = root / rel
    if not _there(path):
        return None
    try:
        digest = "folder" if path.is_dir() else "no file" if not path.is_file() else (
            "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest())
    except OSError:
        digest = "unreadable"
    try:  # not resolve(): before 3.13 it raises RuntimeError on a link to itself (bug 013)
        real = Path(os.path.realpath(path))
    except OSError:  # before 3.13, on a link that opens but cannot be read (macOS)
        return f"{digest} at an unreadable link"
    return digest if real == path else f"{digest} at {os.path.relpath(real, root)}"


def _folders(root: Path, names) -> set:
    """The folders of these files, less the root and the hosts' own (no check loads code there)."""
    return {(root / rel).parent for rel in names
            if Path(rel).parts[0] not in (".claude", ".github")} - {root}


def approved_state(target: Path, names) -> dict:
    """{path: state} of the named files, missing ones too, and of all code in their folders,
    since a check may load what lies beside it. Called with the paths it returned, it finds
    the same files again if nothing changed."""
    root = Path(target).resolve()
    found = {root / rel for rel in names}

    def unlisted(error):  # a file in it can still be loaded by name
        if _there(error.filename):
            found.add(Path(error.filename))

    for top in _folders(root, names):
        for folder, folders, files in os.walk(top, onerror=unlisted):
            here = Path(folder)
            folders[:] = [f for f in folders if f not in NOT_CODE]
            found |= {here / f for f in folders if os.path.islink(here / f)}  # not walked
            found |= {here / f for f in files if _is_code(f)}
    return {p.relative_to(root).as_posix(): _state(root, p.relative_to(root)) for p in found}


def changed(target: Path, approved: dict) -> list:
    """The paths whose state is not the approved one, new code beside them included. Cached
    bytecode is removed first, since it can be forged; if that fails it counts as well. So does
    any failure to compare: a hook that crashes neither blocks nor records the stop (bug 013)."""
    try:
        root = Path(target).resolve()
        caches = [folder / "__pycache__" for folder in _folders(root, approved)]
        for cache in caches:
            shutil.rmtree(cache, ignore_errors=True)
        now = approved_state(root, approved)
        return sorted([c.relative_to(root).as_posix() for c in caches if _there(c)]
                      + [rel for rel in now if rel not in approved or now[rel] != approved[rel]])
    except Exception as error:
        return [f"files that cannot be compared ({error})"]


def git_output(root: Path, *args) -> str:
    """What git prints. It runs no command that the repository's config names."""
    done = subprocess.run(["git", "--no-replace-objects", "-c", "core.fsmonitor=false", "-C",
                           str(root), *args], capture_output=True, check=True)
    return os.fsdecode(done.stdout)


def _own_state(path) -> str:
    """What is at the path itself: a link counts as a link, whatever it leads to."""
    try:
        if os.path.islink(path):
            return f"link to {os.readlink(path)}"
        if not os.path.isfile(path):
            return "no file"
        run = " executable" if os.lstat(path).st_mode & 0o100 else ""
        return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest() + run
    except OSError:
        return "unreadable"


def file_states(root: Path, names) -> dict:
    """What is at each name. A disk that ignores case also finds a file that was renamed from
    `test_a.py` to `TEST_A.py`, and any disk finds one through a folder that became a link. So
    look in the folders' lists: another spelling is another state, and nothing is behind a link."""
    @functools.lru_cache(None)
    def listed(folder):
        try:
            found = [(unicodedata.normalize("NFC", n), n) for n in os.listdir(folder)]
        except OSError:
            found = []
        return {**{n.casefold(): own for n, own in found}, **dict(found),
                **{own: own for _, own in found}}

    @functools.lru_cache(None)
    def find(name):
        folder, _, last = name.rpartition("/")
        at = find(folder) if folder else str(root)
        if at is None or folder and os.path.islink(at):
            return None
        composed = unicodedata.normalize("NFC", last)
        own = next((listed(at)[n] for n in (last, composed, composed.casefold())
                    if n in listed(at)), None)
        return own and f"{at}/{own}"

    states = {}
    for name in names:
        plain = name.rstrip("/")  # git ends a repository inside this one with a slash
        at = find(plain)
        states[name] = at and _own_state(at)
        spelled = at and unicodedata.normalize("NFC", at[len(str(root)) + 1:])
        if at and spelled != unicodedata.normalize("NFC", plain):
            states[name] += f" at {spelled}"
    return states


def _files_record(target: Path, run_id: str) -> Path:
    return ledger_path(target).parent / "launch" / f"{run_id}.json"


def claim_start(target: Path, run_id: str) -> bool:
    """Whether this is the first start of the run's command, of any number at once."""
    mark = _files_record(target, run_id).with_suffix(".started")
    mark.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(str(mark), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
    except FileExistsError:
        return False
    return True


def record_files(target: Path, run_id: str, root: Path, head: str, files: dict) -> str:
    """Write down, before a run, the files that it must leave as they are, and return the
    record's hash for its environment. The ledger is among them as it is now, with the line of
    this run's own launch, which must be in it: other runs add to it."""
    book = ledger_path(target).read_bytes()
    branch = git_output(root, "rev-parse", "--symbolic-full-name", "HEAD").strip()
    record = _files_record(target, run_id)
    record.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"root": str(root), "head": head, "branch": branch, "files": files,
                       "ledger": [len(book), hashlib.sha256(book).hexdigest()]},
                      sort_keys=True).encode()
    record.write_bytes(text)
    return "sha256:" + hashlib.sha256(text).hexdigest()


def strayed(target: Path) -> list:
    """The files outside the run's perimeter that changed or are gone since launch: in the folder,
    in a commit, or in what the next commit would hold. A Copilot worker could move one away, or
    a program it runs could. Files that are new do not count, since a test run leaves some. Any
    failure to compare counts."""
    want, run_id = os.environ.get(FILES_ENV), os.environ.get(RUN_ID_ENV)
    if not want:
        return []
    try:
        record = _files_record(target, run_id)
        text = record.read_bytes() if record.is_file() else b""
        if "sha256:" + hashlib.sha256(text).hexdigest() != want:
            return ["the record of what was there at launch"]
        data = json.loads(text)
        root, head, files = data["root"], data["head"], data["files"]
        top = git_output(target, "rev-parse", "--show-toplevel").rstrip("\n")
        if not os.path.samefile(top, root):  # not where `ready start` ran: a copy, or a link
            return ["the folder (this run was launched for another one)"]
        now = file_states(root, files)
        found = {name for name in files if now[name] != files[name]}
        # The folder's own check does not ask git, where a file can be marked as unchanged.
        options = ("-r", "-z", "--no-renames", "--ignore-submodules=none", "--name-only",
                   "--diff-filter=a")
        if data["branch"] != "HEAD" and not git_output(root, "for-each-ref", data["branch"]):
            return ["the branch of this run (it is gone)"]
        for args in (("diff-index", "--cached", *options, head, "--"),  # `--`: a file named HEAD
                     *(("diff-tree", *options, head, tip, "--")
                       for tip in ("HEAD", data["branch"]))):
            found |= {*files} & {*git_output(root, *args).split("\0")}
        found = sorted(found)
        size, start = data["ledger"]
        book = ledger_path(target)
        kept = book.read_bytes()[:size] if book.is_file() else b""
        if hashlib.sha256(kept).hexdigest() != start:
            found.append("the run ledger")
        return found if len(found) <= 10 else [*found[:10], f"{len(found) - 10} more files"]
    except Exception as error:
        return [f"files that cannot be compared ({error})"]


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


# ---------------------------------------------------------------- the time limit (spec 053)

def count(number, unit: str) -> str:
    return f"{number} {unit}{'' if number == 1 else 's'}"


# How `ready launch` starts Claude, up to the prompt: the limit is in the words themselves.
_LIMITED = re.compile(r"g?timeout -s INT -k \d+ (\d+) claude -p ")


def _process(pid: int) -> tuple:
    """(parent, seconds since it started, command line). One `-o` per column: on macOS the text
    after a `=` is the header, commas included. `etime` is `[[days-]hours:]minutes:seconds`."""
    out = subprocess.run(["ps", "-ww", "-o", "ppid=", "-o", "etime=", "-o", "args=",
                          "-p", str(pid)], capture_output=True, text=True, errors="replace",
                         timeout=2).stdout
    parent, elapsed, args = out.split("\n", 1)[0].split(None, 2)
    days, _, clock = elapsed.rpartition("-")
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return int(parent), int(days or 0) * 86400 + seconds, args


def time_left():
    """Whole seconds until `timeout` ends the Claude run that this process belongs to, or None if
    that is not known. Nothing is stored: the run's own `timeout` is above this process, so runs
    never mix, and nothing in the target can change the answer. Claude, the process below it,
    started when the limit did; `timeout` itself may be an older shell that became it."""
    try:
        pid, age = os.getpid(), None
        while pid > 0:
            parent, seconds, args = _process(pid)
            limit = _LIMITED.match(args)
            if limit and age is not None:
                return max(0, int(limit[1]) - age)
            pid, age = parent, seconds
    except Exception:  # no `ps`, or one that answers otherwise: never a reason to fail
        pass
    return None


def time_said():
    """The time left in words, whole minutes from 60 seconds up, or None."""
    left = time_left()
    if left is None:
        return None
    return (count(left // 60, "minute") if left >= 60 else count(left, "second")) + " left"


def time_note() -> str:
    """What the Stop hook adds when it blocks: a sentence, or nothing."""
    said = time_said()
    return f" {said}." if said else ""


if __name__ == "__main__":  # the one command a Claude worker has for this (ready.TIME_LEFT)
    print(time_said() or "The time left is unknown")
