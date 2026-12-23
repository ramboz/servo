"""Spec 052: the Claude command `ready launch` prints works on its own."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import fnmatch
import json
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger  # noqa: E402
import ready  # noqa: E402
from test_ready import (  # noqa: E402,F401
    PERIMETER,
    approved,
    check,
    commit,
    launch,
    ledger_of,
    run,
    stop,
    target,
)

BUDGET = ("--budget-usd", "5")
POLICY = {"allowed_commands": ["python3 -m pytest"], "timeout_minutes": 1.5}


def policy(target, value=POLICY):
    text = value if isinstance(value, str) else json.dumps(value)
    (target / ".servo/launch.json").write_text(text)
    commit(target)


def printed(target, tmp_path):
    approved(target, tmp_path)
    proc = launch(target, "claude", *BUDGET)
    assert proc.returncode == 0, proc.stderr
    return shlex.split(proc.stdout)


def value(argv, flag):
    assert argv.count(flag) == 1, flag
    return argv[argv.index(flag) + 1]


def refused(target, code, host="claude", args=BUDGET, env=None):
    proc = run("launch", "--target", str(target), "--goal", "g", "--host", host, *args, env=env)
    assert proc.returncode == 2 and f"refused ({code})" in proc.stderr, proc.stderr
    assert proc.stdout == "" and ledger_of(target) == []
    return proc.stderr


# ---------------------------------------------------------------- 052-01

def test_the_command_carries_the_permissions_and_output_format(target, tmp_path):
    policy(target)
    argv = printed(target, tmp_path)
    assert value(argv, "--output-format") == "json"
    # Bug 008 supersedes 052-01's acceptEdits and --allowedTools: the grant is the approved
    # perimeter and the policy's commands, exactly, under dontAsk (test_ready has its shape).
    assert value(argv, "--permission-mode") == "dontAsk"
    assert not {"--allowedTools", "--disallowedTools", "acceptEdits"} & set(argv)
    permissions = json.loads(value(argv, "--settings"))["permissions"]
    assert "Bash(python3 -m pytest)" in permissions["allow"]
    assert "Bash(git push *)" in permissions["deny"]
    assert value(argv, "--max-budget-usd") == "5"


def test_the_time_limit_follows_the_unchanged_env_prefix(target, tmp_path):
    policy(target)
    argv = printed(target, tmp_path)
    (entry,) = ledger_of(target)
    assert argv[:3] == ["env", f"{ledger.UNATTENDED_ENV}=1",
                        f"{ledger.RUN_ID_ENV}={entry['run_id']}"]
    assert argv[3].startswith(f"{ready.PINS_ENV}=")
    assert argv[4] in ("timeout", "gtimeout")
    assert argv[5:12] == ["-s", "INT", "-k", "60", "90", "claude", "-p"]


@pytest.mark.parametrize("answers", [True, False])
def test_the_printed_words_really_interrupt_then_kill(tmp_path, monkeypatch, answers):
    """The same words around a stand-in: an interrupt it can answer, then a kill."""
    monkeypatch.setattr(ready, "INTERRUPT_GRACE", 1)
    monkeypatch.setattr(ready, "launch_policy", lambda _: {**POLICY, "timeout_minutes": 0.04})
    words = ready.claude_command(tmp_path, "goal", 1, PERIMETER)
    words = words[:words.index("claude")]
    handler = "lambda *_: (print(1), sys.exit(0))" if answers else "signal.SIG_IGN"
    body = f"import signal, sys, time; signal.signal(signal.SIGINT, {handler}); time.sleep(30)"
    start = time.monotonic()
    done = subprocess.run([*words, sys.executable, "-c", body], capture_output=True, text=True)
    assert time.monotonic() - start < 20
    assert done.stdout == ("1\n" if answers else "")
    # How a dispatcher tells a timeout from a failure. A killed `timeout` ends by the signal.
    assert done.returncode == 124 if answers else done.returncode in (137, -9)


def test_no_timeout_command_is_refused(target, tmp_path):
    approved(target, tmp_path)
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("git", "sh", "sleep"):
        (tools / name).symlink_to(shutil.which(name))
    assert "gtimeout" in refused(target, "no_timeout_command", env={"PATH": str(tools)})
    (tools / "gtimeout").symlink_to("/bin/sh")
    proc = run("launch", "--target", str(target), "--goal", "g", "--host", "claude", *BUDGET,
               env={"PATH": str(tools)})
    assert shlex.split(proc.stdout)[4] == "gtimeout", proc.stderr


def test_a_missing_policy_is_refused_with_one_that_works(target, tmp_path):
    (target / ".servo/launch.json").unlink()
    commit(target)
    approved(target, tmp_path)
    message = refused(target, "no_launch_policy")
    policy(target, message[message.index("{"):message.rindex("}") + 1])
    printed(target, tmp_path)


@pytest.mark.parametrize("bad", [
    "not json", "[]", {}, {**POLICY, "allow": []},
    {**POLICY, "allowed_commands": ["python3"]}, {**POLICY, "allowed_commands": "pytest"},
    {"allowed_commands": ["pytest"]},
    # what `init` wrote before 2026-12-20: servo grants git itself; `python3` runs anything
    {"allowed_commands": ["python3", "git add", "git commit", "git status", "git diff",
                          "git log"], "timeout_minutes": 40},
    *({**POLICY, "timeout_minutes": m} for m in (0, -1, "40", True, None, 1e308, 10 ** 400)),
    '{"timeout_minutes": Infinity}', '{"timeout_minutes": NaN}'])
def test_a_bad_policy_is_refused(target, tmp_path, bad):
    policy(target, bad)
    approved(target, tmp_path)
    message = refused(target, "bad_launch_policy")
    if isinstance(bad, dict) and "git add" in bad.get("allowed_commands", []):
        assert "'python3' is not a known test runner" in message


@pytest.mark.parametrize("command", [
    "pytest; rm -rf .", "*", "python3 -c import-os", "pytest 'tests'", "pytest tests/[a]*", "",
    "python3", "python", "node", "perl", "ruby", "bash", "sh", "env", "xargs", "find src", "git",
    "git diff", "git add", "./oracle.sh", "npx jest", "sudo pytest", "src/run.sh", "./src/run.sh",
    "make", "python3 -m pytest\nbash src/evil.sh", "pytest\u000bsh x", "pytest\u2028sh -s",
    "pytest  -q", "python3 -cimport", "node --eval=x", "perl -Esay", "uv run src/x.py", "uvx ruff",
    "pipx run x", "poetry run x", "npm exec x", "yarn dlx x", "bun x y", ". /dev/stdin",
    "source /dev/stdin", "python3 -m code", "python3 -i", "python3 /dev/stdin", "node /dev/stdin",
    "make -f /dev/stdin", "make test -f/dev/stdin", "pytest /dev/stdin", "pytest /proc/self/fd/0",
    "ed", "gdb", "tclsh", "python3 -m pip install x", "cp x oracle.sh", "pytest -",
])
def test_a_command_that_grants_nothing_definite_is_refused(tmp_path, command):
    """Bug 008's reviews, now for the launch policy: a command is granted exactly as
    written, so it must be plain words that start with a known test runner."""
    (tmp_path / ".servo").mkdir()
    (tmp_path / ".servo/launch.json").write_text(json.dumps({**POLICY,
                                                             "allowed_commands": [command]}))
    with pytest.raises(ready.Refusal) as refusal:
        ready.launch_policy(tmp_path)
    assert refusal.value.code == "bad_launch_policy"
    if command.split()[:1] in (["git"], ["./oracle.sh"]):
        assert "granted by servo itself" in str(refusal.value)


@pytest.mark.parametrize("commands", [[], ["python3 -m pytest", "pytest -q tests"]])
def test_a_policy_may_name_no_command_or_several(tmp_path, commands):
    (tmp_path / ".servo").mkdir()
    (tmp_path / ".servo/launch.json").write_text(json.dumps({**POLICY,
                                                             "allowed_commands": commands}))
    assert ready.launch_policy(tmp_path)["allowed_commands"] == commands


@pytest.mark.parametrize("before,after", [
    (None, POLICY), (POLICY, {**POLICY, "timeout_minutes": 9}), (POLICY, None)])
def test_a_policy_changed_after_check_needs_a_new_approval(target, tmp_path, before, after):
    path = target / ".servo/launch.json"
    for step in (before, after):
        if step is None:
            path.unlink()
            commit(target)
        else:
            policy(target, step)
        if step is before:
            approved(target, tmp_path)
    refused(target, "launch_policy_changed")
    policy(target, {**POLICY, "timeout_minutes": 3})
    printed(target, tmp_path)


@pytest.mark.parametrize("before,after", [
    (None, POLICY), (POLICY, {**POLICY, "allowed_commands": ["pytest"]}), (POLICY, None)])
def test_copilot_refuses_a_policy_changed_after_check(target, tmp_path, before, after):
    """Copilot grants the policy's commands and may write anywhere in the folder, so the pin
    is what keeps an unapproved command out of its grant."""
    path = target / ".servo/launch.json"
    for step in (before, after):
        if step is None:
            path.unlink()
            commit(target)
        else:
            policy(target, step)
        if step is before:
            approved(target, tmp_path)
    refused(target, "launch_policy_changed", host="copilot", args=("--credits", "40"))


@pytest.mark.parametrize("name,code", [
    ("launch.json", "launch_policy_changed"), ("spend.json", "spend_ceiling_changed")])
def test_an_oracle_that_rewrites_an_owner_file_during_launch_is_refused(
        target, tmp_path, name, code):
    """launch runs the oracle, so the project's tests, after it compared the hashes."""
    path, other = target / ".servo" / name, tmp_path / "other.json"
    path.write_text(json.dumps(POLICY if name == "launch.json" else {"usd": 1}))
    if name != "launch.json":
        policy(target)
    switch = tmp_path / "switch"
    oracle = target / "oracle.sh"
    oracle.write_text(oracle.read_text().replace(
        "\n", f"\n[ -e '{switch}' ] && cp '{other}' '{path}'\n", 1))
    commit(target)
    approved(target, tmp_path)
    other.write_text(json.dumps({**POLICY, "timeout_minutes": 999}
                                if name == "launch.json" else {"usd": 999}))
    switch.touch()
    refused(target, code)


