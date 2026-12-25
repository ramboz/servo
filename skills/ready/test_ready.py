"""Tests for ready.py: three-state verdict, approval gate, T6 launch refusals."""

import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

READY_PY = Path(__file__).resolve().parent / "ready.py"
GOOD = {"verdict": "ready", "dimensions": [
    {"dimension": d, "status": "ok", "note": ""}
    for d in ("precision", "scope", "stop_conditions", "safety_surface", "contradiction")]}


# A perimeter in the shape `check` accepts (bug 008): what the run may edit. What it may run
# is in the launch policy (the owner, 2026-12-20).
PERIMETER = {"allow": ["src/**"], "deny": ["src/vendor/**"]}
# `pytest` beside it for Copilot, whose rules cannot match the longer form (bug 021).
LAUNCH = {"allowed_commands": ["python3 -m pytest", "pytest"], "timeout_minutes": 1}


# Never the real, paid judge: a test that forgets its stub fails closed instead.
NO_JUDGE = {"SERVO_READY_CLAUDE_BIN": "/nonexistent/servo-test-judge"}


def copilot_stub(folder, says="GitHub Copilot CLI 1.0.128.", code=0):
    """`launch` asks the installed Copilot for its version (bug 020); CI has none."""
    path = Path(folder) / "copilot-stub"
    path.write_text("#!/bin/sh\n[ \"$1\" = plugin ] && echo \"${STUB_PLUGINS:-[]}\" && exit 0\n"
                    f"echo '{says}'\nexit {code}\n")
    path.chmod(0o755)
    return {"SERVO_READY_COPILOT_BIN": str(path)}


def copilot_home(folder):
    """A home for workers (bug 023), signed in and with nothing else in it."""
    home = Path(folder) / "copilot-home"
    home.mkdir()
    (home / "config.json").write_text('// Managed by the CLI.\n{"loggedInUsers": [{"login": "x"}]}')
    return {"SERVO_READY_COPILOT_HOME": str(home)}


_STUBS = tempfile.TemporaryDirectory()
COPILOT = {**copilot_stub(_STUBS.name), **copilot_home(_STUBS.name)}


def run(*args, env=None):
    return subprocess.run([sys.executable, str(READY_PY), *args], capture_output=True,
                          text=True, env={**os.environ, **NO_JUDGE, **COPILOT, **(env or {})})


