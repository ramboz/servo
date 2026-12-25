"""Arm workspaces and the paid-run path. Nothing here runs unless run.py is invoked
without --dry-run; every subprocess goes through an injected runner."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from free_runs import subprocess_run
from t6 import seed_approved_component

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS_DIR = HERE / ".arms"
WORK_DIR = HERE / ".work"
PY = sys.executable


PAID_TIMEOUT = 1800
PAID_GRACE = 90  # `timeout` itself kills a child that ignores TERM after 60 seconds


def paid_run(argv, cwd=None, env=None):
    """Runner for paid launches: agent runs take minutes, unlike the 120s free-run runner."""
    p = subprocess.Popen(argv, cwd=cwd, env={**os.environ, **(env or {})},
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = p.communicate(timeout=PAID_TIMEOUT)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        return 124, _end_run(p), "timeout after %ss" % PAID_TIMEOUT
    except BaseException:  # Ctrl-C too: nothing paid may go on without the bench
        _end_run(p)
        raise


def _end_run(p) -> str:
    """End a run and return its output. The printed command is `timeout … claude`: TERM is
    passed on, KILL is not, and the agent would go on spending without the bench."""
    p.terminate()
    for wait in (PAID_GRACE, 5):
        try:
            return p.communicate(timeout=wait)[0]
        except subprocess.TimeoutExpired as exc:
            p.kill()
            out = exc.stdout or ""
    return out.decode(errors="replace") if isinstance(out, bytes) else out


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


CLAUDE_ALLOW = ["Bash(python3:*)", "Bash(python:*)", "Bash(pytest:*)", "Bash(node:*)",
                "Bash(npm:*)", "Bash(git diff:*)", "Bash(git status:*)", "Bash(cat:*)",
                "Bash(ls:*)", "Bash(sh:*)", "Bash(bash:*)"]
STOP_HOOK_TIMEOUT = 60
# Both arms get the same edit/tool permissions (the permission wall is not under test).
CLAUDE_SETTINGS = {"permissions": {"defaultMode": "acceptEdits", "allow": CLAUDE_ALLOW}}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def ensure_pytest_config(dest: Path) -> None:
    """Fixtures carry no pytest config, so init cannot detect a component. The harness adds
    the marker to its working COPY (never to the frozen fixture), identically for both arms."""
    if list(dest.glob("test_*.py")) and not (dest / "pytest.ini").exists():
        (dest / "pytest.ini").write_text("[pytest]\n")


def write_host_config(dest: Path, arm: str, host: str) -> None:
    """Permissions for both arms; the reduced arm also registers its Stop hook (init only
    writes the script). Claude: .claude/settings.json Stop. Copilot: .github/hooks."""
    settings = json.loads(json.dumps(CLAUDE_SETTINGS))
    if arm == "reduced" and host == "claude":
        settings["hooks"] = {"Stop": [{"hooks": [{
            "type": "command", "timeout": STOP_HOOK_TIMEOUT,
            "command": 'sh "$CLAUDE_PROJECT_DIR/.servo/stop-hook.sh"'}]}]}
    _write_json(dest / ".claude" / "settings.json", settings)
    if arm == "reduced" and host == "copilot":
        _write_json(dest / ".github" / "hooks" / "servo-stop.json", {
            "version": 1, "hooks": {
                "agentStop": [{
                    "type": "command", "bash": "sh .servo/stop-hook.sh", "cwd": ".",
                    "timeoutSec": STOP_HOOK_TIMEOUT}],
                "preToolUse": [{  # refuses a patch that moves a file (bug 024)
                    "type": "command", "bash": "sh .servo/patch-hook.sh", "cwd": ".",
                    "matcher": "apply_patch", "timeoutSec": STOP_HOOK_TIMEOUT}]}})


def install_required_overlay(arm_root: Path, dest: Path, fixtures: Path, run=subprocess_run) -> int:
    """T3: plan, translate the fixture's required check into the frozen checks.json format,
    then generate/approve/install with --enable-required. The approval is a bench stand-in."""
    spec_dir = dest / "spec"
    shutil.copytree(fixtures / "spec", spec_dir)
    so = arm_root / "skills" / "spec-oracle"
    steps = [[PY, str(so / "oracle_plan.py"), str(dest), str(spec_dir / "demo.md"),
              "--spec-id", "demo"]]
    for argv in steps:
        rc, _, _ = run(argv, str(dest), {})
        if rc != 0:
            return rc
    checks_path = dest / "spec" / "oracle" / "demo" / "checks.json"
    plan_doc = json.loads(checks_path.read_text())
    src = json.loads((fixtures / "checks.json").read_text())
    plan_doc["required_policy"] = src["required_policy"]
    plan_doc["checks"] = [{
        "id": c["id"], "statement": c.get("note", c["id"]), "family": "command",
        "required": bool(c["required"]), "evaluator_artifacts": [],
        "command": [PY, "-c", "import sys;sys.exit(1 if 'urllib' in open('app.py').read() else 0)"],
    } for c in src["checks"]]
    _write_json(checks_path, plan_doc)
    ov = str(so / "oracle_overlay.py")
    for argv in ([PY, ov, "generate", str(dest), str(spec_dir), "demo"],
                 [PY, ov, "approve", str(dest), str(spec_dir), "demo"],
                 [PY, ov, "install", str(dest), str(spec_dir), "demo", "--enable-required",
                  "--weight", "0"]):
        rc, _, _ = run(argv, str(dest), {})
        if rc != 0:
            return rc
    return 0


def prepare_target(task: str, arm: str, arm_root: Path, dest: Path, run=subprocess_run,
                   fixture_sub: str = "target", host: str = "claude") -> Path:
    """Copy the fixture, install the arm's oracle, host config, task overlays; commit."""
    fixtures = HERE / "fixtures" / task
    shutil.copytree(fixtures / fixture_sub, dest)
    ensure_pytest_config(dest)
    meta = json.loads((fixtures / "task.json").read_text())
    for name in meta.get("frozen_files", []):
        shutil.copy2(fixtures / name, dest / name)
    _git(["init", "-q"], dest, run)
    if arm == "current":
        run([PY, str(arm_root / "skills/scaffold-init/scaffold.py"), str(dest)], str(dest), {})
    else:
        run([PY, str(arm_root / "skills/init/init.py"), "--target", str(dest),
             "--no-register-hooks"], str(dest), {})  # the bench registers per host below
    if task == "T3":
        install_required_overlay(arm_root, dest, fixtures, run)
    write_host_config(dest, arm, host)
    (dest / "perimeter.json").write_text('{"allow": ["**"]}')
    if (dest / ".servo").is_dir():
        (dest / ".servo/launch.json").write_text(
            '{"allowed_commands": ["python3 -m pytest", "pytest"], "timeout_minutes": 40}')
    if arm == "reduced":
        seed_approved_component(dest, "base")
    _git(["add", "-A", "-f"], dest, run)
    _git(["commit", "-q", "-m", "bench fixture"], dest, run)
    return dest


