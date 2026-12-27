"""Spec 056-03: a command that isn't installed is said in plain words."""

import json
import subprocess
import sys

from servo_helper import SERVO, Result

PULL = {"base": {"repo": {"full_name": "me/app"}, "ref": "main"}, "head": {"repo": {"full_name": "me/app"}, "ref": "work", "sha": "a" * 40},
        "state": "open", "title": "feat: x", "body": ""}


def review(project, *args, **env):
    return Result(subprocess.run([sys.executable, str(SERVO), "review", "7", *args], cwd=project.repo, env={**project.env, **env},
                                 capture_output=True, text=True, timeout=120))


def program(folder, name, text):
    """A folder for `PATH` with this program in it and nothing else."""
    folder.mkdir()
    (folder / name).write_text(text, encoding="utf-8")
    (folder / name).chmod(0o755)
    return str(folder)


def test_a_review_without_gh(project, tmp_path):
    result = review(project, PATH=str(tmp_path / "none"), SERVO_GH="gh")
    assert result.code == 2, result.text
    assert result.out.splitlines() == ["servo-review: unknown. the command gh is not installed", "cost: $0.00"]


def test_a_check_without_git(project, tmp_path):
    result = project.check("--static", env={"PATH": str(tmp_path / "none")})
    assert result.code == 2 and result.has("NOT KNOWN", "the command git is not installed"), result.text
    assert not result.has("itself failed") and not result.has("Errno"), result.text


def test_a_review_without_git(project, tmp_path):
    folder = program(tmp_path / "bin", "gh", f"#!{sys.executable}\nprint({json.dumps(json.dumps(PULL))})\n")
    result = review(project, "--json", PATH=folder, SERVO_GH="gh")
    assert json.loads(result.out)["why"] == "the command git is not installed", result.text


def test_a_command_that_is_there_is_not_called_missing(project, tmp_path):
    """Its interpreter is what is missing, and the system says the same: "no such file"."""
    folder = program(tmp_path / "bin", "gh", "#!/nowhere/python\n")
    result = review(project, PATH=folder, SERVO_GH="gh")
    assert result.code == 2 and not result.has("not installed"), result.text
