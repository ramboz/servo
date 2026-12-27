"""Slice 056-02: servo says which version it is."""

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVO = ROOT / "check/servo"


def version():
    return (ROOT / "check/VERSION").read_text(encoding="utf-8").strip()


# 1. `servo --version`.
def test_it_prints_the_version_anywhere(project, tmp_path):
    away, link = tmp_path / "away", tmp_path / "bin-servo"
    away.mkdir()
    link.symlink_to(SERVO)
    for program, folder in ((SERVO, project.repo), (SERVO, away), (link, away)):
        result = project.servo("--version", program=program, cwd=folder)
        assert (result.code, result.out, result.err) == (0, f"servo {version()}\n", "")


# 2. One file has it.
def test_the_form_of_the_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+(-(beta|rc)\.\d+)?", version())


def test_another_number_in_that_file_is_another_version(project, tmp_path):
    shutil.copytree(ROOT / "check", tmp_path / "copy", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (tmp_path / "copy/VERSION").write_text("7.8.9-rc.10\n", encoding="utf-8")
    program = tmp_path / "copy/servo"
    assert project.servo("--version", program=program).out == "servo 7.8.9-rc.10\n"
    project.work({"docs/a.md": "a\n"})
    result = project.servo("check", "--base=origin/main", "--title=docs: a", "--json", program=program)
    assert result.code == 0 and json.loads(result.out)["version"] == "7.8.9-rc.10"
    assert result.has("servo 7.8.9-rc.10, judged by") and version() not in result.text


# 3. The first line.
def test_a_check_starts_with_it(project):
    project.work({"docs/a.md": "a\n"})
    base = project.git("rev-parse", "origin/main")[:12]
    result = project.check()
    assert result.code == 0
    assert result.lines[0].strip() == f"servo {version()}, judged by the rules of origin/main, {base}"


# 4. As data.
def test_the_data_has_it_whatever_the_verdict(project, tmp_path):
    (tmp_path / "away").mkdir()
    project.work({"docs/a.md": "a\n"})
    passed = project.check("--json")
    project.work({"servo.json": "{}"})
    failed = project.check("--json")
    unknown = project.servo("check", "--base=origin/main", "--json", cwd=tmp_path / "away")
    found = [(r.code, json.loads(r.out)["verdict"], json.loads(r.out)["version"]) for r in (passed, failed, unknown)]
    assert found == [(0, "pass", version()), (1, "fail", version()), (2, "unknown", version())]


# 5. What stays.
def test_all_else_is_as_before(project):
    assert project.servo().code == 2
    project.work({"docs/a.md": "a\n"})
    data = json.loads(project.check("--json", "--static").out)
    assert set(data) - {"version"} == {"verdict", "static", "claims", "stopped", "reasons", "not_checked"}


# 6. The guide.
def test_the_guide_names_the_command():
    guide = (ROOT / "check/README.md").read_text(encoding="utf-8")
    assert "servo --version" in guide.split("## Before you push")[1].split("\n## ")[0]
