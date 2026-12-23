"""Bug 016: a target's launch policy may name jig's checker, and a worker is granted exactly
the jig commands a slice needs, so it can pass jig's unattended Stop hook instead of handing
off."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ready import (  # noqa: E402,F401
    LAUNCH,
    approved,
    argv_of,
    check,
    commit,
    flag_value,
    launch,
    note_of,
    target,
)

FORMS_OF = lambda jig: (str(jig), f"python3 {jig}")  # noqa: E731
# What jig's review skill records its verdict with (bug 017).
REPLACE = "git -c trailer.ifexists=replace commit"


@pytest.fixture
def jig_bin(tmp_path):
    """A stand-in for jig's checker, outside the target, where jig's plugin keeps it."""
    path = tmp_path / "plugin" / "bin" / "jig"
    path.parent.mkdir(parents=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path.resolve()


def with_jig(target, jig):
    (target / ".servo/launch.json").write_text(json.dumps({**LAUNCH, "jig": str(jig)}))
    commit(target)


def tools(argv, flag):
    return {argv[i + 1] for i, word in enumerate(argv) if word == flag}


def test_launch_grants_jigs_checker_when_the_policy_names_it(target, tmp_path, jig_bin):
    """Under jig's unattended Stop hook the worker must read its tree sha, run
    `jig check --turn` and prove its test's teeth, or every jig slice ends in hand-off.
    jig's own session text names the checker `python3 <plugin>/bin/jig`."""
    approved(target, tmp_path)
    bare = json.loads(flag_value(argv_of(launch(target, "claude", "--budget-usd", "1")),
                                 "--settings"))["permissions"]
    plain = argv_of(launch(target, "copilot", "--credits", "40"))
    with_jig(target, jig_bin)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    perms = json.loads(flag_value(argv, "--settings"))["permissions"]
    forms = FORMS_OF(jig_bin)
    assert set(perms["allow"]) == set(bare["allow"]) | {
        f"Bash({f} {c})" for f in forms
        for c in ("check --turn", "status", "tag *", "teeth -- python3 -m pytest")} | {
        f"Bash({REPLACE}{tail})" for tail in ("", " *")}
    assert perms["deny"] == bare["deny"]
    note = note_of(argv)
    for part in (f"python3 {jig_bin} check --turn", f"{jig_bin} teeth -- python3 -m pytest",
                 f"{jig_bin} tag", "git rev-parse HEAD^{tree}",
                 f"{REPLACE} --amend --no-edit --trailer"):
        assert part in note, part
    argv = argv_of(launch(target, "copilot", "--credits", "40"))
    assert tools(argv, "--allow-tool") - tools(plain, "--allow-tool") == {
        f"shell({f} {c})" for f in forms
        for c in ("check --turn", "status", "tag", "teeth -- python3 -m pytest")}
    assert tools(argv, "--deny-tool") == tools(plain, "--deny-tool")
    note = note_of(argv)
    for part in (f"`{jig_bin} check --turn`", f"`python3 {jig_bin} tag`",
                 "`git commit --amend --no-edit --trailer 'Key: value'`"):
        assert part in note, part
    assert "git -c" not in note  # not granted on Copilot (bug 017)


def test_a_jig_worker_may_replace_its_review_trailer(target, tmp_path, jig_bin):
    """Bug 017: jig's review skill records its verdict with
    `git -c trailer.ifexists=replace commit --amend --no-edit --trailer "Jig-Review: ..."`, so a
    second review replaces the stale line. That exact `-c` is granted on Claude, and no other:
    settings such as `core.fsmonitor` or `alias.*` run a command."""
    with_jig(target, jig_bin)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    allow = json.loads(flag_value(argv, "--settings"))["permissions"]["allow"]
    assert f"Bash({REPLACE})" in allow and f"Bash({REPLACE} *)" in allow
    assert [r for r in allow if re.search(r"\s-c", r)] == [f"Bash({REPLACE})", f"Bash({REPLACE} *)"]
    note = note_of(argv)
    assert f"`{REPLACE} --amend --no-edit --trailer 'Key: value'`" in note
    assert "any other `git -c` is not granted" in note
    # Not on Copilot: a prefix rule read as `git -c` alone would grant every setting.
    granted = tools(argv_of(launch(target, "copilot", "--credits", "40")), "--allow-tool")
    assert not [t for t in granted if re.search(r"\s-c", t)]


def test_no_git_c_rule_without_jig(target, tmp_path):
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    assert "git -c" not in flag_value(argv, "--settings")
    assert "git -c" not in " ".join(tools(argv_of(launch(target, "copilot", "--credits", "40")),
                                        "--allow-tool"))


