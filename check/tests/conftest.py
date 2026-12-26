"""Every test drives the real command against a real git repository in a temporary folder."""

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))  # pytest runs here in importlib mode
from servo_helper import BUILT, Project, accept, slice_path, slice_text


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    p = Project(tmp_path_factory.mktemp("template"))
    p.main({
        "servo.json": json.dumps(p.config, indent=1),
        "conftest.py": "",
        "app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'app'\n",
        "lint.sh": "echo lint is happy\n",
        "tests/test_app.py": "import app\n\n\ndef test_name():\n    assert app.name() == 'app'\n",
        accept("001-01"): "import app\n\n\ndef test_ac1():\n    assert app.limit() == 10\n",
        slice_path("001-01"): slice_text("ready", accept("001-01")),
        "docs/decisions/adr-0001-old.md": "---\nstatus: accepted\n---\n\n# ADR-0001: Old\n",
    })
    return p.root


@pytest.fixture
def project(template, tmp_path):
    """`app.limit()` is 5 on main and has a unit test. Slice 001-01, which wants 10, is ready."""
    shutil.copytree(template, tmp_path / "p", symlinks=True)
    return Project(tmp_path / "p")


@pytest.fixture
def built():
    """The files of a pull request that builds slice 001-01."""
    return {"app.py": BUILT, slice_path("001-01"): slice_text("done", accept("001-01"))}
