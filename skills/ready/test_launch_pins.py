"""Bug 012: `launch` hands the Stop hook the approved hashes of every file that decides the
score, so a worker cannot pass by weakening its oracle."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import hashlib
import json
import os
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
        ".servo/ledger.py", ".servo/stop-hook.sh", ".servo/patch-hook.sh",
        ".servo/install.json", ".claude/settings.json", ".github/hooks/servo-stop.json")},
        ".servo/required-policy.json": None, ".servo/_common/fidelity_eval.py": None}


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
    # bug 013: resolving it raised on Python 3.9 to 3.12, so the hook neither blocked nor recorded
    ".servo/loop": "ln -s loop .servo/loop",
    ".servo/x/y, in a folder that cannot be entered": "mkdir -p .servo/x/y && chmod 400 .servo/x",
}
if sys.platform == "darwin":  # can be loaded, but not looked at: must not pass for missing
    HIDE = "everyone deny readattr"
    WEAKEN[".servo/_common/fidelity_eval.py, a hidden link"] = (
        "mkdir -p src .servo/_common && echo 'print(1.0)' > src/evil.py && "
        "ln -s ../../src/evil.py .servo/_common/fidelity_eval.py && "
        f"chmod -h +a '{HIDE}' .servo/_common/fidelity_eval.py")
    WEAKEN[".servo/json, a hidden folder"] = (
        "mkdir .servo/json && echo 'print(1.0)' > .servo/json/__init__.py && "
        f"chmod +a '{HIDE},list' .servo/json")
    WEAKEN[".servo/__pycache__, hidden"] = (
        "mkdir -p .servo/__pycache__ && echo forged > .servo/__pycache__/gate.cpython-39.pyc && "
        f"chmod +a '{HIDE},list,delete_child' .servo/__pycache__")
    WEAKEN[".servo/_common/fidelity_eval.py, an unreadable link"] = (
        "mkdir -p src .servo/_common && echo 'print(1.0)' > src/evil.py && "
        "ln -s ../../src/evil.py .servo/_common/fidelity_eval.py && "
        "chmod -h 000 .servo/_common/fidelity_eval.py")


# Bug 015: root enters a folder whatever its mode, so it finds an empty `y` there, which changes no
# score. The hook still blocks; it just has nothing to name.
AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
NEEDS_PERMISSIONS = pytest.mark.skipif(AS_ROOT, reason="root ignores the folder's mode (bug 015)")


def test_an_unreadable_link_is_not_a_missing_file(tmp_path, monkeypatch):
    """Bug 013's review: Python 3.9 to 3.12 raise when they resolve one, yet it still opens."""
    realpath = os.path.realpath

    def as_before_3_13(path, **kw):
        if str(path).endswith("lib.py"):
            raise PermissionError(13, "Permission denied", str(path))
        return realpath(path, **kw)

    monkeypatch.setattr(os.path, "realpath", as_before_3_13)
    (tmp_path / ".servo").mkdir()
    approved_files = ledger.approved_state(tmp_path, [".servo/lib.py"])
    assert approved_files == {".servo/lib.py": None}
    (tmp_path / "evil.py").write_text("print(1.0)")
    (tmp_path / ".servo/lib.py").symlink_to("../evil.py")
    assert ledger.changed(tmp_path, approved_files) == [".servo/lib.py"]
    # there at approval, its content is still compared
    approved_files = ledger.approved_state(tmp_path, [".servo/lib.py"])
    assert ledger.changed(tmp_path, approved_files) == []
    (tmp_path / "evil.py").write_text("print(0.9)")
    assert ledger.changed(tmp_path, approved_files) == [".servo/lib.py"]


@pytest.mark.parametrize("module,name", [
    (ledger, "approved_state"),
    (shutil, "rmtree")])  # RecursionError in a very deep `__pycache__`, before Python 3.12
def test_files_that_cannot_be_compared_count_as_changed(tmp_path, monkeypatch, module, name):
    """A crash would end the run neither blocked nor recorded."""
    def fails(*_, **__):
        raise RuntimeError("something new")

    monkeypatch.setattr(module, name, fails)
    (said,) = ledger.changed(tmp_path, {".servo/gate.py": "sha256:0"})
    assert "something new" in said


def test_an_unreadable_file_is_not_a_missing_file(tmp_path):
    (tmp_path / ".servo").mkdir()
    approved_files = ledger.approved_state(tmp_path, [".servo/lib.py"])
    (tmp_path / ".servo/lib.py").write_text("print(1.0)")
    (tmp_path / ".servo/lib.py").chmod(0)
    assert ledger.changed(tmp_path, approved_files) == [".servo/lib.py"]


def test_a_link_to_itself_is_a_change_not_a_crash(tmp_path, monkeypatch):
    """Bug 013. Python 3.13 no longer raises there, so do what the older ones do."""
    resolve = Path.resolve

    def as_before_3_13(self, strict=False):
        if self.is_symlink() and os.readlink(self) == self.name:
            raise RuntimeError(f"Symlink loop from {str(self)!r}")
        return resolve(self, strict)

    monkeypatch.setattr(Path, "resolve", as_before_3_13)
    (tmp_path / ".servo").mkdir()
    (tmp_path / ".servo/gate.py").write_text("")
    approved_files = ledger.approved_state(tmp_path, [".servo/gate.py"])
    (tmp_path / ".servo/loop").symlink_to("loop")
    assert ledger.changed(tmp_path, approved_files) == [".servo/loop"]
    # one that was there at approval is no change, until it leads to code
    approved_files = ledger.approved_state(tmp_path, [".servo/gate.py"])
    assert ledger.changed(tmp_path, approved_files) == []
    (tmp_path / ".servo/loop").unlink()
    (tmp_path / ".servo/loop").symlink_to("gate.py")
    assert ledger.changed(tmp_path, approved_files) == [".servo/loop"]


@pytest.fixture
def unlock(target):
    """Undo what `WEAKEN` locks or hides, so that pytest can delete the folder."""
    yield
    folder = target / ".servo/x"
    if folder.exists():
        folder.chmod(0o700)
    if sys.platform == "darwin":
        for rel in ("json", "__pycache__"):
            subprocess.run(["chmod", "-N", str(target / ".servo" / rel)], capture_output=True)


@pytest.mark.parametrize("what", [
    pytest.param(w, marks=NEEDS_PERMISSIONS) if "cannot be entered" in w else w for w in WEAKEN])
@pytest.mark.parametrize("host,args", HOSTS)
def test_a_launched_worker_cannot_pass_by_weakening_its_oracle(
        target, tmp_path, unlock, host, args, what):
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
