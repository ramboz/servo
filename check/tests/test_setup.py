"""The action, the set-up page and the size: what no run of the command shows."""

import json
import re

from servo_helper import SERVO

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
    servo, status = re.search(r"\n     servo:\n(.*?)\n     unclaimed:[^\n]*\n(.*)", flow, re.S).groups()
    assert re.search(r"permissions:\n\s+contents: read\n\s+steps:", servo) and "ramboz/servo/check@v1-lean" in servo
    assert re.search(r"permissions:\n\s+contents: read\n\s+statuses: write\n\s+steps:", status)
    assert re.findall(r"- (?:uses|run): (.*)", status) == ["ramboz/servo/check/unclaimed@v1-lean"]


def test_the_config_on_the_set_up_page_is_valid(project):
    guide = (CHECK / "README.md").read_text()
    shown = json.loads(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
    project.main({"servo.json": json.dumps(shown)})
    project.work({"docs/a.md": "a\n"})
    assert project.check().code == 0


def test_size():
    """Spec 055: at most 700 lines, without the empty ones. The review has 220 of its own."""
    files = [p for p in (CHECK / "servo_check").glob("*.py") if p.name != "review.py"]
    lines = [x for p in [SERVO, *files] for x in p.read_text().splitlines()]
    assert sum(bool(x.strip()) for x in lines) <= 700
