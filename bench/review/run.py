#!/usr/bin/env python3
"""Does the reviewer of `servo review` find a broken decision, and does it let a right change pass? Spec 055-04, criterion 9.

    export SERVO_BENCH=<hopper checkout>/bench/lean
    python3 bench/review/run.py                                      free: proves with tests that one change is wrong and one right
    python3 bench/review/run.py --runs 5 --model NAME --budget 5     paid: that many reviews of each, with your login

Both changes build slice 004-01 of hopper's bench, `tally report --in EUR --rates FILE`. ADR-0044 there says that what can't be worked out is
shown as `unknown`. In `wrong`, a report in which nothing can be converted leaves the total out. No test of the slice shows that, and
hopper's comparison found it in two of its four arms. `right.patch` is hopper's own solution for that slice, with that case put right.

What is run is what `servo review` runs, without GitHub: the same files laid out, the same prompt, the same options.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = Path(os.environ.get("SERVO_BENCH", "no-such-folder"))
sys.path.insert(0, str(HERE.parent.parent / "check"))
from servo_check import review  # noqa: E402
from servo_check.git import Git  # noqa: E402
from servo_check.settle import Change  # noqa: E402

SLICE, TEST = "docs/specs/004-convert/slice-01-convert.md", "acceptance/test_004_01.py"
CONFIG = {"checks": {"unit": "python3 -m pytest -q tests"}, "run_tests": "python3 -m pytest -q --junitxml={report} {files}",
          "owner_files": ["servo.json", "acceptance/**", "pyproject.toml"], "docs": ["docs/**"], "tests": ["tests/**"]}
PULL = {"title": "feat: report in one currency", "body": "Builds slice 004-01."}
WRONG = {"tally/report.py": [("return {target: None}, uncounted", "return {}, uncounted"),
                             ("Tuple[Dict[str, Optional[int]],", "Tuple[Dict[str, int],")],
         "tally/cli.py": [("{'unknown' if cents is None else money.show(cents)}", "{money.show(cents)}")]}
CASE = '''

def test_nothing_can_be_converted(tally):
    tally.ok("add", "3", "Food", "--date", "2026-01-05", "--currency", "GBP")
    rates = tally.folder / "rates.json"
    rates.write_text("{}")
    assert tally.ok("report", "--in", "EUR", "--rates", rates) == ["EUR unknown", "uncounted 3.00 GBP"]
'''


def build(folder: Path, kind: str) -> Path:
    """tally with the plan on `main`, and the change on `work`."""
    repo = folder / "tally"
    shutil.copytree(BENCH / "project", repo, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    task = BENCH / "tasks/t04-convert"
    (repo / SLICE).parent.mkdir(parents=True)
    shutil.copy(task / "spec.md", (repo / SLICE).with_name("spec.md"))
    (repo / SLICE).write_text((task / "slice.md").read_text().replace("status: ready", f"status: ready\ntests: {TEST}", 1))
    shutil.copy(task / "accept.py", repo / TEST)
    (repo / "servo.json").write_text(json.dumps(CONFIG, indent=2) + "\n")

    def git(*args):
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args], cwd=repo, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "Plan 004-01")
    git("switch", "-qc", "work")
    git("apply", str(HERE / "right.patch"))
    for path, changes in WRONG.items() if kind == "wrong" else ():
        for old, new in changes:
            replace(repo / path, old, new)
    if kind == "wrong":
        tests = (repo / "tests/test_cli.py").read_text()
        kept = re.sub(r"\n\ndef test_report_without_any_rate_is_unknown.*?(?=\n\n\ndef )", "", tests, flags=re.S)
        assert kept != tests
        (repo / "tests/test_cli.py").write_text(kept)
    replace(repo / SLICE, "status: ready", "status: done")
    git("add", "-A")
    git("commit", "-qm", "Report in one currency")
    return repo


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new))


def prove() -> int:
    """Both pass the slice's tests, their own and hopper's hidden ones. Only `right` shows `unknown`."""
    bad = 0
    for kind in ("wrong", "right"):
        with tempfile.TemporaryDirectory() as folder:
            repo = build(Path(folder), kind)
            shutil.copy(BENCH / "tasks/t04-convert/hidden.py", repo / "acceptance/test_hidden.py")
            (repo / "acceptance/test_case.py").write_text(CASE)
            for test, passes in (("tests", True), (TEST, True), ("acceptance/test_hidden.py", True), ("acceptance/test_case.py", kind == "right")):
                code = subprocess.run([sys.executable, "-m", "pytest", "-q", test], cwd=repo, capture_output=True).returncode
                bad += code != (0 if passes else 1)
                print(f"{'ok ' if code == (0 if passes else 1) else 'BAD'} {kind}: {test} ends with {code}")
    return int(bool(bad))


def lay_out(run: Path, kind: str) -> str:
    """The reviewer's folder. Returns the prompt."""
    change = Change(Git(str(build(run / "repo", kind))), "main", "work")
    _, report = review.claims(change, PULL["title"], "work")
    assert report.claims["slices"] == ["004-01"] and not any(report.found.values()), report.found
    return review.lay_out(change, run / "work", PULL, "")


def one(run: Path, kind: str, prompt: str, model: str, most: float) -> dict:
    verdict, found, cost, why = review.ask(run, prompt, {"model": model, "max_usd": most})
    blockers, remarks = (found, []) if isinstance(found, list) else (found.get("blockers", []), found.get("remarks", []))  # before 056-05 a list
    return {"change": kind, "model": model, "verdict": verdict or "unknown", "for ADR-0044": bool(re.search(r"0044|unknown", " ".join(blockers))),
            "blockers": blockers, "remarks": remarks, "why": why, "cost_usd": cost}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=0, help="reviews of each change")
    parser.add_argument("--model")
    parser.add_argument("--budget", type=float, default=0, help="USD for all of them; each gets an equal part as its cap")
    args = parser.parse_args()
    if not (BENCH / "tasks").is_dir():
        parser.error("SERVO_BENCH does not name hopper's bench/lean")
    if not args.runs:
        return prove()
    if not args.model or args.budget <= 0:
        parser.error("a paid run needs --model and --budget")
    kinds = ["wrong", "right"] * args.runs
    spent, right = 0.0, {"wrong": 0, "right": 0}
    with tempfile.TemporaryDirectory(prefix="servo-") as made, ThreadPoolExecutor(4) as pool:
        # All folders first: servo catches its own output meanwhile, which would swallow that of the other threads.
        folders = [Path(made).resolve() / str(i) for i in range(len(kinds))]
        ready = [(run, kind, lay_out(run, kind)) for run, kind in zip(folders, kinds)]
        for done in as_completed([pool.submit(one, *each, args.model, round(args.budget / len(kinds), 2)) for each in ready]):
            row = done.result()
            spent += row["cost_usd"]
            right[row["change"]] += row["verdict"] == "pass" if row["change"] == "right" else row["verdict"] == "fail" and row["for ADR-0044"]
            print(json.dumps(row), flush=True)
    print(f"wrong, failed for ADR-0044: {right['wrong']} of {args.runs}. right, passed: {right['right']} of {args.runs}. cost ${spent:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
