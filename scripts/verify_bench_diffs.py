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


# Scored reduced rows that cannot be replayed from a diff or a pristine fixture, each with why.
# Any other skip fails the run.
ALLOWED_SKIPS = {
    "T4": "solved live with no diff recorded; a pristine fixture fails, nothing to replay",
    "T6": "free host-refusal cases: no fresh gate verdict is recorded",
    "T7": "free judge-combine replay cases: no fresh gate verdict is recorded",
    "T8": "items solved live with no diff recorded; a pristine fixture fails the item gates",
    "T9": "ready-verdict goals: no fresh gate verdict is recorded",
}


def reduced_rows() -> list:
    """Every scored reduced row that actually ran."""
    out = []
    for f in sorted((ROOT / "bench" / "results").glob("T*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("arm") == "reduced" and row.get("status") == "ran":
                    out.append(row)
    return out


def fixture_meta(task: str) -> dict:
    return json.loads((ROOT / "bench" / "fixtures" / task / "task.json").read_text())


def tree_hash(path: Path) -> str:
    digest = hashlib.sha256()
    files = path.rglob("*") if path.is_dir() else []
    # gate-runs/ is the gate's own per-run output, not a frozen artifact.
    for f in sorted(p for p in files if p.is_file() and "gate-runs" not in p.parts):
        digest.update(f.relative_to(path).as_posix().encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def replay(patch, row: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        target = arms.prepare_target(row["task"], "reduced", ROOT, Path(tmp) / "target",
                                     host=row["host"])
        frozen_before = tree_hash(target / ".servo")
        if patch is not None:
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
    wanted = set(argv)
    failures = checked = 0
    skips = []
    seen = set()
    for row in reduced_rows():
        if row["run_id"] in seen:
            continue
        seen.add(row["run_id"])
        want = row.get("fresh_gate")
        task = row["task"]
        label = f"{task}-{row['host']}-{row['rep']}-{row['run_id']}"
        if row.get("diff_path"):
            patch = ROOT / row["diff_path"]
            label = patch.name
            if not patch.is_file():
                print(f"FAIL {label}: recorded diff is missing")
                failures += 1
                continue
        elif want and not fixture_meta(task).get("solvable", True):
            patch = None
            label += " (pristine fixture)"
        else:
            reason = ALLOWED_SKIPS.get(task)
            skips.append((label, reason or "UNLISTED"))
            continue
        if wanted and not any(w in label for w in wanted):
            continue
        got = replay(patch, row)
        keys = ["exit", "status", "composite"]
        want = dict(want)
        # Older rows predate the recorded `reason`; the fixture's own expectation stands in.
        if want.get("reason") is None and patch is None:
            want["reason"] = fixture_meta(task).get("expect", {}).get("status")
        if want.get("reason") is not None:
            keys.append("reason")
        ok = ("error" not in got and all(got.get(k) == want.get(k) for k in keys)
              and got["frozen_unchanged"])
        checked += 1
        failures += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {label}: recorded="
              f"{ {k: want.get(k) for k in keys} } replayed={got}")
    if checked == 0:
        print("no diffs checked")
        return 2
    unlisted = [x for x in skips if x[1] == "UNLISTED"]
    print(f"skipped {len(skips)}:")
    for label, why in skips:
        print(f"  SKIP {label}: {why}")
    print(f"{checked - failures}/{checked} recorded verdicts reproduced")
    return 1 if failures or unlisted else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
