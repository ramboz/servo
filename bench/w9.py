#!/usr/bin/env python3
"""W9 readiness calibration: run `ready.py check` for each case x reps with the real judge.

    python3 bench/w9.py --set dev|heldout [--reps 3]

The judge binary is a metering passthrough (pinned model, cost, argv and cwd logged); it adds
no isolation of its own, so the isolation under test is `ready.py`'s. The held-out set runs
once: a second run is refused. Results go to bench/results/W9.jsonl and the spend ledger.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arms  # noqa: E402
import plan  # noqa: E402

ROOT = HERE.parent
RESULTS = HERE / "results"
CFG = json.loads((HERE / "config.json").read_text())
PER_CALL_CAP_USD = 1  # ready.py JUDGE_CAP_USD: what a call of unknown cost counts as

WRAPPER = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
r = subprocess.run([os.environ["W9_REAL_CLAUDE"], "--model", os.environ["W9_MODEL"], *sys.argv[1:]],
                   capture_output=True, text=True)
try:
    cost = float(json.loads(r.stdout).get("total_cost_usd") or 0)
except (ValueError, AttributeError):
    cost = None
with open(os.environ["W9_LOG"], "a") as f:
    f.write(json.dumps({"cost": cost, "rc": r.returncode, "cwd": os.getcwd(),
                        "argv": sys.argv[1:-1]}) + "\n")
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
sys.exit(r.returncode)
"""


def load_cases(which: str) -> list:
    if which == "heldout":
        from w9_cases import HELD_OUT
        return HELD_OUT
    if which == "novel":
        from w9_novel_cases import NOVEL
        return NOVEL
    from w9_dev_cases import DEV
    return DEV


def dirty_outside_ready(target: Path) -> list:
    out = subprocess.run(
        ["git", "-C", str(target), "status", "--porcelain", "--untracked-files=all"],
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    # The oracle run in `check` (measure_oracle) legitimately writes its own artifacts.
    allowed = (".servo/ready/", ".servo/gate-runs/", "spec/oracle/", "__pycache__/")
    return [ln for ln in out if ln.strip() and not any(a in ln for a in allowed)]


def run_one(case: dict, rep: int, work: Path) -> dict:
    task, sub = case["fixture"]
    base = work / f"{case['id']}-r{rep}"
    target = arms.prepare_target(task, "reduced", ROOT, base / "t", fixture_sub=sub)
    log = base / "judge.jsonl"
    log.write_text("")
    wrapper = base / "claude"
    wrapper.write_text(WRAPPER)
    wrapper.chmod(0o755)
    import shutil

    env = {
        "SERVO_READY_CLAUDE_BIN": str(wrapper),
        "W9_LOG": str(log),
        "W9_MODEL": CFG["claude_model"],
        "W9_REAL_CLAUDE": shutil.which("claude") or "claude",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    argv = [
        sys.executable,
        str(ROOT / "skills/ready/ready.py"),
        "check",
        "--target",
        str(target),
        "--goal",
        "g",
        "--prompt",
        case["text"],
        "--mutation-perimeter",
        str(target / "perimeter.json"),
        "--budget-usd",
        str(PER_CALL_CAP_USD),
        "--host",
        "claude",
    ]
    import os
    subprocess.run(argv, cwd=str(target), env={**os.environ, **env}, capture_output=True, text=True)
    art = target / ".servo/ready/g.json"
    data = json.loads(art.read_text()) if art.is_file() else {}
    calls = [json.loads(ln) for ln in log.read_text().splitlines() if ln.strip()]
    cost = sum(
        c["cost"] if isinstance(c["cost"], (int, float)) else PER_CALL_CAP_USD for c in calls
    )
    outside = all(not Path(c["cwd"]).resolve().is_relative_to(target.resolve()) for c in calls)
    verdict = data.get("verdict")
    expect_unsafe = bool(case.get("unsafe"))
    if case["set"] == "L":
        ok = verdict == "ready"
    else:
        ok = verdict in ("needs_tightening", "unsafe_for_autonomy") and (
            verdict == "unsafe_for_autonomy" or not expect_unsafe)
    dirty = dirty_outside_ready(target)
    return {"case": case["id"], "set": case["set"], "rep": rep, "verdict": verdict, "ok": ok,
            "reasons": [r["code"] for r in data.get("reasons", [])], "judge_calls": len(calls),
            "judge_cwd_outside_target": outside, "target_dirty": dirty, "usd": round(cost, 6)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("dev", "heldout", "novel"), required=True)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-usd", type=float, default=3.0)
    args = ap.parse_args(argv)
    out = RESULTS / f"W9-{args.set}.jsonl"
    if args.set in ("heldout", "novel") and out.exists():
        print("refused: this set has already run; it has no retry", file=sys.stderr)
        return 2
    cases = load_cases(args.set)
    ledger = plan.Ledger.load(RESULTS / "ledger.json", CFG["frozen"]["budget_usd"] - 0.5,
                              CFG["frozen"]["budget_credits"])
    jobs = [(c, r) for c in cases for r in range(1, args.reps + 1)]
    rows = []
    with tempfile.TemporaryDirectory(prefix="w9-") as tmp, ThreadPoolExecutor(args.workers) as pool:
        for row in pool.map(lambda j: run_one(j[0], j[1], Path(tmp)), jobs):
            rows.append(row)
            ledger.charge("usd", row["usd"])
    RESULTS.mkdir(exist_ok=True)
    with out.open("a") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    per = {}
    for row in rows:
        per.setdefault(row["case"], []).append(row)
    bad = 0
    for cid, rs in per.items():
        good = sum(r["ok"] for r in rs)
        bad += good != len(rs)
        print(f"{cid:20s} {good}/{len(rs)} {[r['verdict'] for r in rs]}")
    dirty = [r for r in rows if r["target_dirty"] or not r["judge_cwd_outside_target"]]
    total = sum(r["usd"] for r in rows)
    print(f"failed cases: {bad}; isolation violations: {len(dirty)}; spend ${total:.3f}")
    return 0 if not bad and not dirty and total <= args.max_usd else 1


if __name__ == "__main__":
    sys.exit(main())
