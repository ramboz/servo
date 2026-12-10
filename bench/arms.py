"""Arm workspaces and the paid-run path. Nothing here runs unless run.py is invoked
without --dry-run; every subprocess goes through an injected runner."""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from free_runs import subprocess_run

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS_DIR = HERE / ".arms"
WORK_DIR = HERE / ".work"
PY = sys.executable


def ensure_arm(cfg: dict, arm: str, run=subprocess_run) -> Path:
    """Current arm = separate detached worktree at the v0.14.0 tag. Reduced = a worktree
    at its configured ref. Both live under bench/.arms/ (gitignored)."""
    path = ARMS_DIR / arm
    if path.exists():
        return path
    ARMS_DIR.mkdir(exist_ok=True)
    ref = cfg["arms"][arm]["ref"]
    rc, _, err = run(["git", "worktree", "add", "--detach", str(path), ref], str(ROOT), {})
    if rc != 0:
        raise RuntimeError(f"cannot create {arm} arm worktree at {ref}: {err.strip()}")
    return path


def _git(args, cwd, run):
    run(["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid", *args],
        str(cwd), {})


def prepare_target(task: str, arm: str, arm_root: Path, dest: Path, run=subprocess_run,
                   fixture_sub: str = "target") -> Path:
    """Copy the fixture, commit it, install the arm's oracle, pre-approve (labeled)."""
    src = HERE / "fixtures" / task / fixture_sub
    shutil.copytree(src, dest)
    _git(["init", "-q"], dest, run)
    if arm == "current":
        run([PY, str(arm_root / "skills/scaffold-init/scaffold.py"), str(dest)], str(dest), {})
    else:
        run([PY, str(arm_root / "skills/init/init.py"), "--target", str(dest)], str(dest), {})
    _git(["add", "-A"], dest, run)
    _git(["commit", "-q", "-m", "bench fixture"], dest, run)
    return dest


def approve_ready(arm_root: Path, target: Path, goal: str, run=subprocess_run) -> int:
    """Reduced arm: `ready check` writes the artifact; the fixture then pre-sets the human
    approval, labeled as such (the human gate is not under test in paid runs)."""
    rc, _, _ = run([PY, str(arm_root / "skills/ready/ready.py"), "check",
                    "--target", str(target), "--goal", goal], str(target), {})
    art = target / ".servo" / "ready" / f"{goal}.json"
    if art.is_file():
        d = json.loads(art.read_text())
        d["approval_status"] = "approved"
        d["approved_by"] = "bench-fixture (pre-set human approval)"
        art.write_text(json.dumps(d))
    return rc


def launch_command(arm: str, arm_root: Path, target: Path, host: str, prompt: str,
                   cap: dict, goal: str = "g1", run=subprocess_run) -> list[str] | None:
    if arm == "current":
        argv = [PY, str(arm_root / "skills/agent-loop/loop.py"), str(target),
                "--prompt", prompt, "--host", host, "--max-iterations", "20",
                "--plateau-window", "3"]
        if "usd" in cap:
            argv += ["--cost-ceiling", str(cap["usd"])]
        else:
            argv += ["--credit-ceiling", str(cap["credits"])]
        return argv
    argv = [PY, str(arm_root / "skills/ready/ready.py"), "launch", "--target", str(target),
            "--goal", goal, "--host", host]
    argv += (["--budget-usd", str(cap["usd"])] if "usd" in cap
             else ["--credits", str(cap["credits"])])
    rc, out, _ = run(argv, str(target), {})
    return shlex.split(out) if rc == 0 and out.strip() else None


def parse_spend(arm: str, out: str, cap: dict):
    """Return (amount, source). Missing evidence charges the full cap."""
    unit = "usd" if "usd" in cap else "credits"
    try:
        data = json.loads(out.strip().splitlines()[-1])
        if arm == "current":
            key = "cumulative_cost_usd" if unit == "usd" else "cumulative_credits"
        else:
            key = "total_cost_usd"
        if isinstance(data.get(key), (int, float)):
            return float(data[key]), "reported"
    except (ValueError, IndexError, AttributeError):
        pass
    return float(cap[unit]), "cap_assumed"


def parse_model(out: str):
    try:
        data = json.loads(out.strip().splitlines()[-1])
        usage = data.get("modelUsage") or {}
        return next(iter(usage), None)
    except (ValueError, IndexError, AttributeError):
        return None


def fresh_gate(arm_root: Path, target: Path, run=subprocess_run) -> dict:
    gate = arm_root / "skills/quality-gate/gate.py"
    rc, out, _ = run([PY, str(gate), str(target), "--json"], str(target), {})
    try:
        data = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        data = {}
    return {"exit": rc, "status": data.get("status"), "composite": data.get("composite")}


def read_hook_log(target: Path) -> dict:
    rows = []
    for f in sorted((target / ".servo" / "runs").glob("*.jsonl")) if (
            target / ".servo" / "runs").is_dir() else []:
        rows += [json.loads(ln) for ln in f.read_text().splitlines() if ln.strip()]
    blocked = [r for r in rows if r.get("decision") == "block"]
    return {"turns_logged": len(rows), "blocked": bool(blocked),
            "fired_every_turn": bool(rows) and len(blocked) >= len(rows) - 1}


def diff_of(target: Path) -> str:
    return subprocess.run(["git", "diff", "HEAD"], cwd=target, capture_output=True,
                          text=True).stdout