def test_a_policy_change_is_not_new_evidence_for_a_failed_goal(target, tmp_path):
    printed(target, tmp_path)
    stop(target, "plateau", ledger_of(target)[0]["run_id"])
    policy(target)
    assert "repeat_failure" in check(target, tmp_path).stderr


def test_check_says_early_that_launch_will_refuse(target, tmp_path):
    """Fixing the file later needs another check, and its judge is paid."""
    policy(target, "[]")
    proc = check(target, tmp_path)
    assert proc.returncode == 0 and "bad_launch_policy" in proc.stderr


@pytest.mark.parametrize("host,args", [
    ("copilot", ("--credits", "40")), ("codex", ("--allow-codex",))])
def test_the_other_hosts_need_no_policy_and_get_no_note(target, tmp_path, host, args):
    (target / ".servo/launch.json").unlink()
    commit(target)
    approved(target, tmp_path)
    proc = launch(target, host, *args)
    argv = shlex.split(proc.stdout)
    assert proc.returncode == 0
    command = argv[argv.index("--") + 1:] if host == "copilot" else argv[1:]  # bug 025
    assert next(a for a in command if "=" not in a) == host  # right after the `env` settings
    said = argv[argv.index("-p" if host == "copilot" else "exec") + 1]
    assert said == "Make tests pass." or host == "copilot" and said.startswith(
        "Make tests pass.\n\n")  # the note on its limits (bug 020)
    assert not set(argv) & {"timeout", "gtimeout", "--settings"}


