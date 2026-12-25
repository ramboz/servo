"""Bug 024: a Copilot model that edits only with `apply_patch` can work, and still cannot take a
file out of its place. Copilot checks only where a patch moves a file to. A `preToolUse` hook
refuses the move, but lets it through when it times out; so the Stop hook records no `pass` when
a file outside `allow` changed or is gone. The spellings of a move below are the ones that
Copilot CLI 1.0.129 carried out (docs/bugs/024-...)."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
import ready as ready_py  # noqa: E402
from test_ready import (  # noqa: E402,F401
    COPILOT_FILE,
    PERIMETER,
    approved,
    argv_of,
    check,
    commit,
    launch,
    ledger_of,
    note_of,
    target,
)

ROOT = Path(__file__).resolve().parents[2]
CREDITS = ("--credits", "40")
HOOK = ROOT / "templates/patch-hook.sh"
PASSING = "echo 'oracle: composite=1.0000 threshold=0.5'\n"


def git(target, *args):
    done = subprocess.run(["git", "-C", str(target), "-c", "user.name=t", "-c", "user.email=t@t",
                           *args], capture_output=True, text=True, check=True)
    return done.stdout


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def ready(target, tmp_path):
    """An approved target with a test, whose oracle passes once `src/done` is there."""
    write(target / "tests/test_a.py", "assert False\n")
    write(target / "src/a.py", "old\n")
    write(target / ".gitignore", "*.log\n")
    write(target / "notes.txt", "the owner's, not in git\n")
    write(target / "gate.py", "import json, pathlib, sys\n"
          "ok = pathlib.Path('src/done').exists()\n"
          "print(json.dumps({'composite': 1.0 if ok else 0.0}))\nsys.exit(0 if ok else 1)\n")
    git(target, "add", "-A")
    git(target, "rm", "-q", "--cached", "notes.txt")
    git(target, "commit", "-qm", "work")
    approved(target, tmp_path)
    return target


def environment(argv):
    return dict(a.split("=", 1) for a in
                argv[1:next(i for i, a in enumerate(argv[1:], 1) if "=" not in a)])


def stopped(target, env, work, sid="s1"):
    """The Stop hook's row after a worker that did `work`. The `preToolUse` hook takes no part."""
    env = {**os.environ, **env, "CLAUDE_PROJECT_DIR": str(target),
           "SERVO_GATE_PY": str(target / ".servo/gate.py")}
    subprocess.run(["sh", "-c", f"touch src/done; {work}"], cwd=target, env=env, check=True,
                   capture_output=True)
    subprocess.run(["sh", ".servo/stop-hook.sh"], cwd=target, env=env, text=True, check=True,
                   input=json.dumps({"session_id": sid}), capture_output=True)
    return json.loads((target / f".servo/runs/{sid}.jsonl").read_text().splitlines()[-1])


@pytest.fixture
def run_env(ready):
    """The environment of a launched Copilot worker; the gate is a stand-in."""
    env = environment(argv_of(launch(ready, "copilot", *CREDITS)))
    pins = json.loads(env["SERVO_APPROVED_PINS"])
    write(ready / ".servo/gate.py", (ready / "gate.py").read_text())
    pins[".servo/gate.py"] = ledger._state(ready.resolve(), ".servo/gate.py")
    return {**env, "SERVO_APPROVED_PINS": json.dumps(pins)}


STAGED = "git -c user.name=t -c user.email=t@t commit -qm w"
COMMIT = f"git add -A; {STAGED}"


