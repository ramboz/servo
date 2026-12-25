"""Bug 025: the printed Copilot command also works in another worktree of the clone. hopper asks
`launch` for it, makes the worktree afterwards, and runs the command there unchanged. A Copilot
rule needs an absolute path, so the command settles the folder when it starts."""
# ruff: noqa: F811  (the fixtures are imported, then named by each test)

import json
import os
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
from test_launch_moves import (  # noqa: E402,F401
    COMMIT,
    CREDITS,
    environment,
    git,
    ready,
    stopped,
    write,
)
from test_ready import (  # noqa: E402,F401
    COPILOT,
    approved,
    argv_of,
    commit,
    launch,
    ledger_of,
    target,
)

NAMES = ("HOME", "PATH", "TMPDIR", "SERVO_LEDGER")  # what hopper passes on, as far as it matters


@pytest.fixture
def host(tmp_path):
    """A stand-in for `copilot` that writes down how it was started."""
    write(tmp_path / "bin/copilot", f"""#!{sys.executable}
import json, os, sys
if sys.argv[1:] == ["--version"]:
    print("GitHub Copilot CLI 1.0.129.")
elif sys.argv[1:3] == ["plugin", "list"]:
    print("[]")
else:
    json.dump({{"argv": sys.argv, "env": dict(os.environ), "cwd": os.getcwd()}},
              open({str(tmp_path / 'started.json')!r}, "w"))
    sys.exit(7)
""")
    (tmp_path / "bin/copilot").chmod(0o755)
    return tmp_path / "bin"


def worktree(ready, name="001-01", at="HEAD"):
    """As hopper makes it: in the clone, on a branch of its own."""
    path = ready / ".hopper/worktrees" / name
    git(ready, "worktree", "add", "-q", "-b", f"hopper/{name}", str(path), at)
    return path


def start(command, folder, host):
    """hopper's `subprocess.run(shlex.split(command), cwd=worktree, env=<named variables>)`."""
    env = {n: os.environ[n] for n in NAMES if n in os.environ}
    return subprocess.run(shlex.split(command), cwd=folder, text=True, capture_output=True,
                          env={**env, "PATH": f"{host}{os.pathsep}{env['PATH']}"})


def printed(ready):
    proc = launch(ready, "copilot", *CREDITS)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def seen(host):
    path = host.parent / "started.json"
    return json.loads(path.read_text()) if path.exists() else None


def rules(argv, flag="--allow-tool"):
    return [b[6:-1] for a, b in zip(argv, argv[1:]) if a == flag and b.startswith("write(")]


def own_part(argv):
    return argv[argv.index("copilot"):]


def refused(ready, proc, host, code):
    """It costs nothing: no Copilot, and the reservation is given back."""
    assert proc.returncode == 2 and f"refused ({code})" in proc.stderr, proc.stderr
    assert seen(host) is None
    (run,) = ledger.runs(ledger_of(ready)).values()
    assert run["settled"] == 0
    return proc.stderr


def test_the_command_edits_in_the_worktree_it_starts_in(ready, host):
    command = printed(ready)
    other = worktree(ready)
    proc = start(command, other, host)
    assert proc.returncode == 7, proc.stderr  # Copilot's own exit code
    got = seen(host)
    root = other.resolve().as_posix()
    assert os.path.samefile(got["cwd"], other)
    assert rules(got["argv"]) == [f"{root}/src/**"]
    denied = rules(got["argv"], "--deny-tool")
    assert f"{root}/**/oracle.sh" in denied and "/**/../**" in denied
    assert all(path.startswith((f"{root}/", "/**/")) for path in denied)
    # All else is as printed.
    plain = [a for a in own_part(shlex.split(command)) if not a.startswith("write(")]
    assert [a for a in got["argv"][1:] if not a.startswith("write(")] == plain[1:]


def test_in_the_folder_of_the_launch_it_is_as_printed(ready, host):
    command = printed(ready)
    assert start(command, ready, host).returncode == 7
    got = seen(host)
    assert got["argv"][1:] == own_part(shlex.split(command))[1:]
    want = environment(shlex.split(command))
    assert {name: got["env"][name] for name in want} == want


def finished(ready, host, work):
    """The Stop hook's row for a worker that did `work` in a new worktree."""
    command = printed(ready)
    other = worktree(ready)
    assert start(command, other, host).returncode == 7
    env = {n: v for n, v in seen(host)["env"].items() if n.startswith(("SERVO_", "PEGBOARD_"))}
    pins = json.loads(env["SERVO_APPROVED_PINS"])
    write(other / ".servo/gate.py", (ready / "gate.py").read_text())
    pins[".servo/gate.py"] = ledger._state(other.resolve(), ".servo/gate.py")
    return stopped(other, {**env, "SERVO_APPROVED_PINS": json.dumps(pins)}, work)


