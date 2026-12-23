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
    GOOD,
    LAUNCH,
    approved,
    argv_of,
    check,
    commit,
    flag_value,
    launch,
    ledger_of,
    note_of,
    run,
    target,
    write_slice,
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
        for c in ("check --turn", "status", "tag *", "teeth -- python3 -m pytest",
                  "teeth -- pytest")} | {
        f"Bash({REPLACE}{tail})" for tail in ("", " *")}
    assert perms["deny"] == bare["deny"]
    note = note_of(argv)
    for part in (f"python3 {jig_bin} check --turn", f"{jig_bin} teeth -- python3 -m pytest",
                 f"{jig_bin} tag", "git rev-parse HEAD^{tree}",
                 f"{REPLACE} --amend --no-edit --trailer"):
        assert part in note, part
    argv = argv_of(launch(target, "copilot", "--credits", "40"))  # none there: bug 022
    for flag in ("--allow-tool", "--deny-tool"):
        assert tools(argv, flag) == tools(plain, flag)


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
    # Not on Copilot, whose rules cannot name one setting.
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
    assert proc.returncode == 0 and proc.stderr.count("(bad_launch_policy)") == 1, proc.stderr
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


# ---------------------------------------------------------------- bug 022: the installed jig

LAUNCH_CLAUDE = ("launch", "--goal", "g", "--host", "claude", "--budget-usd", "1")


class Host:
    """A stand-in for `claude`: the judge's reply, and the plugins it lists as installed."""

    def __init__(self, tmp_path, target):
        self.target, self.root = target, tmp_path / "plugins"
        self.listing, self.binary = tmp_path / "plugins.json", tmp_path / "claude-host"
        reply = json.dumps({"result": json.dumps(GOOD), "total_cost_usd": 0})
        self.binary.write_text(f"#!/bin/sh\nif [ \"$*\" = 'plugin list --json' ]; then\n"
                               f"  pwd > '{tmp_path}/asked-in'\n  exec cat '{self.listing}'\nfi\n"
                               f"cat <<'EOF'\n{reply}\nEOF\n")
        self.binary.chmod(0o755)
        self.env = {"SERVO_READY_CLAUDE_BIN": str(self.binary)}

    def plugin(self, version, scope="user", enabled=True, project=None, name="jig-v3"):
        folder = self.root / name / version
        (folder / "bin").mkdir(parents=True, exist_ok=True)
        (folder / "bin/jig").write_text("#!/bin/sh\n")
        return {"id": f"{name}@market", "version": version, "scope": scope, "enabled": True,
                "projectEnabled": enabled, "installPath": str(folder),
                **({"projectPath": str(project)} if project else {})}

    def path(self, version, name="jig-v3"):
        return str((self.root / name / version / "bin/jig").resolve())

    def lists(self, *plugins):
        self.listing.write_text(json.dumps(plugins))

    def approve(self, *extra):
        proc = run("check", "--target", str(self.target), "--goal", "g", "--prompt",
                   "Make tests pass.", "--mutation-perimeter", str(self.target / "perimeter.json"),
                   "--budget-usd", "5", *extra, env=self.env)
        assert proc.returncode == 0, proc.stderr
        assert run("approve", "--target", str(self.target), "--goal", "g").returncode == 0
        return proc

    def launch(self):
        return run(*LAUNCH_CLAUDE, "--target", str(self.target), env=self.env)

    def refuses(self, code):
        proc = self.launch()
        assert proc.returncode == 2 and f"refused ({code})" in proc.stderr, proc.stderr
        assert proc.stdout == "" and ledger_of(self.target) == []
        return proc.stderr


@pytest.fixture
def host(tmp_path, target):
    with_jig(target, "installed")
    return Host(tmp_path, target)


def test_the_policy_may_ask_for_the_installed_jig(host, tmp_path):
    """Bug 022: `.servo/launch.json` is committed, and jig's path differs per machine and
    version, so a shared repository could not name it."""
    host.lists(host.plugin("1.0"), host.plugin("9.9", name="other"),
               host.plugin("0.9", scope="project", project=tmp_path / "elsewhere"),
               {"id": "no-path@market", "projectEnabled": True, "scope": "user"})
    (host.root / "other/9.9/bin/jig").unlink()  # a plugin that is not jig
    host.approve()
    argv = argv_of(host.launch())
    allow = json.loads(flag_value(argv, "--settings"))["permissions"]["allow"]
    path = host.path("1.0")
    for form in FORMS_OF(path):
        assert f"Bash({form} check --turn)" in allow and f"Bash({form} tag *)" in allow
    assert f"`{path} check --turn`" in note_of(argv)
    assert "0.9" not in " ".join(allow)
    # asked where the worker will run: the project's settings decide what it loads
    assert Path((tmp_path / "asked-in").read_text().strip()) == host.target.resolve()


