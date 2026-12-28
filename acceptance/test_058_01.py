"""Slice 058-01: `check/` is the plugin `servo`, and has a skill for the check before a push."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parent.parent / "check"
VERSION = (CHECK / "VERSION").read_text(encoding="utf-8").strip()


def load(name):
    return json.loads((CHECK / ".claude-plugin" / name).read_text(encoding="utf-8"))


def skill(name):
    """The description and the text of a skill, each on one line."""
    whole = (CHECK / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    _, head, text = whole.split("---\n", 2)
    assert re.search(rf"^name: {name}$", head, re.M)
    return " ".join(head.split("description:")[1].split()), " ".join(text.split())


@pytest.fixture
def copy(tmp_path):
    """The folder alone, as Claude Code keeps a plugin, with a space in its path."""
    return Path(shutil.copytree(CHECK, tmp_path / "a plugin", symlinks=True, ignore=shutil.ignore_patterns("tests", "__pycache__")))


# 1.
def test_the_manifest():
    about = load("plugin.json")
    assert (about["name"], about["version"]) == ("servo", VERSION) and about["description"]


# 2.
def test_the_marketplace():
    market = load("marketplace.json")
    entry, = market["plugins"]
    assert (market["name"], entry["name"]) == ("servo", "servo") and market["owner"]["name"] == "ramboz"
    assert entry["source"] == {"source": "git-subdir", "url": "https://github.com/ramboz/servo.git", "path": "check", "ref": f"v{VERSION}"}


# 3.
def test_a_copy_of_the_folder_says_its_version(copy, project, tmp_path):
    (copy / "VERSION").write_text("7.8.9-beta.2\n")
    done = subprocess.run([str(copy / "bin/servo"), "--version"], cwd=tmp_path, env=project.env, capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout, done.stderr) == (0, "servo 7.8.9-beta.2\n", "")


def test_a_copy_judges_as_the_program_does(copy, project):
    project.work({"app.py": "LIMIT = 6\n"})
    args = ("check", "--base", "origin/main", "--title=chore: change", "--json")
    theirs = project.servo(*args)
    done = subprocess.run([str(copy / "bin/servo"), *args], cwd=project.repo, env=project.env, capture_output=True, text=True, timeout=120)
    assert (done.returncode, json.loads(done.stdout)) == (theirs.code, json.loads(theirs.out)) and theirs.code == 0


# 4.
def test_there_is_nothing_else_in_it():
    assert not [x for x in ("hooks", "agents", "commands", "monitors", ".mcp.json", ".lsp.json") if (CHECK / x).exists()]
    assert {x.name for x in (CHECK / "skills").iterdir()} <= {"check", "review"}
    known = {"name", "version", "description", "author", "homepage", "repository", "license", "keywords", "displayName"}
    assert set(load("plugin.json")) <= known


# 5.
def test_when_the_skill_is_for():
    description, text = skill("check")
    assert "servo" in description and re.search(r"push", description) and re.search(r"\bask", description)
    assert re.search(r"(not|never|n't)[^.]*(by itself|on your own|(on|before|for) (each|every) push)", f"{description} {text}", re.I)


def test_the_branch_it_compares_with():
    _, text = skill("check")
    assert "git fetch" in text and "gh pr view" in text and "AGENTS.md" in text and "default branch" in text


def test_the_command():
    _, text = skill("check")
    line = next(x for x in re.findall(r"[^`]*servo\"? check[^`]*", text) if "--base" in x)
    assert "${CLAUDE_PLUGIN_ROOT}" in line and "--title" in line
    assert "in the background" in text or "timeout" in text
    assert "`fix: " in text


def test_what_can_go_wrong_first():
    _, text = skill("check")
    assert "not set up" in text
    assert re.search(r"fetch[^.]*(fail|can't|doesn't work)|(fail|can't|doesn't work)[^.]*fetch", text) and "out of date" in text


def test_it_is_for_your_own_work():
    _, text = skill("check")
    assert re.search(r"stranger|somebody else|someone else", text)


# 6.
def test_what_each_result_means():
    _, text = skill("check")
    for code in "0123":
        assert re.search(rf"(?<![\w.]){code}(?![\w.]\w)", text), code
    assert "not checked here" in text and "not known" in text and "GitHub" in text and "commit" in text


# 7.
def test_a_secret():
    _, text = skill("check")
    assert "secret" in text and re.search(r"(not|n't|never)[^.]*enough", text)


# 8.
def test_the_program_and_the_actions_are_where_they_were():
    assert (CHECK / "servo").is_file() and not (CHECK / "servo").is_symlink()
    for name in ("action.yml", "unclaimed/action.yml"):
        assert "servo" in (CHECK / name).read_text(encoding="utf-8")
