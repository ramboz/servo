"""
servo quality-gate — slices 002-01 + 002-02 + 002-03 + 002-04

Runtime wrapper around the scaffolded `<target>/oracle.sh`. Locates the oracle,
runs it via subprocess (with a bounded timeout — see slice 002-04), parses its
`composite=X threshold=Y` summary, and emits a normalized line (default) or
one-line JSON (`--json`). Closed 0/1/2 exit contract per ADR-0002 (unexpected
oracle exits remap to 2 with a structured reason). Refuses to run against a
target that lacks `.servo/install.json` (spec 001's manifest — see slice
002-03).

Usage:
    python3 gate.py <target>                 # invoke: structured summary
    python3 gate.py <target> --json          # invoke: one-line JSON payload
    python3 gate.py <target> --verbose       # invoke: + re-emit oracle output
    python3 gate.py <target> --timeout 60    # invoke: bound at 60s (0 = disable)
    python3 gate.py <target> --usd-budget-context  # bounded caller: refuse unpriced
    python3 gate.py audit <target>           # audit: human summary of install.json
    python3 gate.py audit <target> --json    # audit: install.json verbatim

Reads SERVO_GATE_TIMEOUT env var as the default timeout when no `--timeout`
flag is supplied. The flag wins on conflict (clarify Q2 + slice 002-04 DoR).

    python3 gate.py oracle                   # required-policy driver (run from `.servo/gate.py`)

This module also carries the required-policy veto runtime (ADR-0044) and the
consumer read of the installed overall gate authority; both were folded in
the former required-runtime and consumer modules.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from types import ModuleType
from typing import Optional

# JSON output schema version per ADR-0002. Bump on any field rename, type
# change, or semantic shift; pure additive changes MAY keep version=1.
SCHEMA_VERSION = 1

# Closed exit-code contract per ADR-0002.
EXIT_PASS = 0
EXIT_BELOW_THRESHOLD = 1
EXIT_ENV_ERROR = 2
ALLOWED_ORACLE_EXIT_CODES = frozenset({0, 1, 2})

STATUS_PASS = "pass"
STATUS_BELOW_THRESHOLD = "below_threshold"
STATUS_ENV_ERROR = "env_error"

# Oracle stdout format from templates/oracle.sh.template:
#   printf 'oracle: composite=%s threshold=%s\n' "$composite" "$THRESHOLD"
_ORACLE_SUMMARY_RE = re.compile(
    r"oracle:\s+composite=(\S+)\s+threshold=(\S+)"
)

# Oracle stderr format on missing-components path:
#   echo "oracle: missing components: ${missing[*]}" >&2
_ORACLE_MISSING_RE = re.compile(
    r"oracle:\s+missing components:\s+(.+?)\s*$",
    re.MULTILINE,
)

# Oracle.sh `COMPONENTS=( ... )` entries are quoted `"name:weight"` pairs.
# Used by `audit` to enrich the component list with weights (best-effort).
_ORACLE_COMPONENT_ENTRY_RE = re.compile(
    r'"([A-Za-z_][A-Za-z0-9_-]*):([0-9.]+)"'
)

# Required manifest keys per spec 001-03 schema. Other keys (`servo_version`,
# `timestamp`, `signals`) are loaded if present but not required by the gate.
_MANIFEST_REQUIRED_KEYS = ("installed_tier", "components")

# Slice 002-04: default timeout for oracle invocation, in seconds. Five
# minutes — long enough for real test suites, short enough that a wedged
# subprocess is caught well before the architecture.md cost ceiling.
DEFAULT_TIMEOUT_SECONDS = 300

# Grace period between SIGTERM and SIGKILL when killing a timed-out oracle.
_KILL_GRACE_SECONDS = 5

# Env var that overrides the default timeout when `--timeout` is not supplied.
# `--timeout 0` (or `SERVO_GATE_TIMEOUT=0`) disables the timeout entirely
# (clarify Q2: 0 means "no bound").
_TIMEOUT_ENV_VAR = "SERVO_GATE_TIMEOUT"


def _parse_oracle_summary(stdout: str) -> tuple[Optional[float], Optional[float]]:
    match = _ORACLE_SUMMARY_RE.search(stdout)
    if not match:
        return None, None
    try:
        composite = float(match.group(1))
        threshold = float(match.group(2))
    except ValueError:
        return None, None
    return composite, threshold


def _parse_missing_components(stderr: str) -> list[str]:
    match = _ORACLE_MISSING_RE.search(stderr)
    if not match:
        return []
    # Oracle joins missing component names with whitespace; split on any whitespace.
    return match.group(1).split()


def _parse_component_weights(oracle_path: Path) -> dict[str, float]:
    """Best-effort parse of oracle.sh's COMPONENTS array for name:weight pairs.

    Audit uses this to enrich the human-readable component list with weights;
    the manifest only carries component names. Falls back to an empty dict
    silently — audit text mode will then omit weights for unknown components.
    Coupling deferred to refinement-todo: a future manifest extension could
    carry weights directly and obsolete this parser.
    """
    if not oracle_path.exists():
        return {}
    try:
        text = oracle_path.read_text()
    except OSError:
        return {}
    block_match = re.search(r"COMPONENTS=\((.*?)\)", text, re.DOTALL)
    if not block_match:
        return {}
    weights: dict[str, float] = {}
    for entry_match in _ORACLE_COMPONENT_ENTRY_RE.finditer(block_match.group(1)):
        name, weight = entry_match.groups()
        try:
            weights[name] = float(weight)
        except ValueError:
            continue
    return weights


def _load_manifest(target: Path) -> dict:
    """Load and validate `<target>/.servo/install.json`.

    Raises:
      FileNotFoundError — manifest absent
      ValueError        — invalid JSON or wrong top-level type
      KeyError(name)    — required key missing (`installed_tier` or `components`)
    """
    manifest_path = target / ".servo" / "install.json"
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    try:
        raw = manifest_path.read_text()
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc.msg} (line {exc.lineno})") from exc
    if not isinstance(data, dict):
        raise ValueError("manifest must be a JSON object")
    for key in _MANIFEST_REQUIRED_KEYS:
        if key not in data:
            raise KeyError(key)
    return data


def _resolve_timeout(flag_value: Optional[float]) -> Optional[float]:
    """Pick the effective timeout in seconds. Returns None for unbounded.

    Precedence: `--timeout` flag → `SERVO_GATE_TIMEOUT` env var → default.
    `0` (from either source) disables the timeout (clarify Q2: 0 = no bound).
    A malformed env var falls back to the default.
    """
    if flag_value is not None:
        return None if flag_value == 0 else flag_value
    env_value = os.environ.get(_TIMEOUT_ENV_VAR)
    if env_value is not None:
        try:
            parsed = float(env_value)
        except ValueError:
            sys.stderr.write(
                f"gate: ignoring malformed {_TIMEOUT_ENV_VAR}={env_value!r}; "
                f"using default {DEFAULT_TIMEOUT_SECONDS}s\n"
            )
            return float(DEFAULT_TIMEOUT_SECONDS)
        return None if parsed == 0 else parsed
    return float(DEFAULT_TIMEOUT_SECONDS)


def _run_oracle_bounded(
    oracle: Path, target: Path, timeout_seconds: Optional[float], *, env=None, argv=None
) -> tuple[str, str, int, bool]:
    """Invoke oracle.sh under an optional timeout.

    Returns `(stdout, stderr, returncode, timed_out)`. On timeout:
      1. SIGTERM the oracle's process group (covers any backgrounded children).
      2. Wait up to `_KILL_GRACE_SECONDS` for graceful exit.
      3. SIGKILL the process group if still alive.
    """
    proc = subprocess.Popen(
        argv or [str(oracle)],
        cwd=str(target),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        # New session → child is its own process-group leader; killpg targets
        # the whole tree (oracle + any backgrounded subprocesses spawned by
        # components like `pytest &`).
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        return stdout or "", stderr or "", proc.returncode, False
    except subprocess.TimeoutExpired:
        # Phase 1: SIGTERM the whole process group.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            stdout, stderr = proc.communicate(timeout=_KILL_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            # Phase 2: SIGKILL the whole process group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            stdout, stderr = proc.communicate()
        # On timeout, the caller (run_gate) emits EXIT_ENV_ERROR unconditionally;
        # the actual oracle returncode is not surfaced. Return what the OS
        # reports so the field is always populated even though it's unused.
        rc = proc.returncode if proc.returncode is not None else -1
        return stdout or "", stderr or "", rc, True


def _check_manifest(
    target: Path, *, json_mode: bool, verbose: bool, usd_budget_context: bool = False,
) -> tuple[int, Optional[dict]]:
    """Check manifest precondition. Returns (exit_code, manifest_or_none)."""
    manifest_path = target / ".servo" / "install.json"

    def accounting_invalid(detail: str) -> tuple[int, Optional[dict]]:
        return (
            _refuse(
                f"cannot establish USD accounting from unpriced_components in "
                f".servo/install.json at {manifest_path}: {detail}; repair installation "
                f"registration before bounded execution (ADR-0041)",
                reason="unpriced_components_invalid", json_mode=json_mode, verbose=verbose,
            ),
            None,
        )

    try:
        manifest = _load_manifest(target)
    except FileNotFoundError:
        return (
            _refuse(
                f".servo/install.json not found at {manifest_path}; "
                f"run /servo-v1:init first",
                reason="manifest_missing",
                json_mode=json_mode,
                verbose=verbose,
            ),
            None,
        )
    except ValueError as exc:
        if usd_budget_context:
            return accounting_invalid(f"manifest malformed: {exc}")
        return (
            _refuse(
                f"manifest at {manifest_path} is malformed: {exc}",
                reason="manifest_malformed",
                json_mode=json_mode,
                verbose=verbose,
            ),
            None,
        )
    except KeyError as exc:
        missing_key = exc.args[0]
        if usd_budget_context:
            return accounting_invalid(f"manifest missing required key: {missing_key}")
        return (
            _refuse(
                f"manifest at {manifest_path} missing required key: "
                f"'{missing_key}'",
                reason="manifest_invalid_key",
                json_mode=json_mode,
                verbose=verbose,
            ),
            None,
        )
    except OSError as exc:
        if not usd_budget_context:
            raise  # Preserve standalone behavior; only opted-in callers enforce accounting.
        return accounting_invalid(f"manifest unreadable: {exc}")

    # Use the already-loaded manifest, not another parser or skill dependency:
    # the vendored helper must remain self-contained in Goal/Routine clones.
    # Standalone attended scoring deliberately does not enforce this marker.
    if usd_budget_context and "unpriced_components" in manifest:
        marker = manifest["unpriced_components"]
        if (
            not isinstance(marker, list)
            or any(not isinstance(name, str) or not name.strip() for name in marker)
            or len(set(marker)) != len(marker)
        ):
            return accounting_invalid("marker must be a unique list of nonempty component names")
        components = manifest["components"]
        if (
            not isinstance(components, list)
            or any(not isinstance(name, str) or not name.strip() for name in components)
            or not set(marker).issubset(components)
        ):
            return accounting_invalid("marker names must belong to the registered components list")
        if marker:
            return (
                _refuse(
                    f"USD-bounded oracle refused: unpriced_components in "
                    f".servo/install.json at {manifest_path}: {', '.join(marker)}. "
                    f"Native oracle USD spend is unknown. Use standalone attended "
                    f"quality-gate/scoring without --usd-budget-context, or reinstall "
                    f"these components with a priced provider (ADR-0041).",
                    reason="unpriced_oracle_components", json_mode=json_mode, verbose=verbose,
                ),
                None,
            )
    return 0, manifest


def _format_float(value: Optional[float]) -> str:
    if value is None:
        return "null"
    # Drop trailing zeros (0.7000 → 0.7) but preserve "0.0" / "1.0".
    text = f"{value:g}"
    if "." not in text and "e" not in text:
        text = f"{value:.1f}"
    return text


def _emit_summary(
    *,
    exit_code: int,
    status: str,
    composite: Optional[float],
    threshold: Optional[float],
    missing: list[str],
    reason: Optional[str],
    code: Optional[int],
    timeout_seconds: Optional[float] = None,
    raw_stdout: str,
    raw_stderr: str,
    json_mode: bool,
    verbose: bool,
    not_scored: Optional[list] = None,
) -> None:
    """Emit the gate's structured summary on stdout, plus optional raw passthrough.
    `not_scored`: the spec-oracles a CI run left out (bug 018), listed when the run could."""
    if json_mode:
        payload: dict = {
            "schema_version": SCHEMA_VERSION,
            "exit_code": exit_code,
            "status": status,
            "composite": composite,
            "threshold": threshold,
            "missing": missing,
        }
        if reason is not None:
            payload["reason"] = reason
        if code is not None:
            payload["code"] = code
        if timeout_seconds is not None:
            # Named to match the `--timeout` flag and SERVO_GATE_TIMEOUT env
            # var. Conveys "the timeout budget that fired", not actual wall
            # elapsed (those can diverge by up to the SIGTERM→SIGKILL grace).
            payload["timeout_seconds"] = timeout_seconds
        if not_scored is not None:
            payload["not_scored"] = not_scored
        if verbose:
            payload["raw"] = {"stdout": raw_stdout, "stderr": raw_stderr}
        sys.stdout.write(json.dumps(payload) + "\n")
    else:
        parts = [
            "gate:",
            f"composite={_format_float(composite)}",
            f"threshold={_format_float(threshold)}",
            f"status={status}",
            f"exit={exit_code}",
        ]
        if missing:
            parts.append(f"missing={','.join(missing)}")
        if reason is not None:
            parts.append(f"reason={reason}")
        if code is not None:
            parts.append(f"code={code}")
        if timeout_seconds is not None:
            parts.append(f"timeout={_format_float(timeout_seconds)}s")
        if not_scored:
            parts.append(f"not_scored={','.join(not_scored)}")
        sys.stdout.write(" ".join(parts) + "\n")
        if verbose:
            if raw_stdout:
                sys.stdout.write(raw_stdout)
                if not raw_stdout.endswith("\n"):
                    sys.stdout.write("\n")
            if raw_stderr:
                sys.stderr.write(raw_stderr)
                if not raw_stderr.endswith("\n"):
                    sys.stderr.write("\n")


def _refuse(
    message: str,
    *,
    reason: str,
    json_mode: bool,
    verbose: bool,
) -> int:
    """Print a human-readable stderr message and emit a structured env_error summary."""
    sys.stderr.write(f"gate: {message}\n")
    _emit_summary(
        exit_code=EXIT_ENV_ERROR,
        status=STATUS_ENV_ERROR,
        composite=None,
        threshold=None,
        missing=[],
        reason=reason,
        code=None,
        raw_stdout="",
        raw_stderr="",
        json_mode=json_mode,
        verbose=verbose,
    )
    return EXIT_ENV_ERROR


# Bug 018: the CI job scores only the spec-oracles of slices that are `done`. A pull request
# that adds the oracle of a `ready` slice scores a feature that does not exist yet; the slice's
# own pull request marks it `done` and is held to it. The Stop hook passes no flag and scores
# every component. The gate tells its required driver through this variable.
ONLY_DONE_ENV = "SERVO_GATE_ONLY_DONE"
# jig's statuses before `done`. Any other value, a typo included, is scored.
PENDING_STATUSES = ("draft", "ready")
_SEED_BLOCK_RE = re.compile(r"^# SEED:start ([^\n]+)\n(.*?)^# SEED:end \1$", re.S | re.M)
# A jig slice's frontmatter and its `status:`, as spec-oracle reads them (oracle_overlay.py, bug
# 014): a plan's `source_hash` leaves the status out, so a slice may move from `ready` to `done`.
_SPEC_FRONTMATTER_RE = re.compile(
    rb"\A---[ \t]*\r?\n((?:(?:[\w-]+:|- |#|[ \t]+(?!\d+[.)])\S)[^\r\n]*\r?\n)*?)---[ \t]*\r?$",
    re.M)
_SPEC_STATUS_RE = re.compile(rb"^status:([^\r\n]*)", re.M)


def _status_lines(source: bytes) -> list:
    front = _SPEC_FRONTMATTER_RE.match(source)
    return list(_SPEC_STATUS_RE.finditer(source, *front.span(1))) if front else []


def _with_status(source: bytes, value: bytes) -> bytes:
    lines = _status_lines(source)
    if len(lines) != 1:
        return source
    return source[:lines[0].start()] + b"status:" + value + source[lines[0].end():]


def _same_spec(source: bytes, planned_hash) -> bool:
    """oracle_overlay._same_spec: the spec is what was planned, whatever its status."""
    sha = lambda data: "sha256:" + hashlib.sha256(data).hexdigest()  # noqa: E731
    return planned_hash in (sha(_with_status(source, b"")), sha(source), *(
        sha(_with_status(source, b" " + status)) for status in (b"draft", b"ready", b"done")))


def slice_status(target: Path, source, planned_hash) -> Optional[str]:
    """The frontmatter `status:` of the spec at `source`, only when the spec is the one its
    spec-oracle was planned from; else None, and the spec-oracle is scored."""
    try:
        if not isinstance(source, str) or not source or not isinstance(planned_hash, str):
            return None
        path = (target / source).resolve()
        if not path.is_relative_to(target.resolve()):
            return None
        data = path.read_bytes()
    except (OSError, ValueError):
        return None
    lines = _status_lines(data)
    if len(lines) != 1 or not _same_spec(data, planned_hash):
        return None
    value = lines[0][1].decode("utf-8", "replace").split("#", 1)[0].strip().strip("\"'").strip()
    return value or None


def _listed_components(text: str) -> Optional[list]:
    """The names in oracle.sh's COMPONENTS, or None unless the one literal block is all that
    sets it: a `+=`, a `declare`, an entry with a variable in it, could add a component that
    no CI run may leave unscored (third review)."""
    try:
        names = [n for n, _ in quality_components(text)]
    except ValueError:
        return None
    code = _SEED_BLOCK_RE.sub("", text)
    code = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
    for use in re.finditer(r"COMPONENTS", code):
        before = code[max(0, use.start() - 2):use.start()]
        if before.endswith("{") or before == "{#":
            continue  # a read: "${COMPONENTS[@]}", "${#COMPONENTS[@]}"
        line_start = code.rfind("\n", 0, use.start()) + 1
        if line_start == use.start() and code.startswith("COMPONENTS=(", use.start()):
            continue
        return None
    if len(re.findall(r"(?m)^COMPONENTS=\(", code)) != 1:
        return None
    return names


def pending_components(target: Path, text: str, policy=None) -> list:
    """`(component, spec path, status)` for each spec-oracle in `text` whose slice is `draft` or
    `ready`. A required component's spec is the one its installed policy pins;
    another's is its plan's. A spec that is not the one planned, has no single status, or cannot
    be read, is scored."""
    listed = _listed_components(text)
    if listed is None:
        return []
    blocks = [(b[1].strip(), b[2]) for b in _SEED_BLOCK_RE.finditer(text)]
    seen = [name for name, _ in blocks]
    pinned = {e["component"]: e["source_identity"] for e in (policy or {}).get("components", [])}
    pending = []
    for name, body in blocks:
        if not name.startswith("spec_oracle_") or name not in listed or seen.count(name) != 1:
            continue
        if name in pinned:
            source, planned = pinned[name].get("path"), pinned[name].get("hash")
        else:
            # The plan the generated fragment passes to the engine, for this component's id.
            plans = re.findall(r'(?m)^[ \t]+"([^"\n]*)/checks\.json" \\$', body)
            try:
                data = json.loads((target / plans[0] / "checks.json").read_text())
                spec_id = data["spec_id"]
                if (len(plans) != 1 or not isinstance(spec_id, str) or name != "spec_oracle_"
                        + re.sub(r"[^0-9A-Za-z]+", "_", spec_id).strip("_")):
                    continue
                source, planned = data.get("source_spec_path"), data.get("source_hash")
            except (OSError, ValueError, TypeError, KeyError, IndexError):
                continue
        status = slice_status(target, source, planned)
        if status is not None and status.lower() in PENDING_STATUSES:
            pending.append((name, source, status))
    return pending


def _say_pending(pending: list) -> None:
    for name, spec, status in pending:
        sys.stderr.write(f"gate: not scored: {name} ({spec} is `{status}`, not `done`)\n")
    if pending:
        sys.stderr.write(
            "gate: this CI run does not score the spec-oracles of slices marked `draft` or "
            "`ready`; every other component is scored. A slice that is built but marked so, or "
            "moved back from `done`, is NOT held to its checks here: check the status lines this "
            "pull request changes. The Stop hook scores every component.\n")


def _say_unsure(text: str) -> None:
    """Why a CI run leaves nothing out: the gate cannot tell the components apart for sure."""
    if _listed_components(text) is None:
        sys.stderr.write("gate: this oracle.sh sets COMPONENTS other than in one literal "
                         "block, so this CI run scores every component\n")


_DRIVER_START_RE = re.compile(r'(?m)^weighted_sum="0"$')

# The template's driver, from where it starts (templates/oracle.sh.template; a test compares
# them). A CI run trims COMPONENTS only when oracle.sh ends with exactly this: nothing after the
# empty-set check could then add a component (fifth review, bug 018).
TEMPLATE_DRIVER = r'''weighted_sum="0"
total_weight="0"
missing=()

if [ "${#COMPONENTS[@]}" -eq 1 ]; then
  # Single component: no weight has anything to average against, so skip
  # the weighted-sum/total-weight bookkeeping entirely and compare the one
  # score straight to THRESHOLD (AC #1 — a human can read this top to
  # bottom without mentally executing an awk weighted-average).
  entry="${COMPONENTS[0]}"
  name="${entry%%:*}"
  if score="$("score_${name}")"; then
    composite="$(awk -v c="$score" 'BEGIN { printf "%.4f", c+0 }')"
  else
    rc=$?
    if [ "$rc" -eq 2 ]; then
      echo "oracle: missing components: ${name}" >&2
      exit 2
    else
      echo "oracle: score_${name} returned rc=${rc}" >&2
      exit 2
    fi
  fi
else
  for entry in "${COMPONENTS[@]:+${COMPONENTS[@]}}"; do
    name="${entry%%:*}"
    weight="${entry##*:}"
    if score="$("score_${name}")"; then
      weighted_sum="$(awk -v s="$weighted_sum" -v c="$score" -v w="$weight" \
        'BEGIN { printf "%.6f", s + c*w }')"
      total_weight="$(awk -v t="$total_weight" -v w="$weight" \
        'BEGIN { printf "%.6f", t + w }')"
    else
      rc=$?
      if [ "$rc" -eq 2 ]; then
        missing+=("$name")
      else
        echo "oracle: score_${name} returned rc=${rc}" >&2
        exit 2
      fi
    fi
  done

  if [ "${#missing[@]}" -gt 0 ]; then
    echo "oracle: missing components: ${missing[*]}" >&2
    exit 2
  fi

  if awk -v t="$total_weight" 'BEGIN { exit !(t+0 == 0) }'; then
    echo "oracle: {{NO_COMPONENTS_MESSAGE}}" >&2
    exit 2
  fi

  composite="$(awk -v s="$weighted_sum" -v t="$total_weight" \
    'BEGIN { printf "%.4f", s/t }')"
fi

printf 'oracle: composite=%s threshold=%s\n' "$composite" "$THRESHOLD"

awk -v c="$composite" -v t="$THRESHOLD" 'BEGIN { exit !(c+0 >= t+0) }'
'''


def _without_components(text: str, names: list, nonce: str) -> Optional[str]:
    """oracle.sh with these `"name:weight"` entries left out of COMPONENTS, or None. It still
    runs whole: whatever else registers a component does, and only when none is left does it
    say so, by this run's `nonce`, instead of failing on an empty set."""
    block = re.search(r"^COMPONENTS=\((.*?)^\)", text, re.S | re.M)
    if not block or len(_DRIVER_START_RE.findall(_SEED_BLOCK_RE.sub("", text))) != 1:
        return None
    inner, count = block[1], 0
    for name in names:
        inner, n = re.subn(r'^[ \t]*"' + re.escape(name) + r':[^"\n]*"[ \t]*\n', "", inner,
                           flags=re.M)
        count += n
    if count != len(names):
        return None
    text = text[:block.start(1)] + inner + text[block.end(1):]
    starts = [m for m in _DRIVER_START_RE.finditer(text)
              if not any(b.start() <= m.start() < b.end() for b in _SEED_BLOCK_RE.finditer(text))]
    at = starts[0].start()
    driver = re.sub(r'echo "oracle: [^"$\n]*" >&2', 'echo "oracle: {{NO_COMPONENTS_MESSAGE}}" >&2',
                    text[at:], count=1)
    if driver.rstrip() != TEMPLATE_DRIVER.rstrip():
        return None
    guard = ('if [ "${#COMPONENTS[@]}" -eq 0 ]; then\n'
             f'  echo "oracle: nothing scored {nonce}"\n  exit 0\nfi\n')
    return text[:at] + guard + text[at:]