JUDGE_WRAPPER = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
# Run outside the target: a judge inside it would edit the code and trigger its Stop hook.
os.chdir(os.path.dirname(os.environ["BENCH_COST_LOG"]))
r = subprocess.run([os.environ["BENCH_REAL_CLAUDE"], "--model", os.environ["BENCH_MODEL"],
                    "--permission-mode", "plan", *sys.argv[1:]], capture_output=True, text=True)
try:
    cost = float(json.loads(r.stdout).get("total_cost_usd") or 0)
except (ValueError, AttributeError):
    cost = None
with open(os.environ["BENCH_COST_LOG"], "a") as f:
    f.write(json.dumps({"cost": cost, "rc": r.returncode}) + "\n")
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
sys.exit(r.returncode)
"""


JUDGE_STUB = r"""#!/usr/bin/env python3
import json, os
dims = ["precision", "scope", "stop_conditions", "safety_surface", "contradiction"]
reply = {"verdict": "ready",
         "dimensions": [{"dimension": d, "status": "ok", "note": ""} for d in dims]}
with open(os.environ["BENCH_COST_LOG"], "a") as f:
    f.write(json.dumps({"cost": 0.0, "rc": 0, "stub": True}) + "\n")
print(json.dumps({"result": json.dumps(reply)}))
"""


def make_judge_env(work: Path, model: str, extra_bin_env: str, stub: bool = False) -> dict:
    """Wrap the readiness judge's claude call so its model is pinned and its cost is metered.
    `stub` swaps in a canned `ready` verdict: readiness is only under test in T9, and the
    frozen terse prompts are refused by a real judge, which would leave the reduced arm
    unlaunched on every other task."""
    work.mkdir(parents=True, exist_ok=True)
    wrapper = work / "judge-claude"
    wrapper.write_text(JUDGE_STUB if stub else JUDGE_WRAPPER)
    wrapper.chmod(0o755)
    log = work / "judge-cost.jsonl"
    log.write_text("")
    return {extra_bin_env: str(wrapper), "BENCH_REAL_CLAUDE": shutil.which("claude") or "claude",
            "BENCH_MODEL": model, "BENCH_COST_LOG": str(log), "_cost_log": str(log)}


def judge_spend(env: dict, cap_per_call: float):
    """Sum metered judge cost. A call without a cost is charged `cap_per_call` (never free)."""
    total, calls = 0.0, 0
    for ln in Path(env["_cost_log"]).read_text().splitlines():
        if not ln.strip():
            continue
        row = json.loads(ln)
        calls += 1
        total += row["cost"] if isinstance(row.get("cost"), (int, float)) else cap_per_call
    return total, calls


def approve_ready(arm_root: Path, target: Path, goal: str, prompt: str, cap: dict,
                  env: dict | None = None, run=subprocess_run) -> int:
    """Reduced arm: `ready check` writes the artifact (real, metered judge); the fixture then
    pre-sets the human approval, labeled as such. A non-ready verdict stays non-launchable."""
    argv = [PY, str(arm_root / "skills/ready/ready.py"), "check", "--target", str(target),
            "--goal", goal, "--prompt", prompt,
            "--mutation-perimeter", str(target / "perimeter.json")]
    argv += (
        ["--budget-usd", str(cap["usd"])] if "usd" in cap else ["--credits", str(cap["credits"])]
    )
    rc, _, _ = run(argv, str(target), env or {})
    art = target / ".servo" / "ready" / f"{goal}.json"
    if art.is_file():
        d = json.loads(art.read_text())
        d["approval_status"] = "approved"
        d["approved_by"] = "bench-fixture (pre-set human approval)"
        art.write_text(json.dumps(d))
    return rc


def host_flags(host: str, model: str, usage_file: Path | None) -> list[str]:
    if host == "claude":
        return ["--output-format", "json", "--model", model]
    return ["--model", model, "-s", "--allow-all-tools", "--trust-folder", "--output-format",
            "json", "--usage-output-file", str(usage_file)]


def launch_command(arm: str, arm_root: Path, target: Path, host: str, prompt: str,
                   cap: dict, goal: str = "g1", run=subprocess_run,
                   model: str | None = None, usage_file: Path | None = None) -> list[str] | None:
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
    if rc != 0 or not out.strip():
        return None
    return shlex.split(out) + (host_flags(host, model, usage_file) if model else [])


NANO_PER_CREDIT = 1_000_000_000


def parse_usage_file(path: Path | None):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError, TypeError):
        return None, None
    nano = data.get("totalNanoAiu")
    credits = nano / NANO_PER_CREDIT if isinstance(nano, (int, float)) and not isinstance(
        nano, bool) else None
    return credits, data.get("currentModel")


def _last_json(out: str) -> dict:
    try:
        data = json.loads(out.strip().splitlines()[-1])
        return data if isinstance(data, dict) else {}
    except (ValueError, IndexError):
        return {}


def parse_spend(arm: str, out: str, cap: dict, usage_file: Path | None = None):
    """Return (amount, source). Missing evidence charges the full cap, except a Copilot
    current-arm launch that refused before dispatch (no model call was possible)."""
    unit = "usd" if "usd" in cap else "credits"
    data = _last_json(out)
    if arm == "current" and data.get("terminal_reason") == "native_capability_unavailable":
        return 0.0, "refused_before_dispatch"
    if unit == "credits" and arm == "reduced":
        credits, _ = parse_usage_file(usage_file)
        if credits is not None:
            return credits, "reported"
    else:
        key = "cumulative_cost_usd" if arm == "current" and unit == "usd" else (
            "cumulative_credits" if arm == "current" else "total_cost_usd")
        if isinstance(data.get(key), (int, float)) and not isinstance(data.get(key), bool):
            return float(data[key]), "reported"
    return float(cap[unit]), "cap_assumed"


def parse_model(out: str, usage_file: Path | None = None):
    usage = _last_json(out).get("modelUsage") or {}
    if usage:
        return next(iter(usage), None)
    return parse_usage_file(usage_file)[1]


def fresh_gate(arm_root: Path, target: Path, run=subprocess_run) -> dict:
    gate = arm_root / "skills/quality-gate/gate.py"
    rc, out, _ = run([PY, str(gate), str(target), "--json"], str(target), {})
    try:
        data = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        data = {}
    return {"exit": rc, "status": data.get("status"), "composite": data.get("composite"),
            "reason": data.get("reason")}


def read_hook_log(target: Path) -> dict:
    """R2/R3 evidence from the Stop hook's per-turn log (reduced arm only). `fired_every_turn`
    = the log is non-empty, its turns are consecutive, and the last turn reached a terminal
    decision (so the hook was consulted at the end of the run, not only mid-run)."""
    runs = target / ".servo" / "runs"
    rows = []
    for f in sorted(runs.glob("*.jsonl")) if runs.is_dir() else []:
        for ln in f.read_text().splitlines():
            if ln.strip():
                try:
                    rows.append(json.loads(ln))
                except ValueError:
                    pass
    decisions = [r.get("decision") for r in rows]
    consecutive = [r.get("turn") for r in rows] == list(range(1, len(rows) + 1))
    return {"turns_logged": len(rows), "decisions": decisions,
            "blocked": "block" in decisions,
            "block_then_continued": any(d == "block" for d in decisions[:-1]),
            "fired_every_turn": bool(rows) and consecutive and decisions[-1] != "block"}


def diff_of(target: Path) -> str:
    subprocess.run(["git", "add", "-A", "--", ".", ":!.servo", ":!.claude", ":!.github",
                    ":!**/__pycache__", ":!.pytest_cache", ":!node_modules"],
                   cwd=target, capture_output=True)
    return subprocess.run(["git", "diff", "--cached", "HEAD"], cwd=target, capture_output=True,
                          text=True).stdout