def test_init_and_the_refusal_show_the_same_policy():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "init"))
    import init
    assert json.loads(ready.POLICY_EXAMPLE) == init.LAUNCH_POLICY


# ---------------------------------------------------------------- 052-02

def test_the_worker_starts_without_the_users_own_setup(target, tmp_path):
    argv = printed(target, tmp_path)
    assert value(argv, "--setting-sources") == "project" and "--strict-mcp-config" in argv
    settings = json.loads(value(argv, "--settings"))
    home = Path.home() / ".claude"
    assert settings["autoMemoryEnabled"] is False
    assert settings["disableClaudeAiConnectors"] is True
    assert {f"{home}/CLAUDE.md", f"{home}/rules/**"} <= set(settings["claudeMdExcludes"])


def test_the_config_folder_is_excluded_too_also_behind_a_symlink(tmp_path, monkeypatch):
    real, link = tmp_path / "real", tmp_path / "link"
    real.mkdir()
    link.symlink_to(real)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(link))
    globs = ready.personal_instructions(tmp_path / "proj")
    for folder in (link, real.resolve()):
        assert {f"{folder}/CLAUDE.md", f"{folder}/rules/**"} <= set(globs)


@pytest.mark.parametrize("place,config", [
    ("home/code/proj", None),
    ("home/code/proj/.claude/worktrees/x", None),
    ("home", None),                                # the home folder itself is the repo
    ("home/.claude", None),                        # so is the config folder
    ("home/.claude/rules/mine", None),
    ("home/code/proj", "home/code/proj/.claude"),  # a config folder kept in the repo
    ("home/code/proj", "home/code/proj")])
