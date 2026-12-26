"""The action, the set-up page and the size: what no run of the command shows."""

import json
import re

from servo_helper import SERVO

CHECK = SERVO.parent


def test_the_action_has_no_login_and_puts_no_text_of_others_in_a_command():
    text = (CHECK / "action.yml").read_text()
    assert "persist-credentials: false" in text and "fetch-depth: 0" in text
    commands = [line for line in text.splitlines() if line.startswith("      run:")]
    assert len(commands) == 2 and all("${{" not in c and "--title=\"$TITLE\"" in c for c in commands)


def test_the_token_is_only_in_the_step_before_the_check():
    """What the project's commands leave running could read it from a later one."""
    _, status, check = (CHECK / "action.yml").read_text().split("\n    - shell: bash\n")
    assert "github.token" in status and " unclaimed " in status and " check " in check and "token" not in check.lower()


def test_the_workflow_on_the_set_up_page():
    guide = (CHECK / "README.md").read_text()
    flow = re.search(r"```yaml\n(.*?)```", guide, re.S).group(1)
    assert "types: [opened, synchronize, reopened, edited]" in flow
    assert re.search(r"permissions:\n\s+contents: read\n\s+statuses: write.*\n\s+concurrency", flow) and flow.count("write") == 1
    assert re.search(r"jobs:\n\s+servo:\n", flow) and "pull_request_target" not in flow


def test_the_config_on_the_set_up_page_is_valid(project):
    guide = (CHECK / "README.md").read_text()
    shown = json.loads(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
    project.main({"servo.json": json.dumps(shown)})
    project.work({"docs/a.md": "a\n"})
    assert project.check().code == 0


def test_size():
    """Spec 055: at most 700 lines, without the empty ones. The review has 200 of its own."""
    files = [p for p in (CHECK / "servo_check").glob("*.py") if p.name != "review.py"]
    lines = [x for p in [SERVO, *files] for x in p.read_text().splitlines()]
    assert sum(bool(x.strip()) for x in lines) <= 700
