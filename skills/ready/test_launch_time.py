"""Spec 053: a Claude worker knows its time limit."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import hashlib
import json
import shlex
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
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
        printed.append(words(out) and out.stdout.replace(ledger_of(target)[-1]["run_id"], "ID"))
    assert printed[0] == printed[1]
    for word in ("minute", "interrupted", "timeout -s"):
        assert word not in printed[1], word