def stub(tmp_path, reply, name="claude-stub", cost=0):
    path = tmp_path / name
    body = (json.dumps({"result": json.dumps(reply), "total_cost_usd": cost})
            if reply is not None else "not json")
    path.write_text(f"#!/bin/sh\ncat <<'EOF'\n{body}\nEOF\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return {"SERVO_READY_CLAUDE_BIN": str(path)}


SEED = ('# SEED:start spec_oracle_{name}\nscore_spec_oracle_{name}() {{\n'
        '  python3 checks.py \\\n    "{rel}/checks.json" \\\n    --score-only\n}}\n'
        '# SEED:end spec_oracle_{name}\n')


# What a real oracle.sh prints and returns while the work is not done yet.
FAILING = 'echo "oracle: composite=0.0000 threshold=0.5"; exit 1\n'


def install_component(t, rel, status="approved", name="a"):
    """What spec-oracle install + approve leave behind: a SEED block in oracle.sh naming
    the component's checks.json, which carries the approval."""
    (t / rel).mkdir(parents=True)
    (t / rel / "checks.json").write_text(json.dumps({"approval_status": status, "checks": []}))
    oracle = t / "oracle.sh"
    text = oracle.read_text() if oracle.exists() else "#!/bin/sh\n" + FAILING
    oracle.write_text(text + SEED.format(name=name, rel=rel))
    oracle.chmod(0o755)


def commit(t):
    subprocess.run(["git", "-C", str(t), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(t), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "y"], check=True)


def copilot_files(t):
    """What `launch` needs for a Copilot worker (bug 024), as `init` leaves it."""
    root = READY_PY.parents[2]
    for rel in ("templates/stop-hook.sh", "templates/patch-hook.sh", "skills/ready/ledger.py"):
        (t / ".servo" / Path(rel).name).write_text((root / rel).read_text())
    (t / ".github/hooks").mkdir(parents=True)
    (t / ".github/hooks/servo-stop.json").write_text(json.dumps(
        copilot_hooks(timeoutSec=600)))


@pytest.fixture
def target(tmp_path):
    t = tmp_path / "proj"
    install_component(t, "docs/specs/001-a/oracle/a")
    (t / "perimeter.json").write_text(json.dumps(PERIMETER))
    (t / ".servo").mkdir()
    (t / ".servo/.gitignore").write_text("/ready/\n")  # as `init` leaves it
    (t / ".servo/launch.json").write_text(json.dumps(LAUNCH))
    copilot_files(t)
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


def test_judge_failure_names_the_host_error(target, tmp_path):
    """W18: an expired `claude` login came back as a bare "ValueError" and read as a
    problem with the objective. The reason must carry the host's own error text."""
    env = stub(tmp_path, None)
    Path(env["SERVO_READY_CLAUDE_BIN"]).write_text(
        "#!/bin/sh\necho '{\"is_error\": true, \"result\": \"Failed to authenticate: "
        "this login reached its time limit\"}'\nexit 1\n")
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5", env=env)
    assert proc.returncode == 1 and "judge_unavailable" in proc.stderr
    assert "Failed to authenticate" in proc.stderr


def test_judge_crash_names_its_stderr(target, tmp_path):
    env = stub(tmp_path, None)
    Path(env["SERVO_READY_CLAUDE_BIN"]).write_text("#!/bin/sh\necho 'boom: no tty' >&2\nexit 3\n")
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5", env=env)
    assert proc.returncode == 1 and "boom: no tty" in proc.stderr


def test_missing_cap_is_not_ready(target, tmp_path):
    assert check(target, tmp_path, extra=()).returncode == 1


def test_dirty_tree_is_not_ready(target, tmp_path):
    with open(target / "oracle.sh", "a") as fh:
        fh.write("# edit\n")
    assert check(target, tmp_path).returncode == 1


def test_no_oracle_refuses(tmp_path):
    proc = run("check", "--target", str(tmp_path), "--goal", "g", "--prompt", "x")
    assert proc.returncode == 2 and "no_oracle" in proc.stderr


def test_launch_claude_prints_one_capped_command(target, tmp_path):
    approved(target, tmp_path)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 0
    words = shlex.split(proc.stdout)  # one command: nothing around it, the objective quoted
    assert words[0] == "env" and words.count("claude") == 1
    assert words[words.index("--max-budget-usd") + 1] == "5"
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


def slow_approval(target, tmp_path, seconds):
    approved(target, tmp_path)
    artifact = target / ".servo/ready/g.json"
    artifact.write_text(json.dumps({**json.loads(artifact.read_text()),
                                    "oracle_seconds": seconds}))


def test_launch_compares_the_oracle_with_the_gates_own_limit(target, tmp_path):
    """GH-90: 27s passed the old 30s bar, but the hook's gate gives up at 25s."""
    slow_approval(target, tmp_path, 27.0)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "oracle_exceeds_hook_timeout" in proc.stderr
    (target / ".servo/install.json").write_text('{"gate_timeout_seconds": 60}')
    assert "frozen_hash_mismatch" in launch(target, "claude", "--budget-usd", "5").stderr
    slow_approval(target, tmp_path, 27.0)  # it also says which checks are required (bug 012)
    assert launch(target, "claude", "--budget-usd", "5").returncode == 0


CLAUDE_STOP = 'sh "$CLAUDE_PROJECT_DIR/.servo/stop-hook.sh"'


def claude_hooks(**servo):
    other = {"type": "command", "command": "jig stop", "timeout": 1}
    return {"hooks": {"Stop": [{"hooks": [other]},
                               {"hooks": [{"command": CLAUDE_STOP, **servo}]}]}}


def copilot_hooks(**servo):
    return {"version": 1, "hooks": {
        "agentStop": [{"type": "command", "bash": "sh .servo/stop-hook.sh", **servo}],
        "preToolUse": [{"type": "command", "bash": "sh .servo/patch-hook.sh",
                        "matcher": "apply_patch", "timeoutSec": 60}]}}


CLAUDE_FILE, COPILOT_FILE = ".claude/settings.json", ".github/hooks/servo-stop.json"


def registered(target, path, registration):
    (target / path).parent.mkdir(parents=True, exist_ok=True)
    (target / path).write_text(json.dumps(registration))
    commit(target)


@pytest.mark.parametrize("host,args,path,short,good", [
    ("claude", ("--budget-usd", "5"), CLAUDE_FILE, claude_hooks(timeout=30), claude_hooks()),
    ("copilot", ("--credits", "40"), COPILOT_FILE, copilot_hooks(timeoutSec=30),
     copilot_hooks(timeoutSec=600)),
    # Copilot's own default is 30s, and it runs the Claude registration as well.
    ("copilot", ("--credits", "40"), COPILOT_FILE, copilot_hooks(), copilot_hooks(timeoutSec=600)),
    ("copilot", ("--credits", "40"), CLAUDE_FILE, claude_hooks(timeout=30),
     claude_hooks(timeout=600))])
def test_launch_refuses_a_hook_the_host_cuts_off_first(target, tmp_path, host, args, path,
                                                       short, good):
    """GH-90: the 30s an older init registered leaves the 25s gate no room to answer."""
    registered(target, path, short)
    approved(target, tmp_path)
    proc = launch(target, host, *args)
    assert proc.returncode == 2 and "hook_timeout_too_short" in proc.stderr
    assert path in proc.stderr and proc.stdout == ""
    registered(target, path, good)
    assert "frozen_hash_mismatch" in launch(target, host, *args).stderr  # bug 012
    approved(target, tmp_path)
    assert launch(target, host, *args).returncode == 0
    (target / ".servo/install.json").write_text('{"gate_timeout_seconds": 900}')
    assert "hook_timeout_too_short" in launch(target, host, *args).stderr


@pytest.mark.parametrize("name", ["stop-hook.sh", "ledger.py"])
def test_launch_refuses_the_hook_files_of_an_older_servo(target, tmp_path, name):
    """GH-90: the run is gated by the target's own copies. Those from before the gate's time
    limit let a slow oracle's run stop unchecked, whatever install.json says."""
    approved(target, tmp_path)
    assert launch(target, "claude", "--budget-usd", "5").returncode == 0
    copy = target / ".servo" / name
    copy.write_text(copy.read_text().replace("gate_timeout", "old_name"))
    commit(target)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "stale_stop_hook" in proc.stderr and proc.stdout == ""
    assert f"/{name} over it" in proc.stderr


def test_launch_refuses_unapproved(target, tmp_path):
    assert check(target, tmp_path).returncode == 0
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "unapproved_ready" in proc.stderr


def test_launch_refuses_dirty_tree_and_hash_mismatch(target, tmp_path):
    approved(target, tmp_path)
    with open(target / "oracle.sh", "a") as fh:
        fh.write("exit 1\n")
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "dirty_tree" in proc.stderr
    subprocess.run(["git", "-C", str(target), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "y"], check=True)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "frozen_hash_mismatch" in proc.stderr


def test_launch_refuses_missing_component(target, tmp_path):
    approved(target, tmp_path)
    (target / "docs/specs/001-a/oracle/a/checks.json").unlink()
    commit(target)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "no_approved_component" in proc.stderr


def test_component_must_be_approved_and_installed(target, tmp_path):
    """Only an approved spec-oracle that oracle.sh actually runs is a stop condition."""
    install_component(target, "docs/specs/002-b/oracle/b", status="proposed", name="b")
    (target / "docs/specs/003-c/oracle/c").mkdir(parents=True)  # approved, never installed
    (target / "docs/specs/003-c/oracle/c/checks.json").write_text(
        json.dumps({"approval_status": "approved"}))
    commit(target)
    proc = check(target, tmp_path)
    data = json.loads((target / ".servo/ready/g.json").read_text())
    passed = [c["message"] for c in data["checks"] if c["code"] == "approved_component"]
    assert proc.returncode == 0 and passed == ["approved: docs/specs/001-a/oracle/a/checks.json"]


def test_legacy_location_counts(tmp_path):
    t = tmp_path / "legacy"
    install_component(t, ".servo/spec-oracles/a")
    sys.path.insert(0, str(READY_PY.parent))
    import ready
    assert ready.approved_components(t) == [".servo/spec-oracles/a/checks.json"]


def test_approved_criteria_are_pinned(target, tmp_path):
    approved(target, tmp_path)
    pins = json.loads((target / ".servo/ready/g.json").read_text())["pins"]
    assert "docs/specs/001-a/oracle/a/checks.json" in pins


def test_judged_config_is_not_an_evaluability_basis(target, tmp_path):
    (target / "docs/specs/001-a/oracle/a/checks.json").unlink()
    judge = target / ".servo/judge"
    judge.mkdir(parents=True)
    (judge / "config.json").write_text(json.dumps(
        {"approval_status": "approved", "approved_by": "self", "approved_content_hash": "h"}))
    commit(target)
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
    assert "oracle/a/checks.json" in prompt and "$5.0" in prompt and "host: claude" in prompt
    assert "Make tests pass." in prompt


def test_real_spec_oracle_approval_is_counted(tmp_path):
    """Item 3 regression: init + spec-oracle plan/install/approve is enough for `ready`.
    Before the fix `ready` only counted `.servo/spec-oracles/*/plan.json`, which nothing
    writes, so a real project could never pass."""
    t = tmp_path / "real"
    spec = t / "docs/specs/001-x"
    spec.mkdir(parents=True)
    (t / "pytest.ini").write_text("[pytest]\n")
    (t / "README.md").write_text("x\n")
    (spec / "spec.md").write_text("# X\n\n## Acceptance Criteria\n\n"
                                  "1. The file `README.md` exists.\n")
    skills = READY_PY.parent.parent
    so = skills / "spec-oracle"
    def step(*argv):
        subprocess.run([sys.executable, *map(str, argv)], check=True, capture_output=True)
    step(skills / "init/init.py", t, "--no-register-hooks")
    step(so / "oracle_plan.py", t, spec / "spec.md")
    plan_file = spec / "oracle/001-x/checks.json"  # the human step: elaborate each check
    plan = json.loads(plan_file.read_text())
    plan["checks"][0]["path"] = "README.md"
    plan_file.write_text(json.dumps(plan))
    step(so / "oracle_overlay.py", "install", t, spec, "001-x")
    step(so / "oracle_overlay.py", "approve", t, spec, "001-x")
    sys.path.insert(0, str(READY_PY.parent))
    import ready
    assert ready.approved_components(t) == ["docs/specs/001-x/oracle/001-x/checks.json"]


# ---------------------------------------------------------------- run ledger (items 1, 2, 6)

def book_of(target):
    return [json.loads(x) for x in (target / ".git/servo/ledger.jsonl").read_text().splitlines()]


def ledger_of(target):
    """The launched runs' entries, without those of the readiness judge."""
    return [e for e in book_of(target) if not str(e.get("run_id")).startswith("judge-")]


def stop(target, decision, run_id):
    sys.path.insert(0, str(READY_PY.parent))
    import ledger
    ledger.append(ledger.ledger_path(target),
                  {"kind": "observe", "run_id": run_id, "decision": decision})


def test_launch_marks_the_run_unattended_and_reserves_its_cap(target, tmp_path):
    approved(target, tmp_path)
    proc = launch(target, "claude", "--budget-usd", "5")
    argv = proc.stdout.split()
    (entry,) = ledger_of(target)
    sys.path.insert(0, str(READY_PY.parent))
    import ledger
    assert argv[:3] == ["env", f"{ledger.UNATTENDED_ENV}=1",
                        f"{ledger.RUN_ID_ENV}={entry['run_id']}"]
    assert argv[9:12] == ["60", "claude", "-p"]  # after the pins and the `timeout` words
    assert entry["kind"] == "launch" and entry["goal"] == "g" and entry["reserved"] == 5.0
    assert entry["unit"] == "usd" and entry["fingerprint"].startswith("sha256:")


def test_copilot_launch_reports_usage_to_a_file_the_ledger_settles_from(target, tmp_path):
    approved(target, tmp_path)
    proc = launch(target, "copilot", "--credits", "40")
    argv = proc.stdout.split()
    usage = argv[argv.index("--usage-output-file") + 1]
    (entry,) = ledger_of(target)
    assert entry["usage_file"] == usage and entry["reserved"] == pytest.approx(41.005)
    assert Path(usage).parent.is_dir()  # bug 026: nothing else makes it
    Path(usage).write_text(json.dumps({"totalNanoAiu": 9e9}))
    status = json.loads(run("spend", "status", "--target", str(target)).stdout)
    assert status["runs"][0]["settled"] == 9.0 and status["spent"]["credits"] == 9.0


def test_a_launch_that_cannot_make_the_usage_folder_holds_no_budget(target, tmp_path):
    """Bug 026."""
    approved(target, tmp_path)
    (target / ".git/servo/usage").write_text("in the way")
    proc = launch(target, "copilot", "--credits", "40")
    assert proc.returncode == 2 and "refused (no_usage_folder)" in proc.stderr, proc.stderr
    assert proc.stdout == "" and ledger_of(target) == []
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0  # it needs none


def test_a_claude_launch_makes_no_usage_folder(target, tmp_path):
    approved(target, tmp_path)
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0
    assert [p.name for p in (target / ".git/servo").iterdir()] == ["ledger.jsonl"]


def test_the_usage_folder_stays_out_of_git(target, tmp_path, monkeypatch):
    """Bug 026: the ledger may be in the repository. An untracked usage file would count as
    uncommitted work (bug 010), and as a file that a later run must leave as it is (bug 024)."""
    monkeypatch.setenv("SERVO_LEDGER", str(target / "led/ledger.jsonl"))
    approved(target, tmp_path)
    argv = launch(target, "copilot", "--credits", "40").stdout.split()
    usage = Path(argv[argv.index("--usage-output-file") + 1])
    assert usage.parent == target / "led/usage" and usage.parent.is_dir()
    usage.write_text("{}")
    seen = subprocess.run(["git", "-C", str(target), "status", "--porcelain", "-uall"],
                          capture_output=True, text=True, check=True).stdout
    assert "led/ledger.jsonl" in seen and "usage" not in seen


def test_copilot_launch_trusts_the_folder_for_that_run(target, tmp_path):
    """W18 (second live check): `copilot -p` in a folder it does not trust skips the
    repository's hooks, so the printed command ran ungated. `--trust-folder` trusts
    the folder for that one run, and saves nothing."""
    approved(target, tmp_path)
    assert "--trust-folder" in launch(target, "copilot", "--credits", "40").stdout.split()


def ceiling(target, data):
    (target / ".servo").mkdir(exist_ok=True)
    (target / ".servo/spend.json").write_text(json.dumps(data))
    commit(target)


def test_ceiling_caps_the_printed_budget_then_refuses_when_exhausted(target, tmp_path):
    ceiling(target, {"usd": 8})
    approved(target, tmp_path)
    first = launch(target, "claude", "--budget-usd", "5")
    assert "--max-budget-usd 5" in first.stdout
    second = launch(target, "claude", "--budget-usd", "5")
    assert second.returncode == 0 and "--max-budget-usd 3" in second.stdout
    assert "lowered" in second.stderr
    third = launch(target, "claude", "--budget-usd", "5")
    assert third.returncode == 2 and third.stdout == ""
    assert "spend_ceiling_exhausted" in third.stderr and "unknown" in third.stderr
    rid = ledger_of(target)[0]["run_id"]
    assert run("spend", "record", "--target", str(target), "--run", rid,
               "--usd", "0.5").returncode == 0
    fourth = launch(target, "claude", "--budget-usd", "5")
    assert "--max-budget-usd 4.5" in fourth.stdout


def test_goal_ceiling_and_copilot_floor(target, tmp_path):
    ceiling(target, {"credits": 1000, "goals": {"g": {"credits": 60}}})
    approved(target, tmp_path)
    first = launch(target, "copilot", "--credits", "50")
    assert "--max-ai-credits 50" in first.stdout
    proc = launch(target, "copilot", "--credits", "50")  # 60 - 51.005 left: below the floor
    assert proc.returncode == 2 and "spend_ceiling_exhausted" in proc.stderr


def test_bad_ceiling_file_refuses(target, tmp_path):
    (target / ".servo").mkdir(exist_ok=True)
    (target / ".servo/spend.json").write_text("{nope")
    commit(target)
    approved(target, tmp_path)
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and "bad_spend_ceiling" in proc.stderr


def test_repeat_failure_refuses_until_a_pin_changes_or_the_owner_overrides(target, tmp_path):
    approved(target, tmp_path)
    assert ledger_of(target) == []  # check records its judge call, and no run
    launch(target, "claude", "--budget-usd", "1")
    stop(target, "plateau", ledger_of(target)[0]["run_id"])
    proc = launch(target, "claude", "--budget-usd", "1")
    assert proc.returncode == 2 and "repeat_failure" in proc.stderr and "plateau" in proc.stderr
    again = check(target, tmp_path)
    assert again.returncode == 1 and "repeat_failure" in again.stderr
    # The owner overrides explicitly: recorded in the ledger, then launch works.
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 2
    over = run("override", "--target", str(target), "--goal", "g", "--reason", "flaky CI")
    assert over.returncode == 0
    assert ledger_of(target)[-1]["kind"] == "override"
    assert check(target, tmp_path).returncode == 0
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0


def test_repeat_failure_released_by_new_evidence(target, tmp_path):
    approved(target, tmp_path)
    launch(target, "claude", "--budget-usd", "1")
    stop(target, "cap", ledger_of(target)[0]["run_id"])
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt",
               "Make tests pass, starting with test_a.", "--mutation-perimeter",
               str(target / "perimeter.json"), "--budget-usd", "5", env=stub(tmp_path, GOOD))
    assert proc.returncode == 0


