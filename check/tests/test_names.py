"""Slice 057-01: which names the results have, in forms of a workflow that the acceptance tests leave out."""

import sys

import pytest
from servo_helper import SERVO

sys.path.insert(0, str(SERVO.parent))
from servo_check.project import result_names  # noqa: E402

NEW, OLD = ("servo-tests-and-rules", "servo-code-review"), ("servo", "servo-review")
STEPS = "    steps:\n      - run: |\n          name: servo-tests-and-rules\n"


@pytest.mark.parametrize("text, names", [
    ("", OLD), ("jobs:\n", OLD), ("jobs:\n  a:\n", OLD), ("name: servo-tests-and-rules\n", OLD),
    ("jobs:\n  servo-tests-and-rules:\n", NEW),
    ("jobs:  # all\n\n  # first\n  a:\n    runs-on: x\n\n  servo-tests-and-rules:\n    runs-on: x\nenv:\n  a: b\n", NEW),
    ("jobs:\n  a:\n" + STEPS, OLD),
    ("jobs:\n  a:\n" + STEPS + "    name: servo-tests-and-rules   \n", NEW),
    ("jobs:\n  a:\n    steps:\n    - name: servo-tests-and-rules\n      run: x\n", OLD),
    ("jobs:\n  a:\n    env:\n      name: servo-tests-and-rules\n", OLD),
    ("jobs:\n  a:\n    runs-on: x\nenv:\n  servo-tests-and-rules:\n", OLD),
    ("jobs:\n  servo-tests-and-rules-2:\n    runs-on: x\n", OLD),
    ("jobs:\n  a:\n    name:\tservo-tests-and-rules\n", NEW), ("jobs:\n  a:\n    \"name\" : servo-tests-and-rules\n", NEW),
    ("jobs:\n  servo-tests-and-rules :\n    runs-on: x\n", NEW),
    ("jobs:\n  servo-tests-and-rules:\n    'name': Rules\n", OLD), ("jobs:\n  servo-tests-and-rules:\n    name:\n      Rules\n", OLD),
    ("jobs:\n  servo-tests-and-rules:\n    uses: ./.github/workflows/c.yml\n", OLD),
    ("on:\n  workflow_call:\njobs:\n  servo-tests-and-rules:\n    runs-on: x\n", OLD),
    ("on:\n  workflow_call:\n  pull_request:\njobs:\n  servo-tests-and-rules:\n    runs-on: x\n", NEW),
    ("on:\n  workflow_call:\n    inputs:\n      servo-tests-and-rules:\njobs:\n  a:\n    runs-on: x\n", OLD),
])
def test_the_job_as_github_shows_it(text, names):
    assert result_names({"a.yml": "jobs:\n  b:\n    runs-on: x\n", "b.yml": text}) == names
