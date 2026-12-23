"""Bug 020: a Copilot worker is held to the approved mutation perimeter, as a Claude one is.
`copilot help permissions` (1.0.107 and later) documents `write(<path glob>)`; the details
these tests pin (`..`, folders, braces, a link's real path) were measured on the CLI's own
permission check, without a model (docs/bugs/020-...)."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ready import (  # noqa: E402,F401
    PERIMETER,
    approved,
    argv_of,
    check,
    commit,
    copilot_stub,
    flag_value,
    launch,
    ledger_of,
    note_of,
    run,
    target,
)

CREDITS = ("--credits", "40")


def rules(argv, flag):
    """The `write` rules after `flag`: the path of each, None for one without a path."""
    words = [argv[i + 1] for i, word in enumerate(argv) if word == flag]
    return [None if w == "write" else w[len("write("):-1] for w in words
            if w.startswith("write")]


def with_perimeter(target, tmp_path, perimeter):
    (target / "perimeter.json").write_text(json.dumps(perimeter))
    commit(target)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    return rules(argv, "--allow-tool"), rules(argv, "--deny-tool")


def refused(proc, target, code):
    assert proc.returncode == 2 and f"refused ({code})" in proc.stderr, proc.stderr
    assert proc.stdout == "" and ledger_of(target) == []  # reserves nothing
    return proc.stderr


def test_a_copilot_worker_may_edit_only_its_perimeter(target, tmp_path):
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    root = target.resolve()
    # Absolute: a relative rule matches by trailing components, so in any folder.
    assert rules(argv, "--allow-tool") == [f"{root}/src/**"]
    denied = rules(argv, "--deny-tool")
    for glob in ("src/vendor/**", "**/oracle.sh", ".servo/**", ".claude/**", ".github/**",
                 ".git/**", "**/.git/**", "**/.git", "**/perimeter.json",
                 "docs/specs/001-a/oracle/a/**"):
        assert f"{root}/{glob}" in denied, glob
    assert all(d.startswith("/") for d in denied)


def test_a_path_with_dot_dot_does_not_leave_the_perimeter(target, tmp_path):
    """Copilot matches an allow rule against the path as given, so `src/**` allows
    `src/../README.md`. A deny rule for `..` stops it."""
    approved(target, tmp_path)
    assert "/**/../**" in rules(argv_of(launch(target, "copilot", *CREDITS)), "--deny-tool")


def test_a_deny_covers_what_it_covers_on_claude(target, tmp_path):
    """Claude reads a glob as .gitignore does: a folder's name covers what is in it, and a
    name without a slash matches at any depth. Copilot does neither by itself."""
    root = target.resolve()
    allow, deny = with_perimeter(target, tmp_path, {
        "allow": ["src/**"], "deny": ["src/vendor", "./src/gen/", "*.lock"]})
    assert allow == [f"{root}/src/**"]
    for glob in ("src/vendor", "src/vendor/**", "src/gen", "src/gen/**", "**/*.lock"):
        assert f"{root}/{glob}" in deny, glob


def test_a_worker_cannot_move_a_file_out_of_its_place(target, tmp_path):
    """Copilot checks only where `apply_patch` moves a file to: `oracle.sh`, or a failing test,
    could go to `src/`."""
    approved(target, tmp_path)
    assert "--excluded-tools=apply_patch" in argv_of(launch(target, "copilot", *CREDITS))


def test_an_allow_is_relative_to_the_target(target, tmp_path):
    """Never wider than written: `README.md` is the target's own, not every folder's."""
    root = target.resolve()
    allow, _ = with_perimeter(target, tmp_path, {"allow": ["README.md", "src/a b/", "**"]})
    assert allow == [f"{root}/README.md", f"{root}/src/a b/**", f"{root}/**"]


def test_braces_are_literal_as_on_claude(target, tmp_path):
    """Copilot would read `{a,b}` as either, which no other part of servo does."""
    allow, _ = with_perimeter(target, tmp_path, {"allow": ["{a,b}/c?.py", "[cd].py"]})
    root = target.resolve()
    assert allow == [f"{root}/[{{]a,b[}}]/c?.py", f"{root}/[cd].py"]


def test_the_targets_own_path_is_literal(target, tmp_path):
    """A wildcard in the folder's own name must not match its neighbours."""
    moved = target.rename(tmp_path / "a [b] {c}*?, d")
    approved(moved, tmp_path)
    argv = argv_of(launch(moved, "copilot", *CREDITS))
    folder = f"{moved.parent.resolve()}/a [[]b] [{{]c[}}][*][?], d"
    assert rules(argv, "--allow-tool") == [f"{folder}/src/**"]
    assert f"{folder}/**/oracle.sh" in rules(argv, "--deny-tool")