def test_the_exclusions_never_match_the_projects_own_files(tmp_path, monkeypatch, place, config):
    target = tmp_path / place
    target.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    if config:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / config))
    globs = ready.personal_instructions(target)
    for rel in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md", ".claude/rules/a.md", "rules/a.md",
                "pkg/CLAUDE.md"):
        for base in (target, target.resolve()):
            assert not [g for g in globs if fnmatch.fnmatch(str(base / rel), g)], rel


@pytest.mark.parametrize("linked", ["rules", "CLAUDE.md"])
def test_no_exclusion_for_a_personal_file_that_links_into_the_project(
        tmp_path, monkeypatch, linked):
    """A dotfiles repo: the user's own files are the project's files."""
    target, config = tmp_path / "dotfiles", tmp_path / "home/.claude"
    (target / ".claude/rules").mkdir(parents=True)
    (target / ".claude/CLAUDE.md").write_text("x")
    config.mkdir(parents=True)
    (config / linked).symlink_to(target / ".claude" / linked)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    globs = ready.personal_instructions(target)
    assert globs and not [g for g in globs if f"/{linked}" in g]


# ---------------------------------------------------------------- 052-03

def test_the_prompt_is_the_approved_objective_then_the_rules(target, tmp_path):
    policy(target)
    argv = printed(target, tmp_path)
    artifact = json.loads((target / ".servo/ready/g.json").read_text())
    prompt = value(argv, "-p")
    assert artifact["objective"] == "Make tests pass."
    assert prompt.startswith("Make tests pass.\n\n")
    note = prompt[len("Make tests pass.\n\n"):]
    for said in ("`python3 -m pytest`", "`./oracle.sh`", "`git add`", "Other commands are refused",
                 "`git push` is not allowed", "edit tools", "without shell variables or heredocs"):
        assert said in note, said
    assert "\n" not in note


def test_the_note_is_not_part_of_the_evidence(target, tmp_path):
    printed(target, tmp_path)
    artifact = json.loads((target / ".servo/ready/g.json").read_text())
    (entry,) = ledger_of(target)
    assert entry["fingerprint"] == ready.fingerprint("Make tests pass.", artifact["pins"])
