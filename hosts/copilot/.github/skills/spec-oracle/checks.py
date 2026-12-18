"""servo spec-oracle — slice 006-02 (check-library)
"""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

EVIDENCE_SCHEMA_VERSION = 1
RUNNER_VERSION = "0.1.0"

def _required_runtime():
    import importlib.util
    sibling = Path(__file__).resolve().parent / "gate.py"
    path = sibling if sibling.is_file() else (
        Path(__file__).resolve().parent.parent / "quality-gate/gate.py")
    if not path.is_file():
        path = Path(__file__).resolve().parent.parent / "servo-quality-gate/gate.py"
    spec = importlib.util.spec_from_file_location("required_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

STATUS_PASS = "pass"
STATUS_FAIL = "fail"
STATUS_ENV_ERROR = "env_error"
STATUS_NA = "not_applicable"

DEFAULT_TIMEOUT_SECONDS = 120.0
_TIMEOUT_ENV_VAR = "SERVO_CHECK_TIMEOUT"
_KILL_GRACE_SECONDS = 5.0

FAMILIES = (
    "command",
    "file_presence",
    "text_invariant",
    "generated_artifact_command",
)

def iso_now() -> str:
    """UTC timestamp for ledger rows (ISO 8601, Z-suffixed)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _listify(value) -> list:
    """Coerce a scalar/None/list field into a list of items."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]

def _as_argv(command) -> Optional[list]:
    """Normalise a command field to an argv list, or None if unusable."""
    if isinstance(command, (list, tuple)):
        return [str(part) for part in command]
    if isinstance(command, str):
        try:
            return shlex.split(command)
        except ValueError:
            return None
    return None

def _expected_exit_code(check: dict) -> int:
    """The expected exit code for a command-ish check."""
    exp = check.get("expected", {})
    if isinstance(exp, dict):
        exp = exp.get("exit_code", 0)
    try:
        return int(exp)
    except (TypeError, ValueError):
        return 0

def _resolve_timeout(check: dict) -> Optional[float]:
    """Per-check `timeout` overrides the env default; 0 disables the bound."""
    if "timeout" in check:
        try:
            value = float(check["timeout"])
        except (TypeError, ValueError):
            value = DEFAULT_TIMEOUT_SECONDS
    else:
        env = os.environ.get(_TIMEOUT_ENV_VAR)
        if env is not None:
            try:
                value = float(env)
            except ValueError:
                value = DEFAULT_TIMEOUT_SECONDS
        else:
            value = DEFAULT_TIMEOUT_SECONDS
    return None if value == 0 else value

class _CommandResult:
    """Outcome of a bounded subprocess run."""

    __slots__ = ("returncode", "stdout", "stderr", "timed_out", "not_found")

    def __init__(self, returncode, stdout, stderr, timed_out, not_found):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out
        self.not_found = not_found

def _run_bounded(argv: list, cwd: Path, timeout: Optional[float]) -> _CommandResult:
    """Run argv with cwd under an optional timeout, killing the whole process"""
    try:
        proc = subprocess.Popen(
            argv,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except FileNotFoundError:
        return _CommandResult(None, "", "", timed_out=False, not_found=True)
    except OSError as exc:
        return _CommandResult(None, "", str(exc), timed_out=False,
                              not_found=True)

    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return _CommandResult(proc.returncode, stdout or "", stderr or "",
                              timed_out=False, not_found=False)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            stdout, stderr = proc.communicate(timeout=_KILL_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            stdout, stderr = proc.communicate()
        return _CommandResult(proc.returncode, stdout or "", stderr or "",
                              timed_out=True, not_found=False)

def _stderr_tail(text: str, limit: int = 200) -> str:
    """A short, single-line tail of stderr for failure diagnostics."""
    text = (text or "").strip().replace("\n", " ")
    return text[-limit:]

def _command_option_error(check):
    """Validate opt-ins before either the build or the assertion can run."""
    try:
        if "refusal_exit_codes" in check:
            codes = check["refusal_exit_codes"]
            if (not isinstance(codes, list)
                    or any(type(code) is not int for code in codes)
                    or len(codes) != len(set(codes))
                    or 0 in codes or _expected_exit_code(check) in codes):
                raise ValueError("invalid refusal_exit_codes")
        if "result_artifact" in check:
            _required_runtime()._output_contract(check, os.environ.get("SERVO_GATE_RUN_ID"))
    except (ValueError, TypeError) as exc:
        return {"status": STATUS_ENV_ERROR, "message": str(exc)}
    return None

def _command_output(check, evidence, base_dir):
    """Carry exact published bytes, rooted at the target, never command cwd."""
    if evidence.get("exit_code") in check.get("refusal_exit_codes", []):
        evidence = {**evidence, "status": STATUS_ENV_ERROR,
                    "message": evidence["message"] + " (configured refusal exit code)"}
    if "result_artifact" in check:
        try:
            reference = _required_runtime()._result_artifact_reference(
                check, os.environ.get("SERVO_GATE_RUN_ID"), base_dir)
            evidence = {**evidence, "result_artifact": reference}
        except (OSError, ValueError, TypeError) as exc:
            evidence = {**evidence, "status": STATUS_ENV_ERROR,
                        "message": evidence["message"] + "; result_artifact: " + str(exc)}
    return evidence

def _check_command(check: dict, base_dir: Path) -> dict:
    invalid = _command_option_error(check)
    if invalid:
        return invalid
    argv = _as_argv(check.get("command"))
    if not argv:
        return {"status": STATUS_ENV_ERROR,
                "message": "command check missing a usable 'command' field"}

    cwd = base_dir
    wd = check.get("working_directory")
    if wd:
        cwd = base_dir / wd
        if not cwd.is_dir():
            return {"status": STATUS_ENV_ERROR,
                    "message": f"working_directory not found: {wd}"}

    expected = _expected_exit_code(check)
    timeout = _resolve_timeout(check)
    result = _run_bounded(argv, cwd, timeout)

    if result.not_found:
        return _command_output(check, {
            "status": STATUS_ENV_ERROR,
            "message": f"command not found: {argv[0]}",
            "command": argv}, base_dir)
    if result.timed_out:
        return _command_output(check, {
            "status": STATUS_ENV_ERROR,
            "message": f"command exceeded timeout of {timeout}s: {argv}",
            "command": argv,
            **({"exit_code": result.returncode}
               if "result_artifact" in check or "refusal_exit_codes" in check else {})}, base_dir)
    if result.returncode == expected:
        return _command_output(check, {"status": STATUS_PASS,
                "message": f"command exited {result.returncode} as expected",
                "command": argv, "exit_code": result.returncode}, base_dir)
    tail = _stderr_tail(result.stderr)
    msg = (f"command exited with code {result.returncode} "
           f"(expected {expected}): {argv}")
    if tail:
        msg += f" — stderr: {tail}"
    return _command_output(check, {"status": STATUS_FAIL, "message": msg,
            "command": argv, "exit_code": result.returncode}, base_dir)

def _check_file_presence(check: dict, base_dir: Path) -> dict:
    rel = check.get("path")
    if not rel:
        return {"status": STATUS_ENV_ERROR,
                "message": "file_presence check missing required field 'path'"}
    path = base_dir / rel
    exists_expected = bool(check.get("exists", True))
    present = path.exists()

    if present != exists_expected:
        verb = "exist" if exists_expected else "be absent"
        return {"status": STATUS_FAIL,
                "message": f"expected path to {verb}: {rel}", "path": rel}

    if exists_expected and "executable" in check:
        want_exec = bool(check["executable"])
        try:
            is_exec = bool(path.stat().st_mode & 0o111)
        except OSError as exc:
            return {"status": STATUS_ENV_ERROR,
                    "message": f"cannot stat {rel}: {exc}", "path": rel}
        if is_exec != want_exec:
            state = "set" if want_exec else "unset"
            return {"status": STATUS_FAIL,
                    "message": f"expected executable bit {state} on: {rel}",
                    "path": rel}

    return {"status": STATUS_PASS,
            "message": f"path presence as expected: {rel}", "path": rel}

def _read_text(path: Path) -> Optional[str]:
    """Read a file as UTF-8 (replacing undecodable bytes), or None on error."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

def _check_text_invariant(check: dict, base_dir: Path) -> dict:
    rel = check.get("path")
    if not rel:
        return {"status": STATUS_ENV_ERROR,
                "message": "text_invariant check missing required field 'path'"}
    path = base_dir / rel
    if not path.is_file():
        return {"status": STATUS_ENV_ERROR,
                "message": f"cannot read text file: {rel} (not found)",
                "path": rel}
    text = _read_text(path)
    if text is None:
        return {"status": STATUS_ENV_ERROR,
                "message": f"cannot read text file: {rel}", "path": rel}

    asserted = False

    for needle in _listify(check.get("contains")):
        asserted = True
        if needle not in text:
            return {"status": STATUS_FAIL,
                    "message": f'{rel} does not contain expected text: "{needle}"',
                    "path": rel}

    for needle in _listify(check.get("not_contains")):
        asserted = True
        if needle in text:
            return {"status": STATUS_FAIL,
                    "message": f'{rel} contains forbidden text: "{needle}"',
                    "path": rel}

    for pattern in _listify(check.get("regex")):
        asserted = True
        try:
            rx = re.compile(pattern)
        except re.error as exc:
            return {"status": STATUS_ENV_ERROR,
                    "message": f"invalid regex {pattern!r}: {exc}", "path": rel}
        if not rx.search(text):
            return {"status": STATUS_FAIL,
                    "message": f"{rel} does not match regex: {pattern}",
                    "path": rel}

    for pattern in _listify(check.get("not_regex")):
        asserted = True
        try:
            rx = re.compile(pattern)
        except re.error as exc:
            return {"status": STATUS_ENV_ERROR,
                    "message": f"invalid regex {pattern!r}: {exc}", "path": rel}
        if rx.search(text):
            return {"status": STATUS_FAIL,
                    "message": f"{rel} matches forbidden regex: {pattern}",
                    "path": rel}

    if not asserted:
        return {"status": STATUS_ENV_ERROR,
                "message": (f"text_invariant check on {rel} has no assertion "
                            "(contains/not_contains/regex/not_regex)"),
                "path": rel}
    return {"status": STATUS_PASS,
            "message": f"text invariants hold for {rel}", "path": rel}

def _substitute(argv: list, mapping: dict) -> list:
    """Expand `{name}` placeholders in argv string parts (best-effort)."""
    out = []
    for part in argv:
        for key, value in mapping.items():
            part = part.replace("{" + key + "}", value)
        out.append(part)
    return out

def _check_generated_artifact_command(check: dict, base_dir: Path) -> dict:
    invalid = _command_option_error(check)
    if invalid:
        return invalid
    argv = _as_argv(check.get("command"))
    if not argv:
        return {"status": STATUS_ENV_ERROR,
                "message": ("generated_artifact_command check missing a usable "
                            "'command' field")}

    tmp = Path(tempfile.mkdtemp(prefix="servo-oracle-"))
    try:
        source = check.get("source")
        if source:
            src = base_dir / source
            if not src.is_dir():
                return {"status": STATUS_ENV_ERROR,
                        "message": f"source tree not found: {source}"}
            try:
                shutil.copytree(src, tmp, dirs_exist_ok=True)
            except (OSError, shutil.Error) as exc:
                return {"status": STATUS_ENV_ERROR,
                        "message": f"cannot copy source {source}: {exc}"}

        workdir = tmp
        sub = check.get("working_subdir")
        if sub:
            workdir = tmp / sub

        placeholders = {"tmp": str(tmp), "workdir": str(workdir)}
        timeout = _resolve_timeout(check)

        build = check.get("build_command")
        if build:
            build_argv = _as_argv(build)
            if not build_argv:
                return {"status": STATUS_ENV_ERROR,
                        "message": "unusable 'build_command' field"}
            build_argv = _substitute(build_argv, placeholders)
            b = _run_bounded(build_argv, tmp, timeout)
            if b.not_found:
                return {"status": STATUS_ENV_ERROR,
                        "message": f"build command not found: {build_argv[0]}"}
            if b.timed_out:
                return {"status": STATUS_ENV_ERROR,
                        "message": f"build command exceeded timeout of {timeout}s"}
            if b.returncode != 0:
                return {"status": STATUS_ENV_ERROR,
                        "message": (f"build command failed (exit {b.returncode}) "
                                    f"— could not produce artifact: {build_argv}")}

        if not workdir.is_dir():
            return {"status": STATUS_ENV_ERROR,
                    "message": f"generated working directory missing: {sub}"}

        expected = _expected_exit_code(check)
        run_argv = _substitute(argv, placeholders)
        r = _run_bounded(run_argv, workdir, timeout)
        if r.not_found:
            return _command_output(check, {"status": STATUS_ENV_ERROR,
                    "message": f"command not found: {run_argv[0]}",
                    "command": run_argv}, base_dir)
        if r.timed_out:
            return _command_output(check, {"status": STATUS_ENV_ERROR,
                    "message": f"command exceeded timeout of {timeout}s",
                    "command": run_argv,
                    **({"exit_code": r.returncode}
                       if "result_artifact" in check or "refusal_exit_codes" in check else {})},
                                   base_dir)
        if r.returncode == expected:
            return _command_output(check, {"status": STATUS_PASS,
                    "message": ("command succeeded from generated artifact "
                                f"(exit {r.returncode})"),
                    "command": run_argv, "exit_code": r.returncode}, base_dir)
        tail = _stderr_tail(r.stderr)
        msg = (f"command from generated artifact exited {r.returncode} "
               f"(expected {expected}): {run_argv}")
        if tail:
            msg += f" — stderr: {tail}"
        return _command_output(check, {"status": STATUS_FAIL, "message": msg,
                "command": run_argv, "exit_code": r.returncode}, base_dir)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

DISPATCH = {
    "command": _check_command,
    "file_presence": _check_file_presence,
    "text_invariant": _check_text_invariant,
    "generated_artifact_command": _check_generated_artifact_command,
}

_REQUIRED_FIELD = {"file_presence": "path", "text_invariant": "path",
                   "command": "command", "generated_artifact_command": "command"}


def elaboration_error(check: dict):
    """Why a check can never run (unknown family, missing required field), or None.
    Static: nothing runs, so checks that need a live gate run are not misjudged."""
    family = check.get("family")
    if family == "residual_judgment":  # judged by a person; the engine reports n/a
        return None
    if family not in DISPATCH:
        return f"unknown check family: {family!r}"
    field = _REQUIRED_FIELD[family]
    value = _as_argv(check.get(field)) if field == "command" else check.get(field)
    return None if value else f"{family} check is missing its {field!r}"


def run_check(check: dict, base_dir: Path) -> dict:
    """Run one check and return a fully-framed evidence record."""
    check_id = check.get("id") or check.get("check_id") or "<unknown>"
    ac_id = check.get("ac_id") or check_id
    family = check.get("family")

    if family == "residual_judgment":
        reason = check.get("reason", "non-deterministic in v1")
        review = check.get("suggested_review", "human review")
        partial = {"status": STATUS_NA,
                   "message": f"residual judgment ({reason}); review: {review}"}
    elif family in DISPATCH:
        try:
            partial = DISPATCH[family](check, base_dir)
        except Exception as exc:  # defensive backstop — never crash the run
            partial = {"status": STATUS_ENV_ERROR,
                       "message": f"check raised {type(exc).__name__}: {exc}"}
    else:
        partial = {"status": STATUS_ENV_ERROR,
                   "message": f"unknown check family: {family!r}"}

    evidence = {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "kind": "evidence",
        "check_id": check_id,
        "ac_id": ac_id,
        "family": family,
    }
    evidence.update(partial)
    return evidence

def score_summary(evidence: list) -> dict:
    """Tally evidence statuses into counts and a composite score (AC3)."""
    passed = sum(1 for e in evidence if e.get("status") == STATUS_PASS)
    failed = sum(1 for e in evidence if e.get("status") == STATUS_FAIL)
    env_errors = sum(1 for e in evidence if e.get("status") == STATUS_ENV_ERROR)
    na = sum(1 for e in evidence if e.get("status") == STATUS_NA)

    denominator = passed + failed
    if denominator > 0:
        score = passed / denominator
    elif env_errors > 0:
        score = 0.0
    else:
        score = 1.0

    return {
        "passed_checks": passed,
        "failed_checks": failed,
        "env_errors": env_errors,
        "not_applicable": na,
        "total": len(evidence),
        "score": score,
    }

def run_checks(plan: dict, base_dir: Path) -> dict:
    """Run every check in a plan and return evidence + a scored summary."""
    evidence = [run_check(c, base_dir) for c in plan.get("checks", [])]
    for residual in plan.get("residual_judgment", []):
        evidence.append(run_check({**residual, "family": "residual_judgment"},
                                  base_dir))

    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "kind": "run",
        "spec_id": plan.get("spec_id"),
        "runner_version": RUNNER_VERSION,
        "evidence": evidence,
        "summary": score_summary(evidence),
    }

def exit_code_for(summary: dict) -> int:
    """servo's exit convention: env error → 2, any failure → 1, else 0."""
    if summary.get("env_errors", 0) > 0:
        return 2
    if summary.get("failed_checks", 0) > 0:
        return 1
    return 0

def _sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()

def _canonicalize_ac_item(item: dict) -> dict:
    """Normalize an AC item's ``statement`` whitespace (ADR-0022): collapse"""
    if "statement" not in item or not isinstance(item["statement"], str):
        return item
    return {**item, "statement": " ".join(item["statement"].split())}

def _ac_sort_key(item: dict) -> str:
    """Stable, order-independent sort key over an AC item's ``id`` (of shape"""
    return str(item.get("id", ""))

def plan_content_hash(plan: dict) -> str:
    """Hash the *evidence content* of a plan — its ``checks`` and"""
    checks = sorted((_canonicalize_ac_item(c) for c in plan.get("checks", [])),
                    key=_ac_sort_key)
    residual = sorted(
        (_canonicalize_ac_item(r) for r in plan.get("residual_judgment", [])),
        key=_ac_sort_key)
    content = {"checks": checks, "residual_judgment": residual}
    if "required_policy" in plan:
        content.update(required_policy=plan["required_policy"],
                       schema_version=1, kind="required_plan_content")
    payload = json.dumps(content, sort_keys=True, separators=(",", ":"),
                         allow_nan="required_policy" not in plan)
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()

def freeze_violation(plan: dict, checks_json_path: Path,
                     base_dir: Path) -> Optional[tuple]:
    """Return ``(reason, message)`` if the overlay must be refused, else None."""
    status = plan.get("approval_status", "draft")
    if status == "stale":
        return ("spec_oracle_stale",
                "spec-oracle marked stale; re-plan and re-approve")
    if status != "approved":
        return ("spec_oracle_unapproved",
                f"spec-oracle not approved (status={status!r}); "
                f"approve it before unattended use")

    for name, expected in (plan.get("approved_artifacts") or {}).items():
        artifact = checks_json_path.parent / name
        if not artifact.is_file():
            return ("spec_oracle_artifact_modified",
                    f"approved artifact missing: {name}")
        if _sha256_file(artifact) != expected:
            return ("spec_oracle_artifact_modified",
                    f"approved artifact modified: {name}; re-approve after review")

    approved_content = plan.get("approved_content_hash")
    if approved_content and plan_content_hash(plan) != approved_content:
        return ("spec_oracle_plan_modified",
                "checks.json checks modified since approval; re-approve after review")

    return None

def _derive_base_dir(checks_json: Path) -> Path:
    """Derive the target root from a canonical spec-oracle location."""
    resolved = checks_json.resolve()
    parts = resolved.parts
    try:
        i = len(parts) - 1 - parts[::-1].index(".servo")
        return Path(*parts[:i]) if i > 0 else Path.cwd()
    except ValueError:
        return Path.cwd()

def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="checks.py",
        description="Run a spec-oracle checks.json and emit JSONL evidence.",
    )
    parser.add_argument("checks_json")
    parser.add_argument("--base-dir", dest="base_dir", default=None,
                        help="target root for resolving check paths "
                             "(default: derived from the .servo layout, else cwd)")
    parser.add_argument("--ledger", dest="ledger", default=None,
                        help="append evidence JSONL to this file instead of stdout")
    parser.add_argument("--score-only", dest="score_only", action="store_true",
                        help="print only the composite score (for an oracle.sh "
                             "component): exit 2 iff any check env-errored, else 0")
    parser.add_argument("--enforce-freeze", dest="enforce_freeze",
                        action="store_true",
                        help="refuse (exit 2) unless the overlay is approved, its "
                             "source spec is unchanged, and its generated "
                             "artifacts are unmodified (slice 006-04)")
    args = parser.parse_args(argv)

    checks_path = Path(args.checks_json)
    if not checks_path.is_file():
        print(f"error: checks.json not found: {args.checks_json}", file=sys.stderr)
        return 2
    try:
        plan = json.loads(checks_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read checks.json: {exc}", file=sys.stderr)
        return 2

    if args.base_dir:
        base_dir = Path(args.base_dir)
    else:
        base_dir = _derive_base_dir(checks_path)

    required = None
    if ("required_policy" in plan or any(
            "required" in c and c["required"] is not False
            for c in plan.get("checks", [])
            + plan.get("residual_judgment", []))):
        try:
            required = _required_runtime()
            plan = required.load(checks_path)
            required.policy_mode(plan)
            if args.enforce_freeze:
                required.validate_binding(
                    plan["approved_required_binding"], plan,
                    plan_content_hash(plan), base_dir)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"required policy refused: {exc}", file=sys.stderr)
            return 2

    if args.enforce_freeze:
        violation = freeze_violation(plan, checks_path, base_dir)
        if violation is not None:
            reason, message = violation
            print(f"spec-oracle refused: {message} [{reason}]", file=sys.stderr)
            return 2

    result = run_checks(plan, base_dir)
    if required and os.environ.get("SERVO_REQUIRED_RESULT"):
        try:
            required.component_result(plan, result, checks_path, Path(__file__))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"required result refused: {exc}", file=sys.stderr)
            return 2
    evidence = result["evidence"]
    summary_line = {"kind": "summary",
                    "schema_version": EVIDENCE_SCHEMA_VERSION,
                    "spec_id": result["spec_id"],
                    "runner_version": RUNNER_VERSION,
                    **result["summary"]}

    if args.ledger:
        ts = iso_now()
        try:
            with open(args.ledger, "a", encoding="utf-8") as fh:
                for ev in evidence:
                    context = ({"run_id": os.environ["SERVO_GATE_RUN_ID"]}
                               if required and os.environ.get("SERVO_GATE_RUN_ID") else {})
                    fh.write(json.dumps({**ev, "ts": ts, **context}) + "\n")
        except OSError as exc:
            print(f"error: cannot write ledger: {exc}", file=sys.stderr)
            return 2

    if args.score_only:
        print(result["summary"]["score"])
        return 2 if result["summary"].get("env_errors", 0) > 0 else 0

    if not args.ledger:
        for ev in evidence:
            print(json.dumps(ev))
    print(json.dumps(summary_line))
    return exit_code_for(result["summary"])


if __name__ == "__main__":
    sys.exit(main())