@pytest.mark.parametrize("work,names", [
    ("mv tests/test_a.py src/", ["tests/test_a.py"]),
    (f"mv tests/test_a.py src/; {COMMIT}", ["tests/test_a.py"]),
    # The commit still lacks the test, although the folder has it again.
    (f"mv tests/test_a.py src/; {COMMIT}; cp src/test_a.py tests/", ["tests/test_a.py"]),
    ("echo pass > tests/test_a.py", ["tests/test_a.py"]),
    ("git update-index --assume-unchanged tests/test_a.py; rm tests/test_a.py",
     ["tests/test_a.py"]),
    ("rm tests/test_a.py; ln -s ../src/a.py tests/test_a.py", ["tests/test_a.py"]),
    # Another spelling, which a disk that ignores case still finds; pytest does not.
    ("mv tests/test_a.py tests/x; mv tests/x tests/TEST_A.py", ["tests/test_a.py"]),
    ("mv tests x; mv x Tests", ["tests/test_a.py"]),
    ("mv tests src/tests; ln -s src/tests tests", ["tests/test_a.py"]),
    ("cp tests/test_a.py src/; rm tests/test_a.py; ln -s ../src/test_a.py tests/test_a.py",
     ["tests/test_a.py"]),
    ("chmod +x tests/test_a.py", ["tests/test_a.py"]),
    # In the folder and at HEAD all is well, but not on the run's branch.
    (f"H=$(git rev-parse HEAD); git rm -q tests/test_a.py; {STAGED}; git checkout -q $H",
     ["tests/test_a.py"]),
    (f"git tag t; git rm -q tests/test_a.py; {STAGED}; git replace HEAD t; git checkout -q t .",
     ["tests/test_a.py"]),
    ("git rm -q --cached tests/test_a.py", ["tests/test_a.py"]),  # gone in the next commit
    ("git branch -m other", ["the branch of this run (it is gone)"]),
    ("mv perimeter.json src/", ["perimeter.json"]),
    ("mv notes.txt src/", ["notes.txt"]),
    ("mv .git/servo/ledger.jsonl src/", ["the run ledger"]),
    ("echo > .git/servo/ledger.jsonl", ["the run ledger"]),
    ("sed -i.bak '1s/{/{ /' .git/servo/ledger.jsonl", ["the run ledger"]),
    # This run's own launch, which counts against the ceiling.
    ("sed -i.bak '$s/\"reserved\": [0-9.]*/\"reserved\": 0/' .git/servo/ledger.jsonl",
     ["the run ledger"]),
    ("sed -i.bak '$d' .git/servo/ledger.jsonl", ["the run ledger"]),
    ("rm .git/servo/launch/*", ["the record of what was there at launch"]),
    ("for f in .git/servo/launch/*; do echo '{}' > $f; done",
     ["the record of what was there at launch"]),
])
def test_no_pass_when_a_file_outside_allow_changed_or_is_gone(ready, run_env, work, names):
    row = stopped(ready, run_env, work)
    assert (row["decision"], row.get("changed")) == ("block", names)


@pytest.mark.parametrize("work", [
    "true",
    f"echo new > src/a.py; mkdir -p src/b; echo x > src/b/c.py; {COMMIT}",
    f"rm src/a.py; {COMMIT}",
    # What a test run leaves behind, ignored by git or not, and servo's own records.
    f"echo x > run.log; echo x > .coverage; mkdir -p .servo/gate-runs; {COMMIT}",
    f"git rm -q tests/test_a.py; {STAGED}; git revert -n HEAD; {STAGED}",
    f"git checkout -q -b other; echo new > src/a.py; {COMMIT}",
    "touch HEAD",  # git could take it for a commit's name
    # Another run of the same clone writes to the ledger too.
    "echo '{\"kind\": \"judge\", \"run_id\": \"other\"}' >> .git/servo/ledger.jsonl",
])
def test_a_run_that_kept_to_its_perimeter_passes(ready, run_env, work):
    row = stopped(ready, run_env, work)
    assert (row["decision"], row.get("changed")) == ("pass", None)
    assert stopped(ready, run_env, "true")["decision"] == "pass"  # its own records do not count


def test_the_oracle_cannot_change_a_file_either(ready, run_env):
    """The files are compared again after the gate, which runs the project's code."""
    gate = "import pathlib\npathlib.Path('tests/test_a.py').write_text('')\nprint('{}')\n"
    pins = json.loads(run_env["SERVO_APPROVED_PINS"])
    write(ready / ".servo/gate.py", gate)
    pins[".servo/gate.py"] = ledger._state(ready.resolve(), ".servo/gate.py")
    row = stopped(ready, {**run_env, "SERVO_APPROVED_PINS": json.dumps(pins)}, "true")
    assert (row["decision"], row["changed"]) == ("block", ["tests/test_a.py"])


