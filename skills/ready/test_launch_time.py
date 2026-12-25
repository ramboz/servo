"""Spec 053: a Claude worker knows its time limit."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
import ready  # noqa: E402
from test_launch_pins import servo_copies  # noqa: E402
from test_ready import (  # noqa: E402,F401
    approved,
    commit,
    launch,
    ledger_of,
    stop,
    target,
)

BUDGET = ("--budget-usd", "5")
OTHERS = [("copilot", ("--credits", "40")), ("codex", ("--allow-codex",))]


def limit(target, minutes):
    (target / ".servo/launch.json").write_text(json.dumps(
        {"allowed_commands": ["pytest"], **({"timeout_minutes": minutes} if minutes else {})}))
    commit(target)


def words(proc):
    assert proc.returncode == 0, proc.stderr
    return shlex.split(proc.stdout)


def note(argv):
    objective, _, said = argv[argv.index("-p") + 1].partition("\n\n")
    assert objective == "Make tests pass."
    return said


# ---------------------------------------------------------------- 053-01

@pytest.mark.parametrize("minutes,said,seconds", [
    (40, "40 minutes", 2400), (1, "1 minute", 60), (90, "90 minutes", 5400),
    (0.5, "30 seconds", 30), (1.5, "90 seconds", 90)])
def test_the_note_and_timeout_give_the_same_limit(target, tmp_path, minutes, said, seconds):
    limit(target, minutes)
    approved(target, tmp_path)
    argv = words(launch(target, "claude", *BUDGET))
    assert f"This run may take {said}, counted from its start." in note(argv)
    assert argv[argv.index("claude") - 1] == str(seconds)


def test_the_note_says_what_the_limit_means(target, tmp_path):
    approved(target, tmp_path)
    said = note(words(launch(target, "claude", *BUDGET)))
    for part in ("At that limit it is interrupted, and a run cut off there does not count as "
                 "finished.", "Commit work that passes its tests as you go",
                 "leave time for the final check",
                 "Do not stop early because of the limit while criteria are still unmet."):
        assert part in said, part


@pytest.mark.parametrize("own,said", [
    (None, "may take up to 25 seconds"), (600, "may take up to 600 seconds"),
    (1, "may take up to 1 second."), (0, "has no time limit of its own")])
def test_the_note_gives_the_limit_of_the_final_check(target, tmp_path, monkeypatch, own, said):
    monkeypatch.delenv(ledger.GATE_TIMEOUT_ENV, raising=False)
    if own is not None:
        (target / ".servo/install.json").write_text(json.dumps({"gate_timeout_seconds": own}))
        commit(target)
    approved(target, tmp_path)
    assert f"the final check, which {said}" in note(words(launch(target, "claude", *BUDGET)))


def test_the_limit_is_no_part_of_the_approval_or_the_evidence(target, tmp_path):
    """The formula from before spec 053, written out: an approval and a failed run recorded by
    that servo must still match."""
    limit(target, 40)
    approved(target, tmp_path)
    path = target / ".servo/ready/g.json"
    before = path.read_text()
    data = json.loads(before)
    pins = {k: v for k, v in data["pins"].items() if k != ".servo/launch.json"}
    old = "sha256:" + hashlib.sha256(json.dumps(
        {"objective": "Make tests pass.", "pins": pins}, sort_keys=True).encode()).hexdigest()
    words(launch(target, "claude", *BUDGET))
    assert path.read_text() == before and data["objective"] == "Make tests pass."
    assert ledger_of(target)[0]["fingerprint"] == old

    ledger.append(ledger.ledger_path(target), {
        "kind": "launch", "run_id": "old", "goal": "g", "host": "claude", "unit": "usd",
        "reserved": 5.0, "fingerprint": old})
    stop(target, "plateau", "old")
    again = launch(target, "claude", *BUDGET)
    assert again.returncode == 2 and "refused (repeat_failure)" in again.stderr


@pytest.mark.parametrize("host,args", OTHERS)
def test_the_other_hosts_are_told_no_limit(target, tmp_path, host, args):
    """The same command with and without `timeout_minutes`, and not a word about time."""
    printed = []
    for minutes in (None, 40):
        limit(target, minutes)
        approved(target, tmp_path)
        out = launch(target, host, *args)
        said = words(out) and out.stdout.replace(ledger_of(target)[-1]["run_id"], "ID")
        # The hash of the files at launch (bug 024): the limit is in one of them.
        printed.append(re.sub(r"SERVO_LAUNCH_FILES=\S+", "", said))
    assert printed[0] == printed[1]
    if host == "codex":
        assert shlex.split(printed[1])[-3:] == ["codex", "exec", "Make tests pass."]
    for word in ("minute", "interrupted", "timeout -s"):
        assert word not in printed[1], word


# ---------------------------------------------------------------- 053-02

def on_path(folder, name, script):
    folder.mkdir(exist_ok=True)
    (folder / name).write_text("#!/bin/sh\n" + script)
    (folder / name).chmod(0o755)
    return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def fake_ps(tmp_path, elapsed, limit=2400):
    """`ps` for a worker's command, asked about itself, then Claude, then `timeout`. The shell
    that became `timeout` is an hour older than the run."""
    lines = (" 10 00:00 python3 -I .servo/ledger.py", f" 20 {elapsed} claude -p Goal",
             f"  1 2-01:00:00 timeout -s INT -k 60 {limit} claude -p Goal")
    count = tmp_path / "asked"
    count.unlink(missing_ok=True)
    return on_path(tmp_path / "ps", "ps", f"echo x >> '{count}'\ncase $(wc -l < '{count}') in\n"
                   + "".join(f"*{n}) echo '{ln}';;\n" for n, ln in enumerate(lines, 1)) + "esac\n")


def time_left(target, env):
    done = subprocess.run(shlex.split(ready.TIME_LEFT), cwd=target, env=env, text=True,
                          capture_output=True)
    assert done.returncode == 0 and done.stderr == "", done.stderr
    return done.stdout


@pytest.fixture
def current(target):
    """A target whose `.servo/` has this servo's files."""
    servo_copies(target)
    commit(target)
    return target


