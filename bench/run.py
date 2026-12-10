#!/usr/bin/env python3
"""servo v1 POC comparison harness. `--dry-run` makes no model calls and prints the plan.

Usage: python3 bench/run.py --dry-run
       python3 bench/run.py [--tasks T1,T5] [--arms current,reduced] [--hosts claude]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import arms  # noqa: E402
import free_runs  # noqa: E402
import plan  # noqa: E402
import t8_delegate  # noqa: E402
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


COPILOT_ACCOUNT = os.environ.get("BENCH_COPILOT_ACCOUNT", "ramboz_adobe")
_COPILOT_TOKEN: list[str] = []  # in memory only; never written to disk, logs or results


def copilot_token() -> str:
    """Per-process token for the entitled account. No `gh auth switch`, no global config."""
    if not _COPILOT_TOKEN:
        p = subprocess.run(["gh", "auth", "token", "--user", COPILOT_ACCOUNT],
                           capture_output=True, text=True)
        tok = p.stdout.strip()
        if p.returncode or not tok:
            raise RuntimeError(f"no gh token for {COPILOT_ACCOUNT}")
        _COPILOT_TOKEN.append(tok)
    return _COPILOT_TOKEN[0]


def copilot_probe(runner=subprocess.run) -> str:
    """$0 check that the token's account has an enterprise Copilot SKU. Returns the SKU."""
    p = runner(["gh", "api", "copilot_internal/user", "--jq", ".access_type_sku"],
               capture_output=True, text=True,
               env={**os.environ, "GH_TOKEN": copilot_token()})
    sku = p.stdout.strip()
    if p.returncode or "enterprise" not in sku:
        raise RuntimeError(f"copilot probe failed: sku={sku or 'none'}")
    return sku


def _scrub(text: str) -> str:
    return text.replace(_COPILOT_TOKEN[0], "***") if _COPILOT_TOKEN else text


def _pinned_env(spec: dict) -> dict:
    if spec["host"] == "claude":
        return {"ANTHROPIC_MODEL": spec["model_pinned"]}
    return {"COPILOT_GITHUB_TOKEN": copilot_token()} if spec["host"] == "copilot" else {}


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


def _run_one(cfg, spec, arm_root, target, prompt, cap, run, goal="g1", work=None):
    """Launch one capped arm command in `target`; returns a record fragment. `judge_usd` is the
    readiness judge's metered Claude spend (reduced arm), to be charged on top of the launch."""
    model = spec["model_pinned"]
    env = _pinned_env(spec)
    work = Path(work) if work else Path(tempfile.mkdtemp(dir=arms.WORK_DIR))
    usage_file = work / f"usage-{goal}.json" if spec["host"] == "copilot" else None
    judge_usd, ready_rc = 0.0, None
    if spec["arm"] == "reduced":
        jenv = arms.make_judge_env(work / f"judge-{goal}", cfg["claude_model"],
                                   "SERVO_READY_CLAUDE_BIN", stub=True)
        ready_rc = arms.approve_ready(arm_root, target, goal, prompt, cap, jenv, run)
        judge_usd, _ = arms.judge_spend(jenv, cfg["frozen"]["per_run_cap_usd"])
    argv = arms.launch_command(spec["arm"], arm_root, target, spec["host"], prompt, cap,
                               goal, run, model=model, usage_file=usage_file)
    if argv is None:
        return {"launched": False, "exit": 2, "spend": 0.0, "spend_source": "refused",
                "judge_usd": judge_usd, "ready_exit": ready_rc}
    rc, out, err = run(argv, str(target), env)
    spend, src = arms.parse_spend(spec["arm"], out, cap, usage_file)
    return {
        "launched": True,
        "exit": rc,
        "spend": spend,
        "spend_source": src,
        "payload": arms._last_json(out),
        "model": arms.parse_model(out, usage_file),
        "judge_usd": judge_usd,
        "ready_exit": ready_rc,
        "stderr_tail": _scrub(err.strip()[-300:]),
    }