def test_a_new_commit_of_a_submodule_counts(ready, monkeypatch):
    """Also where the owner told git to leave submodules out of a diff."""
    git(ready, "config", "submodule.sub.ignore", "all")
    old, new = "a" * 40, "b" * 40  # git records them without looking for them
    write(ready / ".gitmodules", '[submodule "sub"]\n\tpath = sub\n\turl = ./x\n')
    (ready / "sub").mkdir()
    git(ready, "add", ".gitmodules")
    git(ready, "update-index", "--add", "--cacheinfo", f"160000,{old},sub")
    git(ready, "commit", "-qm", "sub")
    root, head, files = ready_py.outside_now(ready, ready_py.copilot_edits(ready, PERIMETER))
    write(ready / ".git/servo/ledger.jsonl", "")
    monkeypatch.setenv(ledger.RUN_ID_ENV, "r")
    monkeypatch.setenv(ledger.FILES_ENV, ledger.record_files(ready, "r", root, head, files))
    assert ledger.strayed(ready) == []
    git(ready, "update-index", "--cacheinfo", f"160000,{new},sub")
    git(ready, "commit", "-qm", "sub")
    assert ledger.strayed(ready) == ["sub"]


def test_the_worker_gets_the_owners_ledger(ready, tmp_path, monkeypatch):
    """Its Stop hook looks for the record beside it."""
    monkeypatch.setenv("SERVO_LEDGER", str(tmp_path / "all/ledger.jsonl"))
    env = environment(argv_of(launch(ready, "copilot", *CREDITS)))
    assert env["SERVO_LEDGER"] == str(tmp_path / "all/ledger.jsonl")
    assert (tmp_path / f"all/launch/{env[ledger.RUN_ID_ENV]}.json").is_file()


def test_no_pass_in_another_worktree(ready, run_env, tmp_path):
    """The files were compared where `launch` ran. hopper starts the command in a new worktree."""
    other = tmp_path / "other"
    git(ready, "worktree", "add", "-q", "-b", "other", str(other))
    write(other / ".servo/gate.py", (ready / ".servo/gate.py").read_text())
    row = stopped(other, run_env, f"mv tests/t.py src/t.py; {COMMIT}")
    assert (row["decision"], row["changed"]) == (
        "block", ["the folder (this run was launched for another one)"])


def test_a_file_that_a_deny_names_is_outside(ready, tmp_path):
    write(ready / "src/vendor/v.py", "old\n")
    git(ready, "add", "-A", "src")
    git(ready, "commit", "-qm", "v")
    env = environment(argv_of(launch(ready, "copilot", *CREDITS)))
    names = json.loads((ready / ".git/servo/launch" / f"{env[ledger.RUN_ID_ENV]}.json")
                       .read_text())["files"]
    assert "src/vendor/v.py" in names and "src/a.py" not in names and "tests/test_a.py" in names


def test_a_target_in_a_folder_of_the_repository(tmp_path):
    """A patch can also move a file from beside the target."""
    target = tmp_path / "repo/app"
    for rel in ("app/src/a.py", "app/src/vendor/v.py", "app/x.py", "src/a.py", "é.py",
                "app/__pycache__/x.pyc"):
        write(tmp_path / "repo" / rel, "x\n")
    write(target / ".servo/runs/s1.jsonl", "x\n")  # servo's own record, tracked by mistake
    write(tmp_path / "repo/.hopper/passes.jsonl", "x\n")  # hopper's, written during a run
    git(tmp_path / "repo", "init", "-q")
    git(tmp_path / "repo", "add", "-A")
    root, names = ready_py.files_outside(target, ready_py.copilot_edits(target, PERIMETER))
    assert root == (tmp_path / "repo").resolve()
    assert sorted(names) == ["app/src/vendor/v.py", "app/x.py", "src/a.py", "é.py"]


@pytest.mark.parametrize("system,names", [("darwin", ["b.py"]), ("linux", ["SRC/a.py", "b.py"])])
def test_case_counts_where_copilot_says_so(tmp_path, monkeypatch, system, names):
    monkeypatch.setattr(ready_py.sys, "platform", system)
    monkeypatch.setattr(ledger, "git_output", lambda root, cmd, *a: (
        f"{tmp_path}\n" if cmd == "rev-parse" else "SRC/a.py\0b.py\0"))
    assert ready_py.files_outside(
        tmp_path, ready_py.copilot_edits(tmp_path, {"allow": ["src/**"], "deny": []}))[1] == names


