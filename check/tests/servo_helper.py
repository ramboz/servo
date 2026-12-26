"""Every test drives the real command against a real git repository in a temporary folder."""

import json
import os
import subprocess
import sys
from pathlib import Path

SERVO = Path(__file__).resolve().parent.parent / "servo"
SLICE = "docs/specs/{0}-thing/slice-{1}-part.md"
PYTEST = f'"{sys.executable}" -B -m pytest -q -p no:cacheprovider'


def slice_text(status, tests=None, limit=10, notes="", sid="001-01"):
    named = f"tests: {tests}\n" if tests is not None else ""
    return (f"---\nstatus: {status}\n{named}---\n\n# {sid}: Thing\n\n## Acceptance Criteria\n\n"
            f"1. It takes at most {limit}.\n2. It says so.\n{notes}")


def slice_path(sid):
    return SLICE.format(*sid.split("-"))


def accept(sid):
    return f"acceptance/test_{sid.replace('-', '_')}.py"


class Link(str):
    """Content that is written as a symbolic link."""


class Result:
    def __init__(self, done):
        self.code, self.out, self.err = done.returncode, done.stdout, done.stderr
        self.text = done.stdout + done.stderr

    def has(self, *words):
        """Some line has all of the words."""
        return any(all(w in line for w in words) for line in self.text.splitlines())


class Project:
    def __init__(self, root):
        self.root, self.repo = root, root / "repo"
        self.home = root / "home"
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_"))},
                    "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "a",
                    "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "a",
                    "GIT_COMMITTER_EMAIL": "a@example.com"}
        self.remote = root / "remote.git"
        if not self.repo.exists():  # else it is a copy of one made earlier, which takes no git
            self.home.mkdir()
            subprocess.run(["git", "init", "-q", "--template=", "--bare", str(self.remote)], check=True, env=self.env)
            subprocess.run(["git", "init", "-q", "--template=", "-b", "main", str(self.repo)], check=True, env=self.env)
            self.git("remote", "add", "origin", "../remote.git")
        self.config = {
            "checks": {"unit": "grep -q \"def name\" app.py", "lint": "sh lint.sh"},
            "run_tests": f"{PYTEST} --junitxml={{report}} {{files}}",
            "owner_files": ["servo.json", "acceptance/**", ".github/**", "conftest.py"],
            "docs": ["docs/**"], "tests": ["tests/**"],
            "owners": ["owner"], "workers": ["hopper/**"], "timeout_minutes": 1,
        }

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, env=self.env,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files, message="chore: change"):
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_symlink():
                path.unlink()
            if isinstance(text, Link):
                if path.is_dir():
                    path.rmdir()
                path.unlink(missing_ok=True)
                path.symlink_to(text)
            elif isinstance(text, bytes):
                path.write_bytes(text)
            else:
                path.write_text(text, encoding="utf-8")
        self.git("add", "-A", "-f")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def main(self, files):
        """What the owner merges."""
        if self.git("branch", "--show-current") != "main":
            self.git("switch", "-q", "main")
        self.commit(files)
        self.git("update-ref", "refs/remotes/origin/main", "main")

    def settings(self, **changes):
        self.config.update(changes)
        self.main({"servo.json": json.dumps(self.config, indent=1)})

    def work(self, files, branch="work"):
        """One commit on a new branch from main."""
        self.git("switch", "-q", "-C", branch, "main")
        self.commit(files)

    def check(self, *args, title="chore: change", env=None, cwd=None):
        titled = [] if title is None else [f"--title={title}"]
        return Result(subprocess.run(
            [sys.executable, str(SERVO), "check", "--base", "origin/main", *titled, *args],
            cwd=cwd or self.repo, env={**self.env, **(env or {})}, capture_output=True, text=True,
            timeout=120))

    def data(self, *args, **more):
        return json.loads(self.check("--json", *args, **more).out)


BUILT = "def limit():\n    return 10\n\n\ndef name():\n    return 'app'\n"
