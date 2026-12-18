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


def test_below_threshold_blocks_with_reason(env):
    out = json.loads(fire(env, 1, 0.4))
    assert out["decision"] == "block" and "0.4" in out["reason"]
    assert log(env)[0]["decision"] == "block"


def test_plateau_after_k_flat_turns(env):
    fire(env, 1, 0.5)
    fire(env, 1, 0.5)
    assert fire(env, 1, 0.5) == ""
    assert [r["decision"] for r in log(env)] == ["block", "block", "plateau"]


def test_progress_resets_plateau(env):
    for score in (0.2, 0.2, 0.3, 0.3):
        assert fire(env, 1, score) != ""


def test_turn_cap(env):
    for _ in range(2):
        assert fire(env, 1, 0.1, SERVO_STOP_N="3", SERVO_STOP_K="99") != ""
    assert fire(env, 1, 0.1, SERVO_STOP_N="3", SERVO_STOP_K="99") == ""
    assert log(env)[-1]["decision"] == "cap"


def test_hook_is_small():
    assert len(HOOK.read_text().splitlines()) <= 85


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


def test_claude_registration_stands_down_without_a_transcript(env):
    """Copilot runs the `.claude/settings.json` Stop entry too, with no transcript_path
    (live W18 run: the gate ran twice per turn). Only the copy registered for the host
    that is running acts; Claude Code always sends transcript_path."""
    env["state"].write_text(json.dumps({"exit": 1, "composite": 0.4}))
    def run_as(host, event):
        return subprocess.run(["sh", str(HOOK), host], input=json.dumps(event), text=True,
                              capture_output=True, env=env["env"], check=True).stdout
    assert run_as("claude", {"session_id": "s1"}) == ""
    assert not (env["tmp"] / ".servo").exists()
    out = run_as("claude", {"session_id": "s1", "transcript_path": str(env["tmp"] / "t")})
    assert json.loads(out)["decision"] == "block"


def test_copilot_session_id_names_the_log(env):
    """Copilot's agentStop sends camelCase `sessionId`: never the shared default.jsonl."""
    env["state"].write_text(json.dumps({"exit": 1, "composite": 0.4}))
    subprocess.run(["sh", str(HOOK), "copilot"], input='{"sessionId": "cp1"}', text=True,
                   capture_output=True, env=env["env"], check=True)
    assert (env["tmp"] / ".servo/runs/cp1.jsonl").is_file()
    assert not (env["tmp"] / ".servo/runs/default.jsonl").exists()