def test_override_needs_a_reason_and_an_artifact(target, tmp_path):
    assert run("override", "--target", str(target), "--goal", "g", "--reason",
               "x").returncode == 2
    approved(target, tmp_path)
    assert run("override", "--target", str(target), "--goal", "g").returncode != 0


# ---------------------------------------------------------------- jig v3 slices (item 5)

SLICE = "---\nstatus: {status}\n---\n# Slice 02\n\n## Acceptance Criteria\n\n1. Tests pass.\n"


def write_slice(target, status="ready", rel="docs/specs/007-limit/slice-02-limit.md"):
    path = target / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SLICE.format(status=status))
    commit(target)
    return path


def check_slice(target, tmp_path, path, *goal):
    return run("check", "--target", str(target), *goal, "--slice", str(path),
               "--mutation-perimeter", str(target / "perimeter.json"), "--budget-usd", "5",
               env=stub(tmp_path, GOOD))


def test_slice_is_the_brief_and_its_id_the_default_goal(target, tmp_path):
    path = write_slice(target)
    proc = check_slice(target, tmp_path, path)
    assert proc.returncode == 0, proc.stderr
    data = json.loads((target / ".servo/ready/007-02.json").read_text())
    assert data["slice"] == {"id": "007-02", "path": "docs/specs/007-limit/slice-02-limit.md"}
    assert "1. Tests pass." in data["objective"] and "status:" not in data["objective"]
    assert "Jig-Spec: 007-02" in data["objective"]
    asked = data["objective"].partition("\n\n")[0]
    assert "Follow jig's `build` skill" in asked  # GH-95: a worker not told skipped its steps
    assert "docs/specs/007-limit/slice-02-limit.md" in data["pins"]


