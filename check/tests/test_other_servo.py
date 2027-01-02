"""Slice 056-04: a word when GitHub uses another servo."""

import re

from servo_helper import SERVO

MINE = (SERVO.parent / "VERSION").read_text(encoding="utf-8").strip()
COMMIT = "0123456789abcdef0123456789abcdef01234567"
FLOW = ".github/workflows/servo.yml"
OTHER = f"GitHub uses servo 9.9.9, this is servo {MINE} ({FLOW})"


def flow(*uses):
    return "jobs:\n  servo:\n    steps:\n" + "".join(f"      - uses: {x}\n" for x in uses)


def said(project, text, *args, env=None):
    """The lines about versions, with this workflow on main."""
    project.main({FLOW: text})
    project.work({"docs/a.md": "a\n"})
    result = project.check(*args, env=env)
    assert result.code == 0, result.text
    return [x.split("not checked here: ")[1] for x in result.text.splitlines() if "servo GitHub" in x or "GitHub uses" in x]


def test_another_version_is_said(project):
    uses = ["ramboz/servo/check@v9.9.9", f'"ramboz/servo/check@{COMMIT}" # v9.9.9, the newest']
    assert said(project, flow(*uses)) == [OTHER, OTHER]


def test_a_step_without_a_dash_and_with_crlf(project):
    assert said(project, "steps:\r\n  - name: x\r\n    uses: 'ramboz/servo/check@v9.9.9'\r\n") == [OTHER]


def test_no_version_is_not_known(project):
    uses = [f"ramboz/servo/check@{COMMIT}", "ramboz/servo/check@main  # v9.9.9", f"ramboz/servo/check@{COMMIT} # v9.9.9. New",
            f"ramboz/servo/check@{COMMIT[:39]} # v9.9.9"]
    shown = [COMMIT[:12], "main", COMMIT[:12], COMMIT[:39]]
    assert said(project, flow(*uses)) == [f"which servo GitHub uses is not known, {FLOW} names no version: {x}" for x in shown]


def test_nothing_is_said_of_the_same_version_or_other_lines(project):
    text = flow(f"ramboz/servo/check@v{MINE}", "ramboz/servo/check/unclaimed@main") + "# uses: ramboz/servo/check@main\n"
    assert said(project, text) == []


def test_nothing_is_said_on_github(project):
    assert said(project, flow("ramboz/servo/check@v9.9.9"), env={"GITHUB_ACTIONS": "true"}) == []


def test_it_is_said_when_the_settings_are_wrong(project):
    project.config["from_the_future"] = True
    project.settings()
    project.main({FLOW: flow("ramboz/servo/check@v9.9.9")})
    project.work({"docs/a.md": "a\n"})
    result = project.check()
    assert result.code == 1 and result.has(OTHER), result.text
    assert OTHER in project.data()["not_checked"]


def test_the_guide_shows_the_comment():
    guide = (SERVO.parent / "README.md").read_text(encoding="utf-8")
    section = re.search(r"^## Before you push\n(.*?)^## ", guide, re.M | re.S)[1]
    assert "uses: ramboz/servo/check@<commit>  # v1.0.0-beta.10" in section