@pytest.mark.parametrize("work,decision,names", [
    (f"echo new > src/a.py; {COMMIT}", "pass", None),
    (f"mv tests/test_a.py src/; {COMMIT}", "block", ["tests/test_a.py"]),
    ("git branch -m other", "block", ["the branch of this run (it is gone)"]),
])
def test_the_stop_hook_compares_the_worktree(ready, host, work, decision, names):
    row = finished(ready, host, work)
    assert (row["decision"], row.get("changed")) == (decision, names)


def test_a_newer_commit_that_leaves_the_approved_files_alone_is_fine(ready, host):
    """hopper's worktree is at the remote's newest commit, not at the one in the owner's folder."""
    command = printed(ready)
    write(ready / "tests/test_b.py", "new\n")
    git(ready, "add", "tests")
    git(ready, "commit", "-qm", "newer")
    other = worktree(ready)
    git(ready, "reset", "-q", "--keep", "HEAD~1")
    assert start(command, other, host).returncode == 7
    run_id = seen(host)["env"][ledger.RUN_ID_ENV]
    record = json.loads((ready / f".git/servo/launch/{run_id}.json").read_text())
    assert record["root"] == str(other.resolve()) and "tests/test_b.py" in record["files"]


@pytest.mark.parametrize("change,code", [
    ("echo '# x' >> oracle.sh", "frozen_hash_mismatch"),
    ("echo '{\"allow\": [\"**\"], \"deny\": []}' > perimeter.json", "frozen_hash_mismatch"),
    ("echo '{\"allowed_commands\": [\"pytest\"]}' > .servo/launch.json", "launch_policy_changed"),
    ("echo x >> .servo/stop-hook.sh", "stale_stop_hook"),
    ("rm .servo/patch-hook.sh", "copilot_hooks"),
    ("rm .github/hooks/servo-stop.json", "copilot_hooks"),
    ("mkdir -p .github/copilot; echo '{\"disableAllHooks\": true}' > .github/copilot/settings.json",
     "copilot_home"),
])
def test_a_worktree_with_other_approved_files_is_refused(ready, host, change, code):
    command = printed(ready)
    other = worktree(ready)
    subprocess.run(["sh", "-c", change], cwd=other, check=True)
    commit(other)
    refused(ready, start(command, other, host), host, code)


def test_a_worktree_with_changes_is_refused(ready, host):
    command = printed(ready)
    other = worktree(ready)
    write(other / "tests/test_a.py", "")
    refused(ready, start(command, other, host), host, "dirty_tree")


def test_an_older_copilot_on_the_workers_path_is_refused(ready, host):
    command = printed(ready)
    text = (host / "copilot").read_text()
    (host / "copilot").write_text(text.replace("1.0.129", "1.0.50"))
    refused(ready, start(command, worktree(ready), host), host, "copilot_version")


def test_a_worktree_whose_path_no_rule_can_name_is_refused(ready, host):
    command = printed(ready)
    refused(ready, start(command, worktree(ready, "a(b)"), host), host, "copilot_path_rule")


@pytest.mark.parametrize("where", ["elsewhere", "clone", "subfolder"])
def test_any_other_folder_is_refused(ready, host, tmp_path, where):
    command = printed(ready)
    folder = tmp_path / where
    if where == "elsewhere":
        folder.mkdir()
    elif where == "clone":  # its ledger is another one
        git(ready, "clone", "-q", str(ready), str(folder))
    else:
        folder = ready / "src"
    refused(ready, start(command, folder, host), host, "wrong_folder")


@pytest.mark.parametrize("change", [
    {"objective": "Other."}, {"approval_status": "proposed"}, {"scoring_code": {}}])
def test_an_approval_that_changed_since_launch_is_refused(ready, host, change):
    command = printed(ready)
    other = worktree(ready)
    path = ready / ".servo/ready/g.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
    refused(ready, start(command, other, host), host, "approval_changed")


@pytest.mark.parametrize("there", [True, False])
def test_a_run_that_was_settled_does_not_start(ready, host, there):
    """hopper gives a reservation back when another worker has the slice. The command must not
    spend after that."""
    command = printed(ready)
    run_id = environment(shlex.split(command))[ledger.RUN_ID_ENV]
    book = ready / ".git/servo/ledger.jsonl"
    ledger.append(book, {"kind": "settle", "run_id": run_id, "spent": 0, "source": "manual"})
    proc = start(command, ready if there else worktree(ready), host)
    assert "run launch again" in refused(ready, proc, host, "run_over")


