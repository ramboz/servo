"""Stop-hook template: O5 turn cap, O6 plateau, O1 exit contract, JSONL log shape."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "templates" / "stop-hook.sh"
READY = HOOK.parents[1] / "skills" / "ready"
sys.path.insert(0, str(READY))
import ledger  # noqa: E402  (the unattended env name lives there only)


@pytest.fixture
def env(tmp_path):
    gate = tmp_path / "gate.py"
    shutil.copyfile(READY / "ledger.py", tmp_path / "ledger.py")  # vendored next to the gate
    gate.write_text(
        "import json, os, sys\n"
        "v = json.load(open(os.environ['FAKE_GATE']))\n"
        "print(json.dumps({'composite': v['composite']}))\n"
        "sys.exit(v['exit'])\n")
    state = tmp_path / "state.json"
    return {"tmp": tmp_path, "state": state, "env": {
        **os.environ, "SERVO_GATE_PY": str(gate), "FAKE_GATE": str(state),
        "CLAUDE_PROJECT_DIR": str(tmp_path), ledger.UNATTENDED_ENV: "1"}}


def fire(env, exit_code, composite, **extra):
    env["state"].write_text(json.dumps({"exit": exit_code, "composite": composite}))
    proc = subprocess.run(["sh", str(HOOK)], input='{"session_id": "s1"}', text=True,
                          capture_output=True, env={**env["env"], **extra})
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def log(env):
    path = env["tmp"] / ".servo/runs/s1.jsonl"
    return [json.loads(ln) for ln in path.read_text().splitlines()]


def test_pass_allows_stop(env):
    assert fire(env, 0, 1.0) == ""
    assert log(env) == [{"turn": 1, "exit": 0, "composite": 1.0, "decision": "pass"}]


def test_env_error_fails_open(env):
    assert fire(env, 2, None) == ""
    assert log(env)[0]["decision"] == "env_error"


def slow_target(tmp_path, oracle, **manifest):
    """A real gate and oracle beside the real hook, as `init` leaves them."""
    servo = tmp_path / ".servo"
    servo.mkdir()
    for name, src in (("gate.py", HOOK.parents[1] / "skills/quality-gate/gate.py"),
                      ("ledger.py", READY / "ledger.py"), ("stop-hook.sh", HOOK)):
        shutil.copyfile(src, servo / name)
    (servo / "install.json").write_text(json.dumps(
        {"installed_tier": "tier-0", "components": [], **manifest}))
    (tmp_path / "oracle.sh").write_text("#!/bin/sh\n" + oracle)
    (tmp_path / "oracle.sh").chmod(0o755)


def real_stop(tmp_path, **extra):
    base = {k: v for k, v in os.environ.items() if not k.startswith("SERVO_")}
    proc = subprocess.run(["sh", str(tmp_path / ".servo/stop-hook.sh")], text=True,
                          input='{"session_id": "s1"}', capture_output=True, env={
                              **base, "CLAUDE_PROJECT_DIR": str(tmp_path),
                              ledger.UNATTENDED_ENV: "1", **extra})
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_a_gate_timeout_blocks_until_the_plateau(tmp_path):
    """GH-90: a slow oracle is not a broken one. Its timeout must not let the run stop
    unchecked; the usual brakes still end a run that never gets an answer."""
    slow_target(tmp_path, "exec sleep 30\n")
    answers = [real_stop(tmp_path, SERVO_GATE_TIMEOUT="0.3") for _ in range(3)]
    assert [bool(a) for a in answers] == [True, True, False]
    first = json.loads(answers[0])
    assert first["decision"] == "block" and "did not finish in 0.3s" in first["reason"]
    rows = log({"tmp": tmp_path})
    assert [r["decision"] for r in rows] == ["block", "block", "plateau"]
    assert [r["exit"] for r in rows] == [2, 2, 2]  # the gate's own contract is unchanged


def test_the_turn_cap_also_ends_timeouts(tmp_path):
    slow_target(tmp_path, "exec sleep 30\n")
    brakes = {"SERVO_GATE_TIMEOUT": "0.3", "SERVO_STOP_N": "2", "SERVO_STOP_K": "99"}
    assert real_stop(tmp_path, **brakes) and not real_stop(tmp_path, **brakes)
    assert log({"tmp": tmp_path})[-1]["decision"] == "cap"


def test_a_second_copy_of_a_timed_out_stop_repeats_its_answer(tmp_path):
    """Copilot runs both registrations for one stop (W18)."""
    slow_target(tmp_path, "exec sleep 30\n")
    home = copilot_stop({"tmp": tmp_path}, "s1", 1)
    first, second = (real_stop(tmp_path, SERVO_GATE_TIMEOUT="0.3", **home) for _ in range(2))
    assert "did not finish in 0.3s" in first and second == first
    assert len(log({"tmp": tmp_path})) == 1


def test_the_environment_limit_works_beside_an_older_ledger(tmp_path):
    slow_target(tmp_path, "exec sleep 30\n")
    old = tmp_path / ".servo/ledger.py"
    old.write_text(old.read_text().replace("def gate_timeout(", "def _unused("))
    assert "did not finish in 0.3s" in real_stop(tmp_path, SERVO_GATE_TIMEOUT="0.3")


def test_a_broken_oracle_still_fails_open(tmp_path):
    slow_target(tmp_path, "exit 2\n")
    assert real_stop(tmp_path) == ""
    assert log({"tmp": tmp_path}) == [
        {"turn": 1, "exit": 2, "composite": None, "decision": "env_error"}]


def test_the_repo_sets_the_gate_timeout(tmp_path):
    slow_target(tmp_path, "exec sleep 30\n", gate_timeout_seconds=0.3)
    assert "0.3s" in real_stop(tmp_path)


def test_one_check_never_gives_up_before_the_gate(tmp_path):
    """A single spec-oracle check has its own limit (120s by default) and reports an env
    error, which fails open: the hook lifts it to the gate's limit."""
    slow_target(tmp_path, 'echo "oracle: composite=$SERVO_CHECK_TIMEOUT threshold=999"; exit 1\n',
                gate_timeout_seconds=300)
    real_stop(tmp_path)
    assert log({"tmp": tmp_path})[0]["composite"] == 300