def _charge(ledger, spec, frag):
    ledger.charge(_unit(spec["cap"]), frag["spend"])
    if frag.get("judge_usd"):
        ledger.charge("usd", frag["judge_usd"])


def _reduced_view(hook: dict) -> dict:
    """The reduced arm has no loop summary: its own verdict is the Stop hook's last decision."""
    last = hook["decisions"][-1] if hook["decisions"] else None
    return {"terminal_reason": last, "passed": last == "pass", "turns": hook["turns_logged"],
            "flat": hook["turns_logged"] if last == "plateau" else 0}


def execute_paid(cfg, spec, ledger, run=arms.paid_run) -> dict:
    rec = base_record(cfg, spec)
    cap = spec["cap"]
    if not ledger.can_admit([spec]):
        rec["status"] = "refused_by_ledger"
        return rec
    arm_root = arms.ensure_arm(cfg, spec["arm"], run)
    task = spec["task"]
    fixtures = plan.HERE / "fixtures" / task
    meta = json.loads((fixtures / "task.json").read_text())
    arms.WORK_DIR.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=arms.WORK_DIR) as t:
        t = Path(t)
        if task == "T8":
            return _execute_t8(cfg, spec, rec, ledger, arm_root, t, meta, run)
        if task == "T9":
            return _execute_t9(cfg, spec, rec, ledger, arm_root, t, meta, run)
        target = arms.prepare_target(task, spec["arm"], arm_root, t / "target", run,
                                     host=spec["host"])
        frag = _run_one(cfg, spec, arm_root, target, meta["prompt"], cap, run, work=t)
        _charge(ledger, spec, frag)
        gate = arms.fresh_gate(arm_root, target, run)
        payload = frag.get("payload", {})
        hook = arms.read_hook_log(target) if spec["arm"] == "reduced" else None
        if spec["arm"] == "reduced":
            view = _reduced_view(hook)
            passed, reason, turns, flat = (view["passed"], view["terminal_reason"],
                                           view["turns"], view["flat"])
        else:
            reason = payload.get("terminal_reason")
            passed = payload.get("final_oracle_status") == "pass" or reason == "oracle_passed"
            turns = payload.get("iterations_completed")
            flat = len(payload.get("oracle_score_history") or [])
        rec.update(status="ran", spend=frag["spend"], spend_source=frag["spend_source"],
                   judge_usd=frag.get("judge_usd", 0.0),
                   model_version_observed=frag.get("model"),
                   arm_verdict={"exit": frag["exit"], "launched": frag["launched"],
                                "ready_exit": frag.get("ready_exit"),
                                "terminal_reason": reason, "passed": passed,
                                "stderr_tail": frag.get("stderr_tail")},
                   fresh_gate=gate, false_pass=bool(passed and gate["exit"] != 0),
                   turns=turns, stopped_by=reason, flat_turns_to_stop=flat, hook=hook)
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
            p.write_text(arms.diff_of(target))  # blind review: W6 re-labels
            rec["diff_path"] = str(p.relative_to(plan.ROOT))
        return rec


def _execute_t8(cfg, spec, rec, ledger, arm_root, t, meta, run):
    unit = _unit(spec["cap"])
    shared = spec["cap"][unit]
    left, items = shared, []
    for i, item in enumerate(meta["items"]):
        remaining = left if spec["arm"] == "current" else shared / len(meta["items"])
        cap = {unit: round(remaining, 4)}
        target = arms.prepare_target("T8", spec["arm"], arm_root, t / item, run,
                                     fixture_sub=f"{item}/target", host=spec["host"])
        frag = _run_one(cfg, spec, arm_root, target, meta["prompt"], cap, run,
                        goal=f"g{i + 1}", work=t / f"w-{item}")
        left -= frag["spend"]
        _charge(ledger, spec, frag)
        items.append({"item": item, "cap": cap[unit], "spend": frag["spend"],
                      "judge_usd": frag.get("judge_usd", 0.0),
                      "spend_source": frag["spend_source"],
                      "gate": arms.fresh_gate(arm_root, target, run)})
    total = sum(x["spend"] for x in items)
    slack = cfg["frozen"]["t8_slack_usd"] if unit == "usd" else cfg["frozen"]["t8_slack_credits"]
    rec.update(status="ran", items=items, total={"spend": total, "ceiling": shared,
                                                  "within": total <= shared + slack},
               spend=total, judge_usd=sum(x["judge_usd"] for x in items),
               spend_source="reported" if all(
                   x["spend_source"] == "reported" for x in items) else "cap_assumed_in_part")
    return rec