def test_the_target_behind_a_link_is_named_by_its_real_path(target, tmp_path):
    """Copilot follows links before it compares, so a rule with the link's path never matches."""
    link = tmp_path / "link"
    link.symlink_to(target)
    approved(link, tmp_path)
    argv = argv_of(launch(link, "copilot", *CREDITS))
    assert rules(argv, "--allow-tool") == [f"{target.resolve()}/src/**"]


@pytest.mark.parametrize("key,glob", [
    ("allow", "app/(group)/**"), ("allow", "src/\\*.py"), ("allow", "src/[{a}].py"),
    ("allow", "x[(]1[)].py"),
    # An allow that Copilot would read as more (the second review):
    ("allow", "src/**/"), ("allow", "**/"), ("allow", "src/**/."), ("allow", "./"),
    ("allow", "**//*"), ("allow", "[a-c-e].py"),
    ("allow", "src/***"), ("deny", "src/***/gen"), ("deny", "[a-c-e].py"),
    # The third review: `a` sorts after `Z`.
    ("deny", "src/k[a-Z0-9].py"), ("deny", "[!0-9a-Z]*.key"),
    ("deny", "?[[:alpha:]z-a]"), ("deny", "[a[:digit:]z-b]x"), ("deny", "[^[:alpha:]]x"),
    # A deny that Copilot would silently read as something else (the first review):
    ("deny", "app/\\[id\\]/**"), ("deny", "app/\\(group\\)/**"), ("deny", "src/\\!x.py"),
    ("deny", "x[(]1[)].py"), ("deny", "[a(].py"), ("deny", "[{]x[}].py"), ("deny", "a/b**/c")])
def test_a_glob_copilot_cannot_express_is_refused(target, tmp_path, key, glob):
    """Copilot reads no rule with a parenthesis in its path, and `\\` as a separator."""
    (target / "perimeter.json").write_text(json.dumps({"allow": ["src/**"], key: [glob]}))
    commit(target)
    proc = check(target, tmp_path, extra=(*CREDITS, "--host", "copilot"))
    assert "`launch` for copilot will refuse (copilot_path_rule)" in proc.stderr, proc.stderr
    approved(target, tmp_path)
    said = refused(launch(target, "copilot", *CREDITS), target, "copilot_path_rule")
    assert glob in said.replace("\\\\", "\\")
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0


def test_a_perimeter_file_copilot_cannot_name_is_noted_early(target, tmp_path):
    """Its own path is denied too, so it must be one that a rule can say."""
    (target / "perimeter.json").rename(target / "p[1]{a}.json")
    commit(target)
    proc = check(target, tmp_path, extra=(*CREDITS, "--host", "copilot", "--mutation-perimeter",
                                          str(target / "p[1]{a}.json")))
    assert "`launch` for copilot will refuse (copilot_path_rule)" in proc.stderr, proc.stderr


def test_an_allowed_folder_must_say_what_is_in_it(target, tmp_path):
    """On Copilot `src` is the path itself, so the run could edit nothing, at full cost."""
    (target / "src").mkdir()
    (target / "src/a.py").write_text("")
    (target / "perimeter.json").write_text(json.dumps({"allow": ["src"]}))
    commit(target)
    approved(target, tmp_path)
    assert "'src/**'" in refused(launch(target, "copilot", *CREDITS), target, "copilot_path_rule")