@pytest.mark.parametrize("value,env_value,want", [
    (None, None, 25), (90, None, 90), (90, "7.5", 7.5), (90, "soon", 90), ("x", None, 25),
    (-1, None, 25), (0, None, 0), (float("inf"), None, 25)])
def test_gate_timeout_sources(tmp_path, monkeypatch, value, env_value, want):
    (tmp_path / ".servo").mkdir()
    (tmp_path / ".servo/install.json").write_text(json.dumps({"gate_timeout_seconds": value}))
    monkeypatch.delenv(ledger.GATE_TIMEOUT_ENV, raising=False)
    if env_value:
        monkeypatch.setenv(ledger.GATE_TIMEOUT_ENV, env_value)
    assert ledger.gate_timeout(tmp_path) == want


def test_below_threshold_blocks_with_reason(env):
    out = json.loads(fire(env, 1, 0.4))
    assert out["decision"] == "block" and "0.4" in out["reason"]
    assert log(env)[0]["decision"] == "block"


def test_plateau_after_k_flat_turns(env):
    fire(env, 1, 0.5)
    fire(env, 1, 0.5)
    assert fire(env, 1, 0.5) == ""
    assert [r["decision"] for r in log(env)] == ["block", "block", "plateau"]


def test_a_gate_that_never_scores_is_a_plateau(env):
    """An oracle.sh that breaks (exit 1, no score) cannot progress: stop at K turns, not N."""
    assert fire(env, 1, None) != "" and fire(env, 1, None) != ""
    assert fire(env, 1, None) == ""
    assert [r["decision"] for r in log(env)] == ["block", "block", "plateau"]


def test_one_missing_score_is_not_a_plateau(env):
    for score in (0.5, None, 0.5, None):
        assert fire(env, 1, score) != ""


def test_progress_resets_plateau(env):
    for score in (0.2, 0.2, 0.3, 0.3):
        assert fire(env, 1, score) != ""