def test_slice_must_be_ready(target, tmp_path):
    for status in ("draft", "done"):
        proc = check_slice(target, tmp_path, write_slice(target, status))
        assert proc.returncode == 2 and "slice_not_ready" in proc.stderr


def test_slice_needs_frontmatter_and_a_slice_path(target, tmp_path):
    bad = write_slice(target, rel="notes/slice.md")
    proc = check_slice(target, tmp_path, bad)
    assert proc.returncode == 2 and "not_a_slice" in proc.stderr
    path = write_slice(target)
    path.write_text("# no frontmatter\n")
    commit(target)
    proc = check_slice(target, tmp_path, path)
    assert proc.returncode == 2 and "not_a_slice" in proc.stderr


def test_editing_the_slice_after_approval_refuses_launch(target, tmp_path):
    path = write_slice(target)
    assert check_slice(target, tmp_path, path).returncode == 0
    assert run("approve", "--target", str(target), "--goal", "007-02").returncode == 0
    path.write_text(path.read_text() + "2. Also fast.\n")
    commit(target)
    proc = run("launch", "--target", str(target), "--goal", "007-02", "--host", "claude",
               "--budget-usd", "1")
    assert proc.returncode == 2 and "frozen_hash_mismatch" in proc.stderr


def test_goal_is_required_without_a_slice(target, tmp_path):
    proc = run("check", "--target", str(target), "--prompt", "x")
    assert proc.returncode == 2 and "bad_goal_id" in proc.stderr