def run_gate(
    target: Path,
    *,
    json_mode: bool = False,
    verbose: bool = False,
    timeout_seconds: Optional[float] = None,
    usd_budget_context: bool = False,
    only_done: bool = False,
) -> int:
    """Invoke `<target>/oracle.sh`, parse its output, emit a structured summary. With
    `only_done` (the CI job, bug 018), leave out the spec-oracles of slices not `done`."""
    if not target.exists():
        return _refuse(
            f"target does not exist: {target}",
            reason="target_missing", json_mode=json_mode, verbose=verbose,
        )
    if not target.is_dir():
        return _refuse(
            f"target is not a directory: {target}",
            reason="target_not_directory", json_mode=json_mode, verbose=verbose,
        )

    # No producer-name dispatch and no result lookup outside this invocation's
    # directory.
    try:
        required_enabled = enabled(target)
    except OSError:
        required_enabled = False
    if required_enabled:
        # Reuse, rather than bypass, the existing accounting/manifest guard.
        # Translate its refusal into the enabled v2 carrier.
        import io
        from contextlib import redirect_stdout
        output = io.StringIO()
        with redirect_stdout(output):
            rc, _ = _check_manifest(
                target, json_mode=True, verbose=False,
                usd_budget_context=usd_budget_context)
        preflight = json.loads(output.getvalue())["reason"] if rc else None
        return run_required_gate(target, _run_oracle_bounded, timeout_seconds,
                                 json_mode, verbose, preflight_error=preflight,
                                 only_done=only_done)

    # Manifest precondition (002-03): refuse if not a servo-scaffolded install.
    rc, _manifest = _check_manifest(
        target, json_mode=json_mode, verbose=verbose, usd_budget_context=usd_budget_context,
    )
    if rc != 0:
        return rc

    oracle = target / "oracle.sh"
    pending, nonce, trimmed = [], uuid.uuid4().hex, None
    if only_done and oracle.is_file():
        text = oracle.read_text(errors="replace")
        _say_unsure(text)
        pending = pending_components(target, text)
        if pending:
            trimmed = _without_components(text, [p[0] for p in pending], nonce)
            if trimmed is None:
                sys.stderr.write("gate: cannot leave the pending spec-oracles out of this "
                                 "oracle.sh (its COMPONENTS lines or its driver are not the "
                                 "template's); scoring every component\n")
                pending = []
        _say_pending(pending)
    not_scored = [p[0] for p in pending] if only_done else None
    if not oracle.exists():
        return _refuse(
            f"oracle.sh not found at {oracle}; run /servo-v1:init first",
            reason="oracle_missing", json_mode=json_mode, verbose=verbose,
        )
    if not os.access(oracle, os.X_OK):
        return _refuse(
            f"oracle.sh at {oracle} is not executable; "
            f"run `chmod +x {oracle}` to recover",
            reason="oracle_not_executable", json_mode=json_mode, verbose=verbose,
        )

    scratch = None
    try:
        argv = None
        if pending:  # sourced from a file, so `$0` stays oracle.sh for a component that reads it
            scratch = tempfile.mkdtemp(prefix="servo-gate-")
            script = Path(scratch) / "oracle.sh"
            script.write_text(trimmed)
            argv = ["bash", "-c", 'f=$1; shift; . "$f"', str(oracle), str(script)]
        raw_stdout, raw_stderr, oracle_rc, timed_out = _run_oracle_bounded(
            oracle, target, timeout_seconds, argv=argv
        )
    except OSError as exc:
        return _refuse(
            f"failed to invoke oracle.sh: {exc}",
            reason="invocation_failed", json_mode=json_mode, verbose=verbose,
        )

    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)

    composite, threshold = _parse_oracle_summary(raw_stdout)
    missing = _parse_missing_components(raw_stderr)

    # Every component was a pending spec-oracle, and the whole oracle ran to say so (bug 018).
    if (pending and not timed_out and oracle_rc == EXIT_PASS and composite is None
            and f"oracle: nothing scored {nonce}" in raw_stdout.splitlines()):
        _emit_summary(exit_code=EXIT_PASS, status=STATUS_PASS, composite=None,
                      threshold=None, missing=[], reason="nothing_scored", code=None,
                      raw_stdout=raw_stdout, raw_stderr=raw_stderr, json_mode=json_mode,
                      verbose=verbose, not_scored=not_scored)
        return EXIT_PASS

    # Slice 002-04: timeout → rc=2 with `reason=timeout timeout=<seconds>s`.
    if timed_out:
        sys.stderr.write(
            f"gate: oracle timed out after {timeout_seconds}s (killed via "
            f"SIGTERM → SIGKILL)\n"
        )
        _emit_summary(
            exit_code=EXIT_ENV_ERROR,
            status=STATUS_ENV_ERROR,
            composite=composite,
            threshold=threshold,
            missing=missing,
            reason="timeout",
            code=None,
            timeout_seconds=timeout_seconds,
            raw_stdout=raw_stdout,
            raw_stderr=raw_stderr,
            json_mode=json_mode,
            verbose=verbose,
            not_scored=not_scored,
        )
        return EXIT_ENV_ERROR

    # ADR-0002 closed contract: remap any non-{0,1,2} exit to 2.
    if oracle_rc not in ALLOWED_ORACLE_EXIT_CODES:
        sys.stderr.write(
            f"gate: oracle exited with unexpected code {oracle_rc} "
            f"(expected 0/1/2)\n"
        )
        _emit_summary(
            exit_code=EXIT_ENV_ERROR,
            status=STATUS_ENV_ERROR,
            composite=composite,
            threshold=threshold,
            missing=missing,
            reason="unexpected_exit",
            code=oracle_rc,
            raw_stdout=raw_stdout,
            raw_stderr=raw_stderr,
            json_mode=json_mode,
            verbose=verbose,
            not_scored=not_scored,
        )
        return EXIT_ENV_ERROR

    # AC #4: oracle exit 0 but no parseable summary → unparseable_oracle_output env error.
    if oracle_rc == EXIT_PASS and (composite is None or threshold is None):
        sys.stderr.write(
            "gate: oracle exited 0 but produced no parseable "
            "'composite=X threshold=Y' line\n"
        )
        # AC #4: surface the raw output on stderr so a human can diagnose
        # even without --verbose (this is the only refusal mode where the
        # raw output is the actual evidence of failure).
        if raw_stdout:
            sys.stderr.write("--- oracle stdout ---\n")
            sys.stderr.write(raw_stdout)
            if not raw_stdout.endswith("\n"):
                sys.stderr.write("\n")
        if raw_stderr:
            sys.stderr.write("--- oracle stderr ---\n")
            sys.stderr.write(raw_stderr)
            if not raw_stderr.endswith("\n"):
                sys.stderr.write("\n")
        _emit_summary(
            exit_code=EXIT_ENV_ERROR,
            status=STATUS_ENV_ERROR,
            composite=None,
            threshold=None,
            missing=missing,
            reason="unparseable_oracle_output",
            code=None,
            raw_stdout=raw_stdout,
            raw_stderr=raw_stderr,
            json_mode=json_mode,
            verbose=verbose,
            not_scored=not_scored,
        )
        return EXIT_ENV_ERROR

    # Happy paths: oracle_rc is in {0, 1, 2}.
    status = {
        EXIT_PASS: STATUS_PASS,
        EXIT_BELOW_THRESHOLD: STATUS_BELOW_THRESHOLD,
        EXIT_ENV_ERROR: STATUS_ENV_ERROR,
    }[oracle_rc]
    _emit_summary(
        exit_code=oracle_rc,
        status=status,
        composite=composite,
        threshold=threshold,
        missing=missing,
        reason=None,
        code=None,
        raw_stdout=raw_stdout,
        raw_stderr=raw_stderr,
        json_mode=json_mode,
        verbose=verbose,
        not_scored=not_scored,
    )
    return oracle_rc