def test_turn_cap(env):
    for _ in range(2):
        assert fire(env, 1, 0.1, SERVO_STOP_N="3", SERVO_STOP_K="99") != ""
    assert fire(env, 1, 0.1, SERVO_STOP_N="3", SERVO_STOP_K="99") == ""
    assert log(env)[-1]["decision"] == "cap"


def test_hook_is_small():
    assert len(HOOK.read_text().splitlines()) <= 100


def test_launched_run_records_its_end_in_the_ledger(env):
    """Items 1-2: a run `ready launch` started (its run id is in the env) gets one ledger
    `observe` per turn, with the decision and the host-logged spend so far."""
    book = env["tmp"] / "ledger.jsonl"
    transcript = env["tmp"] / "t.jsonl"
    transcript.write_text(json.dumps({"type": "cost-state", "totalCostUSD": 0.2}) + "\n")
    extra = {ledger.RUN_ID_ENV: "r1", ledger.LEDGER_ENV: str(book)}
    event = json.dumps({"session_id": "s1", "transcript_path": str(transcript)})
    for _ in range(3):
        env["state"].write_text(json.dumps({"exit": 1, "composite": 0.5}))
        subprocess.run(["sh", str(HOOK)], input=event, text=True, check=True,
                       capture_output=True, env={**env["env"], **extra})
    rows = ledger.read(book)
    assert not (env["tmp"] / "__pycache__").exists()  # no litter beside the vendored ledger
    assert [r["decision"] for r in rows] == ["block", "block", "plateau"]
    assert rows[-1]["run_id"] == "r1" and rows[-1]["spent"] == 0.2


def test_attended_session_is_never_gated(env):
    """Owner, 2026-12-17: the hook gates only unattended runs. Without the signal it runs
    no gate, never blocks and writes nothing, however low the score."""
    env["env"].pop(ledger.UNATTENDED_ENV)
    env["state"].write_text("{not json: a gate run would crash")
    for _ in range(4):
        assert fire(env, 1, 0.0, SERVO_LEDGER=str(env["tmp"] / "ledger.jsonl")) == ""
    assert not (env["tmp"] / ".servo").exists()
    assert not (env["tmp"] / "ledger.jsonl").exists()


def test_without_vendored_ledger_the_hook_still_gates(env):
    """An init from before the ledger has no ledger.py: keep gating (the old contract)."""
    (env["tmp"] / "ledger.py").unlink()
    assert json.loads(fire(env, 1, 0.4))["decision"] == "block"


def stop(env, event, **extra):
    """One hook run with a raw event, as a host would send it."""
    env["state"].write_text(json.dumps({"exit": 1, "composite": 0.0}))
    proc = subprocess.run(["sh", str(HOOK)], input=json.dumps(event), text=True,
                          capture_output=True, env={**env["env"], **extra})
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def copilot_stop(env, session, n):
    """What Copilot writes before running the hooks for its n-th agentStop."""
    log = env["tmp"] / "copilot-home/session-state" / session / "events.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as fh:
        fh.write(json.dumps({"type": "hook.start", "data": {
            "hookInvocationId": f"stop-{n}", "hookType": "agentStop",
            "input": {"sessionId": session}}}) + "\n")
    return {"COPILOT_HOME": str(env["tmp"] / "copilot-home")}


def test_copilot_session_id_names_the_log(env):
    """Copilot's native agentStop sends camelCase `sessionId`: the turn log is that
    session's, not a `default.jsonl` that every later run would inherit."""
    stop(env, {"sessionId": "c1"})
    assert (env["tmp"] / ".servo/runs/c1.jsonl").exists()
    assert not (env["tmp"] / ".servo/runs/default.jsonl").exists()