def test_ceiling_is_pinned_at_approval(target, tmp_path):
    """Owner, 2026-12-17: a ceiling changed after approval needs fresh approval."""
    ceiling(target, {"usd": 8})
    approved(target, tmp_path)
    assert ".servo/spend.json" in json.loads((target / ".servo/ready/g.json").read_text())["pins"]
    ceiling(target, {"usd": 800})  # raised in a later commit, e.g. by a run
    proc = launch(target, "claude", "--budget-usd", "5")
    assert proc.returncode == 2 and proc.stdout == ""
    assert "spend_ceiling_changed" in proc.stderr and "approve" in proc.stderr
    approved(target, tmp_path)  # the ready artifact is ignored (bug 010): no commit needed
    assert launch(target, "claude", "--budget-usd", "5").returncode == 0


def test_ceiling_added_or_removed_after_approval_refuses(target, tmp_path):
    approved(target, tmp_path)
    ceiling(target, {"usd": 8})
    assert "spend_ceiling_changed" in launch(target, "claude", "--budget-usd", "5").stderr
    approved(target, tmp_path)
    (target / ".servo/spend.json").unlink()
    commit(target)
    assert "spend_ceiling_changed" in launch(target, "claude", "--budget-usd", "5").stderr


def spend_status(target, *goal):
    return json.loads(run("spend", "status", "--target", str(target), *goal).stdout)


def test_the_judges_cost_is_printed_and_counts_towards_the_ceiling(target, tmp_path):
    """GH-97: a check is paid too, and its cost was dropped."""
    ceiling(target, {"usd": 8, "goals": {"g": {"usd": 5}}})
    args = ("check", "--target", str(target), "--prompt", "Make tests pass.",
            "--mutation-perimeter", str(target / "perimeter.json"), "--budget-usd", "5")
    for goal, cost in (("other", 0.5), ("g", 0.083)):
        proc = run(*args, "--goal", goal, env=stub(tmp_path, GOOD, cost=cost))
        assert proc.returncode == 0 and f"the judge cost ${cost:.4f}" in proc.stdout, proc.stderr
    status = spend_status(target)
    assert status["spent"]["usd"] == 0.583 and status["remaining"]["usd"] == pytest.approx(7.417)
    assert status["runs"] == [] and status["unknown_judge_calls"] == 0
    assert [c["settled"] for c in status["judge_calls"]] == [0.5, 0.083]
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0
    proc = launch(target, "claude", "--budget-usd", "5")
    assert "--max-budget-usd 4.917" in proc.stdout, proc.stderr


def test_an_unknown_judge_cost_is_never_counted_as_zero(target, tmp_path):
    proc = check(target, tmp_path, None)  # a reply that is not JSON
    assert proc.returncode == 1 and "cost is unknown" in proc.stderr
    status = spend_status(target)
    assert status["unknown_judge_calls"] == 1 and status["spent"]["usd"] == 1
    (call,) = status["judge_calls"]
    assert call["settled"] is None
    assert f"spend record --target {target} --run {call['run_id']} --usd X" in proc.stderr
    assert run("spend", "record", "--target", str(target), "--run", call["run_id"],
               "--usd", "0.1").returncode == 0
    assert spend_status(target)["spent"]["usd"] == 0.1


@pytest.mark.parametrize("cost,spent", [(0.2, 0.2), (True, 1), (-1, 1), ("0.1", 1), (None, 1)])
def test_a_failed_judge_call_still_reports_its_cost(target, tmp_path, cost, spent):
    env = stub(tmp_path, None)
    reply = json.dumps({"is_error": True, "result": "over budget", "total_cost_usd": cost})
    Path(env["SERVO_READY_CLAUDE_BIN"]).write_text(f"#!/bin/sh\necho '{reply}'\nexit 1\n")
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5", env=env)
    assert proc.returncode == 1 and "judge_unavailable" in proc.stderr
    assert spend_status(target)["spent"]["usd"] == spent


def test_no_judge_call_when_its_cost_cannot_be_recorded(target, tmp_path):
    called = tmp_path / "called"
    judge = tmp_path / "judge"
    judge.write_text(f"#!/bin/sh\ntouch '{called}'\n")
    judge.chmod(0o755)
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5", env={"SERVO_READY_CLAUDE_BIN": str(judge),
                                         "SERVO_LEDGER": str(tmp_path)})  # a folder
    assert proc.returncode == 2 and "ledger_unwritable" in proc.stderr
    assert not called.exists()


def test_a_judge_that_never_started_cost_nothing(target, tmp_path):
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5")  # the default stand-in does not exist
    assert proc.returncode == 1 and spend_status(target)["spent"]["usd"] == 0


