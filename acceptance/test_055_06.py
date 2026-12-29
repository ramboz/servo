"""Slice 055-06: the old servo, its judge and its records are gone, and what the lean servo needs is still there."""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = ["skills", "hooks", "templates", "scripts", "hosts", ".claude-plugin", ".codex-plugin", ".agents", ".github/plugin",
       ".github/release-please-config.json", ".github/.release-please-manifest.json",
       ".github/workflows/release.yml", ".github/workflows/bench-evidence.yml",
       ".github/workflows/jig-check.yml"]
RECORDS = ["docs/bugs", "docs/research", "docs/refinement-todo.md", "docs/v1-field-trial.md", "docs/specs/ROADMAP.md",
           "docs/specs/README.md", "docs/decisions/README.md"]
KEPT = {"0007", "0020", "0044", "0055", "0056", "0057", "0058", "0059"}


def files():
    """What git has, so that a left-over folder on somebody's computer doesn't count."""
    if not (ROOT / ".git").exists():  # servo runs these tests in a copy without git
        return [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and not {".venv", "__pycache__"} & set(p.parts)]
    return subprocess.run(["git", "ls-files"], cwd=ROOT, stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()


def left(names):
    return [f for f in files() if any(f == n or f.startswith(n + "/") for n in names)]


# 1.
def test_the_rules_name_nothing_that_is_gone():
    rules = json.loads((ROOT / "servo.json").read_text(encoding="utf-8"))
    assert "packages" not in rules["checks"] and "scripts/" not in json.dumps(rules["checks"])
    assert "bench/**" in rules["owner_files"]


def test_the_tests_on_github_are_those_of_the_lean_servo():
    flow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "check/tests" in flow and "ruff" in flow and '"3.9"' in flow and '"3.12"' in flow and "scripts/" not in flow


# 2.
def test_the_old_servo_is_gone():
    assert left(OLD) == []
    assert [f for f in left(["bench"]) if not f.startswith("bench/review/")] == [] and (ROOT / "bench/review/run.py").is_file()


# 3.
def test_the_old_records_are_gone():
    assert left(RECORDS) == []
    assert [f for f in left(["docs/specs"]) if re.match(r"docs/specs/0([0-4]\d|5[0-4])-", f)] == []


def test_the_decisions_that_hold_are_still_there():
    there = {m[1] for m in (re.match(r"docs/decisions/adr-(\d{4})-", f) for f in files()) if m}
    assert KEPT <= there and not [n for n in there if n < "0055" and n not in KEPT]


# 4.
def test_the_pages_link_to_nothing_that_is_gone():
    dead = []
    for name in files():
        if not name.endswith(".md") or name.startswith("docs/decisions/adr-0007-") or name == "CHANGELOG.md":
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", (ROOT / name).read_text(encoding="utf-8"), flags=re.S)
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            if not re.match(r"[a-z]+:|#|<", link) and not ((ROOT / name).parent / link.split("#")[0]).exists():
                dead.append((name, link))
    assert dead == []
