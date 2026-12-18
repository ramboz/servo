"""Tests for ledger.py: the durable run ledger behind the spend ceiling and repeat-failure stop."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402


@pytest.fixture
def book(tmp_path, monkeypatch):
    path = tmp_path / "ledger.jsonl"
    monkeypatch.setenv(ledger.LEDGER_ENV, str(path))
    return path


def launch(path, run_id, cap, unit="usd", goal="g", host="claude", fp="f1", **extra):
    ledger.append(path, {"kind": "launch", "run_id": run_id, "goal": goal, "host": host,
                         "unit": unit, "reserved": cap, "fingerprint": fp, **extra})


def test_ledger_defaults_to_the_git_common_dir_shared_by_worktrees(tmp_path, monkeypatch):
    monkeypatch.delenv(ledger.LEDGER_ENV, raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "x"], check=True)
    subprocess.run([*git, "worktree", "add", "-q", str(tmp_path / "wt")], check=True)
    main = ledger.ledger_path(repo)
    assert main == ledger.ledger_path(tmp_path / "wt")
    assert main.resolve() == (repo / ".git/servo/ledger.jsonl").resolve()


def test_ledger_without_git_lives_in_dot_servo(tmp_path, monkeypatch):
    monkeypatch.delenv(ledger.LEDGER_ENV, raising=False)
    assert ledger.ledger_path(tmp_path) == tmp_path / ".servo/ledger.jsonl"


def test_append_only_and_skips_torn_lines(book):
    launch(book, "r1", 2.0)
    with book.open("a") as fh:
        fh.write("{torn\n")
    launch(book, "r2", 3.0)
    assert [e["run_id"] for e in ledger.read(book)] == ["r1", "r2"]


def test_unknown_spend_counts_the_full_reservation(book):
    launch(book, "r1", 2.0)
    runs = ledger.runs(ledger.read(book))
    assert ledger.charge(runs["r1"]) == 2.0 and runs["r1"]["settled"] is None


def test_observed_spend_above_the_reservation_counts(book):
    launch(book, "r1", 30.0, unit="credits", host="copilot")
    ledger.append(book, {"kind": "observe", "run_id": "r1", "spent": 33.5, "decision": "block"})
    assert ledger.charge(ledger.runs(ledger.read(book))["r1"]) == 33.5


def test_settled_spend_replaces_the_reservation(book):
    launch(book, "r1", 2.0)
    ledger.append(book, {"kind": "settle", "run_id": "r1", "spent": 0.4, "source": "manual"})
    assert ledger.charge(ledger.runs(ledger.read(book))["r1"]) == 0.4


def test_remaining_project_and_goal_ceilings_with_window(book, tmp_path):
    launch(book, "r1", 2.0, goal="a")
    launch(book, "r2", 1.0, goal="b")
    old = {"kind": "launch", "run_id": "r0", "goal": "a", "unit": "usd", "reserved": 50.0,
           "at": "2000-01-01T00:00:00Z"}
    with book.open("a") as fh:
        fh.write(json.dumps(old) + "\n")
    ceiling = {"usd": 10, "window_days": 7, "goals": {"a": {"usd": 2.5}}}
    entries = ledger.read(book)
    assert ledger.remaining(entries, ceiling, "usd", "b") == pytest.approx(7.0)
    assert ledger.remaining(entries, ceiling, "usd", "a") == pytest.approx(0.5)
    assert ledger.remaining(entries, {}, "usd", "a") is None
    assert ledger.remaining(entries, {"usd": 10}, "credits", "a") is None
    assert ledger.remaining(entries, {"usd": 100}, "usd", "a") == pytest.approx(47.0)


def write_transcript(path, *costs):
    lines = [{"type": "user", "message": {"content": "hi"}}]
    lines += [{"type": "cost-state", "totalCostUSD": c} for c in costs]
    path.write_text("".join(json.dumps(x) + "\n" for x in lines))


def test_observe_records_only_launched_runs(book, tmp_path, monkeypatch):
    transcript = tmp_path / "t.jsonl"
    write_transcript(transcript, 0.1, 0.25)
    event = {"session_id": "s1", "transcript_path": str(transcript)}
    monkeypatch.delenv(ledger.RUN_ID_ENV, raising=False)
    ledger.observe(tmp_path, event, "block")
    assert ledger.read(book) == []
    monkeypatch.setenv(ledger.RUN_ID_ENV, "r1")
    ledger.observe(tmp_path, event, "plateau")
    (entry,) = ledger.read(book)
    assert entry["spent"] == 0.25 and entry["decision"] == "plateau"
    assert entry["log"] == str(transcript) and entry["session_id"] == "s1"


def test_reconcile_settles_claude_from_a_quiet_transcript_after_the_last_stop(book, tmp_path):
    transcript = tmp_path / "t.jsonl"
    write_transcript(transcript, 0.1)
    launch(book, "r1", 2.0)
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "block",
                         "log": str(transcript), "spent": 0.1})
    ledger.reconcile(book, now=time.time() + 3600)
    assert ledger.runs(ledger.read(book))["r1"]["settled"] is None  # still running
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "pass",
                         "log": str(transcript), "spent": 0.1})
    write_transcript(transcript, 0.1, 0.3)  # the host wrote the final turn's cost after the hook
    ledger.reconcile(book, now=time.time())
    assert ledger.runs(ledger.read(book))["r1"]["settled"] is None  # not quiet yet
    ledger.reconcile(book, now=time.time() + ledger.SETTLE_QUIET_SECONDS + 1)
    run = ledger.runs(ledger.read(book))["r1"]
    assert run["settled"] == 0.3 and ledger.charge(run) == 0.3


def test_reconcile_never_settles_claude_without_a_host_total(book, tmp_path):
    transcript = tmp_path / "t.jsonl"
    write_transcript(transcript)
    launch(book, "r1", 2.0)
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "pass",
                         "log": str(transcript)})
    ledger.reconcile(book, now=time.time() + 3600)
    assert ledger.charge(ledger.runs(ledger.read(book))["r1"]) == 2.0


def test_reconcile_settles_copilot_from_its_usage_file(book, tmp_path):
    usage = tmp_path / "usage.json"
    launch(book, "r1", 41.005, unit="credits", host="copilot", usage_file=str(usage))
    ledger.reconcile(book)
    assert ledger.runs(ledger.read(book))["r1"]["settled"] is None
    usage.write_text(json.dumps({"totalNanoAiu": 12_500_000_000}))
    ledger.reconcile(book)
    ledger.reconcile(book)  # idempotent: one settle entry
    entries = ledger.read(book)
    assert [e["kind"] for e in entries] == ["launch", "settle"]
    assert ledger.runs(entries)["r1"]["settled"] == 12.5


def test_reconcile_settles_copilot_from_session_shutdown(book, tmp_path):
    log = tmp_path / "events.jsonl"
    log.write_text(json.dumps({"type": "session.shutdown", "data": {"totalNanoAiu": 7e9}}) + "\n")
    launch(book, "r1", 41.0, unit="credits", host="copilot")
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "pass", "log": str(log)})
    ledger.reconcile(book)
    assert ledger.runs(ledger.read(book))["r1"]["settled"] == 7.0


def test_copilot_log_found_from_session_id(tmp_path, monkeypatch):
    home = tmp_path / "copilot"
    log = home / "session-state/abc/events.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"type": "session.usage_record", "data": {
        "usage": {"copilotUsage": {"totalNanoAiu": 2e9}}}}) + "\n")
    monkeypatch.setenv("COPILOT_HOME", str(home))
    assert ledger.host_log({"sessionId": "abc"}) == str(log)
    assert ledger.observed_spend(str(log)) == (2.0, False)


def test_last_failure_and_override(book):
    launch(book, "r1", 1.0, fp="f1")
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "block"})
    ledger.append(book, {"kind": "observe", "run_id": "r1", "decision": "plateau"})
    assert ledger.repeat_failure(ledger.read(book), "g", "f1")["decision"] == "plateau"
    assert ledger.repeat_failure(ledger.read(book), "g", "f2") is None  # a pin changed
    assert ledger.repeat_failure(ledger.read(book), "other", "f1") is None
    ledger.append(book, {"kind": "override", "goal": "g", "fingerprint": "f1", "reason": "x"})
    assert ledger.repeat_failure(ledger.read(book), "g", "f1") is None
    launch(book, "r2", 1.0, fp="f1")
    ledger.append(book, {"kind": "observe", "run_id": "r2", "decision": "cap"})
    assert ledger.repeat_failure(ledger.read(book), "g", "f1")["run_id"] == "r2"
    launch(book, "r3", 1.0, fp="f1")  # still running: the last ENDED run decides
    assert ledger.repeat_failure(ledger.read(book), "g", "f1")["run_id"] == "r2"
    ledger.append(book, {"kind": "observe", "run_id": "r3", "decision": "pass"})
    assert ledger.repeat_failure(ledger.read(book), "g", "f1") is None


def test_env_names_live_in_one_place():
    here = Path(__file__).resolve().parent.parent.parent
    hits = subprocess.run(["git", "-C", str(here), "grep", "-l", "PEGBOARD_UNATTENDED", "--",
                           "skills", "templates", "scripts"], capture_output=True, text=True)
    files = {Path(p).name for p in hits.stdout.split()}
    assert files <= {"ledger.py", "test_ledger.py", "SKILL.md"}, files


def test_stop_id_is_the_latest_copilot_agent_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path))
    log = tmp_path / "session-state" / "abc" / "events.jsonl"
    log.parent.mkdir(parents=True)
    rows = [{"type": "hook.start", "data": {"hookType": "agentStop", "hookInvocationId": "a"}},
            {"type": "hook.end", "data": {"hookType": "agentStop", "hookInvocationId": "a"}},
            {"type": "hook.start", "data": {"hookType": "agentStop", "hookInvocationId": "b"}},
            {"type": "hook.start", "data": {"hookType": "preToolUse", "hookInvocationId": "c"}}]
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert ledger.stop_id({"sessionId": "abc"}) == "b"
    assert ledger.stop_id({"session_id": "abc"}) == "b"


def test_stop_id_is_none_without_a_host_stop_event(tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps({"type": "cost-state", "totalCostUSD": 0.1}) + "\n")
    assert ledger.stop_id({"transcript_path": str(transcript)}) is None
    assert ledger.stop_id({}) is None


def test_stop_id_is_none_once_the_stop_has_ended(tmp_path, monkeypatch):
    """Review of the W18 fix: if this stop's `hook.start` is not logged yet, the newest one
    is the previous, ended stop. Replaying its decision would skip the gate for good
    (the turn never advances), so only an open stop counts."""
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path))
    log = tmp_path / "session-state" / "abc" / "events.jsonl"
    log.parent.mkdir(parents=True)
    rows = [{"type": "hook.start", "data": {"hookType": "agentStop", "hookInvocationId": "a"}},
            {"type": "hook.end", "data": {"hookType": "agentStop", "hookInvocationId": "a"}},
            {"type": "assistant.message", "data": {"content": "x"}}]
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert ledger.stop_id({"sessionId": "abc"}) is None
