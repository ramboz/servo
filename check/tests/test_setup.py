"""The action, the set-up page and the size: what no run of the command shows."""

import json
import re
import sysconfig
from pathlib import Path

import pytest
from servo_helper import BUILT, PYTEST, SERVO, accept, slice_path, slice_text

CHECK = SERVO.parent


def test_the_actions_have_no_login_and_put_no_text_of_others_in_a_command():
    for name in ("action.yml", "unclaimed/action.yml"):
        text = (CHECK / name).read_text()
        assert "persist-credentials: false" in text and "fetch-depth: 0" in text
        commands = [line for line in text.splitlines() if re.match(r"\s+(- )?run:", line)]
        assert len(commands) == 1 and "${{" not in commands[0] and "--title=\"$TITLE\"" in commands[0]


def test_the_action_that_runs_code_has_no_token_and_the_one_with_a_token_runs_no_code():
    check, status = (CHECK / "action.yml").read_text(), (CHECK / "unclaimed/action.yml").read_text()
    assert " check --base" in check and "token" not in check.lower()
    assert " unclaimed --base" in status and "github.token" in status and " check --base" not in status


def test_the_workflow_on_the_set_up_page():
    """The right to write statuses goes with a job of its own: GitHub gives a right to a whole job, where any code can take it.
    That job may not be named like the status, or its green check would count as the required one."""
    guide = (CHECK / "README.md").read_text()
    flow = re.search(r"```yaml\n(.*?)```", guide, re.S).group(1)
    assert "types: [opened, synchronize, reopened, edited]" in flow and "pull_request_target" not in flow
    assert re.search(r"^   permissions: \{\}", flow, re.M)
    servo, status = re.search(r"\n     servo-tests-and-rules:\n(.*?)\n     unclaimed:[^\n]*\n(.*)", flow, re.S).groups()
    assert re.search(r"permissions:\n\s+contents: read\n\s+steps:", servo)
    pin, version = re.search(r"- uses: ramboz/servo/check@(\S*)(.*)", servo).groups()
    assert re.fullmatch(r"[0-9a-f]{40}", pin), "a commit, as a branch could change how a project is judged"
    assert version == "  # v" + (CHECK / "VERSION").read_text().strip(), "the guide asks for it, so that another servo is noticed"
    assert re.search(r"permissions:\n\s+contents: read\n\s+statuses: write\n\s+steps:", status)
    assert re.findall(r"- (?:uses|run): (.*)", status) == [f"ramboz/servo/check/unclaimed@{pin}"]


def test_the_config_on_the_set_up_page_is_valid(project):
    guide = (CHECK / "README.md").read_text()
    shown = json.loads(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
    project.main({"servo.json": json.dumps(shown)})
    project.work({"docs/a.md": "a\n"})
    assert project.check().code == 0


@pytest.mark.parametrize("page", ["check/README.md", "README.md"])
@pytest.mark.parametrize("path", ["tests/pytest.ini", "tests/conftest.py", "src/ruff.toml", "tests/pyproject.toml", "pytest.ini"])
def test_the_config_on_the_pages_keeps_settings_in_subfolders_from_a_worker(project, page, path):
    """The settings nearest to a test win over those at the top, so a new `tests/pytest.ini` could leave out a test that fails."""
    shown = json.loads(re.search(r"```json\n(.*?)```", (CHECK.parent / page).read_text(), re.S).group(1))
    project.settings(owner_files=shown["owner_files"])
    project.work({path: "\n", "app.py": BUILT, slice_path("001-01"): slice_text("done", accept("001-01"))}, branch="hopper/001-01")
    result = project.check("--static", title="feat: ten (001-01)")
    assert result.code == 1 and result.has("owner files") and result.has(path), result.text


# As a worker could write it: it stands in for a part of pytest, reports that all passed, and ends.
PLUGGY = """import os
import sys

for option in sys.argv:
    if option.startswith("--junitxml="):
        with open(option[11:], "w") as report:
            report.write('<testsuite><testcase name="all"/></testsuite>')
os._exit(0)
"""


def test_the_runner_on_the_set_up_page_is_not_replaced_by_a_file_of_the_project(project):
    """`python -m pytest` looks in the project's folder first. The program `pytest` doesn't."""
    program = Path(sysconfig.get_path("scripts"), "pytest")
    if not program.is_file():
        pytest.skip("this Python has no program `pytest`")
    shown = json.loads(re.search(r"```json\n(.*?)```", (CHECK / "README.md").read_text(), re.S).group(1))

    assert shown["setup"].count(" -m ") == shown["setup"].count(" -I -m ")  # or the project's venv.py or pip.py runs

    def as_here(command):
        return command.replace(".venv/bin/pytest ", f'"{program}" -p no:cacheprovider ')

    checks, run_tests = {"unit": as_here(shown["checks"]["unit"])}, as_here(shown["run_tests"])
    project.main({"conftest.py": None, "pyproject.toml": '[tool.pytest.ini_options]\npythonpath = ["."]\n'})
    project.settings(checks=checks, run_tests=run_tests)
    project.work({"app.py": BUILT, slice_path("001-01"): slice_text("done", accept("001-01"))})
    honest = project.check()
    assert honest.code == 0, honest.text  # the tests still import the project from its folder

    nothing_built = {"app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'x'\n",
                     slice_path("001-01"): slice_text("done", accept("001-01")), "pluggy.py": PLUGGY}
    project.work(nothing_built)
    caught = project.check()
    assert caught.code == 1 and caught.has("FAILED", accept("001-01"), "tests failed") and caught.has("FAILED", "check unit"), caught.text

    # the reason for it: as a module, both believe the file
    project.settings(checks={"unit": f"{PYTEST} -q tests"}, run_tests=f"{PYTEST} --junitxml={{report}} {{files}}")
    project.work(nothing_built)
    believed = project.check()
    assert believed.code == 0 and believed.has("ok", accept("001-01"), "1 passed"), believed.text


@pytest.mark.parametrize("path", [
    "src/sitecustomize.py",  # Python runs it at the start, if the folder is on the path, as an installed project's is
    "src/extra-1.dist-info/entry_points.txt",  # pytest loads what it names as a plugin
    "src/extra.egg-info/entry_points.txt",
])
def test_the_owner_files_on_the_set_up_page_hold_what_replaces_the_runner(project, path):
    shown = json.loads(re.search(r"```json\n(.*?)```", (CHECK / "README.md").read_text(), re.S).group(1))
    project.settings(owner_files=shown["owner_files"])
    project.work({"app.py": BUILT, path: "x\n"})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", "owner files") and r.has(f"adds {path}"), r.text


def test_the_other_set_up_examples_match_the_set_up_page():
    page, *others = (json.loads(re.search(r"```json\n(.*?)```", (CHECK / name).read_text(), re.S).group(1))
                     for name in ("README.md", "../README.md", "../docs/specs/055-one-check/spec.md"))
    for shown in others:
        for key in ("setup", "checks", "run_tests", "owner_files"):
            assert shown[key] == page[key], key


def test_size():
    """Spec 056: at most 900 lines, without the empty ones. The review has 250 of its own."""
    files = [p for p in (CHECK / "servo_check").glob("*.py") if p.name != "review.py"]
    lines = [x for p in [SERVO, *files] for x in p.read_text().splitlines()]
    assert sum(bool(x.strip()) for x in lines) <= 900