def test_the_projects_own_install_counts(host):
    host.lists(host.plugin("1.0", scope="project", project=host.target))
    host.approve()
    assert host.path("1.0") in flag_value(argv_of(host.launch()), "--settings")


def test_an_updated_jig_needs_a_new_approval(host):
    host.lists(host.plugin("1.0"))
    host.approve()
    host.lists(host.plugin("1.1"))
    said = host.refuses("jig_changed")
    assert host.path("1.0") in said and host.path("1.1") in said
    host.approve()
    assert host.path("1.1") in flag_value(argv_of(host.launch()), "--settings")


@pytest.mark.parametrize("case", ["none", "not_enabled", "elsewhere", "two_versions", "two_jigs",
                                  "old_claude", "odd_path", "in_target", "not_json", "no_claude"])
def test_an_installed_jig_that_is_not_certain_is_refused(host, tmp_path, case):
    """The worker loads the project's plugins, not the user's, and servo must grant the copy
    that it loads."""
    one = host.plugin("1.0")
    lists = {"none": [], "not_enabled": [host.plugin("1.0", enabled=False)],
             "elsewhere": [host.plugin("1.0", scope="project", project=tmp_path)],
             "two_versions": [one, host.plugin("1.1", scope="project", project=host.target)],
             "two_jigs": [one, host.plugin("1.0", name="jig")],
             "odd_path": [{**one, "projectPath": "a\0b"}],
             "old_claude": [{k: v for k, v in one.items() if k != "projectEnabled"}]}
    if case == "in_target":
        host.root = host.target / "vendored"
        lists[case] = [host.plugin("1.0")]
        commit(host.target)
    host.lists(*lists.get(case, [one]))
    if case == "not_json":
        host.listing.write_text("oops")
    if case == "no_claude":
        host.binary.write_text(host.binary.read_text().replace("exec cat", "exit 1; cat"))
    proc = host.approve()
    assert proc.stderr.count("will refuse (bad_launch_policy)") == 1, proc.stderr
    assert "jig" in host.refuses("bad_launch_policy")


def test_an_approval_from_before_the_pin_is_refused(host):
    host.lists(host.plugin("1.0"))
    host.approve()
    path = host.target / ".servo/ready/g.json"
    path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items()
                                if k != "jig"}))
    assert "None was approved" in host.refuses("jig_changed")


def test_the_two_records_of_one_copy_are_one(host):
    host.lists(host.plugin("1.0"), host.plugin("1.0", scope="project", project=host.target))
    host.approve()
    assert host.launch().returncode == 0


def test_a_named_jig_that_now_leads_elsewhere_needs_a_new_approval(target, tmp_path, jig_bin):
    """The policy's text is pinned, not where a link in it leads."""
    link = tmp_path / "local/bin/jig"
    link.parent.mkdir(parents=True)
    link.symlink_to(jig_bin)
    with_jig(target, link)
    approved(target, tmp_path)
    other = tmp_path / "new/bin/jig"
    other.parent.mkdir(parents=True)
    other.write_text("#!/bin/sh\n")
    link.unlink()
    link.symlink_to(other)
    proc = launch(target, "claude", "--budget-usd", "1")
    assert proc.returncode == 2 and "refused (jig_changed)" in proc.stderr, proc.stderr


COPILOT = ("--credits", "40")


def test_a_copilot_worker_is_told_to_go_on_without_jig(host):
    """No Copilot rule allows one jig command and not the others: a rule with arguments never
    matches, and one for the path alone would allow `jig base`. In a live run the first refused
    jig command made the worker stop."""
    host.lists()  # not even installed: nothing is resolved for Copilot
    proc = host.approve("--host", "copilot")
    assert "jig" not in proc.stderr, proc.stderr
    argv = argv_of(launch(host.target, "copilot", *COPILOT))
    assert not [t for t in tools(argv, "--allow-tool") if t.startswith("shell") and "jig" in t]
    note = note_of(argv)
    for part in ("jig's own commands", "`jig check --turn`", "do not stop", "`Jig-Teeth`",
                 "`git commit --amend --no-edit --trailer 'Key: value'`"):
        assert part in note, part
    assert "git -c" not in note


def test_a_copilot_worker_on_a_slice_is_told_too(target, tmp_path):
    """Its objective sends it to jig's `build` skill, whatever the policy says."""
    path = write_slice(target)
    binary = Host(tmp_path, target)
    proc = run("check", "--target", str(target), "--slice", str(path), "--budget-usd", "5",
               "--mutation-perimeter", str(target / "perimeter.json"), env=binary.env)
    assert proc.returncode == 0, proc.stderr
    goal = next((target / ".servo/ready").glob("*.json")).stem
    assert run("approve", "--target", str(target), "--goal", goal).returncode == 0
    proc = run("launch", "--target", str(target), "--goal", goal, "--host", "copilot", *COPILOT)
    assert "jig's own commands" in flag_value(argv_of(proc), "-p")