@pytest.mark.parametrize("glob,yes,no", [
    ("src/**", ["src/a", "src/b/c", "src/.x"], ["src", "xsrc/a", "a/src/b"]),
    ("src/*.py", ["src/a.py", "src/.py"], ["src/b/a.py", "src/a.pyc"]),
    ("**/t_?.py", ["t_a.py", "a/b/t_a.py"], ["t_ab.py", "t_/.py"]),
    ("a/**/b", ["a/b", "a/x/b", "a/x/y/b"], ["a/xb", "ab"]),
    ("**/**/t.py", ["t.py", "a/t.py", "a/b/t.py"], ["at.py"]),
    ("a/**/**/**/b", ["a/b", "a/x/b"], ["ab"]), ("a/**/**", ["a/b", "a/b/c"], ["a"]),
    ("[!]a]x", ["bx", "[x"], ["ax", "]x"]), ("[]]", ["]"], ["a"]),
    ("[!a-c]x[[]", ["dx["], ["ax[", "/x["]), ("a{b,c}", ["a{b,c}"], ["ab"]),
    ("a.b", ["a.b"], ["axb"])])
def test_the_files_are_told_apart_as_copilot_does(tmp_path, glob, yes, no):
    """Compared on 6,573 random cases with what Copilot 1.0.129 let its `create` tool write."""
    (tmp_path / "a+b [c]").mkdir()
    root = tmp_path / "a+b [c]"
    ready_py.verify_copilot_glob(glob, deny=True)
    pattern = re.compile(ready_py._rule_pattern(ready_py.copilot_path(root, glob)))
    root = root.resolve().as_posix()
    assert all(pattern.fullmatch(f"{root}/{name}") for name in yes)
    assert not any(pattern.fullmatch(f"{root}/{name}") for name in no)


def test_an_oracle_that_writes_outside_allow_is_refused(ready, tmp_path):
    """Its run could never pass, so say that before it costs anything."""
    oracle = ready / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(
        "#!/bin/sh\n", "#!/bin/sh\ndate >> tests/test_a.py\ndate >> notes.txt\n"))
    git(ready, "commit", "-qam", "o")
    approved(ready, tmp_path)
    git(ready, "checkout", "-q", "tests/test_a.py")
    before = len(ledger_of(ready))
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 2 and "refused (oracle_changes_files)" in proc.stderr, proc.stderr
    assert "tests/test_a.py" in proc.stderr and "notes.txt" not in proc.stderr
    assert proc.stdout == "" and len(ledger_of(ready)) == before
    git(ready, "checkout", "-q", "tests/test_a.py")
    assert launch(ready, "claude", "--budget-usd", "1").returncode == 0


def test_claude_gets_no_such_check(ready):
    """Every edit tool of Claude's checks the file itself, and none moves one."""
    argv = argv_of(launch(ready, "claude", "--budget-usd", "1"))
    assert "SERVO_LAUNCH_FILES" not in " ".join(argv)


# ---------------------------------------------------------------- the preToolUse hook

HEAD, TAIL = "*** Begin Patch\n*** Update File: tests/t.py\n", "@@\n-a\n+b\n*** End Patch\n"


def asked(patch, env=None, payload=None):
    """What the hook answers Copilot: None when it has nothing against the call."""
    payload = payload or {"sessionId": "s", "cwd": "/p", "toolName": "apply_patch",
                          "toolArgs": patch}
    done = subprocess.run(["sh", str(HOOK)], text=True, capture_output=True,
                          input=payload if isinstance(payload, str) else json.dumps(payload),
                          env={**os.environ, "SERVO_LAUNCH_FILES": "sha256:x", **(env or {})})
    if done.returncode:
        return "failed"  # Copilot denies the call then
    return json.loads(done.stdout)["permissionDecision"] if done.stdout.strip() else None


