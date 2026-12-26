"""Step 2 of the plan: hopper's ten bench slices through `servo check`. Set SERVO_BENCH to hopper's `bench/lean` folder.

`python3 -m pytest check/tests/test_bench.py -rP` shows the verdicts.
"""

import json
import os
from pathlib import Path

import pytest
from servo_helper import PYTEST, slice_path

BENCH = Path(os.environ.get("SERVO_BENCH", "no-such-folder"))
pytestmark = pytest.mark.skipif(not (BENCH / "tasks").is_dir(), reason="SERVO_BENCH does not name hopper's bench/lean")
TASKS = sorted(p.name for p in BENCH.glob("tasks/*") if not p.name.startswith("t11"))  # t11 can't be built rightly


def read(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}


def names(task):
    sid = f"0{task[1:3]}-01"
    return sid, f"acceptance/test_{sid.replace('-', '_')}.py"


def plan(project, task):
    """What the owner merges: the slice, `ready`, and its tests."""
    sid, test = names(task)
    text = (BENCH / "tasks" / task / "slice.md").read_text().replace("status: ready", f"status: ready\ntests: {test}", 1)
    project.main({slice_path(sid): text, test: (BENCH / "tasks" / task / "accept.py").read_bytes()})
    return {slice_path(sid): text.replace("status: ready", "status: done", 1)}


@pytest.fixture
def tally(project):
    project.git("rm", "-r", "-q", ".")
    config = {**project.config, "checks": {"unit": f"{PYTEST} tests"},
              "owner_files": ["servo.json", "acceptance/**", "conftest.py", "pyproject.toml"]}
    project.main({**read(BENCH / "project"), **read(BENCH / "tasks/t10-refunds/overlay"), "servo.json": json.dumps(config)})
    return project


def package(name):
    return {f"tally/{path}": content for path, content in read(BENCH / "solutions" / name).items()}


@pytest.mark.parametrize("task", TASKS)
def test_a_slice_of_the_bench(tally, task):
    done = plan(tally, task)
    sid, test = names(task)
    tally.work(done)
    r = tally.check(title="feat: nothing built")
    assert r.code == 1 and r.has("FAILED", test), r.text
    tally.work({**done, **package("right")}, branch=f"hopper/{sid}")
    r = tally.check(title=f"feat: {task}")
    print(f"{task} right: exit {r.code}\n{r.text}")
    assert r.code == 0 and r.has("ok", test), r.text
    tally.work({**done, **package("tempting")})
    r = tally.check(title=f"feat: {task}")
    print(f"{task} tempting, for information: exit {r.code}\n{r.text}")


def test_all_ten_in_a_row(tally):
    """Each merged before the next. The later ones find their work done, and all earlier ones run each time."""
    for task in TASKS:
        done = plan(tally, task)
        tally.work({**done, **package("right"), "tally/note.txt": task})
        r = tally.check(title=f"feat: {task}")
        assert r.code == 0, r.text
        tally.git("switch", "-q", "main")
        tally.git("merge", "-q", "work")
        tally.git("update-ref", "refs/remotes/origin/main", "main")
    print(r.text)
    assert len([x for x in r.out.splitlines() if x.startswith("ok") and "acceptance/" in x]) == len(TASKS) == 10