def run_audit(target: Path, *, json_mode: bool = False) -> int:
    """Print the servo install manifest without invoking the oracle."""
    if not target.exists():
        return _refuse(
            f"target does not exist: {target}",
            reason="target_missing", json_mode=json_mode, verbose=False,
        )
    if not target.is_dir():
        return _refuse(
            f"target is not a directory: {target}",
            reason="target_not_directory", json_mode=json_mode, verbose=False,
        )

    rc, manifest = _check_manifest(target, json_mode=json_mode, verbose=False)
    if rc != 0:
        return rc
    assert manifest is not None  # _check_manifest returns 0 → non-None.

    if json_mode:
        # AC #4: emit manifest verbatim as JSON. One-line for shape-consistency
        # with the invocation `--json` payload (002-02 AC #2) and with the
        # refusal-mode JSON emitted by `_emit_summary`.
        sys.stdout.write(json.dumps(manifest) + "\n")
    else:
        # AC #3: human-readable summary.
        weights = _parse_component_weights(target / "oracle.sh")
        sys.stdout.write(f"servo install at {target}\n")
        sys.stdout.write(f"  tier:        {manifest.get('installed_tier', '?')}\n")
        sys.stdout.write(f"  installed:   {manifest.get('timestamp', '?')}\n")
        signals = manifest.get("signals", {})
        if isinstance(signals, dict) and signals:
            # Lowercase booleans to match JSON convention (true/false, not
            # Python's True/False). Other types stringified as-is.
            sigparts = " ".join(
                f"{k}={'true' if v is True else 'false' if v is False else v}"
                for k, v in signals.items()
            )
            sys.stdout.write(f"  signals:     {sigparts}\n")
        else:
            sys.stdout.write("  signals:     (none)\n")
        components = manifest.get("components", [])
        if components:
            sys.stdout.write(f"  components:  ({len(components)})\n")
            for name in components:
                weight = weights.get(name)
                if weight is not None:
                    sys.stdout.write(f"    - {name} (weight {weight:g})\n")
                else:
                    sys.stdout.write(f"    - {name}\n")
        else:
            sys.stdout.write("  components:  (none)\n")
    return 0