@pytest.mark.parametrize("patch", [
    HEAD + "*** Move to: src/t.py\n" + TAIL,
    HEAD + "*** Move to: src/t.py\n*** End Patch\n",
    HEAD + " *** Move to: src/t.py\n" + TAIL,
    HEAD + "\t*** Move to: src/t.py\n" + TAIL,
    HEAD + "\u00a0*** Move to: src/t.py\n" + TAIL,
    HEAD + "\ufeff*** Move to: src/t.py\n" + TAIL,
    (HEAD + "*** Move to: src/t.py\n" + TAIL).replace("\n", "\r\n"),
    HEAD[:-1] + "\r*** Move to: src/t.py\n" + TAIL,
    HEAD + "@@\n-a\n+b\r*** Move to: src/t.py\n*** End Patch\n",
    "<<'EOF'\n" + HEAD + "*** Move to: src/t.py\n" + TAIL + "EOF\n",
    # Not known to Copilot today:
    HEAD + "*** move to: src/t.py\n" + TAIL, HEAD + "***Move to: src/t.py\n" + TAIL,
    "*** Begin Patch\n*** Rename File: tests/t.py\n*** To: src/t.py\n*** End Patch\n",
    "diff --git a/tests/t.py b/src/t.py\nrename from tests/t.py\nrename to src/t.py\n",
    "", "x", None, 7, {"input": "x"}, {"patch": HEAD + "*** Move to: src/t.py\n" + TAIL},
])
def test_a_patch_that_moves_a_file_or_cannot_be_read_is_denied(patch):
    assert asked(patch) == "deny"


@pytest.mark.parametrize("patch", [
    HEAD + TAIL,
    (HEAD + TAIL).replace("\n", "\r\n"),
    "*** Begin Patch\n*** Add File: src/n.py\n+x\n*** Delete File: src/o.py\n"
    "*** Update File: src/a.py\n@@ def f():\n a\n-b\n+c\n*** End of File\n*** End Patch",
    # Text about a move, in a line that the patch adds or takes away.
    "*** Begin Patch\n*** Add File: src/n.md\n+*** Move to: x\n*** End Patch\n",
    # `***` in the text around the change.
    HEAD + "@@ /*** banner ***/\n /*** banner ***/\n ***bold***\n-a\n+b\n*** End Patch\n",
])
def test_other_patches_are_left_to_the_write_rules(patch):
    assert asked(patch) is None


def test_the_hook_reads_calls_sent_together():
    """Copilot 1.0.123-2 sent a list of calls (seen by jig)."""
    good, bad = ({"id": "c", "name": "apply_patch", "args": p}
                 for p in (HEAD + TAIL, HEAD + "*** Move to: src/t.py\n" + TAIL))
    other = {"id": "b", "name": "bash", "args": {"command": "ls"}}
    assert asked(None, payload={"toolCalls": [other, good]}) is None
    assert asked(None, payload={"toolCalls": [other, good, bad]}) == "deny"
    for odd in ({"toolCalls": []}, {"toolCalls": "x"}, {"toolCalls": [7]}, {}, "not json", "[]"):
        assert asked(None, payload=odd or "{}") == "deny", odd


def test_the_hook_reads_a_large_patch():
    """Linux takes no environment variable of this size."""
    big = HEAD + "*** Add File: src/b.py\n" + "+text\n" * 400_000
    assert asked(big + TAIL) is None
    assert asked(big + "*** Update File: tests/t.py\n*** Move to: src/t.py\n" + TAIL) == "deny"


def test_the_hook_leaves_an_attended_session_alone():
    """It is in the repository, so it also runs when a person uses Copilot there."""
    assert asked(HEAD + "*** Move to: src/t.py\n" + TAIL, env={"SERVO_LAUNCH_FILES": ""}) is None


# ---------------------------------------------------------------- launch

def test_a_worker_may_use_apply_patch(ready):
    """Some models have no other edit tool. `launch` prints it only with both guards in place."""
    argv = argv_of(launch(ready, "copilot", *CREDITS))
    assert not [a for a in argv if "excluded-tools" in a]
    assert environment(argv)["SERVO_LAUNCH_FILES"].startswith("sha256:")
    assert "moves" in note_of(argv)


