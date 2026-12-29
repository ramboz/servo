"""Slice 058-01: `check/` is the plugin `servo`, with a skill for the check before a push."""

import json
import shutil
import subprocess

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


def test_the_program_in_bin_runs_from_a_copy_through_the_path(project, tmp_path):
    copy = shutil.copytree(CHECK, tmp_path / "a plugin", symlinks=True, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    env = {**project.env, "PATH": f"{copy / 'bin'}:{project.env['PATH']}"}  # as Claude Code does in a session
    done = subprocess.run(["servo", "--version"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout) == (0, f"servo {VERSION}\n")


def test_the_one_skill_starts_the_program_of_its_own_plugin():
    assert [x.name for x in (CHECK / "skills").iterdir()] in (["check"], ["check", "review"], ["review", "check"])
    text = (CHECK / "skills/check/SKILL.md").read_text(encoding="utf-8")
    assert '"${CLAUDE_PLUGIN_ROOT}/bin/servo" check --base' in text