def test_the_judge_call_is_capped_and_no_run(target, tmp_path):
    approved(target, tmp_path)
    launch(target, "claude", "--budget-usd", "1")
    stop(target, "plateau", ledger_of(target)[0]["run_id"])
    env, log = stub(tmp_path, GOOD), tmp_path / "argv"
    judge = Path(env["SERVO_READY_CLAUDE_BIN"])
    judge.write_text(f"#!/bin/sh\necho \"$@\" > '{log}'\n" + judge.read_text())
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--mutation-perimeter", str(target / "perimeter.json"), "--budget-usd", "5",
               env=env)  # the same evidence as the failed run's approval (bug 008)
    assert "--max-budget-usd 1 " in log.read_text()
    assert "repeat_failure" in proc.stderr  # the judge calls did not hide the failed run


def test_ceiling_change_is_not_new_evidence_for_a_failed_goal(target, tmp_path):
    approved(target, tmp_path)
    launch(target, "claude", "--budget-usd", "1")
    stop(target, "plateau", ledger_of(target)[0]["run_id"])
    ceiling(target, {"usd": 50})
    assert "repeat_failure" in check(target, tmp_path).stderr


@pytest.mark.parametrize("code", [2, 3, 127])
def test_oracle_env_error_is_not_ready(target, tmp_path, code):
    """Live-run finding: an approved but unrunnable component makes oracle.sh exit 2
    (the gate fails open on it), yet check said ready. A failing oracle (exit 1) is the
    normal starting point of a run and stays fine."""
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(FAILING, f"exit {code}\n", 1))
    commit(target)
    proc = check(target, tmp_path)
    assert proc.returncode == 1 and "oracle_env_error" in proc.stderr
    oracle.write_text(oracle.read_text().replace(f"exit {code}\n", FAILING, 1))
    commit(target)
    assert check(target, tmp_path).returncode == 0


def test_an_oracle_that_already_passes_is_not_ready(target, tmp_path):
    """Live slice run: the untouched code scored 0.6 against the default 0.5 threshold, so
    the gate would have accepted the first stop with none of the work done."""
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(FAILING, "exit 0\n", 1))
    commit(target)
    proc = check(target, tmp_path)
    assert proc.returncode == 1 and "oracle_already_passes" in proc.stderr
    assert run("approve", "--target", str(target), "--goal", "g").returncode != 0
    assert launch(target, "claude", "--budget-usd", "5").returncode == 2


@pytest.mark.parametrize("body", [
    "exit 1\n",
    "echo 'oracle: composite=0.0000 threshold=100%'; exit 1\n",
    "echo 'oracle: composite= threshold=0.5'; exit 1\n",
    "echo 'oracle: composite=nan threshold=0.5'; exit 1\n",
    "echo 'oracle: composite=0.0000 threshold=0.5' >&2; exit 1\n"])
def test_an_oracle_that_fails_without_a_score_is_not_ready(target, tmp_path, body):
    """A crashed oracle.sh (an unset variable under `set -u`, THRESHOLD=100%) also exits 1.
    Check read that as work left to do, and the run could then never pass."""
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(FAILING, body, 1))
    commit(target)
    proc = check(target, tmp_path)
    assert proc.returncode == 1 and "oracle_unscored" in proc.stderr
    assert run("approve", "--target", str(target), "--goal", "g").returncode != 0


@pytest.mark.parametrize("body,judged", [
    (FAILING, True), ("exit 0\n", False), ("exit 1\n", False), ("exit 3\n", False)])
def test_the_paid_judge_runs_only_for_a_usable_oracle(target, tmp_path, body, judged):
    """The oracle run is free and the judge is paid: a refused oracle settles the verdict."""
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(FAILING, body, 1) + "# edited\n")
    commit(target)
    env, calls = stub(tmp_path, GOOD), tmp_path / "calls"
    judge = Path(env["SERVO_READY_CLAUDE_BIN"])
    judge.write_text(judge.read_text().replace("#!/bin/sh\n", f"#!/bin/sh\necho x >> '{calls}'\n"))
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
               "--budget-usd", "5", env=env)
    assert calls.exists() is judged, proc.stderr
    codes = [c["code"] for c in json.loads((target / ".servo/ready/g.json").read_text())["checks"]]
    assert ("judge_skipped" in codes) is not judged


@pytest.mark.parametrize("later,args,code", [
    ("exit 2\n", (), "oracle_env_error"),
    ("exit 1\n", (), "oracle_unscored"),
    ("echo 'oracle: composite=1.0 threshold=0.5'; exit 0\n", (), "oracle_already_passes"),
    ("sleep 2; " + FAILING, ("--hook-timeout", "1"), "oracle_exceeds_hook_timeout"),
    (FAILING, (), None)])
def test_launch_runs_the_approved_oracle_again(target, tmp_path, later, args, code):
    """A plugin update can break an approved oracle without changing a pinned file: the gate
    then exits 2 and lets the run stop unchecked. Launch must see the oracle work today."""
    engine, oracle = tmp_path / "engine.sh", target / "oracle.sh"
    engine.write_text(FAILING)  # outside the target, like the plugin's checks.py
    oracle.write_text(oracle.read_text().replace(FAILING, f". '{engine}'\n", 1))
    commit(target)
    approved(target, tmp_path)
    engine.write_text(later)
    proc = launch(target, "claude", "--budget-usd", "5", *args)
    runs = json.loads(run("spend", "status", "--target", str(target)).stdout)["runs"]
    if code is None:
        assert proc.returncode == 0 and len(runs) == 1, proc.stderr
    else:
        assert proc.returncode == 2 and code in proc.stderr and proc.stdout == ""
        assert not runs  # a refused launch reserves nothing


# ---------------------------------------------------------------- bug 008: tool grants

GRANTS = {"claude": ("--permission-mode", "--allowedTools", "--allowed-tools", "--settings"),
          "copilot": ("--allow-tool", "--allow-all-tools", "--allow-all")}


@pytest.mark.parametrize("host,cap", [("claude", ("--budget-usd", "1")),
                                      ("copilot", ("--credits", "40"))])