def test_init_registers_the_hooks_that_launch_asks_for():
    sys.path.insert(0, str(ROOT / "skills/init"))
    import init
    assert init.COPILOT_HOOKS == ready_py.COPILOT_HOOKS


@pytest.mark.parametrize("how,what", [
    ("no file", "servo-stop.json"), ("no preToolUse", "preToolUse"), ("no agentStop", "agentStop"),
    ("other tool", "preToolUse"), ("short", "preToolUse"), ("off", "disableAllHooks"),
    ("no script", "patch-hook.sh"), ("old script", "patch-hook.sh"),
    ("crlf script", "patch-hook.sh"),
    # What Copilot 1.0.129 loads without running servo's script (the review).
    ({"version": 99}, "version"), ({"agentStop": {"type": "prompt"}}, "agentStop"),
    ({"agentStop": {"cwd": "src"}}, "agentStop"), ({"preToolUse": {"cwd": "src"}}, "preToolUse"),
    ({"agentStop": {"bash": "echo .servo/stop-hook.sh"}}, "agentStop"),
    ({"preToolUse": {"bash": "true # sh .servo/patch-hook.sh"}}, "preToolUse"),
    ({"preToolUse": {"timeout": 1}}, "preToolUse")], ids=str)
def test_launch_refuses_copilot_without_servos_hooks(ready, tmp_path, how, what):
    path, script = ready / COPILOT_FILE, ready / ".servo/patch-hook.sh"
    data = json.loads(path.read_text())
    if isinstance(how, dict):
        for key, value in how.items():
            if key == "version":
                data[key] = value
            else:
                data["hooks"][key][0].update(value)
        path.write_text(json.dumps(data))
    elif how == "no file":
        path.unlink()
    elif how == "no script":
        script.unlink()
    elif how.endswith("script"):
        script.write_bytes(b"exit 0\n" if how == "old script" else
                           script.read_bytes().replace(b"\n", b"\r\n"))
    else:
        hooks = data["hooks"]
        if how in ("no preToolUse", "no agentStop"):
            del hooks[how.partition(" ")[2]]
        elif how == "off":
            data["disableAllHooks"] = True
        else:
            hooks["preToolUse"][0].update({"matcher": "bash"} if how == "other tool"
                                          else {"timeoutSec": 1})
        path.write_text(json.dumps(data))
    git(ready, "commit", "-qam", "h")
    said = check(ready, tmp_path, extra=("--credits", "40", "--host", "copilot")).stderr
    assert "will refuse (copilot_hooks)" in said and what in said  # said early
    approved(ready, tmp_path)
    before = len(ledger_of(ready))
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 2 and "refused (copilot_hooks)" in proc.stderr, proc.stderr
    assert what in proc.stderr and len(ledger_of(ready)) == before
    assert launch(ready, "claude", "--budget-usd", "1").returncode == 0


@pytest.mark.parametrize("name,change", [
    ("stop-hook.sh", lambda t: t.replace("strayed(", "older(")),
    ("stop-hook.sh", lambda t: t.replace("\n", "\nexit 0\n", 1)),
    ("ledger.py", lambda t: t.replace("strayed(", "older("))])
def test_launch_refuses_other_copies_than_servos(ready, tmp_path, name, change):
    copy = ready / ".servo" / name
    copy.write_text(change(copy.read_text()))
    commit(ready)
    approved(ready, tmp_path)
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 2 and "refused (stale_stop_hook)" in proc.stderr
    assert launch(ready, "claude", "--budget-usd", "1").returncode == 0


def test_launch_refuses_copilot_without_a_stop_hook(ready, tmp_path):
    (ready / ".servo/stop-hook.sh").unlink()
    git(ready, "commit", "-qam", "h")
    approved(ready, tmp_path)
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 2 and "refused (stale_stop_hook)" in proc.stderr
    assert "stop-hook.sh is missing" in proc.stderr


def test_a_launch_that_cannot_write_the_record_holds_no_budget(ready):
    write(ready / ".git/servo/launch", "in the way")
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 2 and "refused (no_file_list)" in proc.stderr, proc.stderr
    (run,) = ledger.runs(ledger_of(ready)).values()
    assert ledger.charge(run) == 0
