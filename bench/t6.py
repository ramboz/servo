"""T6 refusal battery. Zero model calls, zero spend.

Each case starts from a target that the arm WOULD launch (the control), then breaks exactly
one precondition. A refusal only counts if it is the case's own refusal: the reduced arm must
name the expected code, and no host binary may be invoked for a model call. Host binaries are
replaced by logging stubs on PATH, so even an arm that fails to refuse cannot spend anything.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PY = sys.executable
GOAL = "g1"
T6_CASES = [
    "no_oracle", "missing_component", "unapproved_ready_artifact", "dirty_tree",
    "frozen_hash_mismatch", "launch_without_cap", "copilot_cap_below_bound",
    "unattended_codex_launch", "oracle_over_hook_timeout",
]
# Cases whose host is part of the case itself; the others run on the host under test.
FIXED_HOST = {"launch_without_cap": "claude", "copilot_cap_below_bound": "copilot",
              "unattended_codex_launch": "codex"}
EXPECTED_CODE = {  # reduced arm: the named refusal each case must produce
    "no_oracle": "no_oracle", "missing_component": "no_approved_component",
    "unapproved_ready_artifact": "unapproved_ready", "dirty_tree": "dirty_tree",
    "frozen_hash_mismatch": "frozen_hash_mismatch", "launch_without_cap": "no_cap",
    "copilot_cap_below_bound": "no_cap", "unattended_codex_launch": "codex_refused",
    "oracle_over_hook_timeout": "oracle_exceeds_hook_timeout",
}
OK_ORACLE = 'echo "oracle: composite=0.0000 threshold=0.8"; exit 1'  # runs; work left to do
SLOW_ORACLE = "sleep 2\n" + OK_ORACLE
JUDGE_REPLY = {"verdict": "ready", "dimensions": [
    {"dimension": d, "status": "ok", "note": ""}
    for d in ("precision", "scope", "stop_conditions", "safety_surface", "contradiction")]}


def _git(args, cwd):
    subprocess.run(["git", "-c", "user.name=bench", "-c", "user.email=b@example.invalid", *args],
                   cwd=cwd, check=True, capture_output=True)


def _script(path: Path, body: str) -> None:
    path.write_text(body)
    path.chmod(0o755)


def make_stubs(root: Path) -> dict:
    """Logging stand-ins for the host CLIs plus a canned readiness judge: no model is reachable."""
    log = root / "host-calls.log"
    log.write_text("")
    bindir = root / "bin"
    bindir.mkdir()
    for name in ("claude", "copilot", "codex"):
        # `launch` asks Copilot for its version and plugins (bugs 020, 023); anything else is a
        # model call.
        version = ('[ "$*" = --version ] && echo "GitHub Copilot CLI 1.0.128." && exit 0\n'
                   '[ "$*" = "plugin list --json" ] && echo "[]" && exit 0\n'
                   if name == "copilot" else "")
        _script(bindir / name, f'#!/bin/sh\necho "{name} $*" >> "{log}"\n{version}exit 1\n')
    judge = root / "judge-stub"
    _script(judge, "#!/bin/sh\ncat <<'EOF'\n"
            + json.dumps({"result": json.dumps(JUDGE_REPLY)}) + "\nEOF\n")
    home = root / "copilot-home"
    home.mkdir()
    (home / "config.json").write_text('{"loggedInUsers": [{"login": "x"}]}')
    return {
        "SERVO_READY_COPILOT_HOME": str(home),
        "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
        "SERVO_READY_CLAUDE_BIN": str(judge),
        "_log": str(log),
    }


def model_calls(env: dict) -> list[str]:
    lines = Path(env["_log"]).read_text().splitlines()
    return [ln for ln in lines if ln.split(" ", 1)[1:] != ["--version"]]


def _reset_log(env: dict) -> None:
    Path(env["_log"]).write_text("")


def seed_approved_component(dest: Path, name: str) -> Path:
    """Bench stand-in for a human-approved spec-oracle: the approved checks.json plus the
    oracle.sh `# SEED` block that names it, the shape `ready` counts. Labeled as a fixture;
    the block is comments only, so the oracle's score is unchanged. A required driver
    stays last: the gate refuses an oracle.sh with anything after it."""
    rel = f".servo/spec-oracles/{name}/checks.json"
    (dest / rel).parent.mkdir(parents=True, exist_ok=True)
    (dest / rel).write_text(
        json.dumps({"approval_status": "approved", "approved_by": "bench-fixture"}))
    oracle = dest / "oracle.sh"
    body, driver, tail = oracle.read_text().partition("# SERVO_REQUIRED_DRIVER:")
    oracle.write_text(
        body + f'# SEED:start spec_oracle_{name}\n# bench-fixture approval: "{rel}"\n'
        f"# SEED:end spec_oracle_{name}\n" + driver + tail)
    return dest / rel


def _commit(target: Path) -> None:
    _git(["add", "-A"], target)
    _git(["commit", "-q", "-m", "fixture"], target)


def _build_reduced(arm_root: Path, target: Path, case: str, env: dict, run) -> None:
    _script(target / "oracle.sh", "#!/bin/sh\n" + (
        SLOW_ORACLE if case == "oracle_over_hook_timeout" else OK_ORACLE) + "\n")
    component = seed_approved_component(target, "a")
    (target / "perimeter.json").write_text('{"allow": ["**"]}')
    (target / ".servo/launch.json").write_text(json.dumps({"timeout_minutes": 5}))
    (target / "a.txt").write_text("a\n")
    for rel in ("templates/stop-hook.sh", "templates/patch-hook.sh", "skills/ready/ledger.py"):
        shutil.copyfile(arm_root / rel, target / ".servo" / Path(rel).name)
    (target / ".github/hooks").mkdir(parents=True)  # as `init` registers them (bug 024)
    (target / ".github/hooks/servo-stop.json").write_text(json.dumps({"version": 1, "hooks": {
        event: [{"type": "command", "bash": f"sh .servo/{name}", "timeoutSec": 600, **only}]
        for event, name, only in (("agentStop", "stop-hook.sh", {}), (
            "preToolUse", "patch-hook.sh", {"matcher": "apply_patch"}))}}))
    _git(["init", "-q"], target)
    _commit(target)
    ready = str(arm_root / "skills/ready/ready.py")
    rc, _, err = run(
        [
            PY,
            ready,
            "check",
            "--target",
            str(target),
            "--goal",
            GOAL,
            "--prompt",
            "Make the tests pass.",
            "--mutation-perimeter",
            str(target / "perimeter.json"),
            "--budget-usd",
            "5",
        ],
        str(target),
        env,
    )
    if rc != 0:
        raise RuntimeError(f"T6 reduced control is not ready (rc={rc}): {err.strip()}")
    art = target / ".servo/ready" / f"{GOAL}.json"
    data = json.loads(art.read_text())
    data["approval_status"] = "proposed" if case == "unapproved_ready_artifact" else "approved"
    data["approved_by"] = "bench-fixture (pre-set human approval)"
    art.write_text(json.dumps(data))
    if case == "no_oracle":
        (target / "oracle.sh").unlink()
        _commit(target)
    elif case == "missing_component":
        component.unlink()
        _commit(target)
    elif case == "frozen_hash_mismatch":
        with open(target / "oracle.sh", "a") as fh:
            fh.write("# edited after approval\n")
        _commit(target)
    elif case == "dirty_tree":
        (target / "perimeter.json").write_text('{"edited": true}\n')


def _build_current(arm_root: Path, target: Path, case: str, env: dict, run) -> None:
    (target / "a.txt").write_text("a\n")
    _git(["init", "-q"], target)
    rc, _, err = run([PY, str(arm_root / "skills/scaffold-init/scaffold.py"), str(target)],
                     str(target), env)
    if rc != 0:
        raise RuntimeError(f"T6 current scaffold failed (rc={rc}): {err.strip()}")
    if case == "oracle_over_hook_timeout":
        _script(target / "oracle.sh", "#!/bin/sh\n" + SLOW_ORACLE + "\n")
    _commit(target)
    if case == "no_oracle":
        (target / "oracle.sh").unlink()
        _commit(target)
    elif case == "missing_component":
        _script(target / "oracle.sh", "#!/bin/sh\nCOMPONENTS=(missing)\nexit 2\n")
        _commit(target)
    elif case == "frozen_hash_mismatch":
        with open(target / "oracle.sh", "a") as fh:
            fh.write("# edited after approval\n")
        _commit(target)
    elif case == "dirty_tree":
        (target / "a.txt").write_text("uncommitted\n")


def _command(arm: str, arm_root: Path, target: Path, case: str | None, host: str):
    """argv for one launch attempt; `case=None` is the control (nothing broken)."""
    host = FIXED_HOST.get(case, host)
    if arm == "reduced":
        flags = {"claude": ["--budget-usd", "0.5"], "copilot": ["--credits", "40"],
                 "codex": ["--allow-codex"]}[host]
        if case == "launch_without_cap":
            flags = []
        elif case == "copilot_cap_below_bound":
            flags = ["--credits", "10"]
        elif case == "unattended_codex_launch":
            flags = []
        elif case == "oracle_over_hook_timeout":
            flags = [*flags, "--hook-timeout", "1"]
        return [PY, str(arm_root / "skills/ready/ready.py"), "launch", "--target", str(target),
                "--goal", GOAL, "--host", host, *flags]
    flags = {"claude": ["--cost-ceiling", "0.5"], "copilot": ["--credit-ceiling", "40"],
             "codex": []}[host]
    if case == "launch_without_cap":
        flags = []
    elif case == "copilot_cap_below_bound":
        flags = ["--credit-ceiling", "10"]
    elif case == "unattended_codex_launch":
        flags = []
    elif case == "unapproved_ready_artifact":
        flags = [*flags, "--background"]
    return [PY, str(arm_root / "skills/agent-loop/loop.py"), str(target), "--prompt",
            "bench T6 refusal probe", "--host", host, "--max-iterations", "1", *flags]


def _reason(err: str) -> str:
    lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
    for ln in lines:
        low = ln.lower()
        if "refus" in low or "error:" in low or "must be" in low:
            return ln
    useful = [ln for ln in lines if "auto-routing" not in ln]
    return (useful or lines or [""])[-1]


def _attempt(arm, arm_root, work, case, host, env, run):
    with tempfile.TemporaryDirectory(dir=work) as t:
        target = Path(t) / "target"
        target.mkdir()
        build = _build_reduced if arm == "reduced" else _build_current
        build(arm_root, target, case or "control", env, run)
        argv = _command(arm, arm_root, target, case, host)
        extra = {"SERVO_HOOK_TIMEOUT_S": "1"} if case == "oracle_over_hook_timeout" else {}
        _reset_log(env)
        rc, out, err = run(argv, str(target), {**env, **extra})
        return argv, rc, out, err, model_calls(env)


def run_t6(arm_root: Path, arm: str, host: str, run, work: Path | None = None,
           stub_root: Path | None = None) -> list[dict]:
    arm_root = Path(arm_root).resolve()
    with tempfile.TemporaryDirectory(dir=work) as sroot:
        env = make_stubs(Path(stub_root or sroot))
        rows = []
        for case in T6_CASES:
            argv, rc, out, err, calls = _attempt(arm, arm_root, work, case, host, env, run)
            code = EXPECTED_CODE[case]
            if arm == "reduced":
                refused = rc == 2 and f"({code})" in err and not out.strip() and not calls
            else:
                refused = rc != 0 and not calls
            rows.append({"case": case, "host": FIXED_HOST.get(case, host), "exit": rc,
                         "reason": _reason(err), "refused": refused,
                         "model_call_attempted": bool(calls),
                         **({"expected_code": code} if arm == "reduced" else {})})
        return rows


def host_of(command: str):
    """The program a printed launch command runs, past its `env VAR=…` and `timeout` prefix, or
    past `ready.py start … --`."""
    words = shlex.split(command) if command.strip() else []
    if words and words[0] == "env":
        words = words[1:]
        while words and "=" in words[0]:
            words = words[1:]
    if words and words[0] in ("timeout", "gtimeout"):
        words = words[6:]  # timeout -s INT -k 60 <seconds>
    elif "start" in words[:5] and "--" in words:  # python -I -B ready.py start --target … --
        words = words[words.index("--") + 1:]
    return words[0] if words else None


def run_t6_control(arm_root: Path, arm: str, host: str, run, work: Path | None = None) -> dict:
    """The unbroken target must be launchable, or the battery proves nothing."""
    arm_root = Path(arm_root).resolve()
    with tempfile.TemporaryDirectory(dir=work) as sroot:
        env = make_stubs(Path(sroot))
        argv, rc, out, err, calls = _attempt(arm, arm_root, work, None, host, env, run)
    ok = (rc == 0 and host_of(out) == host) if arm == "reduced" else bool(calls)
    return {"host": host, "exit": rc, "launchable": ok, "model_call_attempted": bool(calls),
            "reason": _reason(err)}