def test_launch_grants_the_headless_worker_its_tools(target, tmp_path, host, cap):
    """Bug 008: headless, a worker with no granted tools cannot edit, run the tests or
    commit, so the gate stays at 0 and the Stop hook ends the run as plateau. The printed
    command must itself grant them: a target's own settings are ignored in an untrusted
    folder, and hopper runs the command as printed."""
    approved(target, tmp_path)
    argv = launch(target, host, *cap).stdout.split()
    assert any(flag in argv for flag in GRANTS[host]), argv


def argv_of(proc):
    assert proc.returncode == 0, proc.stderr
    return shlex.split(proc.stdout)


def flag_value(argv, flag):
    assert argv.count(flag) == 1, argv
    return argv[argv.index(flag) + 1]


def note_of(argv):
    """The note `launch` adds after the approved objective (spec 052-03)."""
    prompt = flag_value(argv, "-p")
    assert prompt.startswith("Make tests pass.\n\n"), prompt
    return prompt[len("Make tests pass.\n\n"):]


def test_claude_grant_is_the_perimeter_and_nothing_wider(target, tmp_path):
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    assert flag_value(argv, "--permission-mode") == "dontAsk"
    perms = json.loads(flag_value(argv, "--settings"))["permissions"]
    allow, deny = set(perms["allow"]), set(perms["deny"])
    for rule in ("Edit(src/**)", "Write(src/**)", "Read", "Glob", "Grep",
                 "Bash(python3 -m pytest)", "Bash(./oracle.sh)",
                 "Bash(git add *)", "Bash(git commit *)", "Agent", "Task"):
        assert rule in allow, rule
    component = "docs/specs/001-a/oracle/a"
    for rule in ("Edit(src/vendor/**)", "Write(src/vendor/**)", "Edit(oracle.sh)",
                 "Write(oracle.sh)", "Edit(.servo/**)", "Edit(.claude/**)", "Edit(.github/**)",
                 f"Edit({component}/**)", f"Write({component}/**)", "Edit(.git/**)",
                 "Write(.git/**)", "Edit(**/.git/**)", "Write(**/.git/**)", "Write(**/.git)",
                 "Edit(perimeter.json)", "Write(perimeter.json)",
                 "Bash(git push)", "Bash(git push *)"):
        assert rule in deny, rule
    commands = {r for r in allow if r.startswith("Bash(")}
    # Exactly as written: extra arguments could add flags (`make test --eval=...`) or
    # `git diff --output=oracle.sh`. Only these git subcommands take arguments.
    exact = {"python3 -m pytest", "pytest", "./oracle.sh", "git diff", "git log",
             "git branch --show-current", "git add", "git commit", "git status",
             "git rev-parse", "git ls-files", "python3 -I .servo/ledger.py"}  # the time left
    with_args = {"git add", "git commit", "git status", "git rev-parse", "git ls-files"}
    # Harmless built-ins, with arguments: they cannot change what judges the run.
    with_args |= {"ls", "mkdir"}
    exact |= {"ls", "pwd"}
    assert commands == {f"Bash({c})" for c in exact} | {f"Bash({c} *)" for c in with_args}
    edits = {r for r in allow if r.startswith(("Edit(", "Write("))}
    assert edits == {"Edit(src/**)", "Write(src/**)"}
    others = allow - edits - {r for r in allow if r.startswith("Bash(")}
    assert others == {"Read", "Glob", "Grep", "Agent", "Task"}
    assert not {"Bash(*)", "Bash", "Edit", "Write"} & allow
    for wide in ("bypassPermissions", "acceptEdits", "--dangerously-skip-permissions",
                 "--allow-dangerously-skip-permissions"):
        assert wide not in argv


def test_copilot_grant_is_scoped_and_denies_push(target, tmp_path):
    """What it may edit is in test_launch_copilot.py (bug 020)."""
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", "--credits", "40"))
    allowed = [argv[i + 1] for i, a in enumerate(argv) if a == "--allow-tool"]
    denied = [argv[i + 1] for i, a in enumerate(argv) if a == "--deny-tool"]
    assert [d for d in denied if not d.startswith("write(")] == ["shell(git push)"]
    assert not any(a.startswith("--allow-all") for a in argv)
    granted = ["pytest", "./oracle.sh", "git add", "git commit", "git status", "git rev-parse",
               "git ls-files", "ls", "pwd", "mkdir"]
    assert {a for a in allowed if not a.startswith("write")} == {f"shell({c})" for c in granted}


def test_launch_has_no_jig_flag(target, tmp_path):
    """The owner removed `--jig` (2026-12-20): under jig's unattended Stop hook the worker
    hands off, and the grant names nothing of jig's."""
    approved(target, tmp_path)
    jig = tmp_path / "plugin/bin/jig"  # one the old flag would have granted
    jig.parent.mkdir(parents=True)
    jig.write_text("#!/bin/sh\n")
    jig.chmod(0o755)
    proc = launch(target, "claude", "--budget-usd", "1", "--jig", str(jig))
    assert proc.returncode == 2 and "unrecognized arguments: --jig" in proc.stderr, proc.stderr
    assert proc.stdout == ""
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    assert "jig" not in flag_value(argv, "--settings") and "jig" not in note_of(argv)


@pytest.mark.parametrize("perimeter", [
    {}, {"allow": []}, {"allow": "src/**"}, {"allow": [""]}, {"allow": ["/etc/**"]},
    {"allow": ["../x/**"]}, {"allow": ["src/**"], "command": ["pytest"]},
    {"allow": ["src/**"], "deny": "x"}, [], {"allow": ["~/x/**"]},
    {"allow": ["src/**\n**"]},
    # since 2026-12-20 the commands go in .servo/launch.json
    {"allow": ["src/**"], "commands": ["python3 -m pytest"]},
])
def test_check_refuses_a_perimeter_that_grants_nothing_definite(target, tmp_path, perimeter):
    (target / "perimeter.json").write_text(json.dumps(perimeter))
    commit(target)
    proc = check(target, tmp_path)
    assert proc.returncode == 1, proc.stderr
    assert "mutation_perimeter_invalid" in proc.stderr
    if isinstance(perimeter, dict) and "commands" in perimeter:
        assert ".servo/launch.json" in proc.stderr and "allowed_commands" in proc.stderr