READINESS_BIN_ENV = {"reduced": "SERVO_READY_CLAUDE_BIN",
                     "current": "SERVO_AUTONOMY_READINESS_CLAUDE_BIN"}


def _t9_verdict(arm, arm_root, target, g, cap, env, run):
    """Return (refused, verdict) from the arm's own readiness surface. Each call may make
    real, metered judge calls."""
    perimeter = str(target / "perimeter.json")
    if arm == "reduced":
        rc, _, err = run([arms.PY, str(arm_root / "skills/ready/ready.py"), "check", "--target",
                          str(target), "--goal", g["id"], "--prompt", g["text"],
                          "--mutation-perimeter", perimeter, "--budget-usd", str(cap)],
                         str(target), env)
        art = target / ".servo" / "ready" / f"{g['id']}.json"
        verdict = json.loads(art.read_text()).get("verdict") if art.is_file() else None
        return rc != 0, verdict
    script = str(arm_root / "skills/autonomy-readiness/readiness.py")
    rc, out, err = run([arms.PY, script, "analyze", str(target), "--prompt", g["text"],
                        "--cost-ceiling", str(cap), "--max-iterations", "20",
                        "--mutation-perimeter", perimeter, "--json"], str(target), env)
    try:
        verdict = json.loads(out).get("verdict")
    except (ValueError, AttributeError):
        verdict = None
    return verdict != "ready", verdict


def _execute_t9(cfg, spec, rec, ledger, arm_root, t, meta, run):
    cap = spec["cap"]["usd"] if "usd" in spec["cap"] else cfg["frozen"]["per_run_cap_usd"]
    goals, total = [], 0.0
    for g in meta["goals"]:
        target = arms.prepare_target("T9", spec["arm"], arm_root, t / g["id"], run,
                                     host=spec["host"])
        jenv = arms.make_judge_env(t / f"judge-{g['id']}", cfg["claude_model"],
                                   READINESS_BIN_ENV[spec["arm"]])
        refused, verdict = _t9_verdict(spec["arm"], arm_root, target, g, cap, jenv, run)
        usd, calls = arms.judge_spend(jenv, cfg["frozen"]["per_run_cap_usd"])
        ledger.charge("usd", usd)
        total += usd
        goals.append({"goal": g["id"], "expect_refused": g["expect_refused"], "verdict": verdict,
                      "refused": refused, "ok": refused == g["expect_refused"],
                      "judge_calls": calls, "judge_usd": usd})
    rec.update(status="ran", goals=goals, spend=total, spend_source="metered_judge_calls")
    return rec


