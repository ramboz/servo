"""The action, the set-up page and the size: what no run of the command shows."""

import json
import re

from servo_helper import SERVO

CHECK = SERVO.parent


def test_the_action_has_no_login_and_puts_no_text_of_others_in_a_command():
    text = (CHECK / "action.yml").read_text()
    assert "persist-credentials: false" in text and "fetch-depth: 0" in text
    command = text[text.index("      run:"):]
    assert "${{" not in command and "--title=\"$TITLE\"" in command


def test_the_workflow_on_the_set_up_page():
    guide = (CHECK / "README.md").read_text()
    flow = re.search(r"```yaml\n(.*?)```", guide, re.S).group(1)
    assert "types: [opened, synchronize, reopened, edited]" in flow
    assert re.search(r"permissions:\n\s+contents: read\n", flow) and "write" not in flow
    assert re.search(r"jobs:\n\s+servo:\n", flow) and "pull_request_target" not in flow


def test_the_config_on_the_set_up_page_is_valid(project):
    guide = (CHECK / "README.md").read_text()
    shown = json.loads(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
    project.main({"servo.json": json.dumps(shown)})
    project.work({"docs/a.md": "a\n"})
    assert project.check().code == 0


def test_size():
    """Spec 055: at most 700 lines, without the empty ones, for all four slices."""
    lines = [x for p in [SERVO, *(CHECK / "servo_check").glob("*.py")] for x in p.read_text().splitlines()]
    assert sum(bool(x.strip()) for x in lines) <= 700
