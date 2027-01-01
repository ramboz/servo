"""Slice 058-01: `check/` is the plugin `servo`, with the skills `check` (058-01) and `review` (058-02)."""

import json
import re
import shutil
import subprocess

import pytest
from servo_helper import SERVO

CHECK = SERVO.parent
VERSION = (CHECK / "VERSION").read_text(encoding="utf-8").strip()


def load(name):
    return json.loads((CHECK / ".claude-plugin" / name).read_text(encoding="utf-8"))


def test_the_manifests_name_the_version():
    about, market = load("plugin.json"), load("marketplace.json")
    assert (about["name"], about["version"]) == ("servo", VERSION)
    plugin, = market["plugins"]
    assert (market["name"], plugin["name"], plugin["source"]["path"], plugin["source"]["ref"]) == ("servo", "servo", "check", f"v{VERSION}")


@pytest.mark.parametrize("links", [True, False], ids=["Claude Code keeps links", "Copilot CLI makes files of them"])
def test_the_program_in_bin_runs_from_a_copy_through_the_path(project, tmp_path, links):
    copy = shutil.copytree(CHECK, tmp_path / "a plugin", symlinks=links, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    env = {**project.env, "PATH": f"{copy / 'bin'}:{project.env['PATH']}"}  # as Claude Code does in a session
    done = subprocess.run(["servo", "--version"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout) == (0, f"servo {VERSION}\n")


def test_the_check_skill_starts_the_program_of_its_own_plugin():
    assert sorted(x.name for x in (CHECK / "skills").iterdir()) == ["check", "review"]
    text = (CHECK / "skills/check/SKILL.md").read_text(encoding="utf-8")
    assert '"${CLAUDE_PLUGIN_ROOT}/bin/servo" check --base' in text


def test_the_review_skill_starts_the_program_of_its_own_plugin():
    text = (CHECK / "skills/review/SKILL.md").read_text(encoding="utf-8")
    assert '"${CLAUDE_PLUGIN_ROOT}/bin/servo" review <number>' in text


def test_the_review_skill_reads_the_settings_that_count():
    """main's `max_usd` is the one that is spent, not that of the branch that is checked out."""
    text = (CHECK / "skills/review/SKILL.md").read_text(encoding="utf-8")
    assert "git show 'origin/<branch>:servo.json'" in text


def test_the_descriptions_name_the_review_and_its_cost():
    about, (offered,) = load("plugin.json"), load("marketplace.json")["plugins"]
    assert about["description"] == offered["description"] and "review" in about["description"] and "allowance" in about["description"]


def test_the_review_skill_says_that_a_status_is_written_also_without_a_review():
    text = " ".join((CHECK / "skills/review/SKILL.md").read_text(encoding="utf-8").split())
    said, = [x for x in text.split(". ") if "has no `review`" in x]
    assert "nobody will read the change" in said and "status" in said


@pytest.mark.parametrize("name", ["check", "review"])
def test_a_branch_name_runs_nothing_in_the_shell(name):
    """Git allows `;`, `$(…)` and `'` in the name of a branch."""
    text = (CHECK / f"skills/{name}/SKILL.md").read_text(encoding="utf-8")
    commands = [x for block in re.findall(r"^```\n(.*?)^```", text, re.S | re.M) for x in block.splitlines() if "<branch>" in x]
    assert len(commands) == 2 and not [x for x in commands if "<branch>" in re.sub(r"'[^']*'", "", x)]
    assert "`'\\''`" in text  # how a quote in the name is written


def test_the_review_names_its_cost_in_the_description_of_the_command():
    """Claude Code shows that text when it asks for permission. A message alone was left out in every try (058-02)."""
    text = " ".join((CHECK / "skills/review/SKILL.md").read_text(encoding="utf-8").split())
    run = text.partition("## 4. Run it")[2].partition("## 5.")[0]
    assert "description" in run and "up to $<twice max_usd> of your allowance, writes on the pull request`" in run