def test_a_refused_path_does_not_run_the_oracle(target, tmp_path):
    """A judged oracle makes paid model calls."""
    ran = tmp_path / "ran"
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace("#!/bin/sh\n", f"#!/bin/sh\ntouch '{ran}'\n", 1))
    (target / "perimeter.json").write_text(json.dumps({"allow": ["app/(group)/**"]}))
    commit(target)
    approved(target, tmp_path)
    ran.unlink()  # `check` ran it
    refused(launch(target, "copilot", *CREDITS), target, "copilot_path_rule")
    assert not ran.exists()


def test_a_target_copilot_cannot_name_is_refused(target, tmp_path):
    moved = target.rename(tmp_path / "proj (1)")
    approved(moved, tmp_path)
    refused(launch(moved, "copilot", *CREDITS), moved, "copilot_path_rule")


def test_a_deny_copilot_cannot_express_is_widened(target, tmp_path):
    """`?` is any one character: a deny may cover more than written, never less."""
    root = target.resolve()
    _, deny = with_perimeter(target, tmp_path, {"allow": ["src/**"], "deny": ["src/(x)/**"]})
    assert f"{root}/src/?x?/**" in deny


def test_a_literal_bracket_is_a_class_of_one(target, tmp_path):
    """The form the refusal of `\\[id\\]` names, which both hosts read alike."""
    _, deny = with_perimeter(target, tmp_path, {"allow": ["src/**"], "deny": ["app/[[]id]/**"]})
    assert f"{target.resolve()}/app/[[]id]/**" in deny


@pytest.mark.parametrize("says,code", [
    ("GitHub Copilot CLI 1.0.106.", 0), ("GitHub Copilot CLI 0.0.400.", 0),
    ("something else 9.9.9", 0), ("GitHub Copilot CLI 1.0.128.", 1)])
def test_a_copilot_without_path_rules_is_refused(target, tmp_path, says, code):
    """Fail closed: an older CLI could read a glob as a plain name, and deny nothing."""
    env = copilot_stub(tmp_path, says, code)
    proc = run("check", "--target", str(target), "--goal", "g", "--prompt", "x", "--host",
               "copilot", *CREDITS, "--mutation-perimeter", str(target / "perimeter.json"),
               env=env)
    assert "will refuse (copilot_version)" in proc.stderr, proc.stderr
    approved(target, tmp_path)
    launch_args = ("launch", "--target", str(target), "--goal", "g", "--host")
    assert "1.0.107" in refused(run(*launch_args, "copilot", *CREDITS, env=env), target,
                                "copilot_version")
    assert run(*launch_args, "claude", "--budget-usd", "1", env=env).returncode == 0


def test_no_copilot_on_the_path_is_refused(target, tmp_path):
    approved(target, tmp_path)
    proc = run("launch", "--target", str(target), "--goal", "g", "--host", "copilot", *CREDITS,
               env={"SERVO_READY_COPILOT_BIN": "/nonexistent/copilot"})
    refused(proc, target, "copilot_version")


@pytest.mark.parametrize("says", ["GitHub Copilot CLI 1.0.107.", "GitHub Copilot CLI 1.0.120-2.",
                                  "GitHub Copilot CLI 1.1.0.", "GitHub Copilot CLI 2.0.0"])
def test_a_copilot_with_path_rules_is_accepted(target, tmp_path, says):
    approved(target, tmp_path)
    assert run("launch", "--target", str(target), "--goal", "g", "--host", "copilot", *CREDITS,
               env=copilot_stub(tmp_path, says)).returncode == 0


def test_the_callers_environment_does_not_widen_the_grant(target, tmp_path):
    """Either variable, set where the command runs, would approve what no rule allows."""
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    prefix = argv[:argv.index("copilot")]
    assert "COPILOT_ALLOW_ALL=false" in prefix and "COPILOT_ASSISTED_APPROVAL=false" in prefix
    assert "COPILOT_ALLOW_ALL" not in launch(target, "claude", "--budget-usd", "1").stdout


def test_the_copilot_worker_is_told_its_limits(target, tmp_path):
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    note = note_of(argv)
    for part in ("unattended", "`src/**`", "`src/vendor/**`", "`pytest`",
                 "`./oracle.sh`", "`git commit`", "`>`", "`git push`", "no tool that edits files",
                 "commit what you have"):
        assert part in note, part
    assert "jig" not in note
    # The approval is for the objective alone; the note is not part of it.
    assert json.loads((target / ".servo/ready/g.json").read_text())["objective"] == \
        "Make tests pass."
    assert flag_value(argv, "-p").startswith("Make tests pass.\n\n")
    assert not re.search(r"git -c", note)


