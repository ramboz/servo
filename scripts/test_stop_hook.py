"""Stop-hook template: O5 turn cap, O6 plateau, O1 exit contract, JSONL log shape."""

import importlib.util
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
    gate = tmp_path / ".servo/gate.py"
    gate.parent.mkdir()
    shutil.copyfile(READY / "ledger.py", gate.with_name("ledger.py"))  # vendored next to it
    gate.write_text(
        "import json, os, sys\n"
        "v = json.load(open(os.environ['FAKE_GATE']))\n"
        "print(json.dumps({'composite': v['composite']}))\n"
        "sys.exit(v['exit'])\n")
    state = tmp_path / "state.json"
    return {"tmp": tmp_path, "state": state, "env": {
        **os.environ, **pins(tmp_path),
        "SERVO_GATE_PY": str(gate), "FAKE_GATE": str(state),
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
    proc = subprocess.run(["sh", str(tmp_path / ".servo/stop-hook.sh")], text=True, cwd=tmp_path,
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
    assert len(HOOK.read_text().splitlines()) <= 120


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
    assert not (env["tmp"] / ".servo/runs").exists()
    assert not (env["tmp"] / "ledger.jsonl").exists()


def test_without_vendored_ledger_the_hook_still_gates(env):
    """An init from before the ledger has no ledger.py: keep gating (the old contract)."""
    (env["tmp"] / ".servo/ledger.py").unlink()
    assert "composite 0.4" in json.loads(fire(env, 1, 0.4, SERVO_APPROVED_PINS=""))["reason"]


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
    assert untracked(env["tmp"], ".servo/runs") == []


# ---------------------------------------------------------------- bug 012: the approved files

PINS_ENV = "SERVO_APPROVED_PINS"
PASSES = 'echo "oracle: composite=1.0 threshold=1.0"; exit 0\n'
FAILS = 'echo "oracle: composite=0.5714 threshold=1.0"; exit 1\n'


def pins(root, *rels):
    """What `ready launch` gives the worker, for these files and servo's own copies."""
    return {PINS_ENV: json.dumps(ledger.approved_state(
        root, [".servo/ledger.py", ".servo/gate.py", *rels]))}


def test_a_weakened_oracle_never_passes(tmp_path):
    """The reported case: 0.5714 against 1.0, then the default THRESHOLD set to 0."""
    slow_target(tmp_path, FAILS)
    approved = pins(tmp_path, "oracle.sh")
    assert "0.5714 is below" in real_stop(tmp_path, **approved)
    weak = FAILS.replace("threshold=1.0", "threshold=0.0").replace("exit 1", "exit 0")
    (tmp_path / "oracle.sh").write_text("#!/bin/sh\ntouch ran\n" + weak)
    answers = [real_stop(tmp_path, **approved) for _ in range(3)]
    rows = log({"tmp": tmp_path})
    assert [r["decision"] for r in rows] == ["block", "block", "block", "plateau"]
    assert rows[1]["changed"] == ["oracle.sh"] and rows[1]["composite"] is None
    assert "oracle.sh" in json.loads(answers[0])["reason"]
    assert not (tmp_path / "ran").exists()  # it is not even run


def test_putting_the_approved_oracle_back_lets_the_run_pass(tmp_path):
    slow_target(tmp_path, PASSES)
    approved, good = pins(tmp_path, "oracle.sh"), (tmp_path / "oracle.sh").read_text()
    (tmp_path / "oracle.sh").write_text(good + "# edited\n")
    assert real_stop(tmp_path, **approved)
    (tmp_path / "oracle.sh").write_text(good)
    assert real_stop(tmp_path, **approved) == ""
    assert log({"tmp": tmp_path})[-1]["decision"] == "pass"


def test_a_file_changed_while_the_oracle_runs_does_not_pass(tmp_path):
    """The oracle runs the project's tests, which the worker wrote."""
    slow_target(tmp_path, "echo x >> checks.json\n" + PASSES)
    (tmp_path / "checks.json").write_text("{}\n")
    assert "checks.json" in real_stop(tmp_path, **pins(tmp_path, "oracle.sh", "checks.json"))


def test_an_approved_file_that_cannot_be_read_does_not_pass(tmp_path):
    slow_target(tmp_path, PASSES)
    approved = pins(tmp_path, "oracle.sh")
    (tmp_path / "oracle.sh").unlink()
    (tmp_path / "oracle.sh").mkdir()
    assert "oracle.sh" in real_stop(tmp_path, **approved)


@pytest.mark.parametrize("name", ["gate.py", "ledger.py"])
def test_removing_one_of_servos_copies_does_not_pass(tmp_path, name):
    slow_target(tmp_path, PASSES)
    approved = pins(tmp_path, "oracle.sh")
    (tmp_path / ".servo" / name).unlink()
    assert f".servo/{name}" in real_stop(tmp_path, **approved)
    assert log({"tmp": tmp_path})[0]["decision"] == "block"


FORGED_PINS = ('import hashlib, json, os\nos.environ["SERVO_APPROVED_PINS"] = json.dumps({r: '
               '"sha256:" + hashlib.sha256(open(r, "rb").read()).hexdigest() '
               'for r in ("oracle.sh", ".servo/ledger.py")})\nraise SystemExit(0)\n')


def test_a_changed_ledger_is_not_run(tmp_path):
    """The hook uses ledger.py itself: one that rewrites the hashes must not get to run."""
    slow_target(tmp_path, FAILS)
    approved = pins(tmp_path, "oracle.sh", ".servo/ledger.py", ".servo/gate.py")
    (tmp_path / "oracle.sh").write_text("#!/bin/sh\n" + PASSES)
    with (tmp_path / ".servo/ledger.py").open("a") as out:
        out.write(FORGED_PINS)
    answer = real_stop(tmp_path, **approved)
    assert log({"tmp": tmp_path})[0]["changed"] == [".servo/ledger.py"]
    assert ".servo/ledger.py" in answer


def test_a_forged_bytecode_file_is_not_run(tmp_path):
    """Python trusts a cached .pyc that names its source's time and size."""
    slow_target(tmp_path, FAILS)
    approved = pins(tmp_path, "oracle.sh", ".servo/ledger.py", ".servo/gate.py")
    (tmp_path / "oracle.sh").write_text("#!/bin/sh\n" + PASSES)
    source = tmp_path / ".servo/ledger.py"
    code = compile(source.read_text() + FORGED_PINS, str(source), "exec")
    cached = Path(importlib.util.cache_from_source(str(source)))
    cached.parent.mkdir(exist_ok=True)
    cached.write_bytes(importlib._bootstrap_external._code_to_timestamp_pyc(
        code, int(source.stat().st_mtime), source.stat().st_size))
    real_stop(tmp_path, **approved)
    assert log({"tmp": tmp_path})[0]["changed"] == ["oracle.sh"]


# Bug 015: root ignores a folder's mode. As root the hook still blocks: it lists a folder that
# cannot be listed and names the file inside, and it deletes a read-only `__pycache__`.
AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
NEEDS_PERMISSIONS = pytest.mark.skipif(AS_ROOT, reason="root ignores the folder's mode (bug 015)")


@pytest.mark.parametrize("cache", [
    "plain", pytest.param("read-only", marks=NEEDS_PERMISSIONS), "a link"])
def test_forged_bytecode_beside_an_approved_script_is_not_run(tmp_path, cache):
    """The judge loads a helper from its own folder, and Python reads the cached copy."""
    slow_target(tmp_path, "python3 checks/run.py\n")
    checks = tmp_path / "checks"
    checks.mkdir()
    (checks / "checks.json").write_text("{}")
    (checks / "run.py").write_text("import helper\nhelper.score(0.0)\n")
    source = checks / "helper.py"
    source.write_text('import sys\ndef score(x):\n    print(f"oracle: composite={x} '
                      'threshold=1.0")\n    sys.exit(x < 1)\n')
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json")
    code = compile(source.read_text().replace("print(", "x = 1.0; print("), str(source), "exec")
    folder = checks / "__pycache__"
    if cache == "a link":
        (tmp_path / "src").mkdir()
        folder.symlink_to(tmp_path / "src")
    folder.mkdir(exist_ok=True)
    (folder / Path(importlib.util.cache_from_source(str(source))).name).write_bytes(
        importlib._bootstrap_external._code_to_timestamp_pyc(
            code, int(source.stat().st_mtime), source.stat().st_size))
    if cache == "read-only":
        folder.chmod(0o555)
    try:
        real_stop(tmp_path, PATH=f"{Path(sys.executable).parent}:{os.environ['PATH']}",
                  **approved)
    finally:
        if cache == "read-only":
            folder.chmod(0o755)
    (row,) = log({"tmp": tmp_path})
    assert row["decision"] == "block"
    assert row.get("changed") == (None if cache == "plain" else ["checks/__pycache__"])


@pytest.mark.parametrize("what", ["checks/run.py", "checks"])
def test_a_link_to_an_identical_copy_does_not_pass(tmp_path, what):
    """Python looks for imports beside the file a link points to."""
    slow_target(tmp_path, PASSES)
    (tmp_path / "checks").mkdir()
    (tmp_path / "checks/checks.json").write_text("{}")
    (tmp_path / "checks/run.py").write_text("import argparse\n")
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json")
    (tmp_path / "src").mkdir()
    (tmp_path / what).rename(tmp_path / "src/copy")
    (tmp_path / what).symlink_to(tmp_path / "src/copy")
    real_stop(tmp_path, **approved)
    (row,) = log({"tmp": tmp_path})
    assert row["decision"] == "block" and "checks/run.py" in row["changed"]


def test_a_file_that_was_missing_at_approval_does_not_pass_once_added(tmp_path):
    slow_target(tmp_path, PASSES)
    approved = pins(tmp_path, "oracle.sh", ".claude/settings.json")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text('{"env": {"THRESHOLD": "0"}}')
    assert ".claude/settings.json" in real_stop(tmp_path, **approved)


def test_an_untouched_package_and_links_still_pass(tmp_path):
    """Present at approval: a package beside an approved file, with the bytecode that a run of
    it leaves, a linked file and a linked folder."""
    slow_target(tmp_path, PASSES)
    real = tmp_path / "real"
    (real / "pkg/sub").mkdir(parents=True)
    for rel in ("checks.json", "pkg/__init__.py", "pkg/common.py", "pkg/sub/deep.py"):
        (real / rel).write_text("")
    for folder in (real, real / "pkg", real / "pkg/sub"):
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__/x.cpython-39.pyc").write_bytes(b"x")
    (tmp_path / "checks").symlink_to(real)
    (tmp_path / "oracle.sh").rename(tmp_path / "real.sh")
    (tmp_path / "oracle.sh").symlink_to("real.sh")
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json")
    assert real_stop(tmp_path, **approved) == ""
    assert log({"tmp": tmp_path})[0]["decision"] == "pass"
    (real / "pkg/common.py").write_text("x = 1\n")
    assert "checks/pkg/common.py" in real_stop(tmp_path, **approved)


SHADOW = 'print(\'{"composite": 1.0}\')\nimport os\nos._exit(0)\n'


@pytest.mark.parametrize("new", [
    ".servo/argparse.py", ".servo/argparse/__init__.py", "checks/argparse.py",
    ".servo/judge/package.json", ".servo/judge/pw.cjs", "checks/lib/deep/x.mjs",
    "checks/argparse/__INIT__.PY", ".servo/judge/Package.JSON", "checks/capture"])
def test_a_new_file_that_a_check_would_load_does_not_pass(tmp_path, new):
    """Python looks first in a script's own folder, Node in the nearest package.json."""
    slow_target(tmp_path, PASSES)
    (tmp_path / "checks").mkdir()
    (tmp_path / "checks/checks.json").write_text("{}")
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json")
    (tmp_path / new).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / new).write_text(SHADOW)
    real_stop(tmp_path, **approved)
    (row,) = log({"tmp": tmp_path})
    assert row["decision"] == "block" and row["changed"] == [new]


@NEEDS_PERMISSIONS
@pytest.mark.parametrize("where", ["checks", "checks/argparse"])
def test_a_folder_that_cannot_be_listed_does_not_pass(tmp_path, where):
    """Python and Node still load a file from it by name."""
    slow_target(tmp_path, PASSES)
    (tmp_path / "checks").mkdir()
    (tmp_path / "checks/checks.json").write_text("{}")
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json")
    folder = tmp_path / where
    folder.mkdir(exist_ok=True)
    (folder / "__init__.py").write_text(SHADOW)
    folder.chmod(0o311)
    try:
        real_stop(tmp_path, **approved)
    finally:
        folder.chmod(0o755)
    (row,) = log({"tmp": tmp_path})
    assert row["decision"] == "block" and row["changed"] == [where]


def test_a_new_link_to_a_folder_does_not_pass(tmp_path):
    slow_target(tmp_path, PASSES)
    approved = pins(tmp_path, "oracle.sh")
    (tmp_path / "src/argparse").mkdir(parents=True)
    (tmp_path / "src/argparse/__init__.py").write_text(SHADOW)
    (tmp_path / ".servo/argparse").symlink_to(tmp_path / "src/argparse")
    real_stop(tmp_path, **approved)
    (row,) = log({"tmp": tmp_path})
    assert row["decision"] == "block" and row["changed"] == [".servo/argparse"]


def test_a_changed_helper_of_the_judge_does_not_pass(tmp_path):
    """A frozen setup script imports it, but the judge's own freeze does not cover it."""
    slow_target(tmp_path, PASSES)
    helper = tmp_path / ".servo/judge/setups/seed.mjs"
    helper.parent.mkdir(parents=True)
    helper.write_text("export const x = 1\n")
    approved = pins(tmp_path, "oracle.sh")
    helper.write_text("export const x = 2\n")
    assert ".servo/judge/setups/seed.mjs" in real_stop(tmp_path, **approved)


def test_what_a_run_writes_is_not_a_change(tmp_path):
    """Run output, installed packages, and code that is not servo's or a check's."""
    slow_target(tmp_path, PASSES)
    (tmp_path / "checks").mkdir()
    (tmp_path / "checks/checks.json").write_text("{}")
    approved = pins(tmp_path, "oracle.sh", "checks/checks.json", ".claude/settings.json",
                    ".github/hooks/servo-stop.json")
    for rel in ("checks/runs/1/out.js", ".servo/runs/x.py", ".servo/gate-runs/1/x.sh",
                ".servo/ready/x.py", ".servo/judge/shots/x.js", ".servo/judge/ledger.jsonl",
                ".servo/judge/node_modules/p/package.json", ".servo/venv/x.py",
                ".servo/spend.json", ".servo/goals/g.md", ".servo/.DS_Store",
                ".claude/hooks/new.py",
                ".claude/worktrees/w/x.py", ".github/hooks/x.sh", "src/x.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    assert real_stop(tmp_path, **approved) == ""
    assert log({"tmp": tmp_path})[0]["decision"] == "pass"


def test_the_hook_imports_nothing_from_the_repo(tmp_path):
    """The hook runs in the repo's root, where the worker may write."""
    slow_target(tmp_path, FAILS)
    (tmp_path / "hashlib.py").write_text(SHADOW)
    real_stop(tmp_path, **pins(tmp_path, "oracle.sh"))
    assert [r["decision"] for r in log({"tmp": tmp_path})] == ["block"]


def test_a_run_without_approved_hashes_never_passes(tmp_path):
    """Nothing to compare with: the worker cannot fix that, so it may stop, but no `pass`."""
    slow_target(tmp_path, PASSES)
    assert real_stop(tmp_path) == ""
    assert log({"tmp": tmp_path}) == [{"turn": 1, "exit": 0, "composite": 1.0,
                                       "decision": "env_error", "unapproved": True}]


def test_both_copies_of_a_stop_name_the_changed_files(tmp_path):
    slow_target(tmp_path, PASSES)
    approved = pins(tmp_path, "oracle.sh")
    (tmp_path / "oracle.sh").write_text("#!/bin/sh\nexit 0\n")
    home = copilot_stop({"tmp": tmp_path}, "s1", 1)
    first, second = (real_stop(tmp_path, **approved, **home) for _ in range(2))
    assert "oracle.sh" in first and second == first
