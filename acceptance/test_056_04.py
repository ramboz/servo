"""Slice 056-04: a word when the local servo and the one on GitHub are not the same version."""

import json
from pathlib import Path

import pytest

COMMIT = "0123456789abcdef0123456789abcdef01234567"
FLOW = ".github/workflows/servo.yml"


def flow(uses):
    return f"name: servo\non: [pull_request]\njobs:\n  servo:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: {uses}\n"


def said(project, *uses, **env):
    """What `servo check` says about versions, with these workflows on main."""
    project.main({FLOW.replace("servo.yml", f"{i or 'servo'}.yml"): flow(x) for i, x in enumerate(uses)})
    project.work({"docs/a.md": "a\n"})
    result = project.check(**env)
    assert result.code == 0, result.text
    return [x.strip() for x in result.lines if "GitHub uses" in x or "servo GitHub" in x]


def mine(project):
    return project.servo("--version").out.split()[1]


# 1. Another version.
@pytest.mark.parametrize("uses", [
    "ramboz/servo/check@v9.9.9-rc.2",
    f"ramboz/servo/check@{COMMIT}  # v9.9.9-rc.2",
    f"ramboz/servo/check@{COMMIT} # v9.9.9-rc.2, the newest",
    '"ramboz/servo/check@v9.9.9-rc.2"',
    f"'ramboz/servo/check@{COMMIT}' # v9.9.9-rc.2",
])
def test_another_version_is_said(project, uses):
    assert said(project, uses) == [f"not checked here: GitHub uses servo 9.9.9-rc.2, this is servo {mine(project)} ({FLOW})"]


# 2. It can't be told.
@pytest.mark.parametrize("uses, shown", [
    (f"ramboz/servo/check@{COMMIT}", COMMIT[:12]),
    (f"ramboz/servo/check@{COMMIT}  # the newest", COMMIT[:12]),
    ("ramboz/servo/check@main", "main"),
    ("ramboz/servo/check@v1", "v1"),
    ("ramboz/servo/check@v1-lean  # v9.9.9", "v1-lean"),
    (f"ramboz/servo/check@{COMMIT}  # v9.9.9-alpha", COMMIT[:12]),
    (f"ramboz/servo/check@{COMMIT}  # v9.9.9.1", COMMIT[:12]),
    (f"ramboz/servo/check@{COMMIT}  # v9.9.9+x", COMMIT[:12]),
    (f"ramboz/servo/check@{COMMIT}  # v9.9.9-rc.2x", COMMIT[:12]),
    (f"ramboz/servo/check@{COMMIT}  # was v9.9.9", COMMIT[:12]),
    ("ramboz/servo/check@v9.9.9-alpha", "v9.9.9-alpha"),
    ("ramboz/servo/check@v9.9.9.1", "v9.9.9.1"),
    ("ramboz/servo/check@v9.9.9+x", "v9.9.9+x"),
    ("ramboz/servo/check@v9.9.9,x", "v9.9.9,x"),
    ("ramboz/servo/check@9.9.9", "9.9.9"),
])
def test_what_names_no_version_is_not_known(project, uses, shown):
    assert said(project, uses) == [f"not checked here: which servo GitHub uses is not known, {FLOW} names no version: {shown}"]


# 3. Nothing to say.
def test_the_same_version_is_not_mentioned(project):
    number = mine(project)
    assert said(project, f"ramboz/servo/check@v{number}", f"ramboz/servo/check@{COMMIT}  # v{number}") == []


@pytest.mark.parametrize("uses", ["actions/checkout@v7", "ramboz/servo/check/unclaimed@v9.9.9", "someone/servo/check@v9.9.9",
                                  "actions/checkout@v7\n      # - uses: ramboz/servo/check@v9.9.9"])
def test_other_actions_are_not_mentioned(project, uses):
    assert said(project, uses) == []


def test_a_workflow_in_a_folder_below_is_not_read(project):
    project.main({".github/workflows/old/servo.yml": flow("ramboz/servo/check@v9.9.9"),
                  "sub/.github/workflows/servo.yml": flow("ramboz/servo/check@main")})
    assert said(project) == []


def test_on_github_nothing_is_said(project):
    assert said(project, "ramboz/servo/check@v9.9.9", GITHUB_ACTIONS="true") == []


# 4. Where it reads, and when.
def test_main_counts_and_not_the_pull_request(project):
    project.main({FLOW: flow("ramboz/servo/check@v9.9.9")})
    project.work({FLOW: flow("ramboz/servo/check@v8.8.8")})
    result = project.check("--static")
    assert result.code == 3 and result.has("GitHub uses servo 9.9.9,") and not result.has("8.8.8"), result.text


def test_two_workflows_and_a_yaml_file(project):
    project.main({FLOW: flow("ramboz/servo/check@v9.9.9"), ".github/workflows/z.yaml": flow("ramboz/servo/check@main")})
    project.work({"docs/a.md": "a\n"})
    result = project.check()
    assert result.has("GitHub uses servo 9.9.9,", f"({FLOW})") and result.has("not known, .github/workflows/z.yaml names no version: main")


def test_it_is_said_when_this_servo_does_not_know_a_setting_too(project):
    project.config["from_the_future"] = True
    project.settings()
    project.main({FLOW: flow("ramboz/servo/check@v9.9.9")})
    project.work({"docs/a.md": "a\n"})
    result = project.check()
    assert result.code == 1 and result.has("`from_the_future` is not a setting") and result.has("GitHub uses servo 9.9.9,"), result.text


# 5. As data, and without a change of the verdict.
def test_the_data_has_it_too(project):
    project.main({FLOW: flow("ramboz/servo/check@v9.9.9")})
    project.work({"docs/a.md": "a\n"})
    result = project.check("--json")
    data = json.loads(result.out)
    assert (result.code, data["verdict"], data["reasons"]) == (0, "pass", [])
    assert [x for x in data["not_checked"] if x.startswith("GitHub uses servo 9.9.9, this is servo ")], data


# 6. The guide.
def test_the_guide_shows_the_comment():
    guide = (Path(__file__).resolve().parent.parent / "check/README.md").read_text(encoding="utf-8")
    assert "ramboz/servo/check@<commit>  # v" in guide