def test_never_base_or_adopt(target, tmp_path, jig_bin):
    """`base` and `adopt` move what jig compares against: the owner's call, not the worker's."""
    with_jig(target, jig_bin)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    granted = " ".join([*json.loads(flag_value(argv, "--settings"))["permissions"]["allow"],
                        *tools(argv_of(launch(target, "copilot", "--credits", "40")),
                               "--allow-tool")])
    assert " base" not in granted and " adopt" not in granted


def test_launch_grants_no_jig_rule_without_the_key(target, tmp_path):
    approved(target, tmp_path)
    argv = argv_of(launch(target, "claude", "--budget-usd", "1"))
    assert "jig" not in flag_value(argv, "--settings")
    assert "jig" not in note_of(argv)
    granted = tools(argv_of(launch(target, "copilot", "--credits", "40")), "--allow-tool")
    assert not [t for t in granted if t.startswith("shell") and "jig" in t]


def test_check_says_early_that_a_bad_jig_will_be_refused(target, tmp_path):
    with_jig(target, "plugin/bin/jig")
    proc = check(target, tmp_path)
    assert proc.returncode == 0 and "bad_launch_policy" in proc.stderr, proc.stderr
    assert "jig" in proc.stderr


def test_a_linked_checker_is_granted_by_the_path_it_leads_to(target, tmp_path, jig_bin):
    """jig's session text names its resolved plugin root, so the rule must name it too."""
    link = tmp_path / "local" / "bin" / "jig"
    link.parent.mkdir(parents=True)
    link.symlink_to(jig_bin)
    with_jig(target, link)
    approved(target, tmp_path)
    allow = json.loads(flag_value(argv_of(launch(target, "claude", "--budget-usd", "1")),
                                  "--settings"))["permissions"]["allow"]
    assert f"Bash({jig_bin} check --turn)" in allow
    assert not any(str(link) in rule for rule in allow)


def test_a_changed_jig_path_needs_a_new_approval(target, tmp_path, jig_bin):
    with_jig(target, jig_bin)
    approved(target, tmp_path)
    other = tmp_path / "other" / "bin" / "jig"
    other.parent.mkdir(parents=True)
    other.write_text("#!/bin/sh\n")
    with_jig(target, other.resolve())
    proc = launch(target, "claude", "--budget-usd", "1")
    assert proc.returncode == 2 and "launch_policy_changed" in proc.stderr, proc.stderr


@pytest.mark.parametrize("where", ["relative", "inside", "not_jig", "spaced", "missing",
                                   "link_inside", "link_not_jig", "not_text", "nul"])
def test_launch_refuses_a_jig_path_it_cannot_grant_exactly(target, tmp_path, jig_bin, where):
    """The rule names the checker by path: one the worker could edit, or one with shell
    syntax in it, would grant more than jig."""
    path = {"relative": "plugin/bin/jig", "missing": str(tmp_path / "gone" / "bin" / "jig"),
            "not_text": 7, "nul": str(jig_bin).replace("plugin", "plu\x00gin")}.get(where)
    if where in ("inside", "link_inside"):
        inner = target / "tools" / "bin" / "jig"
        inner.parent.mkdir(parents=True)
        inner.write_text("#!/bin/sh\n")
        path = str(inner)
        if where == "link_inside":
            link = tmp_path / "elsewhere" / "bin" / "jig"
            link.parent.mkdir(parents=True)
            link.symlink_to(inner)
            path = str(link)
    elif where == "not_jig":
        other = jig_bin.parent / "python3"
        other.write_text("#!/bin/sh\n")
        path = str(other)
    elif where == "spaced":
        spaced = tmp_path / "Application Support" / "bin" / "jig"
        spaced.parent.mkdir(parents=True)
        spaced.write_text("#!/bin/sh\n")
        path = str(spaced)
    elif where == "link_not_jig":
        other = tmp_path / "py" / "python3"
        other.parent.mkdir()
        other.write_text("#!/bin/sh\n")
        link = tmp_path / "other" / "bin" / "jig"
        link.parent.mkdir(parents=True)
        link.symlink_to(other)
        path = str(link)
    (target / ".servo/launch.json").write_text(json.dumps({**LAUNCH, "jig": path}))
    commit(target)
    approved(target, tmp_path)
    for host, args in (("claude", ("--budget-usd", "1")), ("copilot", ("--credits", "40"))):
        proc = launch(target, host, *args)
        assert proc.returncode == 2 and "refused (bad_launch_policy)" in proc.stderr, proc.stderr
        assert "jig" in proc.stderr and "unknown key" not in proc.stderr
