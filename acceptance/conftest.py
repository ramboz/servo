"""What the acceptance tests share: a small project in a temporary folder, on which they run this repo's `check/servo`.

They use nothing of `check/tests`, which a builder may change."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SERVO = ROOT / "check/servo"


class Result:
    def __init__(self, done):
        self.code, self.out, self.err = done.returncode, done.stdout, done.stderr
        self.text = done.stdout + done.stderr
        self.lines = self.text.splitlines()

    def has(self, *words):
        """Some line has all of the words."""
        return any(all(w in line for w in words) for line in self.lines)


class Project:
    """`main` has a passing check, a unit test, and slice 001-01, which is ready."""

    def __init__(self, root):
        self.root, self.repo = root, root / "repo"
        self.repo.mkdir()
        (root / "home").mkdir()
        who = {f"GIT_{role}_{what}": "a@example.com" for role in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        kept = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_", "SERVO_", "GH_"))}
        self.env = {**kept, **who, "HOME": str(root / "home"), "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q", "--template=", "-b", "main", ".")
        self.config = {
            "checks": {"unit": "true pytest -q tests", "lint": "true ruff check ."},
            "run_tests": "true {report} {files}",
            "owner_files": ["servo.json", "acceptance/**", ".github/**"],
            "docs": ["docs/**"], "tests": ["tests/**"], "owners": ["owner"], "workers": ["hopper/**"],
            "timeout_minutes": 1,
        }
        self.main({
            "servo.json": json.dumps(self.config),
            "app.py": "LIMIT = 5\n",
            "tests/test_app.py": "import app\n",
            "acceptance/test_001_01.py": "import app\n",
            "docs/specs/001-thing/slice-01-part.md": self.slice("ready"),
        })

    @staticmethod
    def slice(status):
        return f"---\nstatus: {status}\ntests: acceptance/test_001_01.py\n---\n\n# 001-01: Thing\n\n1. It takes 10.\n"

    def git(self, *args):
        done = subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", "chore: change")

    def main(self, files):
        """What the owner merges."""
        if self.git("branch", "--show-current") != "main":
            self.git("switch", "-q", "main")
        self.commit(files)
        self.git("update-ref", "refs/remotes/origin/main", "main")

    def settings(self, **changes):
        self.config.update(changes)
        self.main({"servo.json": json.dumps(self.config)})

    def work(self, files, branch="work"):
        """A pull request: one commit on a new branch from main."""
        self.git("switch", "-q", "-C", branch, "main")
        self.commit(files)

    def built(self, files, branch="hopper/001-01"):
        """A pull request that builds the slice, on a worker's branch."""
        done = {"app.py": "LIMIT = 10\n", "docs/specs/001-thing/slice-01-part.md": self.slice("done")}
        self.work({**done, **files}, branch)

    def servo(self, *args, cwd=None, program=SERVO, **env):
        return Result(subprocess.run([sys.executable, str(program), *args], cwd=cwd or self.repo, capture_output=True,
                                     env={**self.env, **env}, encoding="utf-8", timeout=120))

    def check(self, *args, title="chore: change", **env):
        return self.servo("check", "--base", "origin/main", f"--title={title}", *args, **env)

    def program(self, name, code):
        """A stand-in for a command, in a folder that has nothing else. Returns the folder."""
        folder = self.root / f"only-{name}"
        folder.mkdir()
        (folder / name).write_text(f"#!{sys.executable} -I\n{code}", encoding="utf-8")
        (folder / name).chmod(0o755)
        return str(folder)


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)
