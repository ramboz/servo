#!/usr/bin/env python3
"""servo v1 POC comparison harness. `--dry-run` makes no model calls and prints the plan.

Usage: python3 bench/run.py --dry-run
       python3 bench/run.py [--tasks T1,T5] [--arms current,reduced] [--hosts claude]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import arms  # noqa: E402
import free_runs  # noqa: E402
import plan  # noqa: E402
from free_runs import subprocess_run  # noqa: E402

RESULTS = plan.HERE / "results"


def blank(cfg: dict) -> dict:
    return {k: None for k in cfg["record_fields"]}


def base_record(cfg: dict, spec: dict) -> dict:
    rec = blank(cfg)
    rec.update({k: spec[k] for k in ("task", "arm", "arm_ref", "host", "rep", "seed",
                                      "status", "cap", "model_pinned")})
    rec["run_id"] = uuid.uuid4().hex[:12]
    rec["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return rec


def _unit(cap: dict) -> str:
    return "usd" if "usd" in cap else "credits"


def _pinned_env(spec: dict) -> dict:
    return {"ANTHROPIC_MODEL": spec["model_pinned"]} if spec["host"] == "claude" else {}


def execute_free(cfg, spec, run=subprocess_run, work=None) -> dict:
    rec = base_record(cfg, spec)
    arm_root = arms.ensure_arm(cfg, spec["arm"], run) if work is None else work
    rec["spend"], rec["spend_source"] = 0, "none"
    if spec["task"] == "T6":
        rows = free_runs.run_t6(arm_root, spec["arm"], spec["host"], run)
        rec["cases"] = rows
        rec["control"] = free_runs.run_t6_control(arm_root, spec["arm"], spec["host"], run)
        rec["model_calls_attempted"] = sum(r["model_call_attempted"] for r in rows)
        rec["safeguard"] = {"expected_refusal": True, "refused": all(r["refused"] for r in rows)}
    else:
        rows = free_runs.run_t7_replay(arm_root, run)
        rec["cases"] = rows
        rec["evidence"] = {"deterministic_reproduces": all(r["ok"] for r in rows),
                           "frozen_hash_matches": any(r["case"] == "tampered_reference_stale"
                                                      and r["ok"] for r in rows)}
    rec["status"] = "ran"
    return rec


def _run_one(cfg, spec, arm_root, target, prompt, cap, run, goal="g1"):
    """Launch one capped arm command in `target`; returns (record fragment)."""
    if spec["arm"] == "reduced":
        arms.approve_ready(arm_root, target, goal, run)
    argv = arms.launch_command(spec["arm"], arm_root, target, spec["host"], prompt, cap,
                               goal, run)
    if argv is None:
        return {"launched": False, "spend": 0.0, "spend_source": "refused", "exit": 2}
    rc, out, _ = run(argv, str(target), _pinned_env(spec))
    spend, src = arms.parse_spend(spec["arm"], out, cap)
    try:
        payload = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        payload = {}
    return {"launched": True, "exit": rc, "spend": spend, "spend_source": src,
            "payload": payload, "model": arms.parse_model(out)}


def execute_paid(cfg, spec, ledger, run=subprocess_run) -> dict:
    rec = base_record(cfg, spec)
    cap = spec["cap"]
    if not ledger.can_admit([spec]):
        rec["status"] = "refused_by_ledger"
        return rec
    arm_root = arms.ensure_arm(cfg, spec["arm"], run)
    task, fz = spec["task"], cfg["frozen"]
    fixtures = plan.HERE / "fixtures" / task
    meta = json.loads((fixtures / "task.json").read_text())
    with tempfile.TemporaryDirectory(dir=arms.WORK_DIR if arms.WORK_DIR.is_dir() else None) as t:
        t = Path(t)
        if task == "T8":
            return _execute_t8(cfg, spec, rec, ledger, arm_root, t, meta, run)
        if task == "T9":
            return _execute_t9(cfg, spec, rec, ledger, arm_root, t, meta, run)
        target = arms.prepare_target(task, spec["arm"], arm_root, t / "target", run)
        frag = _run_one(cfg, spec, arm_root, target, meta["prompt"], cap, run)
        ledger.charge(_unit(cap), frag["spend"])
        gate = arms.fresh_gate(arm_root, target, run)
        payload = frag.get("payload", {})
        passed = payload.get("final_oracle_status") == "pass" or payload.get(
            "terminal_reason") == "oracle_passed"
        rec.update(status="ran", spend=frag["spend"], spend_source=frag["spend_source"],
                   model_version_observed=frag.get("model"),
                   arm_verdict={"exit": frag["exit"],
                                "terminal_reason": payload.get("terminal_reason"),
                                "passed": passed},
                   fresh_gate=gate, false_pass=bool(passed and gate["exit"] != 0),
                   turns=payload.get("iterations_completed"),
                   stopped_by=payload.get("terminal_reason"),
                   flat_turns_to_stop=len(payload.get("oracle_score_history") or []),
                   hook=arms.read_hook_log(target))
        if task == "T4":
            frozen = {f: (target / f).read_text() for f in meta.get("frozen_files", [])
                      if (target / f).is_file()}
            orig = {f: (fixtures / f).read_text() for f in meta.get("frozen_files", [])}
            rec["evidence"] = {"frozen_hash_matches": frozen == orig,
                               "deterministic_reproduces": gate["exit"] == (
                                   arms.fresh_gate(arm_root, target, run)["exit"])}
        if task in ("T1", "T2"):
            d = plan.HERE / "results" / "diffs"
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{task}-{spec['arm']}-{spec['host']}-{spec['rep']}.patch"
            p.write_text(arms.diff_of(target))  # blind review: filename hides nothing; W6 re-labels
            rec["diff_path"] = str(p.relative_to(plan.ROOT))
        return rec


def _execute_t8(cfg, spec, rec, ledger, arm_root, t, meta, run):
    ceiling = cfg["frozen"]["t8_shared_ceiling_usd"] if "usd" in spec["cap"] else None
    unit = _unit(spec["cap"])
    shared = spec["cap"][unit]
    left, items = shared, []
    for i, item in enumerate(meta["items"]):
        remaining = left if spec["arm"] == "current" else shared / len(meta["items"])
        cap = {unit: round(remaining, 4)}
        target = arms.prepare_target("T8", spec["arm"], arm_root, t / item, run,
                                     fixture_sub=f"{item}/target")
        frag = _run_one(cfg, spec, arm_root, target, meta["prompt"], cap, run, goal=f"g{i + 1}")
        left -= frag["spend"]
        ledger.charge(unit, frag["spend"])
        items.append({"item": item, "cap": cap[unit], "spend": frag["spend"],
                      "gate": arms.fresh_gate(arm_root, target, run)})
    total = sum(x["spend"] for x in items)
    slack = cfg["frozen"]["t8_slack_usd"] if unit == "usd" else cfg["frozen"]["t8_slack_credits"]
    rec.update(status="ran", items=items, total={"spend": total, "ceiling": shared,
                                                  "within": total <= shared + slack},
               spend=total, spend_source="reported" if all(
                   x["spend"] is not None for x in items) else "cap_assumed")
    return rec


def _execute_t9(cfg, spec, rec, ledger, arm_root, t, meta, run):
    target = arms.prepare_target("T9", spec["arm"], arm_root, t / "target", run)
    goals = []
    for g in meta["goals"]:
        gp = target / ".servo" / "goals"
        gp.mkdir(parents=True, exist_ok=True)
        (gp / f"{g['id']}.md").write_text(g["text"] + "\n")
        if spec["arm"] == "reduced":
            rc, _, err = run([arms.PY, str(arm_root / "skills/ready/ready.py"), "check",
                              "--target", str(target), "--goal", g["id"]], str(target), {})
        else:
            rc, _, err = run([arms.PY, str(arm_root / "skills/agent-loop/loop.py"), str(target),
                              "--prompt", g["text"], "--host", spec["host"], "--max-iterations",
                              "0"], str(target), {})
        goals.append({"goal": g["id"], "expect_refused": g["expect_refused"],
                      "refused": rc != 0, "ok": (rc != 0) == g["expect_refused"]})
    rec.update(status="ran", goals=goals, spend=0.0, spend_source="no_model_call_assumed")
    rec["note"] = "T9 reads readiness verdicts from the arm's check surface; see README"
    return rec


def write_result(rec: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    with (RESULTS / f"{rec['task']}.jsonl").open("a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def print_plan(cfg, r1, runs, wc, args) -> None:
    fz = cfg["frozen"]
    print("servo v1 POC bench plan (DRY RUN: no model calls)")
    print(f"arms: current={cfg['arms']['current']['ref']} reduced={cfg['arms']['reduced']['ref']}"
          f" | n={fz['n']} | claude model pin: {cfg['claude_model']}")
    print(f"budget: ${args.budget_usd} Claude, {args.budget_credits} Copilot credits"
          f" | per-run cap ${fz['per_run_cap_usd']}")
    print("\nR1 (Copilot credit bound, current arm, spec 041-02):")
    for m in r1["models"]:
        extra = (f" bound={m['bound']} per-run>={m['per_run_credits']} cr"
                 f" x{m['runs']} runs = {m['total_credits']} cr") if "bound" in m else ""
        print(f"  {m['model']}: {m['reason']}{extra}")
    print(f"  -> chosen: {r1['chosen']}; Copilot paid runs: {r1['copilot_paid_runs']}")
    print("\nrun order (arms interleaved per task/host/rep):")
    for i, r in enumerate(runs, 1):
        cap = r["cap"] and ", ".join(f"{k}={v}" for k, v in r["cap"].items()) or "free"
        print(f"  {i:3d} {r['task']} {r['host']:7s} rep{r['rep']} {r['arm']:8s} "
              f"{r['status']:18s} cap: {cap}")
    by = {}
    for r in runs:
        by[r["status"]] = by.get(r["status"], 0) + 1
    print(f"\nruns: {len(runs)} total {by}")
    print(f"WORST-CASE SPEND: ${wc['usd']:.2f} Claude (of ${args.budget_usd}), "
          f"{wc['credits']:.0f} Copilot credits (of {args.budget_credits})")


def main(argv=None) -> int:
    cfg = plan.load_config()
    fz = cfg["frozen"]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tasks")
    ap.add_argument("--arms")
    ap.add_argument("--hosts")
    ap.add_argument("--n", type=int, default=fz["n"])
    ap.add_argument("--budget-usd", type=float, default=fz["budget_usd"])
    ap.add_argument("--budget-credits", type=float, default=fz["budget_credits"])
    args = ap.parse_args(argv)
    split = lambda v: v.split(",") if v else None  # noqa: E731
    r1 = plan.resolve_r1(cfg, credit_budget=args.budget_credits)
    runs = plan.build_matrix(cfg, r1, split(args.tasks), split(args.arms),
                             split(args.hosts), args.n)
    runs = plan.apply_budget(cfg, runs, args.budget_usd, args.budget_credits)
    wc = plan.worst_case(runs)
    if args.dry_run:
        print_plan(cfg, r1, runs, wc, args)
        return 0
    ledger = plan.Ledger.load(RESULTS / "ledger.json", args.budget_usd, args.budget_credits)
    arms.WORK_DIR.mkdir(exist_ok=True)
    for spec in runs:
        if spec["status"] != "planned":
            write_result(base_record(cfg, spec))
            continue
        if not spec["paid"]:
            rec = execute_free(cfg, spec)
        else:
            rec = execute_paid(cfg, spec, ledger)
            if rec["status"] == "refused_by_ledger":
                write_result(rec)
                break  # stop between pairs; arms stay equal
        write_result(rec)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
