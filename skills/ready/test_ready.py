"""Tests for ready.py: three-state verdict, approval gate, T6 launch refusals."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

READY_PY = Path(__file__).resolve().parent / "ready.py"
GOOD = {"verdict": "ready", "dimensions": [
    {"dimension": d, "status": "ok", "note": ""}
    for d in ("precision", "scope", "stop_conditions", "safety_surface", "contradiction")]}


def run(*args, env=None):
    return subprocess.run([sys.executable, str(READY_PY), *args], capture_output=True,
                          text=True, env={**os.environ, **(env or {})})


def stub(tmp_path, reply, name="claude-stub"):
    path = tmp_path / name
    body = json.dumps({"result": json.dumps(reply)}) if reply is not None else "not json"
    path.write_text(f"#!/bin/sh\ncat <<'EOF'\n{body}\nEOF\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return {"SERVO_READY_CLAUDE_BIN": str(path)}


@pytest.fixture
def target(tmp_path):
    t = tmp_path / "proj"
    (t / ".servo/spec-oracles/a").mkdir(parents=True)
    (t / "oracle.sh").write_text("#!/bin/sh\nexit 0\n")
    (t / "oracle.sh").chmod(0o755)
    (t / ".servo/spec-oracles/a/plan.json").write_text(json.dumps({"approval_status": "approved"}))
    (t / "perimeter.json").write_text("{}")
    for cmd in (["init", "-q"], ["add", "-A"],
                ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(t), *cmd], check=True)
    return t


def check(target, tmp_path, reply=GOOD, extra=("--budget-usd", "5")):
    return run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--mutation-perimeter", str(target / "perimeter.json"), *extra,
               env=stub(tmp_path, reply))


def approved(target, tmp_path):
    assert check(target, tmp_path).returncode == 0
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0


def launch(target, host="claude", *extra):
    return run("launch", "--target", str(target), "--goal", "g", "--host", host, *extra)


def test_ready_writes_proposed_artifact(target, tmp_path):
    assert check(target, tmp_path).returncode == 0
    data = json.loads((target / ".servo/ready/g.json").read_text())
    assert data["verdict"] == "ready" and data["approval_status"] == "proposed"


def test_needs_tightening_exit_1(target, tmp_path):
    reply = {"verdict": "needs_tightening", "dimensions": [
        {**d, "status": "concern", "note": "vague"} if d["dimension"] == "scope" else d
        for d in GOOD["dimensions"]]}
    assert check(target, tmp_path, reply).returncode == 1


def test_unsafe_exit_2(target, tmp_path):
    assert check(target, tmp_path, {**GOOD, "verdict": "unsafe_for_autonomy"}).returncode == 2


@pytest.mark.parametrize("reply", [None, {"verdict": "ready", "dimensions": []}])
def test_judge_failure_fails_closed(target, tmp_path, reply):
    proc = check(target, tmp_path, reply)
    assert proc.returncode == 1 and "judge_unavailable" in proc.stderr


def test_missing_cap_is_not_ready(target, tmp_path):
    assert check(target, tmp_path, extra=()).returncode == 1


def test_dirty_tree_is_not_ready(target, tmp_path):
    (target / "oracle.sh").write_text("#!/bin/sh\nexit 0 # edit\n")
    assert check(target, tmp_path).returncode == 1


def test_no_oracle_refuses(tmp_path):
    proc = run("check", "--target", str(tmp_path), "--goal", "g", "--prompt", "x")
    assert proc.returncode == 2 and "no_oracle" in proc.stderr


def test_launch_claude_prints_one_capped_command(target, tmp_path):
    approved(target, tmp_path)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 0
    assert proc.stdout.count("\n") == 1 and "--max-budget-usd 5" in proc.stdout
    assert "--bg" not in proc.stdout and "/goal" not in proc.stdout


def test_launch_copilot_cap(target, tmp_path):
    approved(target, tmp_path)
    low = launch(target, "copilot", "--credits", "30")
    assert low.returncode == 2 and "no_cap" in low.stderr
    ok = launch(target, "copilot", "--credits", "40")
    assert ok.returncode == 0 and "--max-ai-credits 40" in ok.stdout and "--autopilot" in ok.stdout


@pytest.mark.parametrize("args,code", [
    (("claude",), "no_cap"),
    (("claude", "--budget-usd", "5", "--bg"), "bg_refused"),
    (("codex", "--budget-usd", "5"), "codex_refused"),
])
def test_launch_refusals(target, tmp_path, args, code):
    approved(target, tmp_path)
    proc = launch(target, *args)
    assert proc.returncode == 2 and code in proc.stderr and proc.stdout == ""


def test_launch_refuses_oracle_over_hook_timeout(target, tmp_path):
    approved(target, tmp_path)
    artifact = target / ".servo/ready/g.json"
    data = json.loads(artifact.read_text())
    data["oracle_seconds"] = 5.0  # a known value: a real measurement can round to 0.0
    artifact.write_text(json.dumps(data))
    proc = launch(target, "claude", "--budget-usd", "5", "--hook-timeout", "1")
    assert proc.returncode == 2 and proc.stdout == ""
    assert "oracle_exceeds_hook_timeout" in proc.stderr


def test_launch_refuses_unapproved(target, tmp_path):
    assert check(target, tmp_path).returncode == 0
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "unapproved_ready" in proc.stderr


def test_launch_refuses_dirty_tree_and_hash_mismatch(target, tmp_path):
    approved(target, tmp_path)
    (target / "oracle.sh").write_text("#!/bin/sh\nexit 1\n")
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "dirty_tree" in proc.stderr
    subprocess.run(["git", "-C", str(target), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "y"], check=True)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "frozen_hash_mismatch" in proc.stderr


def test_launch_refuses_missing_component(target, tmp_path):
    approved(target, tmp_path)
    (target / ".servo/spec-oracles/a/plan.json").unlink()
    subprocess.run(["git", "-C", str(target), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "y"], check=True)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "no_approved_component" in proc.stderr


def test_judged_config_is_not_an_evaluability_basis(target, tmp_path):
    (target / ".servo/spec-oracles/a/plan.json").unlink()
    judge = target / ".servo/judge"
    judge.mkdir()
    (judge / "config.json").write_text(json.dumps(
        {"approval_status": "approved", "approved_by": "self", "approved_content_hash": "h"}))
    subprocess.run(["git", "-C", str(target), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "y"], check=True)
    assert "no_approved_component" in check(target, tmp_path).stderr
    run("approve", "--target", str(target), "--goal", "g")
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "no_approved_component" in proc.stderr


def test_launch_refuses_no_oracle(target, tmp_path):
    approved(target, tmp_path)
    (target / "oracle.sh").unlink()
    assert "no_oracle" in launch(target, "claude", "--budget-usd", "5").stderr


def test_judge_runs_without_tools_outside_the_target_with_context(target, tmp_path):
    log = tmp_path / "call.json"
    bin_ = tmp_path / "claude-spy"
    bin_.write_text(
        "#!/usr/bin/env python3\nimport json, os, sys\n"
        f"json.dump({{'argv': sys.argv[1:], 'cwd': os.getcwd()}}, open({str(log)!r}, 'w'))\n"
        f"print(json.dumps({{'result': json.dumps({GOOD!r})}}))\n"
    )
    bin_.chmod(0o755)
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--mutation-perimeter", str(target / "perimeter.json"), "--budget-usd", "5",
               "--host", "claude", env={"SERVO_READY_CLAUDE_BIN": str(bin_)})
    assert proc.returncode == 0
    call = json.loads(log.read_text())
    argv = call["argv"]
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--permission-mode") + 1] == "plan"
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert not Path(call["cwd"]).resolve().is_relative_to(target.resolve())
    prompt = argv[-1]
    assert "spec-oracles/a/plan.json" in prompt and "$5.0" in prompt and "host: claude" in prompt
    assert "Make tests pass." in prompt