@pytest.mark.parametrize("where", ["proj", "x"])
def test_a_command_starts_once(ready, host, tmp_path, where):
    """A second start is refused, and does not give back what the first may still spend."""
    command = printed(ready)
    assert start(command, ready, host).returncode == 7
    (host.parent / "started.json").unlink()
    (tmp_path / "x").mkdir()
    proc = start(command, tmp_path / where, host)
    assert proc.returncode == 2 and "refused (run_over)" in proc.stderr
    (run,) = ledger.runs(ledger_of(ready)).values()
    assert seen(host) is None and run["settled"] is None


def test_of_many_starts_at_once_one_runs(ready, host):
    command = printed(ready)
    with ThreadPoolExecutor(6) as pool:
        done = [*pool.map(lambda _: start(command, ready, host).returncode, range(6))]
    assert sorted(done) == [2, 2, 2, 2, 2, 7]
    (run,) = ledger.runs(ledger_of(ready)).values()
    assert run["settled"] is None


def test_a_start_that_cannot_be_written_down_does_not_run(ready, host):
    command = printed(ready)
    (ready / ".git/servo/launch").chmod(0o500)
    try:
        if os.access(ready / ".git/servo/launch", os.W_OK):
            pytest.skip("root ignores the folder's mode")
        proc = start(command, ready, host)
    finally:
        (ready / ".git/servo/launch").chmod(0o755)
    assert proc.returncode == 2 and "refused (cannot_start)" in proc.stderr
    assert seen(host) is None


def test_a_copilot_that_cannot_run_costs_nothing(ready, host):
    command = printed(ready)
    (host / "copilot").write_text("not a program\n")
    refused(ready, start(command, ready, host), host, "cannot_start")


def test_no_copilot_to_start_costs_nothing(ready, host):
    command = printed(ready)
    (host / "copilot").unlink()
    env = {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"]}
    proc = subprocess.run(shlex.split(command), cwd=ready, env=env, text=True, capture_output=True)
    refused(ready, proc, host, "no_copilot")


def test_a_relative_ledger_path_counts_from_where_launch_ran(ready, monkeypatch):
    monkeypatch.chdir(ready)
    monkeypatch.setenv("SERVO_LEDGER", "led/ledger.jsonl")
    argv = shlex.split(printed(ready))
    assert os.path.isabs(argv[argv.index("--usage-output-file") + 1])


def test_the_owners_ledger_is_used_from_the_worktree(ready, host, tmp_path, monkeypatch):
    monkeypatch.setenv("SERVO_LEDGER", str(tmp_path / "all/ledger.jsonl"))
    command = printed(ready)
    other = worktree(ready)
    monkeypatch.delenv("SERVO_LEDGER")
    assert start(command, other, host).returncode == 7
    record = tmp_path / f"all/launch/{seen(host)['env'][ledger.RUN_ID_ENV]}.json"
    assert json.loads(record.read_text())["root"] == str(other.resolve())


@pytest.mark.parametrize("own_ledger", [False, True])
def test_copilot_can_write_its_usage_from_another_worktree(ready, host, tmp_path, monkeypatch,
                                                           own_ledger):
    """Bug 026: a Copilot that makes no folder still leaves a usage file to settle from."""
    if own_ledger:
        monkeypatch.setenv("SERVO_LEDGER", str(tmp_path / "all/ledger.jsonl"))
    command = printed(ready)
    stub = host / "copilot"
    stub.write_text(stub.read_text().replace("    sys.exit(7)", """\
    try:
        with open(sys.argv[sys.argv.index("--usage-output-file") + 1], "w") as out:
            json.dump({"totalNanoAiu": 9e9}, out)
    except FileNotFoundError:
        sys.exit(8)"""))
    proc = start(command, worktree(ready), host)
    assert proc.returncode == 0, proc.stderr
    book = ledger.ledger_path(ready)
    (run,) = (r for r in ledger.runs(ledger.reconcile(book)).values() if r["kind"] == "launch")
    assert run["settled"] == 9.0


def test_a_target_in_a_folder_of_the_repository(ready, host, tmp_path):
    """The command starts in the same folder of the worktree, and compares the whole of it."""
    repo = tmp_path / "repo"
    git(tmp_path, "init", "-q", str(repo))
    write(repo / "beside.txt", "x\n")
    target = repo / "app"
    subprocess.run(["cp", "-R", str(ready), str(target)], check=True)
    subprocess.run(["rm", "-r", "-f", str(target / ".git")], check=True)
    commit(repo)
    approved(target, tmp_path)
    command = printed(target)
    other = worktree(repo)
    assert "wrong_folder" in start(command, other, host).stderr
    command = printed(target)
    assert start(command, other / "app", host).returncode == 7
    got = seen(host)
    assert rules(got["argv"]) == [f"{(other / 'app').resolve()}/src/**"]
    record = json.loads((repo / f".git/servo/launch/{got['env'][ledger.RUN_ID_ENV]}.json")
                        .read_text())
    assert record["root"] == str(other.resolve()) and "beside.txt" in record["files"]