@pytest.mark.parametrize("command", ["python3 -m pytest", "pytest -q tests", "npm test",
                                     "go test ./...", "cargo test", "make test",
                                     "python3 -m pytest -c pytest.ini", "pytest -E x",
                                     "python3 -m unittest", "npm run test"])
def test_the_launch_policy_names_the_commands(target, tmp_path, command):
    """The owner, 2026-12-20: `.servo/launch.json` is the one place for the commands. For
    Copilot see test_launch_copilot.py (bug 021)."""
    (target / ".servo/launch.json").write_text(json.dumps({"allowed_commands": [command],
                                                            "timeout_minutes": 2}))
    commit(target)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    allow = json.loads(flag_value(argv, "--settings"))["permissions"]["allow"]
    assert f"Bash({command})" in allow and f"`{command}`" in note_of(argv)


def test_a_copilot_run_without_a_launch_policy_runs_no_tests(target, tmp_path):
    (target / ".servo/launch.json").unlink()
    commit(target)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", "--credits", "40"))
    tools = {argv[i + 1] for i, a in enumerate(argv) if a == "--allow-tool"}
    assert "shell(./oracle.sh)" in tools and "shell(pytest)" not in tools


@pytest.mark.parametrize("host,cap,policy,noted", [
    ("claude", ("--budget-usd", "5"), {"timeout_minutes": 40}, True),  # what `init` writes
    ("copilot", ("--credits", "40"), {"timeout_minutes": 40}, True),
    ("copilot", ("--credits", "40"), None, True),
    ("claude", ("--budget-usd", "5"), LAUNCH, False),
    ("codex", (), {"timeout_minutes": 40}, False)])  # is granted no command anyway
def test_check_says_when_the_worker_may_run_no_tests(target, tmp_path, host, cap, policy, noted):
    """Only a note: a target whose `./oracle.sh` runs the tests needs no other command."""
    path = target / ".servo/launch.json"
    path.unlink() if policy is None else path.write_text(json.dumps(policy))
    if subprocess.run(["git", "status", "--porcelain"], cwd=target, capture_output=True,
                      text=True).stdout:
        commit(target)
    proc = check(target, tmp_path, extra=(*cap, "--host", host))
    assert proc.returncode == 0 or host == "codex", proc.stderr
    assert ("names no test command" in proc.stderr) == noted, proc.stderr
    if noted:
        assert ".servo/launch.json" in proc.stderr and "allowed_commands" in proc.stderr
        assert "will refuse" not in proc.stderr


def test_a_bad_launch_policy_stops_a_copilot_run_too(target, tmp_path):
    (target / ".servo/launch.json").write_text(json.dumps({**LAUNCH,
                                                            "allowed_commands": ["bash"]}))
    commit(target)
    proc = check(target, tmp_path)
    assert "will refuse (bad_launch_policy)" in proc.stderr, proc.stderr
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0
    proc = launch(target, "copilot", "--credits", "40")
    assert proc.returncode == 2 and "bad_launch_policy" in proc.stderr and proc.stdout == ""


def test_copilot_needs_no_time_limit_and_codex_no_policy(target, tmp_path):
    """Only a Claude run has servo's time limit; Codex is granted no command."""
    (target / ".servo/launch.json").write_text('{"allowed_commands": ["pytest"]}')
    commit(target)
    proc = check(target, tmp_path, extra=("--credits", "40", "--host", "copilot"))
    assert proc.returncode == 0 and "will refuse" not in proc.stderr, proc.stderr
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0
    argv = argv_of(launch(target, "copilot", "--credits", "40"))
    assert "shell(pytest)" in {argv[i + 1] for i, a in enumerate(argv) if a == "--allow-tool"}
    (target / ".servo/launch.json").write_text('{"allowed_commands": ["bash"]}')
    commit(target)
    proc = check(target, tmp_path, extra=("--host", "codex"))
    assert "bad_launch_policy" not in proc.stderr, proc.stderr


def test_check_pins_the_perimeter_and_launch_refuses_an_edit(target, tmp_path):
    approved(target, tmp_path)
    data = json.loads((target / ".servo/ready/g.json").read_text())
    assert data["perimeter"] == "perimeter.json" and "perimeter.json" in data["pins"]
    wider = {**PERIMETER, "allow": ["**"]}
    (target / "perimeter.json").write_text(json.dumps(wider))
    commit(target)
    proc = launch(target, "claude", "--budget-usd", "1")
    assert proc.returncode == 2 and "frozen_hash_mismatch" in proc.stderr


def test_launch_refuses_an_approval_without_a_perimeter(target, tmp_path):
    """An artifact from before bug 008 names no perimeter: there is nothing to grant from."""
    approved(target, tmp_path)
    path = target / ".servo/ready/g.json"
    data = json.loads(path.read_text())
    data.pop("perimeter")
    path.write_text(json.dumps(data))
    proc = launch(target, "claude", "--budget-usd", "1")
    assert proc.returncode == 2 and "no_perimeter" in proc.stderr


def test_claude_worker_is_told_its_limits(target, tmp_path):
    """Probe (2026-12-19): the worker chained `./oracle.sh; echo ...` and
    `git add && git commit ...; echo`, each denied whole because `echo` is not granted, and
    then asked a person to approve Bash. The command tells it what it may do instead."""
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    note = note_of(argv)
    for part in ("src/**", "python3 -m pytest", "./oracle.sh", "git commit", "git push",
                 "on its own", "nobody", "ls and mkdir with arguments, and pwd exactly",
                 "rm, mv and cp are not granted"):
        assert part in note, part


def test_the_ready_artifact_is_not_left_untracked(target, tmp_path):
    """Bug 010 (probe 6 of bug 008): jig's unattended Stop hook blocks UNCOMMITTED on
    `.servo/ready/<goal>.json`, written at check and approve, after the tree was committed."""
    approved(target, tmp_path)
    assert (target / ".servo/ready/g.json").exists()
    out = subprocess.run(["git", "-C", str(target), "ls-files", "-o", "--exclude-standard",
                          "--", ".servo"], capture_output=True, text=True, check=True)
    assert out.stdout.split() == []