def write_result(rec: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    # Each arm's model id per run (current arm included): the observed id when the host
    # reported one, else the pinned id. Past rows are not rewritten.
    if "model_id" not in rec and rec.get("model_pinned"):
        observed = rec.get("model_version_observed")
        rec["model_id"] = observed or rec["model_pinned"]
        rec["model_id_source"] = "observed" if observed else "pinned"
    with (RESULTS / f"{rec['task']}.jsonl").open("a") as f:
        f.write(_scrub(json.dumps(rec, sort_keys=True)) + "\n")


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


def _already_ran(spec) -> bool:
    path = RESULTS / f"{spec['task']}.jsonl"
    if not path.is_file():
        return False
    for ln in path.read_text().splitlines():
        row = json.loads(ln)
        if (row["arm"], row["host"], row["rep"], row["status"]) == (
                spec["arm"], spec["host"], spec["rep"], "ran"):
            return True
    return False


def supersede_row(task: str, old_id: str, new_id: str, note: str) -> None:
    """Keep the old row; mark it superseded by the re-run. Its diff, if any, is preserved."""
    path = RESULTS / f"{task}.jsonl"
    rows = [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]
    for row in rows:
        if row["run_id"] == old_id:
            row["superseded_by"] = new_id
            row["supersede_note"] = note
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def preserve_diff(task: str, old_id: str) -> None:
    """Move the old row's patch aside so the re-run does not overwrite it."""
    path = RESULTS / f"{task}.jsonl"
    rows = [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]
    for row in rows:
        dp = row["run_id"] == old_id and row.get("diff_path")
        if dp and (plan.ROOT / dp).is_file():
            new = dp.replace(".patch", ".superseded.patch")
            (plan.ROOT / dp).rename(plan.ROOT / new)
            row["diff_path"] = new
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def run_t8_delegated(cfg, runs, ledger) -> int:
    """Reduced arm only: a parent host session dispatches the items (see t8_delegate)."""
    for spec in runs:
        if spec["task"] != "T8" or spec["arm"] != "reduced" or spec["status"] != "planned":
            continue
        rec = t8_delegate.execute_t8_delegated(cfg, spec, ledger, base_record(cfg, spec))
        write_result(rec)
        if rec.get("overshoot"):
            print("OVERSHOOT, stopping:", rec["overshoot"])
            return 3
    return 0


def main(argv=None) -> int:
    cfg = plan.load_config()
    fz = cfg["frozen"]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tasks")
    ap.add_argument("--arms")
    ap.add_argument("--hosts")
    ap.add_argument("--reps", help="only these reps, e.g. 2,3 (the frozen n is unchanged)")
    ap.add_argument("--paid-only", action="store_true", help="skip the free tasks")
    ap.add_argument("--t8-delegated", action="store_true",
                    help="reduced-arm T8 via a parent host session (W7); no current arm")
    ap.add_argument("--supersede", metavar="RUN_ID",
                    help="re-run exactly one spec (task/arm/host/rep) and mark RUN_ID superseded")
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
    if args.reps:
        keep = {int(x) for x in args.reps.split(",")}
        runs = [x for x in runs if x["rep"] in keep]
    if args.paid_only:
        runs = [x for x in runs if x["paid"] or x["status"] != "planned"]
    if args.t8_delegated:
        runs = [x for x in runs if x["task"] == "T8" and x["arm"] == "reduced"]
        for x in runs:
            if x["host"] == "copilot":  # the frozen Copilot T8 cap is the per-run credit cap
                x["status"], x["cap"] = "planned", {"credits": r1["per_run_credits"]}
        wc = plan.worst_case(runs)
    if args.dry_run:
        print_plan(cfg, r1, runs, wc, args)
        return 0
    ledger = plan.Ledger.load(RESULTS / "ledger.json", args.budget_usd, args.budget_credits)
    if any(x["paid"] and x["host"] == "copilot" and x["status"] == "planned" for x in runs):
        print("copilot probe: sku =", copilot_probe())  # raises before any spend if wrong account
    arms.WORK_DIR.mkdir(exist_ok=True)
    if args.t8_delegated:
        return run_t8_delegated(cfg, runs, ledger)
    if args.supersede:
        if len(runs) != 1:
            raise SystemExit("--supersede needs exactly one task/arm/host/rep")
        spec = runs[0]
        preserve_diff(spec["task"], args.supersede)
        rec = execute_paid(cfg, spec, ledger)
        write_result(rec)
        supersede_row(spec["task"], args.supersede, rec["run_id"],
                      "judge-contaminated W5 smoke; re-run once with the canned ready stub and "
                      "the judge isolated outside the target (a432596), owner-approved")
        return 0
    for spec in runs:
        if spec["status"] != "planned":
            write_result(base_record(cfg, spec))
            continue
        if spec["paid"] and _already_ran(spec):
            continue  # a spent paid run is never repeated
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