def worker(tmp_path, script):
    """The environment for a printed command: its `claude` runs this script instead."""
    return on_path(tmp_path / "bin", "claude", script)


def start(target, printed, env):
    return subprocess.Popen(["sh", "-c", printed], cwd=target, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def test_the_worker_is_granted_one_exact_command_and_told_its_name(current, tmp_path):
    approved(current, tmp_path)
    argv = words(launch(current, "claude", *BUDGET))
    allow = json.loads(argv[argv.index("--settings") + 1])["permissions"]["allow"]
    assert [r for r in allow if "python3 -I" in r or "ledger" in r] == [f"Bash({ready.TIME_LEFT})"]
    said = note(argv)
    exact = said[said.index("exactly as written"):said.index(" with arguments")]
    assert f"`{ready.TIME_LEFT}`" in exact
    assert f"`{ready.TIME_LEFT}` prints the time left." in said


@pytest.mark.parametrize("elapsed,said", [
    ("00:00", "40 minutes left"), ("30:00", "10 minutes left"), ("39:15", "45 seconds left"),
    ("40:00", "0 seconds left"), ("41:07", "0 seconds left"), ("1-02:03:04", "0 seconds left"),
    ("38:01", "1 minute left"), ("39:00", "1 minute left"), ("39:01", "59 seconds left"),
    ("39:59", "1 second left"), ("00:01", "39 minutes left")])
def test_the_command_prints_the_time_left_as_one_line(current, tmp_path, elapsed, said):
    assert time_left(current, fake_ps(tmp_path, elapsed)) == said + "\n"


def test_long_runs_are_counted_in_days_and_hours(current, tmp_path):
    assert time_left(current, fake_ps(tmp_path, "1-02:03:04", 7 * 86400)) == (
        f"{(7 * 86400 - 93784) // 60} minutes left\n")


def test_each_run_counts_from_its_own_start(current, tmp_path):
    """Two worktrees of one repository, the same limit, started 10 seconds apart and asked at the
    same moment. The second command waited since it was printed, in the shell that then became
    it, and still starts with the full limit."""
    limit(current, 68 / 60)  # room for 8 seconds of a slow machine
    other = tmp_path / "other"
    subprocess.run(["git", "-C", str(current), "worktree", "add", "-q", str(other)], check=True)
    printed = []
    for folder in (current, other):
        approved(folder, tmp_path)
        proc = launch(folder, "claude", *BUDGET)
        assert words(proc)
        printed.append(proc.stdout)
    go = tmp_path / "go"
    env = worker(tmp_path, f"touch started\nwhile [ ! -e '{go}' ]; do sleep 0.05; done\n"
                           f"{ready.TIME_LEFT}\n")
    first = start(current, printed[0], env)
    second = start(other, "sleep 10; exec " + printed[1], env)
    deadline = time.monotonic() + 30
    while not (other / "started").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    go.touch()
    said = [run.communicate(timeout=30) for run in (first, second)]
    assert said[0][0].endswith(" seconds left\n") and int(said[0][0].split()[0]) <= 59, said
    assert said[1][0] == "1 minute left\n", said


BROKEN_PS = ["exit 1\n", "echo nonsense\n", "echo ' 10 soon claude -p'\n", "exec sleep 30\n",
             "echo ' 0 10:00 timeout -s INT -k 60 2400 claude -p Goal'\n",  # it, and no child
             "echo ' 0 10:00 timeout 2400 make test'\n"]


@pytest.mark.parametrize("script", BROKEN_PS)
def test_an_unknown_start_is_said_and_fails_nothing(current, tmp_path, script):
    assert time_left(current, on_path(tmp_path / "ps", "ps", script)) == (
        "The time left is unknown\n")


def test_no_ps_at_all_is_an_unknown_start(current, tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/python3").symlink_to(sys.executable)
    env = {**os.environ, "PATH": str(tmp_path / "bin")}
    assert time_left(current, env) == "The time left is unknown\n"


def stops(target, tmp_path, printed, session, ps=None):
    """Four stops of a launched worker: what the hook said, and the decisions it logged."""
    if ps:
        on_path(tmp_path / "bin", "ps", ps)
    env = worker(tmp_path, "for n in 1 2 3 4; do echo '{\"session_id\": \"%s\"}' | "
                           "sh .servo/stop-hook.sh; done\n" % session)
    out, err = start(target, printed, env).communicate(timeout=60)
    assert err == ""
    rows = (target / f".servo/runs/{session}.jsonl").read_text().splitlines()
    return [json.loads(ln)["reason"] for ln in out.splitlines()], [json.loads(r) for r in rows]


def test_a_blocked_stop_also_says_the_time_left(current, tmp_path):
    limit(current, 40.5)
    approved(current, tmp_path)
    printed = launch(current, "claude", *BUDGET).stdout
    reasons, rows = stops(current, tmp_path, printed, "known")
    assert len(reasons) == 2 and all(r.endswith("then stop again. 40 minutes left.")
                                     for r in reasons), reasons
    unknown, same = stops(current, tmp_path, printed, "unknown", ps="exit 1\n")
    assert len(unknown) == 2 and all(r.endswith("then stop again.") for r in unknown), unknown
    assert rows == same
    assert [r["decision"] for r in rows] == ["block", "block", "plateau", "plateau"]


def test_the_printed_command_keeps_its_shape(current, tmp_path):
    """hopper runs stdout as it is and reads the run id from the prefix."""
    approved(current, tmp_path)
    proc = launch(current, "claude", *BUDGET)
    argv = words(proc)
    (entry,) = ledger_of(current)
    assert proc.stdout.startswith(
        f"env {ledger.UNATTENDED_ENV}=1 {ledger.RUN_ID_ENV}={entry['run_id']} ")
    assert argv[3].startswith(f"{ready.PINS_ENV}=")
    assert argv[4:12] == [ready.timeout_command(), "-s", "INT", "-k", "60", "60", "claude", "-p"]


def test_what_the_worker_writes_does_not_move_the_limit(current, tmp_path):
    limit(current, 0.05)
    approved(current, tmp_path)
    proc = launch(current, "claude", *BUDGET)
    env = worker(tmp_path, "echo '{\"timeout_minutes\": 999}' > .servo/launch.json\n"
                           "echo 'print(\"999 minutes left\")' > .servo/ledger.py\n"
                           "rm -rf .servo/ready .git/servo\nexec sleep 40\n")
    begun = time.monotonic()
    run = start(current, proc.stdout, env)
    run.communicate(timeout=60)
    assert run.returncode == 124 and 2 < time.monotonic() - begun < 20


def test_an_older_target_is_served_without_the_command(current, tmp_path):
    """Its ledger.py cannot tell the time: the worker hears its limit, and of no command."""
    book = current / ".servo/ledger.py"
    text = book.read_text()
    book.write_text(text[:text.index("# ---------------------------------------------------------"
                                     "------- the time limit")])
    commit(current)
    approved(current, tmp_path)
    proc = launch(current, "claude", *BUDGET)
    argv = words(proc)
    assert "This run may take 1 minute" in note(argv)
    assert not [a for a in argv if ready.TIME_LEFT in a]
    reasons, _ = stops(current, tmp_path, proc.stdout, "old")
    assert len(reasons) == 2 and all(r.endswith("then stop again.") for r in reasons), reasons


def test_a_target_without_a_ledger_gets_no_command(target, tmp_path):
    for name in ("ledger.py", "stop-hook.sh"):
        (target / ".servo" / name).unlink()
    commit(target)
    approved(target, tmp_path)
    assert not [a for a in words(launch(target, "claude", *BUDGET)) if ready.TIME_LEFT in a]


@pytest.mark.parametrize("host,args", OTHERS)
def test_the_other_hosts_get_no_command(current, tmp_path, host, args):
    approved(current, tmp_path)
    argv = words(launch(current, host, *args))
    assert not [a for a in argv if "python3 -I" in a or "time left" in a]
