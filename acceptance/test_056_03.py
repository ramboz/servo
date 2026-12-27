"""Slice 056-03: a command that isn't installed is said in plain words."""

import json

PULL = {"base": {"repo": {"full_name": "me/app"}, "ref": "main"}, "head": {"repo": {"full_name": "me/app"}, "ref": "work", "sha": "a" * 40},
        "state": "open", "title": "feat: x", "body": ""}


def plain_words(result, name):
    assert result.code == 2, result.text
    assert result.has(f"the command {name} is not installed"), result.text
    assert not result.has("itself failed") and not result.has("Errno") and not result.has("Error:"), result.text


# 1. `servo review` without gh.
def test_a_review_without_gh(project, tmp_path):
    result = project.servo("review", "7", PATH=str(tmp_path / "home"))
    plain_words(result, "gh")
    assert result.lines == ["servo-review: unknown. the command gh is not installed", "cost: $0.00"]


def test_a_review_without_gh_as_data(project, tmp_path):
    result = project.servo("review", "7", "--json", PATH=str(tmp_path / "home"))
    data = json.loads(result.out)
    assert (result.code, data["verdict"], data["why"], data["cost_usd"]) == (2, "unknown", "the command gh is not installed", 0)


# 2. Without git.
def test_a_check_without_git(project, tmp_path):
    result = project.check("--static", PATH=str(tmp_path / "home"))
    plain_words(result, "git")
    assert result.has("NOT KNOWN", "the command git is not installed")


def test_a_review_without_git(project):
    plain_words(project.servo("review", "7", PATH=project.program("gh", f"print({json.dumps(json.dumps(PULL))})")), "git")


# 3. What stays.
def test_what_gh_itself_says_is_still_shown(project):
    folder = project.program("gh", "import sys\nsys.exit('To get started, please run: gh auth login')")
    result = project.servo("review", "7", PATH=folder)
    assert result.code == 2 and result.has("servo-review: unknown", "gh auth login") and not result.has("not installed"), result.text


def test_what_git_itself_says_is_still_shown(project, tmp_path):
    result = project.servo("check", "--base=origin/main", cwd=tmp_path / "home")
    assert result.code == 2 and result.has("NOT KNOWN", "not a git repository") and not result.has("not installed"), result.text