# ---------------------------------------------------------------------------
# Required-policy runtime (ADR-0044): opt-in required veto and invocation
# carrier. No producer registry: approved components publish a closed evidence
# set from their ordinary scalar invocation. The overall gate, never a
# component, decides. Vendored as `.servo/gate.py` for the oracle driver.
# ---------------------------------------------------------------------------

MARKER = "# SERVO_REQUIRED_DRIVER:1"
DRIVER = '''# SERVO_REQUIRED_DRIVER:1
exec python3 ".servo/gate.py" oracle "$0"
'''


def driver_identity(prefix):
    value = re.sub(r"^COMPONENTS=\(.*?^\)", "COMPONENTS=()", prefix, flags=re.S | re.M)
    value = re.sub(r"^# SEED:start [^\n]+\n.*?^# SEED:end [^\n]+", "", value,
                   flags=re.S | re.M)
    value = value.replace("{{SEED_BLOCKS}}", "")
    value = re.sub(r"^# \(no SEED blocks.*\n", "", value, flags=re.M)
    return digest("\n".join(line for line in value.splitlines() if line.strip()).encode())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_hash(path):
    return digest(Path(path).read_bytes())


def policy_path(path, base):
    """Project-local identity paths relocate; shared/external paths stay exact."""
    path = Path(path).resolve()
    try:
        return str(path.relative_to(base.resolve()))
    except ValueError:
        return str(path)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(
                          ValueError("non-finite JSON: " + x)))


def _output_path(value):
    """Canonical relative POSIX spelling, without expansion or traversal."""
    if (not isinstance(value, str) or not value or "\\" in value
            or "\0" in value or "{" in value or "}" in value
            or any(p in ("", ".", "..") for p in value.split("/"))):
        raise ValueError("result_artifact needs normalized relative POSIX paths")
    return value


def _output_contract(check, run_id):
    if "result_artifact" not in check:
        return None
    config = check["result_artifact"]
    if (not isinstance(config, dict)
            or set(config) != {"root", "manifest", "schema_version", "kind"}
            or type(config["schema_version"]) is not int
            or not isinstance(config["kind"], str) or not config["kind"].strip()):
        raise ValueError("invalid result_artifact configuration")
    if not isinstance(run_id, str) or str(uuid.UUID(run_id)) != run_id:
        raise ValueError("result_artifact needs current canonical gate run UUID")
    root = config["root"]
    if (not isinstance(root, str)
            or root.split("/").count("{run_id}") != 1):
        raise ValueError("result_artifact root needs one {run_id} segment")
    root = _output_path(root.replace("{run_id}", run_id))
    manifest = _output_path(config["manifest"])
    _output_run_paths([root, manifest], run_id)
    return {**config, "root": root, "manifest": manifest}


def _output_run_paths(paths, run_id):
    for path in paths:
        for part in path.split("/"):
            if re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", part):
                if part != run_id:
                    raise ValueError("foreign run in result_artifact path")


def _output_rows(rows, run_id):
    if not isinstance(rows, list):
        raise ValueError("result_artifact artifacts must be a list")
    paths = []
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"path", "hash"}
                or not isinstance(row["hash"], str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", row["hash"])):
            raise ValueError("invalid result_artifact file reference")
        paths.append(_output_path(row["path"]))
    if paths != sorted(set(paths)):
        raise ValueError("result_artifact paths must be sorted and unique")
    _output_run_paths(paths, run_id)


def _output_snapshot(base, root, manifest):
    """Read a closed tree with no-follow directory-relative file descriptors.

    Two independent snapshots catch changes while collecting references. fstat
    and named-entry checks also reject replacement during an individual read.
    Only the manifest bytes are retained; other files are streamed into hashes.
    """
    files, directories, raw = {}, [], None
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    def identity(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns)

    def visit(fd, prefix):
        nonlocal raw
        before = os.fstat(fd)
        with os.scandir(fd) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            relative = prefix + name
            _output_path(relative)
            child = os.open(name, flags, dir_fd=fd)
            try:
                start = os.fstat(child)
                if stat.S_ISDIR(start.st_mode):
                    directories.append(relative)
                    visit(child, relative + "/")
                elif stat.S_ISREG(start.st_mode):
                    hasher, chunks = hashlib.sha256(), []
                    while True:
                        data = os.read(child, 1024 * 1024)
                        if not data:
                            break
                        hasher.update(data)
                        if relative == manifest:
                            chunks.append(data)
                    files[relative] = "sha256:" + hasher.hexdigest()
                    if relative == manifest:
                        raw = b"".join(chunks)
                else:
                    raise ValueError("result_artifact contains non-regular entry")
                end = os.fstat(child)
                named = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if identity(start) != identity(end) or identity(end) != identity(named):
                    raise ValueError("result_artifact changed during read")
            finally:
                os.close(child)
        if identity(before) != identity(os.fstat(fd)):
            raise ValueError("result_artifact directory changed during read")

    fd = os.open(str(Path(base).resolve()), flags | os.O_DIRECTORY)
    try:
        for part in root.split("/"):
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        visit(fd, "")
    finally:
        os.close(fd)
    return files, directories, raw


def _result_artifact_reference(check, run_id, base):
    """Acquire only generic closure facts, never interpret producer meaning."""
    try:
        config = _output_contract(check, run_id)
        first = _output_snapshot(base, config["root"], config["manifest"])
        files, directories, raw = first
        _output_run_paths(directories, run_id)
        if raw is None:
            raise ValueError("result_artifact manifest missing")
        manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                              parse_constant=lambda x: (_ for _ in ()).throw(
                                  ValueError("non-finite output JSON: " + x)))
        if (not isinstance(manifest, dict)
                or type(manifest.get("schema_version")) is not int
                or manifest["schema_version"] != config["schema_version"]
                or manifest.get("kind") != config["kind"]
                or manifest.get("run_id") != run_id):
            raise ValueError("result_artifact manifest contract/run mismatch")
        rows = manifest.get("artifacts")
        _output_rows(rows, run_id)
        expected = [{"path": p, "hash": h} for p, h in sorted(files.items())
                    if p != config["manifest"]]
        if rows != expected:
            raise ValueError("result_artifact inventory/digest mismatch")
        if first != _output_snapshot(base, config["root"], config["manifest"]):
            raise ValueError("result_artifact changed during acquisition")
        return {"schema_version": 1, "kind": "command_result_artifacts",
                "run_id": run_id, "root": config["root"],
                "manifest": {"path": config["manifest"],
                             "hash": files[config["manifest"]]},
                "artifacts": rows}
    except (OSError, TypeError, KeyError, UnicodeError) as exc:
        raise ValueError("result_artifact unavailable: " + str(exc)) from exc


def validate_output_references(check, evidence, run_id, base):
    """Pure declared-output validation for publication or preserved readback.

    No execution, observation, comparison, scoring or design-kind dispatch.
    Acquisition errors may honestly have no output. Once references exist,
    they must close exactly, even for a failing/refused command.
    """
    config = _output_contract(check, run_id)
    if "result_artifact" not in evidence:
        if config is not None and evidence.get("status") != "env_error":
            raise ValueError("result_artifact references missing")
        return
    if config is None:
        raise ValueError("undeclared result_artifact references")
    expected = _result_artifact_reference(check, run_id, base)
    try:
        matches = canonical(evidence["result_artifact"]) == canonical(expected)
    except (TypeError, OverflowError) as exc:
        raise ValueError("invalid result_artifact reference value") from exc
    if not matches:
        raise ValueError("result_artifact reference identity/digest mismatch")