def test_copilot_runs_the_gate_once_per_stop(env):
    """W18 live runs: Copilot ran both registrations (`.claude/settings.json` with Claude
    field names, `.github/hooks` with camelCase) on every agentStop, so the gate ran
    twice a turn, the ledger got two rows and, once both shared a log, the plateau came
    after two real turns. A second copy of one stop repeats the first's answer."""
    book = env["tmp"] / "ledger.jsonl"
    extra = {ledger.RUN_ID_ENV: "r1", ledger.LEDGER_ENV: str(book)}
    answers = []
    for n in range(1, 4):
        home = copilot_stop(env, "c1", n)
        first = stop(env, {"session_id": "c1"}, **home, **extra)
        second = stop(env, {"sessionId": "c1"}, **home, **extra)
        assert first == second
        answers.append(first)
    assert [bool(a) for a in answers] == [True, True, False]  # block, block, plateau
    assert [r["decision"] for r in log_of(env, "c1")] == ["block", "block", "plateau"]
    assert [r["decision"] for r in ledger.read(book)] == ["block", "block", "plateau"]


@pytest.mark.parametrize("main,sub", [  # fields as Copilot CLI 1.0.128 sent them
    ({"sessionId": "m"}, {"sessionId": "a", "agentId": "a", "agentType": "code-review",
                          "parentAgentId": "m"}),
    ({"session_id": "m"}, {"session_id": "a", "agent_id": "a", "agent_type": "code-review",
                           "parent_agent_id": "m"})])
def test_a_subagent_stop_is_not_the_runs_stop(env, main, sub):
    """Live slice run: Copilot fires agentStop for a subagent too. Gating it would tell a
    reviewer to fix the code, and its plateau would be recorded as the run's end."""
    book = env["tmp"] / "ledger.jsonl"
    extra = {ledger.RUN_ID_ENV: "r1", ledger.LEDGER_ENV: str(book)}
    assert [stop(env, sub, **extra) for _ in range(3)] == ["", "", ""]
    assert not (env["tmp"] / ".servo/runs/a.jsonl").exists() and not book.exists()
    assert "block" in stop(env, main, **extra)  # the main agent is still gated, from turn 1
    assert [r["turn"] for r in log_of(env, "m")] == [1]


def test_claude_code_gates_every_stop(env):
    """Claude Code logs no `hook.start`: no stop id, so each run is a turn of its own."""
    transcript = env["tmp"] / "t.jsonl"
    transcript.write_text(json.dumps({"type": "cost-state", "totalCostUSD": 0.1}) + "\n")
    event = {"session_id": "s1", "transcript_path": str(transcript)}
    assert stop(env, event) and stop(env, event)
    assert [r["turn"] for r in log_of(env, "s1")] == [1, 2]
    assert all("stop" not in r for r in log_of(env, "s1"))


def log_of(env, session):
    path = env["tmp"] / ".servo/runs" / (session + ".jsonl")
    return [json.loads(ln) for ln in path.read_text().splitlines()]


def test_an_ended_stop_never_replays(env):
    """Without an open stop the hook gates every run: turns advance, plateau still ends it."""
    home = copilot_stop(env, "c1", 1)
    log = Path(home["COPILOT_HOME"]) / "session-state/c1/events.jsonl"
    stop(env, {"sessionId": "c1"}, **home)
    with log.open("a") as fh:
        fh.write(json.dumps({"type": "hook.end", "data": {
            "hookInvocationId": "stop-1", "hookType": "agentStop"}}) + "\n")
    answers = [stop(env, {"sessionId": "c1"}, **home) for _ in range(2)]
    assert [r["turn"] for r in log_of(env, "c1")] == [1, 2, 3]
    assert answers[-1] == ""  # plateau


def untracked(root, *paths):
    """What jig's turn check sees as uncommitted: untracked, not ignored."""
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-o", "--exclude-standard",
                          "--", *paths], capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_the_run_log_is_not_left_untracked(env):
    """Bug 010 (probe 6 of bug 008): jig's unattended Stop hook blocks UNCOMMITTED on
    `.servo/runs/<session>.jsonl`, which the worker did not write and will not commit."""
    subprocess.run(["git", "init", "-q", str(env["tmp"])], check=True)
    fire(env, 1, 0.4)
    assert (env["tmp"] / ".servo/runs/s1.jsonl").exists()
    assert untracked(env["tmp"], ".servo") == []
