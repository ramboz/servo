"""Re-run the recorded reduced-arm bench diffs through the deterministic gate.

For every `bench/results/diffs/<task>-reduced-<host>-<rep>.patch`, rebuild the fixture the
way the harness did, apply the diff, run `skills/quality-gate/gate.py --json` and fail unless
the verdict (exit, status, composite) matches the recorded result row. Judged components are
not re-judged: the `.servo/` tree (frozen artifacts) must hash identically before and after.
No model calls, no network, no secrets.

    python3 scripts/verify_bench_diffs.py            # all recorded diffs
    python3 scripts/verify_bench_diffs.py --template # run templates/servo-gate.yml's steps
    python3 scripts/verify_bench_diffs.py T1-reduced-claude-2   # one diff, by stem
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))

import arms  # noqa: E402

DIFFS = ROOT / "bench" / "results" / "diffs"
# Interpreter droppings and tooling logs that the recorded diffs captured; not part of the verdict.
EXCLUDES = ["*.pyc", "*/__pycache__/*", "__pycache__/*", ".jig/*", ".pytest_cache/*"]


def recorded_verdicts() -> dict:
    """diff_path -> the last row that actually ran and scored it."""
    out = {}
    for f in sorted((ROOT / "bench" / "results").glob("T*.jsonl")):
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("arm") == "reduced" and row.get("status") == "ran" and row.get("diff_path"):
                out[row["diff_path"]] = row
    return out


def tree_hash(path: Path) -> str:
    digest = hashlib.sha256()
    for f in sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else []:
        digest.update(f.relative_to(path).as_posix().encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def replay(patch: Path, row: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        target = arms.prepare_target(row["task"], "reduced", ROOT, Path(tmp) / "target",
                                     host=row["host"])
        frozen_before = tree_hash(target / ".servo")
        apply = subprocess.run(
            ["git", "apply", *[f"--exclude={e}" for e in EXCLUDES], str(patch)],
            cwd=target, capture_output=True, text=True)
        if apply.returncode != 0:
            return {"error": "git apply failed: " + apply.stderr.strip()[-300:]}
        gate = arms.fresh_gate(ROOT, target)
        gate["frozen_unchanged"] = frozen_before == tree_hash(target / ".servo")
        return gate


def template_run_steps() -> list:
    """The `run:` commands of templates/servo-gate.yml, read from the shipped file."""
    text = (ROOT / "templates" / "servo-gate.yml").read_text()
    steps = [m.group(1).strip() for m in re.finditer(r"^\s+run:\s*(.+)$", text, re.M)]
    if not steps:
        raise SystemExit("templates/servo-gate.yml has no run step")
    return steps


def run_template() -> int:
    """Init the T1 fixture with the recorded passing diff, then run the template's steps in it."""
    patch = DIFFS / "T1-reduced-claude-2.patch"
    with tempfile.TemporaryDirectory() as tmp:
        target = arms.prepare_target("T1", "reduced", ROOT, Path(tmp) / "target")
        subprocess.run(["git", "apply", *[f"--exclude={e}" for e in EXCLUDES], str(patch)],
                       cwd=target, check=True)
        for step in template_run_steps():
            print(f"template step: {step}")
            rc = subprocess.run(step, shell=True, cwd=target).returncode
            if rc != 0:
                print(f"FAIL template step exited {rc}")
                return 1
    print("OK   templates/servo-gate.yml steps pass on an init-ed fixture")
    return 0


def main(argv: list) -> int:
    if argv == ["--template"]:
        return run_template()
    rows = recorded_verdicts()
    wanted = set(argv)
    failures = 0
    checked = 0
    for patch in sorted(DIFFS.glob("*-reduced-*.patch")):
        rel = str(patch.relative_to(ROOT))
        if wanted and patch.stem not in wanted:
            continue
        row = rows.get(rel)
        if row is None:
            print(f"SKIP {patch.name}: no scored 'ran' row records this diff")
            continue
        got = replay(patch, row)
        want = row["fresh_gate"]
        keys = ("exit", "status", "composite")
        ok = ("error" not in got and all(got.get(k) == want.get(k) for k in keys)
              and got["frozen_unchanged"])
        checked += 1
        failures += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {patch.name}: recorded="
              f"{ {k: want.get(k) for k in keys} } replayed={got}")
    if checked == 0:
        print("no diffs checked")
        return 2
    print(f"{checked - failures}/{checked} recorded verdicts reproduced")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