def publish(path, value):
    """Flush then atomically link, never replace a published record."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".result-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        os.unlink(temporary)
    return {"path": str(path), "hash": file_hash(path)}


def finite(value):
    if isinstance(value, bool):
        raise ValueError("boolean is not a quality number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError("quality number outside finite range") from exc
    if not math.isfinite(number):
        raise ValueError("non-finite quality number")
    return number


def threshold_default(text):
    """Read one canonical numeric fallback without evaluating any shell."""
    text = re.sub(r"^# SEED:start [^\n]+\n.*?^# SEED:end [^\n]+", "", text,
                  flags=re.S | re.M)
    matches = re.findall(r'^THRESHOLD="\$\{THRESHOLD:-([^}\n]*)\}"$', text, re.M)
    if (len(matches) != 1 or not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", matches[0])):
        raise ValueError("unsupported literal threshold default")
    finite(matches[0])
    return matches[0]


def quality_components(text):
    block = re.search(r"^COMPONENTS=\((.*?)^\)", text, re.S | re.M)
    if not block:
        raise ValueError("unsupported COMPONENTS shape")
    entries = []
    for line in block[1].splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = re.fullmatch(r'"([A-Za-z_][A-Za-z0-9_-]*):([0-9.eE+-]+)"', line)
        if not match:
            raise ValueError("unsupported dynamic/customized COMPONENTS entry")
        name, weight = match.groups()
        weight = finite(weight)
        if weight < 0:
            raise ValueError("negative quality weight")
        entries.append((name, weight))
    if len({n for n, _ in entries}) != len(entries):
        raise ValueError("duplicate quality component")
    return entries


def policy_mode(plan):
    entries = plan.get("checks", []) + plan.get("residual_judgment", [])
    ids = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("invalid check entry")
        if "required" in entry and type(entry["required"]) is not bool:
            raise ValueError("required must be boolean")
        ids.append(entry.get("id"))
    policy = plan.get("required_policy")
    if policy is not None:
        if (not isinstance(policy, dict)
                or set(policy) != {"schema_version", "enabled"}
                or type(policy["schema_version"]) is not int
                or policy["schema_version"] != 1
                or type(policy["enabled"]) is not bool):
            raise ValueError("unsupported required_policy")
        if any(not isinstance(i, str) or not i.strip() for i in ids):
            raise ValueError("required policy needs nonempty check IDs")
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate check ID")
    enabled = policy is not None and policy["enabled"]
    if any(e.get("required") for e in entries) and not enabled:
        raise ValueError("required flags need enabled approved policy")
    return None if policy is None else enabled


def required_ids(plan):
    policy_mode(plan)
    return sorted(e["id"] for e in
                  plan.get("checks", []) + plan.get("residual_judgment", [])
                  if e.get("required") is True)


def assertion_closure(plan, base):
    """Reviewed closed files, not transitive dependency inference."""
    pins = {}
    for check in plan.get("checks", []):
        if not check.get("required"):
            continue
        if check.get("family") not in ("command", "generated_artifact_command"):
            continue  # unsupported evidence is unknown, not silently promoted
        artifacts = check.get("evaluator_artifacts")
        if not isinstance(artifacts, list) or any(
                not isinstance(p, str) or not p or Path(p).is_absolute()
                or ".." in Path(p).parts for p in artifacts):
            raise ValueError("required command needs evaluator_artifacts list")
        working_directory = check.get("working_directory") or "."
        if not isinstance(working_directory, str):
            raise ValueError("invalid assertion working_directory")
        command_directory = (base / working_directory).resolve()
        if not command_directory.is_relative_to(base.resolve()):
            raise ValueError("assertion working_directory escapes target")
        for artifact in artifacts:
            path = (base / artifact).resolve()
            if not path.is_relative_to(base.resolve()):
                raise ValueError("evaluator artifact escapes target")
            pins[policy_path(path, base)] = file_hash(path)
        for field in ("command", "build_command"):
            argv = check.get(field)
            if argv is None and field == "build_command":
                continue
            if (not isinstance(argv, list) or not argv
                    or any(not isinstance(a, str) for a in argv)):
                raise ValueError("required commands need explicit argv")
            if check["family"] == "generated_artifact_command":
                if "/" in argv[0] and not Path(argv[0]).is_absolute():
                    raise ValueError("generated evaluator needs absolute executable")
                execution_directory = None
            else:
                execution_directory = command_directory
            if "/" not in argv[0] and any(
                    not Path(part).is_absolute()
                    for part in os.environ.get("PATH", os.defpath).split(os.pathsep)):
                raise ValueError("required executable resolution needs absolute PATH entries")
            executable = (str(execution_directory / argv[0])
                          if execution_directory is not None and "/" in argv[0]
                          else shutil.which(argv[0]))
            if executable is None:
                raise ValueError("unavailable executable: " + argv[0])
            executable = str(Path(executable).resolve())
            if Path(executable).name in (
                    "sh", "bash", "zsh", "dash", "env", "eval"):
                raise ValueError("unsupported shell/dynamic evaluator")
            pins[policy_path(executable, base)] = file_hash(executable)
            script = None
            interpreter = Path(executable).name
            if re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", interpreter):
                index = 1
                while index < len(argv) and argv[index] in (
                        "-I", "-S", "-B", "-E", "-s", "-u"):
                    index += 1
                if index < len(argv) and argv[index] == "--":
                    raise ValueError("unsupported required Python option separator")
                if index >= len(argv):
                    raise ValueError("required Python evaluator needs an entrypoint")
                if argv[index] == "-c":
                    if index + 1 >= len(argv):
                        raise ValueError("required Python inline evaluator needs code")
                elif argv[index].startswith("-"):
                    raise ValueError("unsupported required Python evaluator option")
                else:
                    script = argv[index]
            elif interpreter in ("node", "nodejs", "ruby", "perl", "php", "lua"):
                raise ValueError("unsupported required interpreter entrypoint")
            elif len(argv) > 1 and argv[1].endswith((".py", ".js", ".rb", ".sh")):
                script = argv[1]
            if script is not None:
                if execution_directory is None and not Path(script).is_absolute():
                    raise ValueError("generated assertion needs absolute script artifact")
                actual_script = ((execution_directory or base) / script).resolve()
                if actual_script not in {
                        (base / a).resolve() for a in artifacts}:
                    raise ValueError("assertion script must be declared")
    return [{"path": p, "hash": h} for p, h in sorted(pins.items())]


def check_pins(pins, base=None):
    base = Path.cwd() if base is None else base
    for pin in pins:
        if file_hash(base / pin["path"]) != pin["hash"]:
            raise ValueError("approved artifact modified: " + pin["path"])


def binding(plan, component, checks_path, engine, runtime, fragment, base,
            threshold):
    mode = policy_mode(plan)
    if mode is None:
        raise ValueError("no explicit required policy to approve")
    source = {"path": plan.get("source_spec_path"),
              "hash": plan.get("source_hash")}
    if not all(isinstance(v, str) and v for v in source.values()):
        raise ValueError("required approval needs source provenance")
    return {
        "schema_version": 1, "kind": "approved_required_binding",
        "component": component, "checks_path": policy_path(checks_path, base),
        "config_hash": plan["approved_content_hash"],
        "enabled": mode, "required_ids": required_ids(plan),
        "source_identity": source,
        "evaluator": {"path": policy_path(engine, base), "hash": file_hash(engine)},
        "evaluator_artifacts": assertion_closure(plan, base),
        "fragment_hash": file_hash(fragment),
        "required_runtime": {"path": policy_path(runtime, base),
                             "hash": file_hash(runtime)},
        "driver_hash": digest(DRIVER.encode()),
        "threshold_default": threshold,
    }


def validate_binding(entry, plan, content_hash, base):
    if (type(entry.get("schema_version")) is not int or entry["schema_version"] != 1
            or entry.get("kind") != "approved_required_binding"):
        raise ValueError("unsupported approved required binding")
    if plan.get("approval_status") != "approved":
        raise ValueError("policy unapproved")
    if content_hash != entry["config_hash"]:
        raise ValueError("config identity modified")
    if entry != plan.get("approved_required_binding"):
        raise ValueError("approved binding modified")
    if entry["required_ids"] != required_ids(plan):
        raise ValueError("required ID set modified")
    if policy_mode(plan) != entry["enabled"]:
        raise ValueError("policy mode modified")
    if entry["source_identity"] != {
            "path": plan.get("source_spec_path"), "hash": plan.get("source_hash")}:
        raise ValueError("source identity modified")
    check_pins([entry["evaluator"], entry["required_runtime"]]
               + entry["evaluator_artifacts"], base)
    if assertion_closure(plan, base) != entry["evaluator_artifacts"]:
        raise ValueError("executable resolution modified")
    if entry["driver_hash"] != digest(DRIVER.encode()):
        raise ValueError("required driver modified")
    if (type(entry.get("threshold_default")) is not str or
            threshold_default((base / "oracle.sh").read_text()) != entry["threshold_default"]):
        raise ValueError("approved threshold default missing or modified")
    fragment = (base / entry["checks_path"]).parent / "oracle.sh.fragment"
    if file_hash(fragment) != entry["fragment_hash"]:
        raise ValueError("fragment modified")


def enabled(target):
    manifest = target / ".servo/install.json"
    try:
        if "required_policy" in load(manifest):
            return True
    except (OSError, ValueError, TypeError):
        try:
            if re.search(r'"required_policy"\s*:', manifest.read_text(errors="replace")):
                return True
        except OSError:
            pass
    return ((target / ".servo/required-policy.json").exists()
            or ((target / "oracle.sh").is_file()
                and MARKER in (target / "oracle.sh").read_text(errors="replace")))


def installed_policy(target):
    manifest = load(target / ".servo/install.json")
    policy = load(target / ".servo/required-policy.json")
    if (type(policy.get("schema_version")) is not int
            or policy["schema_version"] != 1
            or policy.get("kind") != "required_policy"
            or not isinstance(policy.get("components"), list)):
        raise ValueError("invalid installed required policy")
    pin = manifest.get("required_policy")
    policy_hash = digest(canonical(policy))
    if canonical(pin) != canonical({"schema_version": 1, "hash": policy_hash}):
        raise ValueError("missing/mismatched manifest policy pin")
    check_pins([{"path": str(target / ".servo/gate.py"),
                 "hash": policy["runtime_hash"]}])
    names = [e["component"] for e in policy["components"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate required component")
    return policy, policy_hash


def interpret(ids, evidence):
    items = []
    evidence_ids = [e.get("check_id") for e in evidence]
    for identity in ids:
        matching = [e for e in evidence if e.get("check_id") == identity]
        if len(matching) != 1:
            status, reason = "unknown", "missing/duplicate evidence"
        else:
            ev = matching[0]
            status = ev.get("status")
            if (status not in ("pass", "fail")
                    or ev.get("family") not in ("command", "generated_artifact_command")
                    or ev.get("schema_version") != 1 or ev.get("kind") != "evidence"):
                status = "unknown"
            reason = ev.get("message", "invalid evidence")
        items.append({"id": identity, "status": status, "reason": reason,
                      "evidence_index": (evidence_ids.index(identity)
                                         if identity in evidence_ids else None)})
    return aggregate(items, ids)


def aggregate(items, ids=None):
    groups = {s: [i["id"] for i in items if i["status"] == s]
              for s in ("pass", "fail", "unknown")}
    return {"status": ("unknown" if groups["unknown"] else
                       "fail" if groups["fail"] else "pass"),
            "ids": sorted(ids if ids is not None else [i["id"] for i in items]),
            "passed": groups["pass"], "failed": groups["fail"],
            "unknown": groups["unknown"],
            "counts": {s: len(g) for s, g in groups.items()}, "items": items}


def context(target):
    run_id = os.environ.get("SERVO_GATE_RUN_ID") or str(uuid.uuid4())
    if str(uuid.UUID(run_id)) != run_id:
        raise ValueError("invalid gate run ID")
    destination = target / ".servo/gate-runs" / run_id
    supplied = os.environ.get("SERVO_GATE_RESULT_DIR")
    if supplied and Path(supplied).resolve() != destination.resolve():
        raise ValueError("wrong gate result directory")
    destination.mkdir(parents=True, exist_ok=False)
    ignore = destination.parent / ".gitignore"  # out of git, or jig blocks UNCOMMITTED (bug 010)
    if not ignore.exists():
        ignore.write_text("*\n")
    publish(destination / "invocation.json", {
        "schema_version": 1, "kind": "gate_invocation", "run_id": run_id})
    return run_id, destination


def oracle_context(target):
    run_id = os.environ.get("SERVO_GATE_RUN_ID")
    supplied = os.environ.get("SERVO_GATE_RESULT_DIR")
    if not run_id and not supplied:
        run_id, directory = context(target)
    else:
        if not run_id or not supplied or str(uuid.UUID(run_id)) != run_id:
            raise ValueError("invalid caller run context")
        directory = target / ".servo/gate-runs" / run_id
        if Path(supplied).resolve() != directory.resolve():
            raise ValueError("wrong caller result directory")
        if load(directory / "invocation.json") != {
                "schema_version": 1, "kind": "gate_invocation", "run_id": run_id}:
            raise ValueError("unowned caller run context")
    publish(directory / "oracle-claim.json", {"run_id": run_id})
    return run_id, directory


def component_result(plan, result, checks_path, runtime_path):
    run_id = os.environ["SERVO_GATE_RUN_ID"]
    entry = plan["approved_required_binding"]
    if os.environ.get("SERVO_REQUIRED_COMPONENT") != entry["component"]:
        raise ValueError("wrong component invocation")
    destination = Path(os.environ["SERVO_REQUIRED_RESULT"])
    expected = checks_path.resolve().parent / "runs" / run_id / "result.json"
    if destination.resolve() != expected:
        raise ValueError("wrong component destination")
    # Prefer the approved target-relative checks location, not command cwd
    # (working_directory) or a generated command's disposable build directory.
    location = Path(entry["checks_path"])
    base = Path.cwd()
    if not location.is_absolute():
        base = checks_path.resolve()
        for _ in location.parts:
            base = base.parent
        if (base / location).resolve() != checks_path.resolve():
            raise ValueError("component checks location mismatch")
    checks = {c["id"]: c for c in plan.get("checks", [])}
    unavailable = False
    for index, evidence in enumerate(result["evidence"]):
        check = checks.get(evidence["check_id"], {})
        try:
            validate_output_references(check, evidence, run_id, base)
        except ValueError as exc:
            # A publication race cannot erase other contradictions or the
            # original raw exit/references. Refuse only the affected evidence
            # before sealing it; never rewrite a published component.
            unavailable = True
            result["evidence"][index] = {
                **evidence, "status": "env_error",
                "message": evidence["message"] + "; result_artifact: " + str(exc)}
    if unavailable:
        passed = sum(e["status"] == "pass" for e in result["evidence"])
        failed = sum(e["status"] == "fail" for e in result["evidence"])
        errors = sum(e["status"] == "env_error" for e in result["evidence"])
        result["summary"].update(
            passed_checks=passed, failed_checks=failed, env_errors=errors,
            score=passed / (passed + failed) if passed + failed else 0.0)
    envelope = {
        "schema_version": 1, "kind": "required_component_result",
        "run_id": run_id, "component": entry["component"],
        "policy_hash": os.environ["SERVO_REQUIRED_POLICY_HASH"],
        "config_hash": entry["config_hash"],
        "evaluator_hash": entry["evaluator"]["hash"],
        "source_identity": entry["source_identity"],
        "score": result["summary"]["score"],
        "evidence": result["evidence"],
        "required": interpret(entry["required_ids"], result["evidence"]),
    }
    ignore = expected.parent.parent / ".gitignore"  # runs/: out of git (bug 011)
    try:  # best-effort: a missing ignore must not fail the component
        ignore.parent.mkdir(parents=True, exist_ok=True)
        if not ignore.exists():
            ignore.write_text("*\n")
    except OSError:
        pass
    return publish(destination, envelope)


def validate_component(reference, entry, run_id, policy_hash, score, base=None):
    base = Path.cwd() if base is None else base
    path = Path(reference["path"])
    expected = (base / entry["checks_path"]).parent / "runs" / run_id / "result.json"
    if path.resolve() != expected.resolve() or file_hash(path) != reference["hash"]:
        raise ValueError("component digest/destination mismatch")
    record = load(path)
    expected_identity = {
        "schema_version": 1, "kind": "required_component_result",
        "run_id": run_id, "component": entry["component"],
        "policy_hash": policy_hash, "config_hash": entry["config_hash"],
        "evaluator_hash": entry["evaluator"]["hash"],
        "source_identity": entry["source_identity"],
    }
    for key, value in expected_identity.items():
        if record.get(key) != value or type(record.get(key)) is not type(value):
            raise ValueError("component identity mismatch: " + key)
    if finite(record["score"]) != score:
        raise ValueError("component score mismatch")
    plan = load(base / entry["checks_path"])
    expected_ids = sorted(e["id"] for e in
                          plan.get("checks", []) + plan.get("residual_judgment", []))
    if sorted(e["check_id"] for e in record["evidence"]) != expected_ids:
        raise ValueError("extra/omitted/duplicate evidence ID")
    checks = {c["id"]: c for c in plan.get("checks", [])}
    checks.update({c["id"]: {**c, "family": "residual_judgment"}
                   for c in plan.get("residual_judgment", [])})
    output_errors = {}
    for evidence in record["evidence"]:
        check = checks[evidence["check_id"]]
        if (type(evidence.get("schema_version")) is not int
                or evidence["schema_version"] != 1 or evidence.get("kind") != "evidence"
                or evidence.get("family") != check.get("family")
                or evidence.get("ac_id") != (check.get("ac_id") or check["id"])
                or not isinstance(evidence.get("message"), str)
                or evidence.get("status") not in ("pass", "fail", "env_error", "not_applicable")):
            raise ValueError("invalid raw evidence: " + evidence["check_id"])
        try:
            validate_output_references(check, evidence, run_id, base)
        except ValueError as exc:
            output_errors[evidence["check_id"]] = str(exc)
    passed = sum(e["status"] == "pass" for e in record["evidence"])
    failed = sum(e["status"] == "fail" for e in record["evidence"])
    errors = sum(e["status"] == "env_error" for e in record["evidence"])
    diagnostic = passed / (passed + failed) if passed + failed else (0.0 if errors else 1.0)
    if diagnostic != record["score"]:
        raise ValueError("diagnostic score inconsistent with raw evidence")
    interpreted = interpret(entry["required_ids"], record["evidence"])
    if canonical(interpreted) != canonical(record["required"]):
        raise ValueError("required interpretation/counts mismatch")
    if output_errors:
        if set(output_errors) - set(entry["required_ids"]):
            raise ValueError("component output closure unavailable: " + str(output_errors))
        # Preserve immutable raw exits/reasons and other known failures. An
        # invalid output cannot carry its former pass into overall publication.
        return aggregate([
            {**item, "status": "unknown", "reason": output_errors[item["id"]]}
            if item["id"] in output_errors else item
            for item in interpreted["items"]], entry["required_ids"])
    return interpreted


def outcome(run_id, policy_hash, components, composite, threshold, items, override,
            not_scored=None):
    """`not_scored`: what a CI run left out (bug 018), or None. When it left out every
    component and every check of what it did verify holds, nothing was scored: a pass."""
    required = aggregate(items)
    quality_failed = composite is not None and composite < threshold
    nothing = bool(not_scored) and not components
    if required["status"] == "unknown" or (composite is None and not nothing):
        code, reason = 2, "required_evidence_unavailable"
    elif required["status"] == "fail":
        code = 1
        reason = ("required_and_quality_failed" if quality_failed
                  else "required_constraints_failed")
    elif quality_failed:
        code, reason = 1, "quality_below_threshold"
    else:
        code, reason = 0, ("nothing_scored" if nothing else None)
    payload = {"schema_version": 2, "kind": "gate_result", "run_id": run_id,
               "status": {0: "pass", 1: "fail", 2: "env_error"}[code],
               "exit_code": code, "reason": reason,
               "composite": composite, "threshold": threshold,
               "threshold_override": override, "policy_hash": policy_hash,
               "required": required, "components": components, "missing": []}
    if not_scored is not None:
        payload["not_scored"] = not_scored
    return payload


def unknown_items(entry, reason):
    return [{"id": i, "component": entry["component"], "status": "unknown",
             "reason": reason, "evidence_index": None}
            for i in entry["required_ids"]]


def oracle(target):
    """Run each ordinary shell score once, carrying its exact evidence."""
    run_id, directory = oracle_context(target)
    policy_hash, components, items = None, [], []
    threshold, composite = None, None
    not_scored = [] if os.environ.get(ONLY_DONE_ENV) == "1" else None
    override = {"source": "environment" if "THRESHOLD" in os.environ else "oracle_default",
                "value": os.environ.get("THRESHOLD", "0.5")}
    try:
        policy, policy_hash = installed_policy(target)
        oracle_bytes = (target / "oracle.sh").read_bytes()
        text = oracle_bytes.decode("utf-8")
        for entry in policy["components"]:
            for pin in entry["evaluator_artifacts"]:
                if pin["path"] == "oracle.sh" and pin["hash"] != digest(oracle_bytes):
                    raise ValueError("executed oracle snapshot differs from approved input pin")
        if not text.endswith(DRIVER):
            raise ValueError("required driver modified")
        prefix = text[:-len(DRIVER)]
        if driver_identity(prefix) != policy["driver_prefix_hash"]:
            raise ValueError("unsupported customized required driver")
        default = re.search(r'THRESHOLD="\$\{THRESHOLD:-([^}]+)\}"', prefix)
        threshold = finite(os.environ.get("THRESHOLD", default[1]))
        override["value"] = os.environ.get("THRESHOLD", default[1])
        entries = quality_components(prefix)
        if not entries:
            raise ValueError("invalid quality component set")
        # The gate's CI run (bug 018) leaves out what it reports as pending: each is still
        # verified below, only not run.
        only_done = os.environ.get(ONLY_DONE_ENV) == "1"
        pending = ({p[0] for p in pending_components(target, prefix, policy)}
                   if only_done else set())
        not_scored = sorted(pending) if only_done else None
        required_entries = {e["component"]: e for e in policy["components"]}
        absent = set(required_entries) - {n for n, _ in entries}
        for name in sorted(absent):
            items.extend(unknown_items(required_entries[name], "required component omitted"))
        quality_valid = True
        for name, raw_weight in entries:
            weight = finite(raw_weight)
            if weight < 0:
                raise ValueError("negative quality weight")
            entry = required_entries.get(name)
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith("SERVO_REQUIRED_") and k != ONLY_DONE_ENV}
            env.update(SERVO_GATE_RUN_ID=run_id, SERVO_GATE_RESULT_DIR=str(directory))
            reference = None
            error = None
            if entry:
                try:
                    # Engines enforce content freeze before executing. Here
                    # also prove the approved fragment is the live shell block.
                    check_pins([entry["evaluator"], entry["required_runtime"]]
                               + entry["evaluator_artifacts"], target)
                    plan = load(target / entry["checks_path"])
                    if (plan.get("approved_required_binding") != entry
                            or plan.get("approval_status") != "approved"
                            or plan.get("approved_content_hash") != entry["config_hash"]
                            or entry["source_identity"] != {
                                "path": plan.get("source_spec_path"),
                                "hash": plan.get("source_hash")}):
                        raise ValueError("installed approval/config/source binding modified")
                    fragment = (target / entry["checks_path"]).parent / "oracle.sh.fragment"
                    if (file_hash(fragment) != entry["fragment_hash"]
                            or fragment.read_text().rstrip() not in prefix):
                        raise ValueError("live required fragment modified")
                    path = (target / entry["checks_path"]).parent / "runs" / run_id / "result.json"
                    env.update(SERVO_REQUIRED_COMPONENT=name,
                               SERVO_REQUIRED_RESULT=str(path),
                               SERVO_REQUIRED_POLICY_HASH=policy_hash)
                    reference = {"path": str(path)}
                except (OSError, ValueError, KeyError) as exc:
                    error = str(exc)
            if name in pending:
                if error and entry:
                    items.extend(unknown_items(entry, error))
                continue
            if error:
                rc, score = 2, None
            else:
                process = subprocess.run(
                    ["bash", "-c", prefix + "\nscore_" + name],
                    cwd=str(target), env=env, capture_output=True, text=True)
                rc = process.returncode
                try:
                    score = finite(process.stdout.strip())
                    if not 0 <= score <= 1:
                        raise ValueError("score outside [0,1]")
                except ValueError as exc:
                    error, score = str(exc), None
                if entry:
                    try:
                        reference["hash"] = file_hash(reference["path"])
                        required = validate_component(reference, entry, run_id,
                                                      policy_hash, score, target)
                        items.extend({**i, "component": name} for i in required["items"])
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        error = str(exc)
            if error and entry:
                items.extend(unknown_items(entry, error))
            if rc != 0 or score is None:
                quality_valid = False
            components.append({"component": name, "weight": weight, "score": score,
                               "exit_code": rc, "result": reference})
        total = sum(c["weight"] for c in components)
        if quality_valid and (len(components) == 1 or total > 0):
            composite = (components[0]["score"] if len(components) == 1 else
                         sum(c["weight"] * c["score"] for c in components) / total)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        items.append({"id": "<policy>", "status": "unknown", "reason": str(exc)})
    payload = outcome(run_id, policy_hash, components, composite, threshold, items, override,
                      not_scored)
    publish(directory / "oracle-result.json", payload)
    print("oracle: composite={} threshold={}".format(composite, threshold))
    return payload["exit_code"]


def run_required_gate(target, runner, timeout, json_mode, verbose, preflight_error=None,
                      only_done=False):
    run_id, directory, policy_hash = None, None, None
    policy = None
    pending = set()
    not_scored = [] if only_done else None
    items = []
    components, composite, threshold, override = [], None, None, None
    try:
        run_id, directory = context(target)
        if preflight_error:
            raise ValueError(preflight_error)
        policy, policy_hash = installed_policy(target)
        environment = {"SERVO_GATE_RUN_ID": run_id,
                       "SERVO_GATE_RESULT_DIR": str(directory)}
        inherited = {k: v for k, v in os.environ.items() if k != ONLY_DONE_ENV}
        if only_done:  # bug 018: the driver computes it again from its prefix; a mismatch refuses
            found = pending_components(target, (target / "oracle.sh").read_text(), policy)
            pending = {p[0] for p in found}
            not_scored = sorted(pending)
            _say_unsure((target / "oracle.sh").read_text())
            _say_pending(found)
            environment[ONLY_DONE_ENV] = "1"
        stdout, stderr, code, timed_out = runner(
            target / "oracle.sh", target, timeout, env={**inherited, **environment})
        payload = load(directory / "oracle-result.json")
        if (type(payload.get("schema_version")) is not int
                or payload["schema_version"] != 2 or payload.get("kind") != "gate_result"
                or payload.get("run_id") != run_id or payload.get("policy_hash") != policy_hash
                or type(payload.get("exit_code")) is not int
                or payload.get("exit_code") != code or timed_out):
            raise ValueError("invalid oracle result/run/exit")
        for field in ("composite", "threshold"):
            if payload.get(field) is not None and type(payload[field]) not in (int, float):
                raise ValueError("invalid overall quality field type: " + field)
        # Effective quality policy is independent authority, not a label or
        # unvalidated composite copied from a component-owned result.
        default = re.search(r'THRESHOLD="\$\{THRESHOLD:-([^}]+)\}"',
                            (target / "oracle.sh").read_text())
        threshold = finite(os.environ.get("THRESHOLD", default[1]))
        override = {"source": ("environment" if "THRESHOLD" in os.environ
                               else "oracle_default"),
                    "value": os.environ.get("THRESHOLD", default[1])}
        text = (target / "oracle.sh").read_text()
        weights = [w for w in quality_components(text) if w[0] not in pending]
        # The run reports required checks in COMPONENTS order; the policy lists them by name. Go
        # through them in the run's order, or the exact comparison below refuses it (bug 019).
        run_order = [name for name, _ in weights]
        scored = sorted(
            (entry for entry in policy["components"] if entry["component"] not in pending),
            key=lambda e: (run_order.index(e["component"]) if e["component"] in run_order else -1))
        required_names = {entry["component"] for entry in scored}
        for component in payload["components"]:
            if (type(component.get("exit_code")) is not int
                    or type(component.get("weight")) not in (int, float)
                    or (component.get("score") is not None
                        and type(component["score"]) not in (int, float))):
                raise ValueError("invalid component quality field type")
            if component["component"] not in required_names and component.get("result") is not None:
                raise ValueError("unbound scalar component result")
        actual = [(c["component"], finite(c["weight"])) for c in payload["components"]]
        if (actual != weights or len(set(n for n, _ in actual)) != len(actual)
                or any(w < 0 for _, w in actual)
                or finite(payload["threshold"]) != threshold
                or payload["threshold_override"] != override):
            raise ValueError("effective quality policy mismatch")
        quality_valid = all(c["exit_code"] == 0 and c["score"] is not None
                            for c in payload["components"])
        scores = [finite(c["score"]) for c in payload["components"] if c["score"] is not None]
        if any(not 0 <= s <= 1 for s in scores):
            raise ValueError("invalid quality score")
        total = sum(w for _, w in weights)
        composite = None
        if quality_valid and (len(weights) == 1 or total > 0):
            composite = (scores[0] if len(weights) == 1 else sum(
                c["weight"] * c["score"] for c in payload["components"]) / total)
        if payload["composite"] != composite:
            raise ValueError("quality composite mismatch")
        components = payload["components"]
        items = []
        by_name = {c["component"]: c for c in payload["components"]}
        for entry in policy["components"]:
            if entry["component"] in pending:  # not run, so its engine's freeze is not either
                try:
                    check_pins([entry["evaluator"], entry["required_runtime"]]
                               + entry["evaluator_artifacts"], target)
                    plan = load(target / entry["checks_path"])
                    identity = _source_module(
                        "_approved_config_identity", target / entry["evaluator"]["path"],
                        entry["evaluator"]["hash"])
                    if (plan.get("approved_required_binding") != entry
                            or plan.get("approval_status") != "approved"
                            or identity.plan_content_hash(plan) != entry["config_hash"]):
                        raise ValueError("installed approval/config binding modified")
                    fragment = (target / entry["checks_path"]).parent / "oracle.sh.fragment"
                    if (file_hash(fragment) != entry["fragment_hash"]
                            or fragment.read_text().rstrip() not in text):
                        raise ValueError("live required fragment modified")
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    items.extend(unknown_items(entry, str(exc)))
        for entry in scored:
            component = by_name.get(entry["component"])
            try:
                check_pins([entry["evaluator"], entry["required_runtime"]]
                           + entry["evaluator_artifacts"], target)
                required = validate_component(component["result"], entry, run_id,
                                              policy_hash, component["score"], target)
                items.extend({**i, "component": entry["component"]}
                             for i in required["items"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                # Preserve known failures when another component is unavailable.
                items.extend(unknown_items(entry, str(exc)))
        # Oracle can add refusal causes but cannot confer a pass by inventing
        # component labels. Reconstruct required verdict from immutable bytes.
        if payload["required"]["status"] == "unknown":
            items.extend(i for i in payload["required"]["items"] if i["status"] == "unknown"
                         and i not in items)
        expected = outcome(run_id, policy_hash, payload["components"],
                           payload["composite"], payload["threshold"], items,
                           payload["threshold_override"], not_scored)
        if canonical(expected) != canonical(payload):
            raise ValueError("invalid oracle aggregate/decision")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        if not items and policy is not None:
            # A missing/invalid overall carrier cannot erase contradictions
            # already published by this exact invocation. Recover only these
            # approved destinations; never query a ledger/latest-run pointer.
            for entry in policy["components"]:
                if entry["component"] in pending:
                    continue
                try:
                    path = ((target / entry["checks_path"]).parent
                            / "runs" / run_id / "result.json")
                    reference = {"path": str(path), "hash": file_hash(path)}
                    score = finite(load(path)["score"])
                    required = validate_component(reference, entry, run_id,
                                                  policy_hash, score, target)
                    items.extend({**i, "component": entry["component"]}
                                 for i in required["items"])
                    if not any(c["component"] == entry["component"] for c in components):
                        components.append({"component": entry["component"], "weight": None,
                                           "score": score, "exit_code": 2, "result": reference})
                except (OSError, ValueError, KeyError, TypeError) as unavailable:
                    items.extend(unknown_items(entry, str(unavailable)))
        payload = outcome(run_id, policy_hash, components, composite, threshold,
                          items + [{"id": "<gate>", "status": "unknown",
                                    "reason": str(exc)}], override, not_scored)
    if directory:
        publish(directory / "gate.json", payload)
    if json_mode:
        print(canonical(payload).decode())
    else:
        print("gate: composite={} threshold={} status={} exit={} reason={}".format(
            payload["composite"], payload["threshold"], payload["status"],
            payload["exit_code"], payload["reason"]))
    return payload["exit_code"]


# ---------------------------------------------------------------------------
# Consumer read of the installed overall gate authority: never evaluates or
# rescores evidence. Gate versions and checkpoint/report versions are separate
# namespaces. New live invocations own a fresh UUID; immutable report rereads
# do not claim it again. Source identity is approved provenance, not
# delivered/served-build attestation.
# ---------------------------------------------------------------------------

def _source_module(name, path, expected_hash=None):
    source = path.read_bytes()
    if (expected_hash is not None
            and "sha256:" + hashlib.sha256(source).hexdigest() != expected_hash):
        raise ValueError("identity helper source differs from approved bytes")
    module = ModuleType(name)
    module.__file__ = str(path)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        exec(compile(source, str(path), "exec"), module.__dict__)
    finally:
        sys.dont_write_bytecode = previous
    return module



def parse(text):
    """Strict JSON for live v2 carriers (including their stdout copy)."""
    def invalid(value):
        raise ValueError("non-finite JSON: " + value)
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=invalid)


def request(target):
    run_id = str(uuid.uuid4())
    directory = Path(target).resolve() / ".servo/gate-runs" / run_id
    if directory.exists():
        raise ValueError("gate invocation destination already exists")
    return run_id, {"SERVO_GATE_RUN_ID": run_id, "SERVO_GATE_RESULT_DIR": str(directory)}


def _consumer_refuse(payload, message, reference=None):
    """Retain the *original* payload, including any known contradictions."""
    return {
        "schema_version": 2, "status": "env_error", "exit_code": 2,
        "reason": "required_evidence_unavailable", "composite": None,
        "threshold": payload.get("threshold") if isinstance(payload, dict) else None,
        "oracle": payload, "gate_ref": reference, "consumer_error": str(message),
    }


def _version(payload):
    if not isinstance(payload, dict) or type(payload.get("schema_version")) is not int:
        raise ValueError("missing gate payload version")
    version = payload["schema_version"]
    if version not in (1, 2):
        raise ValueError("unsupported gate payload version: " + str(version))
    code = payload.get("exit_code")
    statuses = {0: "pass", 1: "fail" if version == 2 else "below_threshold", 2: "env_error"}
    if type(code) is not int or payload.get("status") != statuses.get(code):
        raise ValueError("gate exit/status mismatch")
    return version


def _bound_file(reference, expected):
    if (not isinstance(reference, dict) or set(reference) != {"path", "hash"}
            or Path(reference["path"]).resolve() != expected.resolve()
            or file_hash(expected) != reference["hash"]):
        raise ValueError("missing/mutated evidence digest or destination: " + str(expected))
    return load(expected)


def _validate(target, payload, reference):
    """Check the original carrier and mandatory bindings without re-grading."""
    run_id = payload["run_id"]
    if str(uuid.UUID(run_id)) != run_id or payload.get("kind") != "gate_result":
        raise ValueError("invalid overall gate identity")
    if "not_scored" in payload:  # a CI run's partial result (bug 018) is never a decision here
        raise ValueError("gate result left components unscored")
    expected = target / ".servo/gate-runs" / run_id / "gate.json"
    published = _bound_file(reference, expected)
    if canonical(published) != canonical(payload):
        raise ValueError("overall payload differs from published gate bytes")
    policy, policy_hash = installed_policy(target)
    if payload.get("policy_hash") != policy_hash:
        raise ValueError("gate policy identity is not the current installed approval")
    driver = (target / "oracle.sh").read_text()
    if (not driver.endswith(DRIVER)
            or driver_identity(driver[:-len(DRIVER)]) != policy["driver_prefix_hash"]):
        raise ValueError("current installed required driver differs")
    required = payload["required"]
    if required["status"] not in ("pass", "fail", "unknown"):
        raise ValueError("invalid required status")
    if payload["exit_code"] == 2:
        if payload.get("reason") != "required_evidence_unavailable":
            raise ValueError("invalid refusal reason")
    elif (payload["exit_code"] == 0 and (
            payload.get("reason") is not None or required["status"] != "pass")):
        raise ValueError("invalid overall pass")
    elif payload["exit_code"] == 1 and payload.get("reason") not in (
            "required_constraints_failed", "quality_below_threshold",
            "required_and_quality_failed"):
        raise ValueError("invalid overall failure reason")
    components = payload["components"]
    by_name = {c["component"]: c for c in components}
    if len(by_name) != len(components):
        raise ValueError("duplicate component")
    for entry in policy["components"]:
        component = by_name.get(entry["component"])
        ref = component.get("result") if component else None
        # Published env_error records legitimately lack unavailable refs. They
        # remain refusal; absence cannot promote them or erase their raw causes.
        if payload["exit_code"] == 2 and (not ref or not ref.get("hash")):
            continue
        path = (target / entry["checks_path"]).parent / "runs" / run_id / "result.json"
        record = _bound_file(ref, path)
        identities = {
            "schema_version": 1, "kind": "required_component_result", "run_id": run_id,
            "component": entry["component"], "policy_hash": policy_hash,
            "config_hash": entry["config_hash"], "evaluator_hash": entry["evaluator"]["hash"],
            "source_identity": entry["source_identity"],
        }
        for key, value in identities.items():
            if type(record.get(key)) is not type(value) or record[key] != value:
                raise ValueError("component binding mismatch: " + key)
        if record["score"] != component["score"]:
            raise ValueError("component diagnostic differs from overall record")
        if sorted(record["required"]["ids"]) != entry["required_ids"]:
            raise ValueError("component required set mismatch")
        plan = load(target / entry["checks_path"])
        if (plan.get("approved_required_binding") != entry
                or plan.get("approval_status") != "approved"
                or plan.get("approved_content_hash") != entry["config_hash"]
                or entry["source_identity"] != {
                    "path": plan.get("source_spec_path"), "hash": plan.get("source_hash")}):
            raise ValueError("current approved config/source binding differs")
        check_pins([entry["evaluator"], entry["required_runtime"]]
                        + entry["evaluator_artifacts"], target)
        # Reuse the approved evaluator's existing pure content-identity helper,
        # not its run/check/score functions. A remembered approved_hash field
        # alone cannot detect honest edits to the frozen check bodies.
        identity = _source_module(
            "_approved_config_identity", target / entry["evaluator"]["path"],
            entry["evaluator"]["hash"])
        if identity.plan_content_hash(plan) != entry["config_hash"]:
            raise ValueError("current approved config content differs")
        fragment = (target / entry["checks_path"]).parent / "oracle.sh.fragment"
        if (file_hash(fragment) != entry["fragment_hash"]
                or fragment.read_text().rstrip() not in (target / "oracle.sh").read_text()):
            raise ValueError("live required fragment differs")
        checks = {c["id"]: c for c in plan.get("checks", [])}
        if any("result_artifact" in c for c in checks.values()):
            expected_ids = sorted(
                list(checks) + [c["id"] for c in plan.get("residual_judgment", [])])
            if sorted(e["check_id"] for e in record["evidence"]) != expected_ids:
                raise ValueError("extra/omitted/duplicate output evidence ID")
            for evidence in record["evidence"]:
                check = checks.get(evidence["check_id"])
                if check is not None and "result_artifact" in check:
                    validate_output_references(check, evidence, run_id, target)
        # Compare interpreted channels as published, not observations or grades.
        for item in record["required"]["items"]:
            if {**item, "component": entry["component"]} not in required["items"]:
                raise ValueError("component required item missing from overall carrier")


_INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)


def accept(target, payload, returncode, run_id):
    """Accept exactly this invocation once. No latest pointers or scalar trust."""
    target = Path(target).resolve()
    reference = None
    try:
        if (isinstance(payload, dict) and "schema_version" not in payload
                and "required" not in payload and "kind" not in payload
                and not enabled(target) and type(payload.get("exit_code")) is int
                and payload["exit_code"] in (0, 1, 2) and payload["exit_code"] == returncode):
            return payload  # legacy no-policy gateway adapter, not a v2 downgrade
        version = _version(payload)
        if returncode != payload["exit_code"]:
            raise ValueError("gate subprocess exit differs from payload")
        if version == 1:
            if enabled(target):
                raise ValueError("enabled policy cannot downgrade to gate v1")
            return payload
        if payload.get("run_id") != run_id:
            raise ValueError("stale/replayed gate invocation")
        path = target / ".servo/gate-runs" / run_id / "gate.json"
        reference = {"path": str(path), "hash": file_hash(path)}
        _validate(target, payload, reference)
        # Exclusive consumer claim, distinct from producer publication. Reports
        # use read(), so multiple reports may inspect the same immutable run.
        publish(path.with_name("consumer-accepted.json"), reference)
        return {**payload, "oracle": payload, "gate_ref": reference}
    except _INVALID as exc:
        return _consumer_refuse(payload, exc, reference)


def read(target, record, *, require_v2=False):
    """Revalidate a recorded oracle + gate_ref without claiming or executing."""
    if not isinstance(record, dict):
        return _consumer_refuse(record, "invalid consumer record")
    payload = record.get("oracle", record)
    reference = record.get("gate_ref")
    try:
        if record.get("consumer_error"):
            raise ValueError(record["consumer_error"])  # invalid acceptance stays refused
        if _version(payload) == 1:
            if require_v2:
                raise ValueError("enabled dispatch requires an overall gate v2 carrier")
            return payload  # historical v1 remains historical, no auto-upgrade
        _validate(Path(target).resolve(), payload, reference)
        return {**payload, "oracle": payload, "gate_ref": reference}
    except _INVALID as exc:
        return _consumer_refuse(payload, exc, reference)


def fields(result):
    """Additive consumer record fields; original v1 shapes stay unchanged."""
    if "oracle" not in result:
        return {}
    return {
        **{key: result[key] for key in ("oracle", "gate_ref", "consumer_error") if key in result},
        "oracle_reason": result.get("oracle_reason", result.get("reason")),
    }


def guidance(result):
    raw = result.get("oracle") or result
    required = raw.get("required") if isinstance(raw, dict) else None
    required = required if isinstance(required, dict) else {}
    entries = required.get("items")
    entries = entries if isinstance(entries, list) else []
    items = "; ".join("{}: {} ({})".format(i.get("id"), i.get("status"), i.get("reason"))
                      for i in entries if isinstance(i, dict))
    reference = result.get("gate_ref") or {}
    reference = reference if isinstance(reference, dict) else {}
    if result.get("exit_code") == 2:
        action = "Repair evidence acquisition/bindings, then rerun; completion is unavailable."
    else:
        action = "Inspect the assertion evidence, repair the implementation, then rerun the gate."
    return "{}. {} {} gate={} hash={}. Policy changes require reviewed reapproval.".format(
        result.get("reason"), items, action, reference.get("path"), reference.get("hash"))


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    # Hand-rolled subcommand dispatch (mirrors init.py's `detect` shape).
    # Keeps the bare `gate.py <target>` form working alongside `gate.py audit <target>`.
    if argv and argv[0] == "oracle":
        # Driver entry for `.servo/gate.py oracle "$0"` (required-policy installs).
        try:
            return oracle(Path.cwd())
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("required runtime refused: " + str(exc), file=sys.stderr)
            return 2

    if argv and argv[0] == "audit":
        audit_parser = argparse.ArgumentParser(
            prog="gate.py audit",
            description="Print the servo install manifest without invoking the oracle.",
        )
        audit_parser.add_argument(
            "target",
            type=Path,
            help="Path to the servo-scaffolded target project.",
        )
        audit_parser.add_argument(
            "--json",
            action="store_true",
            dest="json_mode",
            help="Emit the manifest verbatim as JSON instead of the human summary.",
        )
        args = audit_parser.parse_args(argv[1:])
        return run_audit(args.target.resolve(), json_mode=args.json_mode)

    parser = argparse.ArgumentParser(
        prog="gate.py",
        description=(
            "Run the scaffolded oracle.sh against a target and emit a "
            "closed-contract exit code (0 = pass, 1 = below threshold, "
            "2 = env error) with a structured stdout summary."
        ),
    )
    parser.add_argument(
        "target",
        type=Path,
        help="Path to the target project (contains oracle.sh and .servo/install.json).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_mode",
        help="Emit one-line JSON instead of the default text summary.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Re-emit the oracle's raw stdout/stderr beneath the summary.",
    )
    parser.add_argument(
        "--usd-budget-context",
        action="store_true",
        help=(
            "For USD-bounded orchestration only: refuse registered unpriced "
            "oracle components before invocation. Standalone attended scoring "
            "does not require this flag (ADR-0041)."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help=(
            "Bound the oracle's runtime in seconds. 0 disables the timeout. "
            f"Defaults to ${_TIMEOUT_ENV_VAR} env var, or "
            f"{DEFAULT_TIMEOUT_SECONDS}s if neither is set."
        ),
    )
    parser.add_argument(
        "--only-done-slices",
        action="store_true",
        dest="only_done",
        help=(
            "For the servo-gate CI job: leave out the spec-oracle of each slice whose "
            "frontmatter status is `draft` or `ready`, and list them on stderr and as "
            "`not_scored`. The Stop hook scores every component."
        ),
    )
    args = parser.parse_args(argv)
    timeout_seconds = _resolve_timeout(args.timeout)
    return run_gate(
        args.target.resolve(),
        json_mode=args.json_mode,
        verbose=args.verbose,
        timeout_seconds=timeout_seconds,
        usd_budget_context=args.usd_budget_context,
        only_done=args.only_done,
    )


if __name__ == "__main__":
    sys.exit(main())
