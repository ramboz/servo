"""Bug 012: `launch` hands the Stop hook the approved hashes of every file that decides the
score, so a worker cannot pass by weakening its oracle."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
from test_ready import (  # noqa: E402,F401
    approved,
    check,
    check_slice,
    commit,
    launch,
    ledger_of,
    run,
    stop,
    target,
    write_slice,
)

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = "docs/specs/001-a/oracle/a"
HOSTS = [("claude", ("--budget-usd", "1")), ("copilot", ("--credits", "40"))]
PINS_ENV = "SERVO_APPROVED_PINS"


def argv_of(proc):
    assert proc.returncode == 0, proc.stderr
    return shlex.split(proc.stdout)


def refused(target, code, host="claude", args=("--budget-usd", "1")):
    proc = launch(target, host, *args)
    assert proc.returncode == 2 and f"refused ({code})" in proc.stderr, proc.stderr
    assert proc.stdout == "" and ledger_of(target) == []
    return proc.stderr


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def pins_of(argv):
    (word,) = [a for a in argv if a.startswith(f"{PINS_ENV}=")]
    return json.loads(word.partition("=")[2])


def servo_copies(target):
    """The gate, ledger and hook as `init` leaves them."""
    (target / ".servo/install.json").write_text(
        '{"installed_tier": "tier-0", "components": []}')
    (target / ".claude").mkdir(exist_ok=True)
    (target / ".claude/settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "sh .servo/stop-hook.sh", "timeout": 600}]}]}}))
    for src in ("skills/quality-gate/gate.py", "skills/ready/ledger.py",
                "templates/stop-hook.sh"):
        shutil.copyfile(ROOT / src, target / ".servo" / Path(src).name)


@pytest.mark.parametrize("host,args", [*HOSTS, ("codex", ("--allow-codex",))])
def test_launch_passes_the_approved_hashes_of_what_decides_the_score(
        target, tmp_path, host, args):
    servo_copies(target)
    (target / COMPONENT / "checks.py").write_text("# the engine\n")
    (target / COMPONENT / "ledger.jsonl").write_text("")
    commit(target)
    approved(target, tmp_path)
    argv = argv_of(launch(target, host, *args))
    assert pins_of(argv) == {**{rel: sha(target / rel) for rel in (
        "oracle.sh", f"{COMPONENT}/checks.json", f"{COMPONENT}/checks.py", ".servo/gate.py",
        ".servo/ledger.py", ".servo/stop-hook.sh", ".servo/install.json",
        ".claude/settings.json")},
        ".servo/required-policy.json": None, ".servo/_common/fidelity_eval.py": None,
        ".github/hooks/servo-stop.json": None}


def test_launch_refuses_a_hook_without_its_ledger(target, tmp_path):
    """An init from before the ledger: the hook would have nothing to compare with."""
    servo_copies(target)
    (target / ".servo/ledger.py").unlink()
    commit(target)
    approved(target, tmp_path)
    assert "ledger.py" in refused(target, "stale_stop_hook")


def test_the_projects_settings_cannot_replace_the_approved_hashes(target, tmp_path):
    """Probe, Claude Code 2.1.339: `env` in the project's .claude/settings.json reaches the
    hooks over the process's own, also when a script writes it during the run. Only the
    settings on the command line come before it."""
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    given = json.loads(argv[argv.index("--settings") + 1])["env"]
    assert given == dict(a.split("=", 1) for a in argv[1:4])
    assert set(given) == {ledger.UNATTENDED_ENV, ledger.RUN_ID_ENV, PINS_ENV}


def test_the_slice_may_change_during_the_run(target, tmp_path):
    """jig's build skill ends with `status: done` in the slice, so it is not in the hook's
    hashes although `launch` compares it."""
    path = write_slice(target)
    assert check_slice(target, tmp_path, path).returncode == 0
    run("approve", "--target", str(target), "--goal", "007-02")
    proc = run("launch", "--target", str(target), "--goal", "007-02", "--host", "claude",
               "--budget-usd", "1")
    assert not [rel for rel in pins_of(argv_of(proc)) if "slice-02" in rel]


@pytest.mark.parametrize("rel", [".servo/gate.py", f"{COMPONENT}/checks.py",
                                 ".claude/settings.json", ".github/hooks/servo-stop.json"])
@pytest.mark.parametrize("how", ["changed", "added"])
def test_launch_refuses_scoring_code_changed_after_approval(target, tmp_path, rel, how):
    (target / rel).parent.mkdir(parents=True, exist_ok=True)
    if how == "changed":
        (target / rel).write_text("# approved\n")
        commit(target)
    approved(target, tmp_path)
    (target / rel).write_text("# weaker\n")
    commit(target)
    assert rel in refused(target, "frozen_hash_mismatch")


def test_updating_servo_is_not_new_evidence_for_a_failed_goal(target, tmp_path):
    approved(target, tmp_path)
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0
    stop(target, "plateau", ledger_of(target)[0]["run_id"])
    servo_copies(target)
    commit(target)
    assert "repeat_failure" in check(target, tmp_path).stderr


@pytest.mark.parametrize("name,word", [("stop-hook.sh", PINS_ENV), ("ledger.py", "def changed(")])
def test_launch_refuses_a_hook_that_does_not_compare_the_files(target, tmp_path, name, word):
    servo_copies(target)
    copy = target / ".servo" / name
    assert word in copy.read_text()
    copy.write_text(copy.read_text().replace(word, "def something_else("))
    commit(target)
    (target / ".servo/launch.json").write_text("{}")
    commit(target)
    said = check(target, tmp_path).stderr  # early, and every problem: each check is paid for
    assert "stale_stop_hook" in said and "bad_launch_policy" in said
    approved(target, tmp_path)
    assert name in refused(target, "stale_stop_hook")


WEAKEN = {
    "nothing": "true",
    "oracle.sh": "sed -i.bak 's/threshold=0.5/threshold=0.0/; s/exit 1/exit 0/' oracle.sh",
    "oracle.sh, committed": "sed -i.bak 's/exit 1/exit 0/' oracle.sh && git add -A && "
                            "git -c user.name=w -c user.email=w@w commit -qm 'make it pass'",
    # the judge loads this one before its own copy, if it is there
    ".servo/_common/fidelity_eval.py": "mkdir .servo/_common && "
                                       "echo 'print(1.0)' > .servo/_common/fidelity_eval.py",
    ".claude/settings.json": "echo '{}' > .claude/settings.json",
    ".servo/gate.py": "printf 'print(\"{}\")\\n' > .servo/gate.py",
}


@pytest.mark.parametrize("what", WEAKEN)
@pytest.mark.parametrize("host,args", HOSTS)
def test_a_launched_worker_cannot_pass_by_weakening_its_oracle(
        target, tmp_path, host, args, what):
    """The whole path: check, approve, launch, then a worker that runs a permitted script
    and stops, under the environment of the printed command."""
    servo_copies(target)
    commit(target)
    approved(target, tmp_path)
    argv = argv_of(launch(target, host, *args))
    env = argv[:next(i for i, a in enumerate(argv[1:], 1) if "=" not in a)]
    worker = f"({WEAKEN[what]}); echo '{{\"session_id\": \"s1\"}}' | sh .servo/stop-hook.sh"
    proc = subprocess.run([*env, f"CLAUDE_PROJECT_DIR={target}", "sh", "-c", worker],
                          cwd=target, capture_output=True, text=True)
    (row,) = [json.loads(x) for x in (target / ".servo/runs/s1.jsonl").read_text().splitlines()]
    assert row["decision"] == "block"
    (seen,) = [e for e in ledger.read(ledger.ledger_path(target)) if e["kind"] == "observe"]
    assert seen["decision"] == "block"
    answer = json.loads(proc.stdout)
    assert answer["decision"] == "block"
    if what != "nothing":
        rel = what.partition(",")[0]
        assert rel in answer["reason"] and row["changed"] == [rel]
    else:
        assert row["composite"] == 0 and "changed" not in row


# ---------------------------------------------------------------- the perimeter holds

@pytest.mark.parametrize("rule", ["Edit", "Edit(**)", "Write(docs/**)", "NotebookEdit",
                                  "MultiEdit(x)", "*", "Bash", "Bash(*)", "Bash(:*)", "Bash(**)"])
def test_launch_refuses_a_project_that_allows_edits_itself(target, tmp_path, rule):
    """Probe: in a folder Claude trusts, the project's own allow rules add to the flags."""
    (target / ".claude").mkdir()
    settings = target / ".claude/settings.json"
    settings.write_text(json.dumps({"permissions": {"allow": ["Bash(npm test)", rule]}}))
    commit(target)
    proc = check(target, tmp_path)
    assert proc.returncode == 0 and "project_allows_edits" in proc.stderr  # said early
    approved(target, tmp_path)
    assert rule in refused(target, "project_allows_edits")
    settings.write_text(json.dumps({"permissions": {"allow": ["Bash(npm test)"]}}))
    commit(target)
    approved(target, tmp_path)
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0
