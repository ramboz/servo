"""Slice 056-02: servo says which version it is."""

import json
import re
import shutil
import subprocess
import sys

from servo_helper import SERVO

VERSION = (SERVO.parent / "VERSION").read_text(encoding="utf-8")


def servo(project, program, *args, cwd=None):
    return subprocess.run([sys.executable, str(program), *args], cwd=cwd or project.repo, env=project.env,
                          capture_output=True, text=True, timeout=120)


def test_the_file_is_one_line_with_the_number():
    assert re.fullmatch(r"\d+\.\d+\.\d+(-(beta|rc)\.\d+)?\n", VERSION)


def test_the_option_works_outside_git_and_through_a_link(project, tmp_path):
    link = tmp_path / "linked-servo"
    link.symlink_to(SERVO)
    result = servo(project, link, "--version", cwd=tmp_path)
    assert (result.returncode, result.stdout, result.stderr) == (0, f"servo {VERSION}", "")


def test_the_number_comes_from_the_file_alone(project, tmp_path):
    shutil.copytree(SERVO.parent, tmp_path / "copy", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (tmp_path / "copy/VERSION").write_text("7.8.9-beta.2\n", encoding="utf-8")
    project.work({"docs/a.md": "a\n"})
    result = servo(project, tmp_path / "copy/servo", "check", "--base=origin/main", "--title=docs: a", "--json")
    assert result.stderr.splitlines()[0].strip().startswith("servo 7.8.9-beta.2, judged by the rules of origin/main, ")
    assert json.loads(result.stdout)["version"] == "7.8.9-beta.2"


def test_the_data_has_it_outside_git(project, tmp_path):
    result = project.check("--json", cwd=tmp_path)
    assert (result.code, json.loads(result.out)["version"]) == (2, VERSION.strip())
