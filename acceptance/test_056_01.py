"""Slice 056-01: settings that steer the tests or the linter, and that `owner_files` doesn't cover."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STEERS = "steers the tests or the linter"
PYTEST = ["pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg", "pyproject.toml", "conftest.py", "pyvenv.cfg"]
RUFF = ["ruff.toml", ".ruff.toml", "pyproject.toml", ".ignore"]
NODE = {
    "jest": ["jest.config.js", "jest.config.json", "babel.config.cjs", ".babelrc", ".babelrc.json"],
    "vitest": ["vitest.config.ts", "vitest.workspace.json", "vitest.projects.js", "vite.config.mjs"],
    "eslint": ["eslint.config.js", ".eslintrc", ".eslintrc.json"],
}
RUNS = {"pytest": ".venv/bin/pytest -q tests", "ruff": "uvx ruff@0.15 check .", "jest": "node_modules/.bin/jest",
        "vitest": "node_modules/.bin/vitest run", "eslint": "npm ci && eslint ."}


def nothing_said(result):
    return not result.has("steer")


# 1. What counts.
@pytest.mark.parametrize("tool, names", [("pytest", PYTEST), ("ruff", RUFF), *NODE.items()])
def test_the_names_of_each_tool_at_the_top_and_in_any_folder(project, tool, names):
    project.settings(checks={"one": RUNS[tool]})
    files = {f"{folder}{name}": "x\n" for name in names for folder in ("", "tests/deep/")}
    project.built(files)
    result = project.check("--static")
    assert result.code == 1, result.text
    assert [path for path in files if not result.has("  | ", f"adds {path}")] == [], result.text


def test_a_tool_in_run_tests_counts_too(project):
    project.settings(checks={"one": "make check"}, run_tests="python3 -m pytest --junitxml={report} {files}")
    project.built({"tests/tox.ini": "x\n"})
    assert project.check("--static").has("  | ", "adds tests/tox.ini")


@pytest.mark.parametrize("command", ["make check", "npm test", "my-pytest tests", "pytest2 tests", "sh run_pytest.sh", "pytest-fast"])
def test_a_command_without_the_word_does_not_count(project, command):
    project.settings(checks={"one": command})
    project.built({"tests/pytest.ini": "x\n", "tests/conftest.py": "x\n"})
    result = project.check("--static")
    assert result.code == 3 and nothing_said(result), result.text


def test_only_the_names_of_the_tools_that_are_used_count(project):
    project.settings(checks={"one": "pytest tests"})
    project.built({"ruff.toml": "x\n", "jest.config.js": "x\n", "src/my-pytest.ini": "x\n", "pytest.ini.md": "x\n", "tox.ini/a.txt": "x\n"})
    result = project.check("--static")
    assert result.code == 3 and nothing_said(result), result.text


def test_a_star_stays_in_the_name_of_the_file(project):
    project.settings(checks={"one": "jest && vitest run && eslint ."})
    project.built({"jest.config.d/x.js": "x\n", "web/.babelrc.d/x.js": "x\n", "vite.config.old/a/b.js": "x\n", ".eslintrc.d/x.json": "x\n"})
    result = project.check("--static")
    assert result.code == 3 and nothing_said(result), result.text


def test_letter_case_does_not_matter(project):
    project.built({"tests/PyTest.INI": "x\n"})
    assert project.check("--static").has("  | ", "adds tests/PyTest.INI")


# 2. On a worker's branch.
def test_a_worker_is_refused(project):
    project.main({"tests/tox.ini": "[pytest]\n", "src/ruff.toml": "\n"})
    project.built({"tests/pytest.ini": "[pytest]\n", "tests/tox.ini": "[pytest]\naddopts = -x\n", "src/ruff.toml": None})
    for how in ([], ["--static"]):
        result = project.check(*how, title="feat: ten (001-01)")
        assert result.code == 1, result.text
        assert result.has("FAILED", "a worker may not change settings that steer the tests or the linter"), result.text
        for line in ("adds tests/pytest.ini", "changes tests/tox.ini", "removes src/ruff.toml"):
            assert result.has("  | ", line), result.text
        assert not result.has("app.py", "steer") and not result.has("  | ", "app.py")


def test_a_worker_is_refused_for_a_bug_fix_and_by_the_name_of_the_branch(project):
    project.work({"app.py": "LIMIT = 9\n", "tests/test_app.py": "import app  # new\n", "tests/conftest.py": "x\n"}, "elsewhere")
    result = project.check("--static", "--branch=hopper/fix-it", title="fix: the limit")
    assert result.code == 1 and result.has("  | ", "adds tests/conftest.py"), result.text


# 3. On any other branch.
def advice(result):
    """The line on `owner_files`, from "to keep" on. It may come only once."""
    line, = [x[x.index("to keep workers"):] for x in result.lines if "to keep workers" in x]
    return line.rstrip()


def test_others_are_warned_and_pass(project):
    project.work({"tests/pytest.ini": "[pytest]\n", "tests/setup.cfg": "\n"})
    result = project.check()
    assert result.code == 0, result.text
    assert result.has("WARNING", "2 files that steer the tests or the linter changed: tests/pytest.ini, tests/setup.cfg"), result.text
    assert advice(result) == 'to keep workers from them, put these into `owner_files` of servo.json: "**/pytest.ini", "**/setup.cfg"'


def test_one_file_and_the_pattern_for_it(project):
    project.settings(checks={"one": "true jest"})
    project.work({"web/jest.config.mjs": "x\n"})
    result = project.check()
    assert result.code == 0, result.text
    assert result.has("WARNING", f"1 file that {STEERS} changed: web/jest.config.mjs"), result.text
    assert advice(result) == 'to keep workers from it, put this into `owner_files` of servo.json: "**/jest.config.*"'


def test_two_files_with_one_pattern(project):
    project.work({"tests/conftest.py": "x\n", "tests/deep/conftest.py": "x\n"})
    assert advice(project.check()) == 'to keep workers from them, put this into `owner_files` of servo.json: "**/conftest.py"'


def test_a_pattern_comes_once_and_in_the_order_of_the_table(project):
    # pyproject.toml is a file of both tools, and there are two of it. The names of the files have another order than the table.
    project.work({f"{folder}/{name}": "x\n" for folder in ("a", "b") for name in (".ignore", "conftest.py", "pyproject.toml", "tox.ini")})
    assert advice(project.check()) == ('to keep workers from them, put these into `owner_files` of servo.json: '
                                       '"**/tox.ini", "**/pyproject.toml", "**/conftest.py", "**/.ignore"')


def test_the_warning_is_on_the_page_and_names_ten_files(project):
    project.work({f"tests/t{i:02}/conftest.py": "x\n" for i in range(12)})
    result = project.check(GITHUB_ACTIONS="true")
    line, = [x for x in result.lines if x.startswith("::warning") and "steer" in x]
    assert "12 files that steer" in line and "tests/t09/conftest.py" in line and "tests/t10" not in line, line


# 4. The status `servo-review`.
GH = '''
import json, pathlib, sys
if "--input" in sys.argv:
    pathlib.Path(__file__).with_name("sent.json").write_text(sys.stdin.read())
print(json.dumps([{"context": "servo-review", "state": "success", "description": "nothing claimed", "target_url": None}] * STATUSES))
'''


def status(project, title, before=0):
    """What the job `unclaimed` writes, if there are `before` statuses already."""
    folder = project.program("gh", GH.replace("STATUSES", str(before)))
    result = project.servo("unclaimed", "--base=origin/main", "--branch=work", f"--title={title}", f"--commit={'a' * 40}",
                           SERVO_GH=f"{folder}/gh")
    assert result.code == 0, result.text
    with open(f"{folder}/sent.json", encoding="utf-8") as sent:
        return json.load(sent)["description"]


@pytest.mark.parametrize("files, said", [
    ({"tests/pytest.ini": "x\n"}, f"nothing claimed: 1 file that {STEERS} changed"),
    ({"tests/pytest.ini": "x\n", "tox.ini": "x\n", "app.py": "LIMIT = 6\n"},
     "nothing claimed: 2 files that steer the tests or the linter changed; 2 code files changed without proof or review"),
    ({"app.py": "LIMIT = 6\n"}, "nothing claimed: 1 code file changed without proof or review"),
])
def test_the_status_says_it_first(project, files, said):
    project.work(files)
    assert status(project, "chore: x") == said


def test_it_stands_behind_the_status_of_a_claim(project):
    project.settings(review={"model": "claude-sonnet-5-6", "max_usd": 0.5})
    project.work({"tests/pytest.ini": "x\n", "app.py": "LIMIT = 6\n"})
    assert status(project, "fix: x", before=1) == f"waits for `servo review`; 1 file that {STEERS} changed"


# 5. What stays.
def test_covered_files_are_refused_as_owner_files_as_before(project):
    project.settings(owner_files=["servo.json", "acceptance/**", "**/pytest.ini"])
    project.built({"tests/pytest.ini": "x\n"})
    result = project.check("--static")
    assert result.code == 1 and result.has("changes owner files") and nothing_said(result), result.text


def test_other_changes_hear_nothing_of_it(project):
    project.main({"tests/pytest.ini": "x\n"})  # it is there, and not covered, but nobody changes it
    project.built({})
    result = project.check("--static")
    assert result.code == 3 and nothing_said(result), result.text


# 6 and 7. The examples.
@pytest.mark.parametrize("page", ["README.md", "check/README.md"])
def test_the_examples_cover_all_names_of_pytest_and_ruff(project, page):
    shown = json.loads(re.search(r"```json\n(.*?)```", (ROOT / page).read_text(encoding="utf-8"), re.S).group(1))
    project.settings(checks=shown["checks"], owner_files=shown["owner_files"])
    files = {f"{folder}{name}": "x\n" for name in PYTEST + RUFF for folder in ("", "tests/deep/")}
    project.work({**files, "app.py": "LIMIT = 6\n"})
    result = project.check("--static")
    assert result.code == 1 and nothing_said(result), result.text
    assert [path for path in files if not result.has("  | ", f"adds {path}")] == [], result.text


@pytest.mark.parametrize("page", ["README.md", "check/README.md", "docs/specs/055-one-check/spec.md"])
def test_ruff_leaves_gitignore_out_of_account_in_the_examples(page):
    shown = json.loads(re.search(r"```json\n(.*?)```", (ROOT / page).read_text(encoding="utf-8"), re.S).group(1))
    assert shown["checks"]["lint"] == ".venv/bin/ruff check --no-respect-gitignore ."


def test_the_guide_says_what_the_new_names_do():
    guide = (ROOT / "check/README.md").read_text(encoding="utf-8")
    part, = [x for x in guide.split("\n\n") if "all that can change how your test runner works" in x]
    assert [x for x in ("`pyvenv.cfg`", "`.ignore`", "`.gitignore`", "`--no-respect-gitignore`") if x not in part] == []


def test_the_guide_says_what_the_new_text_means():
    guide = (ROOT / "check/README.md").read_text(encoding="utf-8")
    assert "that steers the tests or the linter changed" in guide.split("## What to read before you merge")[1].split("\n## ")[0]


# 8. The size.
def test_the_size():
    def lines(files):
        return sum(bool(x.strip()) for f in files for x in f.read_text(encoding="utf-8").splitlines())
    code = sorted((ROOT / "check/servo_check").glob("**/*.py"))
    assert lines([ROOT / "check/servo", *(f for f in code if f.name != "review.py")]) <= 900
    assert lines([f for f in code if f.name == "review.py"]) <= 250
