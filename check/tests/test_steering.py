"""Slice 056-01: the settings that steer the tests or the linter, when `owner_files` doesn't cover them."""

import json
import re
import sys
from pathlib import Path

import pytest
from servo_helper import BUILT, SERVO, accept, slice_path, slice_text

sys.path.insert(0, str(SERVO.parent))
from servo_check.git import Git  # noqa: E402
from servo_check.review import claims  # noqa: E402
from servo_check.settle import Change  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CHECKS = {"unit": "true pytest -q", "lint": "true uvx ruff@0.15 check ."}
WHAT = "steers the tests or the linter changed"


@pytest.fixture
def tools(project):
    project.settings(checks=CHECKS)
    return project


def built(files):
    return {"app.py": BUILT, slice_path("001-01"): slice_text("done", accept("001-01")), **files}


def test_a_worker_is_refused(tools):
    tools.main({"tests/tox.ini": "[pytest]\n", "src/ruff.toml": "\n"})
    tools.work(built({"tests/PyTest.ini": "x\n", "tests/tox.ini": "x\n", "src/ruff.toml": None}), "hopper/001-01")
    result = tools.check("--static", title="feat: ten (001-01)")
    assert result.code == 1, result.text
    assert result.has("FAILED", "a worker may not change settings that steer the tests or the linter"), result.text
    for line in ("adds tests/PyTest.ini", "changes tests/tox.ini", "removes src/ruff.toml"):
        assert result.has("  | ", line), result.text


def test_others_are_warned_and_told_the_patterns_in_the_order_of_the_table(tools):
    tools.work({f"{folder}/{name}": "x\n" for folder in "ab" for name in (".ignore", "conftest.py", "pyproject.toml", "tox.ini")})
    result = tools.check("--static")
    assert result.code == 3 and result.has("WARNING", "8 files that steer the tests or the linter changed: a/.ignore"), result.text
    assert result.has('to keep workers from them, put these into `owner_files` of servo.json: '
                      '"**/tox.ini", "**/pyproject.toml", "**/conftest.py", "**/.ignore"'), result.text


def test_one_file(project):
    project.settings(checks={"web": "npx jest"})
    project.work({"web/jest.config.mjs": "x\n"})
    result = project.check("--static")
    assert result.has("WARNING", f"1 file that {WHAT}: web/jest.config.mjs"), result.text
    assert result.has('to keep workers from it, put this into `owner_files` of servo.json: "**/jest.config.*"'), result.text


@pytest.mark.parametrize("command, path", [
    ("my-pytest", "pytest.ini"), ("pytest2", "pytest.ini"), ("sh run_pytest.sh", "pytest.ini"), ("PYTEST", "pytest.ini"),
    ("pytest", "src/my-pytest.ini"), ("pytest", "pytest.ini.md"), ("pytest", "tox.ini/a.txt"), ("jest", "jest.config.d/x.js"),
    ("pytest", "ruff.toml")])
def test_what_does_not_count(project, command, path):
    project.settings(checks={"one": command}, run_tests="true {report} {files}")
    project.work({path: "x\n"})
    result = project.check("--static")
    assert result.code == 3 and not result.has("steer"), result.text


def test_the_status_says_it_first(tools):
    tools.work({"tests/pytest.ini": "x\n", "app.py": BUILT})
    change = Change(Git(str(tools.repo)), "main", "HEAD")
    assert claims(change, "chore: x", "work")[0] == (
        f"not reviewed, nothing claimed: 1 file that {WHAT}; 1 code file changed without proof or review")


@pytest.mark.parametrize("page", ["README.md", "check/README.md"])
def test_the_examples_keep_every_name_of_pytest_and_ruff_from_a_worker(project, page):
    shown = json.loads(re.search(r"```json\n(.*?)```", (ROOT / page).read_text(encoding="utf-8"), re.S).group(1))
    assert shown["checks"]["lint"] == ".venv/bin/ruff check --no-respect-gitignore ."
    project.settings(checks=shown["checks"], owner_files=shown["owner_files"])
    names = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg", "pyproject.toml", "conftest.py",
             "pyvenv.cfg", "ruff.toml", ".ruff.toml", ".ignore")
    files = [f"tests/deep/{name}" for name in names]
    project.work({**dict.fromkeys(files, "x\n"), "app.py": BUILT})
    result = project.check("--static")
    assert [path for path in files if not result.has("  | ", f"adds {path}")] == [], result.text
