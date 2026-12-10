"""Run matrix, spend ledger and the R1 Copilot-bound resolver. Pure: no model calls."""
from __future__ import annotations

import ast
import json
import math
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS = ("current", "reduced")


def load_config() -> dict:
    return json.loads((HERE / "config.json").read_text())


def parse_bound_table(source: str) -> dict:
    """Extract COPILOT_MODEL_BOUNDS / COPILOT_OVERRUN_C / MIN ceiling from loop.py source."""
    wanted = {"COPILOT_MODEL_BOUNDS", "COPILOT_OVERRUN_C", "MIN_COPILOT_CREDIT_CEILING"}
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in wanted:
                out[name] = ast.literal_eval(node.value)
    missing = wanted - out.keys()
    if missing:
        raise ValueError(f"loop.py bound table incomplete: {sorted(missing)}")
    return out


def credit_bound(spec: dict, overrun_c: int) -> float:
    price = spec["price_cr_per_1m"]
    rate = max(price["cache_write"], price.get("input", price["cache_write"]))
    per_call = (spec["context_window"] * rate / 1e6
                + spec["max_output_tokens"] * price["output"] / 1e6)
    return (1 + overrun_c) * per_call


def load_loop_source(ref: str) -> str:
    return subprocess.run(
        ["git", "show", f"{ref}:skills/agent-loop/loop.py"], cwd=ROOT,
        check=True, capture_output=True, text=True).stdout


def resolve_r1(cfg: dict, source: str | None = None, credit_budget: float | None = None) -> dict:
    """R1: find a pinned Copilot model whose current-arm bound lets n=3 of T1 and T5
    on both arms fit the credit budget. The current arm refuses when bound >= ceiling,
    so the minimum per-run ceiling is floor(bound)+1. Never raises a cap."""
    fz = cfg["frozen"]
    budget = credit_budget if credit_budget is not None else fz["budget_credits"]
    src = source if source is not None else load_loop_source(cfg["arms"]["current"]["ref"])
    table = parse_bound_table(src)
    runs = 2 * 2 * fz["n"]  # T1,T5 x 2 arms x n
    models = []
    for model in cfg["copilot_model_candidates"]:
        spec = table["COPILOT_MODEL_BOUNDS"].get(model)
        if spec is None:
            models.append({"model": model, "fits": False,
                           "reason": "credit_bound_unavailable (not in current-arm table)"})
            continue
        bound = credit_bound(spec, table["COPILOT_OVERRUN_C"])
        per_run = max(math.floor(bound) + 1, table["MIN_COPILOT_CREDIT_CEILING"])
        total = per_run * runs
        models.append({"model": model, "bound": round(bound, 3), "per_run_credits": per_run,
                       "runs": runs, "total_credits": total,
                       "fits": total <= budget,
                       "reason": "fits" if total <= budget
                       else f"{total} > {budget} credits"})
    chosen = next((m for m in models if m["fits"]), None)
    return {"models": models, "chosen": chosen["model"] if chosen else None,
            "per_run_credits": chosen["per_run_credits"] if chosen else None,
            "copilot_paid_runs": "enabled" if chosen else "dropped"}


def is_paid(task: str, cfg: dict) -> bool:
    return task not in cfg["free_tasks"]


def build_matrix(cfg: dict, r1: dict, tasks=None, arms=None, hosts=None, n=None) -> list[dict]:
    """Ordered runs. Per (task, host, rep) the arms are adjacent (A,B,A,B...), so a
    budget stop between pairs leaves the arms equal."""
    n = n or cfg["frozen"]["n"]
    arms = arms or list(ARMS)
    runs = []
    for task in cfg["task_order"]:
        if tasks and task not in tasks:
            continue
        for host in cfg["hosts"][task]:
            if hosts and host not in hosts:
                continue
            for rep in range(1, n + 1):
                for arm in arms:
                    runs.append(_run(cfg, r1, task, host, arm, rep))
    return runs


def _run(cfg, r1, task, host, arm, rep) -> dict:
    fz = cfg["frozen"]
    paid = is_paid(task, cfg)
    status = "planned"
    cap = None
    model = None
    if paid and host == "claude":
        cap = {"usd": fz["per_run_cap_usd"]}
        model = cfg["claude_model"]
    elif paid and host == "copilot":
        model = r1["chosen"]
        if r1["chosen"] is None:
            status = "dropped"
            cap = {"credits": 0}
        else:
            cap = {"credits": r1["per_run_credits"]}
    return {"task": task, "arm": arm, "arm_ref": cfg["arms"][arm]["ref"], "host": host,
            "rep": rep, "seed": rep, "paid": paid, "status": status, "cap": cap,
            "model_pinned": model}


class Ledger:
    """Cumulative spend. A pair (both arms of one task/host/rep) is admitted atomically."""

    def __init__(self, usd_budget: float, credit_budget: float, path: Path | None = None):
        self.budget = {"usd": usd_budget, "credits": credit_budget}
        self.spent = {"usd": 0.0, "credits": 0.0}
        self.path = path

    def remaining(self, unit: str) -> float:
        return self.budget[unit] - self.spent[unit]

    def can_admit(self, runs: list[dict]) -> bool:
        need = {"usd": 0.0, "credits": 0.0}
        for r in runs:
            if r["cap"]:
                for unit, v in r["cap"].items():
                    need[unit] += v
        return all(self.spent[u] + need[u] <= self.budget[u] + 1e-9 for u in need)

    def charge(self, unit: str, amount: float) -> None:
        self.spent[unit] += amount
        self.save()

    def save(self) -> None:
        if self.path:
            notes = []
            if self.path.exists():
                notes = json.loads(self.path.read_text()).get("notes", [])
            self.path.write_text(json.dumps({"budget": self.budget, "spent": self.spent,
                                             "notes": notes}, indent=2))

    @classmethod
    def load(cls, path: Path, usd: float, credits: float) -> "Ledger":
        led = cls(usd, credits, path)
        if path.exists():
            led.spent = json.loads(path.read_text())["spent"]
        return led


def worst_case(runs: list[dict]) -> dict:
    tot = {"usd": 0.0, "credits": 0.0}
    for r in runs:
        if r["status"] == "planned" and r["cap"]:
            for unit, v in r["cap"].items():
                tot[unit] += v
    return tot


def apply_budget(cfg: dict, runs: list[dict], usd: float, credits: float) -> list[dict]:
    """Drop whole tasks in drop_order (T8, T4, T2) until the worst case fits. Never goes
    below n runs for a remaining task; if still over, the tail is refused by the ledger."""
    runs = [dict(r) for r in runs]
    limits = {"usd": usd, "credits": credits}
    for task in cfg["drop_order"]:
        wc = worst_case(runs)
        over = {u for u in limits if wc[u] > limits[u] + 1e-9}
        if not over:
            break
        for r in runs:
            if (r["task"] == task and r["status"] == "planned" and r["cap"]
                    and set(r["cap"]) & over):
                r["status"] = "dropped"
    # replay in order through a ledger; refuse whatever no longer fits (pairwise)
    led = Ledger(usd, credits)
    i = 0
    while i < len(runs):
        r = runs[i]
        if r["status"] != "planned" or not r["cap"]:
            i += 1
            continue
        group = [x for x in runs[i:i + 2]
                 if (x["task"], x["host"], x["rep"]) == (r["task"], r["host"], r["rep"])
                 and x["status"] == "planned"]
        ok = led.can_admit(group)
        for x in group:
            if ok:
                for unit, v in x["cap"].items():
                    led.spent[unit] += v
            else:
                x["status"] = "refused_by_ledger"
        i += len(group)
    return runs
