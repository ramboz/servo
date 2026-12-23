"""Bug 023: a Copilot worker gets the project's setup, not the user's. Copilot has no flag that
leaves out personal skills or instructions, so the run has its own `COPILOT_HOME`; what a clean
one loads was measured with the CLI's SDK, without a model (docs/bugs/023-...)."""
# ruff: noqa: F811  (the `target` fixture is imported, then named by each test)

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ready import (  # noqa: E402,F401
    GOOD,
    approved,
    argv_of,
    commit,
    copilot_home,
    ledger_of,
    run,
    stub,
    target,
)

CREDITS = ("--credits", "40")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def plugins(*names):
    return {"STUB_PLUGINS": json.dumps(
        [{"name": n.split("@")[0], "marketplace": n.split("@")[1], "enabled": True} for n in names]
        + [{"name": "off", "marketplace": "", "enabled": False}])}


@pytest.fixture()
def home(tmp_path, monkeypatch):
    for name in ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    path = Path(copilot_home(tmp_path)["SERVO_READY_COPILOT_HOME"])
    monkeypatch.setenv("SERVO_READY_COPILOT_HOME", str(path))
    return path


def launch(target, home, env=None):
    return run("launch", "--target", str(target), "--goal", "g", "--host", "copilot", *CREDITS,
               env={"SERVO_READY_COPILOT_HOME": str(home), **(env or {})})


def refused(proc, target):
    assert proc.returncode == 2 and "refused (copilot_home)" in proc.stderr, proc.stderr
    assert proc.stdout == "" and ledger_of(target) == []  # reserves nothing
    return proc.stderr


def test_a_copilot_worker_does_not_get_the_users_setup(target, tmp_path, home):
    approved(target, tmp_path)
    argv = argv_of(launch(target, home))
    prefix = argv[:argv.index("copilot")]
    assert f"COPILOT_HOME={home.resolve()}" in prefix
    # Set in the caller's environment, these add personal folders, or drop every plugin.
    assert {"COPILOT_SKILLS_DIRS=", "COPILOT_CUSTOM_INSTRUCTIONS_DIRS=",
            "COPILOT_PLUGIN_DIR_ONLY=false"} <= set(prefix)
    assert "--disable-builtin-mcps" in argv
    assert "--no-custom-instructions" not in argv  # it would drop the project's AGENTS.md too


@pytest.mark.parametrize("rel,data", [
    ("copilot-instructions.md", "Be brief."), ("instructions/a.instructions.md", "x"),
    ("skills/mine/SKILL.md", "x"), ("agents/mine.agent.md", "x"), ("hooks/mine.json", {}),
    ("extensions/mine/extension.mjs", "x"), ("providers.json", {}),
    ("mcp-config.json", {"mcpServers": {"mine": {"command": "x"}}}),
    ("mcp-config.json", "not json"), ("lsp-config.json", {"lspServers": {"mine": {}}}),
    # "Don't ask again", answered once in this home, holds for every later run.
    ("permissions-config.json", {"locations": {"/x": {"tool_approvals": []}}}),
    ("settings.json", {"hooks": {}}), ("settings.json", {"skillDirectories": ["/x"]}),
    ("config.json", {"loggedInUsers": [{"login": "x"}], "allow_all_tools": True})])
def test_a_home_with_a_setup_of_its_own_is_refused(target, tmp_path, home, rel, data):
    approved(target, tmp_path)
    write(home / rel, data)
    assert rel.split("/")[0] in refused(launch(target, home), target)


def test_a_folder_that_cannot_be_listed_is_refused(target, tmp_path, home):
    approved(target, tmp_path)
    write(home / "skills/mine/SKILL.md", "x")
    (home / "skills").chmod(0)
    try:
        assert "skills" in refused(launch(target, home), target)
    finally:
        (home / "skills").chmod(0o755)


def test_an_empty_folder_and_plain_settings_are_no_setup(target, tmp_path, home):
    approved(target, tmp_path)
    write(home / "skills/.DS_Store", "")
    write(home / "permissions-config.json", {"locations": {}})
    write(home / "mcp-config.json", {"mcpServers": {}})
    write(home / "settings.json", '// mine\n{"model": "some-model"}')
    assert launch(target, home).returncode == 0