def test_the_perimeter_is_the_same_on_both_hosts(target, tmp_path):
    """The fixture's perimeter, so a change to one host's grant is a change to look at."""
    approved(target, tmp_path)
    claude = json.loads(flag_value(argv_of(launch(target, "claude", "--budget-usd", "1")),
                                   "--settings"))["permissions"]
    copilot = argv_of(launch(target, "copilot", *CREDITS))
    globs = [r[len("Edit("):-1] for r in claude["deny"] if r.startswith("Edit(")]
    denied = rules(copilot, "--deny-tool")
    for glob in globs:
        anchored = glob if "/" in glob else f"**/{glob}"
        assert f"{target.resolve()}/{anchored}" in denied, glob
    assert len(rules(copilot, "--allow-tool")) == len(PERIMETER["allow"])


# ---------------------------------------------------------------- bug 021: the test commands

def with_commands(target, *commands):
    (target / ".servo/launch.json").write_text(json.dumps(
        {"allowed_commands": list(commands), "timeout_minutes": 2}))
    commit(target)


@pytest.mark.parametrize("command,instead", [
    ("python3 -m pytest", "`pytest`"), ("python3 -m pytest -q tests/test_a.py", "`pytest`"),
    ("python -m pytest", "`pytest`"), ("pytest -q", "`pytest`"), ("go test ./...", "`go test`"),
    ("npm run test", "`npm test`"), ("cargo test --all", "`cargo test`"),
    ("make test", "./oracle.sh"), ("make check", "./oracle.sh"), ("bun test", "./oracle.sh"),
    ("python3 -m unittest", "./oracle.sh")])
def test_a_command_copilot_cannot_match_is_refused(target, tmp_path, command, instead):
    """Copilot compares a rule with a command's name, and one subcommand of some tools: a live
    worker was refused `python3 -m pytest` that a rule named word for word."""
    with_commands(target, command)
    proc = check(target, tmp_path, extra=(*CREDITS, "--host", "copilot"))
    assert "`launch` for copilot will refuse (copilot_command)" in proc.stderr, proc.stderr
    assert run("approve", "--target", str(target), "--goal", "g").returncode == 0
    said = refused(launch(target, "copilot", *CREDITS), target, "copilot_command")
    assert repr(command) in said and instead in said
    assert launch(target, "claude", "--budget-usd", "1").returncode == 0


@pytest.mark.parametrize("command", [
    "pytest", "py.test", "npm test", "yarn test", "pnpm test", "jest", "vitest", "go test",
    "cargo test", "mvn test", "gradle test", "dotnet test", "swift test", "mix test", "rspec",
    "ctest"])
def test_a_command_copilot_matches_is_granted(target, tmp_path, command):
    with_commands(target, command)
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    assert f"shell({command})" in argv and f"`{command}`" in note_of(argv)


def test_a_policy_may_name_both_hosts_forms(target, tmp_path):
    """One committed file for both: Claude's exact variants beside the form Copilot matches."""
    with_commands(target, "python3 -m pytest", "python3 -m pytest -q tests", "pytest")
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    assert "shell(pytest)" in argv and "python3" not in " ".join(argv)
    claude = flag_value(argv_of(launch(target, "claude", "--budget-usd", "1")), "--settings")
    assert "Bash(python3 -m pytest -q tests)" in claude and "Bash(pytest)" in claude


def test_every_command_rule_is_one_copilot_can_match(target, tmp_path):
    """A name, or a name and one subcommand; never an interpreter, which would allow any code."""
    approved(target, tmp_path)
    argv = argv_of(launch(target, "copilot", *CREDITS))
    shells = [a[len("shell("):-1] for a in argv if a.startswith("shell(")]
    assert "pytest" in shells and "./oracle.sh" in shells
    assert all(len(s.split()) <= (2 if s.startswith("git ") else 1) for s in shells), shells
    assert "any arguments" in note_of(argv)
