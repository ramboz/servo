"""Stop-hook template: O5 turn cap, O6 plateau, O1 exit contract, JSONL log shape."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "templates" / "stop-hook.sh"


@pytest.fixture
def env(tmp_path):
    gate = tmp_path / "gate.py"
    gate.write_text(
        "import json, os, sys\n"
        "v = json.load(open(os.environ['FAKE_GATE']))\n"
        "print(json.dumps({'composite': v['composite']}))\n"
        "sys.exit(v['exit'])\n")
    state = tmp_path / "state.json"
    return {"tmp": tmp_path, "state": state, "env": {
        **os.environ, "SERVO_GATE_PY": str(gate), "FAKE_GATE": str(state),
        "CLAUDE_PROJECT_DIR": str(tmp_path)}}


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
