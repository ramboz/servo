"""Slice 058-02: a skill for the review. What an agent makes of it shows only in a real session."""

import re
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parent.parent / "check"


@pytest.fixture
def words():
    """The description and the text of the skill, each on one line."""
    path = CHECK / "skills/review/SKILL.md"
    assert path.is_file(), "there is no skill `review`"
    _, head, text = path.read_text(encoding="utf-8").split("---\n", 2)
    assert re.search(r"^name: review$", head, re.M)
    return " ".join(head.split("description:")[1].split()), " ".join(text.split())


# 1.
def test_both_skills_are_there():
    assert {x.parent.name for x in CHECK.glob("skills/*/SKILL.md")} == {"check", "review"}


# 2.
def test_only_when_servo_is_named(words):
    description, _ = words
    assert "servo" in description and re.search(r"\bask", description)
    assert re.search(r"(Not|not) for [^.]*(review)[^.]*", description)


# 3.
def test_the_project_has_servo(words):
    assert re.search(r"servo\.json`?[^`]*(not set up|n't set up|\bstop)", words[1])


# 4.
def test_the_command(words):
    _, text = words
    assert re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}[^`]*servo\"? review", text) and "gh pr view" in text


# 5.
def test_what_it_says_first(words):
    _, text = words
    assert "max_usd" in text and "twice" in text and "allowance" in text and re.search(r"on the pull request", text)


# 6.
def test_it_has_time(words):
    assert "in the background" in words[1] or "timeout" in words[1]


# 7.
def test_what_each_result_means(words):
    _, text = words
    for code in "012":
        assert re.search(rf"(?<![\w.]){code}(?![\w.]\w)", text), code
    for word in ("blocker", "remark", "cost", "not reviewed", "no verdict"):
        assert word in text, word


# 8.
def test_it_runs_once(words):
    assert re.search(r"\bonce\b", words[1])


# 9.
def test_the_owners_part_stays_the_owners(words):
    _, text = words
    assert re.search(r"(never|Never|don't|Don't)[^.]*`servo: accept`", text) and "status" in text