def test_a_home_without_a_sign_in_is_refused(target, tmp_path, home):
    """Copilot would take the account active in `gh`, which may be another one."""
    approved(target, tmp_path)
    (home / "config.json").write_text("{}")
    assert "login`" in refused(launch(target, home), target)
    assert launch(target, home, {"COPILOT_GITHUB_TOKEN": "x"}).returncode == 0


def test_the_users_own_home_or_none_is_refused(target, tmp_path, home):
    approved(target, tmp_path)
    assert "login`" in refused(launch(target, tmp_path / "none"), target)
    write(tmp_path / ".copilot/config.json", {"loggedInUsers": [{"login": "x"}]})
    own = launch(target, tmp_path / ".copilot", {"HOME": str(tmp_path)})
    assert "is your own" in refused(own, target)
    write(target / ".home/config.json", {"loggedInUsers": [{"login": "x"}]})
    assert "in the target" in refused(launch(target, target / ".home"), target)


def test_the_default_home_is_servos(target, tmp_path, home):
    approved(target, tmp_path)
    env = {"SERVO_READY_COPILOT_HOME": "", "XDG_STATE_HOME": str(tmp_path / "state")}
    assert str(tmp_path / "state/servo-v1/copilot") in refused(launch(target, home, env), target)


def test_the_projects_plugins_must_be_there(target, tmp_path, home):
    """Without jig's plugin, its Stop hook would not run, and nobody would see that."""
    write(target / ".claude/settings.json", {"enabledPlugins": {"jig@jig": True, "x@y": True}})
    write(target / ".github/copilot/settings.json", {"enabledPlugins": {"x@y": False}})
    commit(target)
    approved(target, tmp_path)
    assert "jig@jig" in refused(launch(target, home), target)
    assert "z@y" in refused(launch(target, home, plugins("jig@jig", "z@y")), target)
    assert "no list" in refused(launch(target, home, {"STUB_PLUGINS": "none"}), target)
    # The project's `false` turns x off, also when the home has it on.
    assert launch(target, home, plugins("jig@jig", "x@y")).returncode == 0


@pytest.mark.parametrize("rel,data,said", [
    (".claude/settings.local.json", {"enabledPlugins": {}}, "enabledPlugins"),
    (".github/copilot/settings.local.json", {"hooks": {}}, "hooks"),
    (".github/copilot/settings.json", {"enabledPlugins": ["x@y"]}, "not a JSON object"),
    (".github/copilot/settings.json", {"disableAllHooks": True}, "no Stop hook")])
def test_settings_in_the_target_that_change_the_setup_are_refused(target, tmp_path, home, rel,
                                                                  data, said):
    write(target / rel, data)
    if "local" not in rel:  # git ignores a user's own
        commit(target)
    approved(target, tmp_path)
    assert said in refused(launch(target, home), target)


def test_check_says_early_that_the_home_will_be_refused(target, tmp_path, home):
    write(home / "skills/mine/SKILL.md", "x")
    ask = ("check", "--target", str(target), "--goal", "g", "--prompt", "Make tests pass.",
           "--mutation-perimeter", str(target / "perimeter.json"))
    env = {"SERVO_READY_COPILOT_HOME": str(home), **stub(tmp_path, GOOD)}
    proc = run(*ask, *CREDITS, "--host", "copilot", env=env)
    assert "`launch` for copilot will refuse (copilot_home)" in proc.stderr, proc.stderr
    assert "copilot_home" not in run(*ask, "--budget-usd", "5", env=env).stderr


def test_a_claude_run_needs_no_copilot_home(target, tmp_path, home):
    approved(target, tmp_path)
    proc = run("launch", "--target", str(target), "--goal", "g", "--host", "claude",
               "--budget-usd", "1", env={"SERVO_READY_COPILOT_HOME": str(tmp_path / "none")})
    assert proc.returncode == 0 and "COPILOT_HOME" not in proc.stdout, proc.stderr
