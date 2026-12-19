"""servo spec-oracle — slice 006-01 (evidence-plan), colocated by slice 019-02
(ADR-0023: co-locate durable spec-oracle artifacts with the spec)
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import shlex
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path


def _load_sibling(name: str) -> object:
    """Import a sibling module by path (this dir is not an importable"""
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_oracle_overlay = _load_sibling("oracle_overlay")
oracle_dir_for_spec = _oracle_overlay.oracle_dir_for_spec

SERVO_VERSION = "0.1.0"
PLANNER_VERSION = "0.1.0"
SCHEMA_VERSION = 1

FAMILIES = (
    "command",
    "file_presence",
    "text_invariant",
    "generated_artifact_command",
    "residual_judgment",
)

RESIDUAL_REASON_TASTE = "tone / product positioning / subjective quality judgment"
RESIDUAL_REASON_UNMATCHED = (
    "no deterministic check family matched the criterion text"
)
RESIDUAL_REVIEW = "human or craft-review pass"

def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

_AC_ITEM_RE = re.compile(r"^\s*(\d+)[.)]\s+(.*\S)\s*$")  # `1.` (jig v2) or `1)` (v3)
# jig v3 `lint` accepts any heading or bold label naming acceptance criteria.
_AC_OPENER_RE = re.compile(
    r"^\s*(?:#{1,6}\s+|\*\*\s*)[^\n]*?acceptance\s+criteria\b", re.IGNORECASE)
# A jig v3 slice is identified by its path: docs/specs/NNN-name/slice-MM-x.md -> NNN-MM.
_V3_SLICE_PATH_RE = re.compile(r"(\d+)-[^/]+/slice-(\d+)-[^/]*\.md$")
_SLICE_ID_RE = re.compile(r"^\d+-\d+$")
_SLICE_HEADING_RE = re.compile(
    r"^#{1,6}\s+Slice\s+([0-9A-Za-z][0-9A-Za-z._-]*)\b", re.IGNORECASE)
_HEADING_RE = re.compile(r"^#{1,6}\s+\S")
_BOLD_LABEL_RE = re.compile(r"^\s*\*\*[^*]+\*\*")

def _slice_id_for_line(lines: list, ac_line_idx: int) -> str | None:
    """Return the nearest preceding `## Slice <id>` id, or None."""
    for i in range(ac_line_idx, -1, -1):
        m = _SLICE_HEADING_RE.match(lines[i])
        if m:
            return m.group(1)
    return None

def extract_acs(source_text: str, spec_id: str | None = None) -> list:
    """Extract numbered acceptance criteria from spec/slice Markdown."""
    lines = source_text.splitlines()
    acs = []

    in_ac_section = False
    items_in_section = 0
    counters: dict = {}
    pending: dict | None = None

    def flush() -> None:
        nonlocal pending
        if pending is None:
            return
        acs.append({
            "id": f"AC-{pending['scope']}-{pending['n']}",
            "statement": _statement_text(" ".join(pending["parts"])),
            "source_line": pending["source_line"],
            "number": pending["number"],
        })
        pending = None

    for idx, line in enumerate(lines):
        if _AC_OPENER_RE.match(line):
            flush()
            in_ac_section = True
            items_in_section = 0
            continue

        if _HEADING_RE.match(line) or _BOLD_LABEL_RE.match(line):
            closes = _HEADING_RE.match(line) is not None or items_in_section > 0
            if closes:
                flush()
                in_ac_section = False
            continue

        if not in_ac_section:
            continue

        m = _AC_ITEM_RE.match(line)
        if m:
            flush()
            slice_id = (None if _SLICE_ID_RE.match(spec_id or "")
                        else _slice_id_for_line(lines, idx))
            scope = slice_id if slice_id is not None else (spec_id or "SPEC")
            counters[scope] = counters.get(scope, 0) + 1
            items_in_section += 1
            pending = {
                "scope": scope,
                "n": counters[scope],
                "number": int(m.group(1)),  # as written; an id counts positions
                "source_line": idx + 1,
                "parts": [m.group(2)],
            }
            continue

        if pending is not None:
            stripped = line.strip()
            if stripped:
                pending["parts"].append(stripped)

    flush()  # finalize the last AC at end of input
    return acs

def _has_ac_section(source_text: str) -> bool:
    """True when the source has an 'Acceptance Criteria' section opener."""
    return any(
        _AC_OPENER_RE.match(line) for line in source_text.splitlines()
    )

def _warn_if_empty_ac_section(source_text: str, plan: dict,
                              resolved_id: str) -> None:
    """Bug 003: never *silently* yield 0 ACs from a present AC section."""
    if plan["checks"] or plan["residual_judgment"]:
        return
    if _has_ac_section(source_text):
        sys.stderr.write(
            f"warning: spec {resolved_id} has an 'Acceptance Criteria' section "
            "but 0 acceptance criteria parsed — check for a stray heading or "
            "bold label between the header and the numbered list.\n"
        )

def _statement_text(raw: str) -> str:
    """Normalise an AC body: strip a leading ``**Bold label.**`` prefix and"""
    text = raw.strip()
    m = re.match(r"^\*\*(.+?)\*\*\s*(.*)$", text)
    if m:
        label, rest = m.group(1), m.group(2)
        text = (rest.strip() if rest.strip()
                else label.strip())
    return text

def _has(text: str, *needles: str) -> bool:
    return any(n in text for n in needles)

def _has_word(text: str, *words: str) -> bool:
    """Word-boundary match for short/ambiguous tokens."""
    return any(
        re.search(r"\b" + re.escape(w) + r"\b", text) for w in words
    )

def _classify_family(statement: str) -> str:
    """Return the check family for an AC statement (deterministic)."""
    t = statement.lower()

    if (_has(t, "scaffold target", "scaffold tree", "generated tree",
             "generated into", "from the scaffold", "into a tempdir",
             "into a temp dir", "temp scaffold", "scaffolded target")
            or (_has(t, "scaffold") and _has(t, "command", "runs", "run "))):
        return "generated_artifact_command"

    if _has(t, "executable bit", "is present", "is absent", "is removed",
            "is deleted", "exists", "present and", "removed and",
            "absent from", "file is present", "no longer exists",
            "does not exist"):
        return "file_presence"

    if (_has(t, "test suite", "exit code", "exits 0", "exit 0", "exits zero",
             "build passes", "lint passes", "tests pass", "test passes",
             "command runs", "command exits")
            or (_has(t, "command", "verifier", "runs", "build", "lint")
                and (_has(t, "exit", "exits", "pass", "passes", "run", "runs")
                     or _has_word(t, "0", "zero")))):
        return "command"

    if (_has(t, "fails when", "fails if")
            or _has(t, "is excluded")
            or re.search(r"\bdoes\s+not\s+(run|compile|pass|build)\b", t)
            or _has(t, "is never", "never happens")):
        return "command"

    if _has(t, "contains", "containing", "does not contain", "doesn't contain",
            "mentions", "documents", "references", "the string",
            "version string"):
        return "text_invariant"

    return "residual_judgment"

def classify_one(ac: dict) -> dict:
    """Classify a single extracted AC into a check entry."""
    statement = ac["statement"]
    t = statement.lower()

    taste = _has(
        t, "tone", "positioning", "good enough", "appropriate",
        "appropriately", "readable", "reads well", "quality", "taste",
        "elegant", "polished", "feels ",
    )

    if taste:
        family = "residual_judgment"
        reason = RESIDUAL_REASON_TASTE
    else:
        family = _classify_family(statement)
        reason = RESIDUAL_REASON_UNMATCHED if family == "residual_judgment" else None

    entry = {
        "id": ac["id"],
        "statement": statement,
        "family": family,
        "source_line": ac["source_line"],
    }
    if family == "residual_judgment":
        entry["reason"] = reason
        entry["suggested_review"] = RESIDUAL_REVIEW
    return entry

def classify_acs(acs: list) -> list:
    """Classify a list of extracted ACs."""
    return [classify_one(ac) for ac in acs]

def _spec_id_from_path(spec_path: Path) -> str:
    """A slice file's id (`NNN-MM`, from its path, so slices of one spec never share an
    oracle dir); otherwise the spec file's parent directory name."""
    m = _V3_SLICE_PATH_RE.search(spec_path.as_posix())
    return f"{m.group(1)}-{m.group(2)}" if m else spec_path.parent.name

# ---------------------------------------------------------------- tests that already exist

_AC_TEST_RE = re.compile(r"^test_ac_?0*(\d+)(?![0-9])", re.IGNORECASE)
_SLICE_REF_RE = re.compile(r"(?<![\w-])(\d{3,}-\d{2,})(?![\w-])")
_SLICE_PATH_REF_RE = re.compile(r"(?<!\d)(\d+)-[^/\s]+/slice-(\d+)-")
_SKIP_DIRS = {"node_modules", "site-packages", "build", "dist", "__pycache__"}


def _test_files(target: Path):
    for folder, dirs, files in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")
                         and not os.path.exists(os.path.join(folder, d, "pyvenv.cfg")))
        for name in sorted(files):
            if re.match(r"(test_.*|.*_test)\.py$", name):
                yield Path(folder) / name


def _ac_tests_in(text: str) -> list:
    """(criterion number, pytest name) of each test pytest would collect in this file."""
    try:
        with warnings.catch_warnings():  # about the target's code, not for this reader
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found = []

    def collect(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                m = _AC_TEST_RE.match(node.name)
                if m:
                    found.append((int(m.group(1)), prefix + node.name))
            elif isinstance(node, ast.ClassDef) and (
                    node.name.startswith("Test")
                    or any(ast.unparse(b).endswith("TestCase") for b in node.bases)):
                collect(node.body, f"{prefix}{node.name}::")
    collect(tree.body)
    return found


def find_ac_tests(target: Path, scopes: set) -> tuple:
    """({AC id: [pytest node ids]}, files left out). Criterion numbers repeat from slice to
    slice, so a file counts only for the one slice it names: in its file name, or else in
    its text if it names no other."""
    tests, left_out = {}, []
    for path in _test_files(target):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue
        found = _ac_tests_in(text)
        if not found:
            continue
        rel = path.relative_to(target).as_posix()
        stem = path.stem.replace("_", "-")
        named = set(re.findall(r"(?<!\d)\d{3,}-\d{2,}(?!\d)", stem))
        if not named:
            named = set(_SLICE_REF_RE.findall(text)) | {
                f"{a}-{b}" for a, b in _SLICE_PATH_REF_RE.findall(text)}
        if not named or (len(named) > 1 and named & scopes):
            left_out.append(rel)
        for scope in named & scopes if len(named) == 1 else ():
            for n, name in found:
                tests.setdefault(f"AC-{scope}-{n}", []).append(f"{rel}::{name}")
    return tests, left_out


def _tests_by_ac(acs: list, target: Path) -> dict:
    """{AC id: [pytest node ids]}; says on stderr which tests it could not use."""
    numbers: dict = {}
    for ac in acs:
        scope = ac["id"][len("AC-"):].rpartition("-")[0]
        if _SLICE_ID_RE.match(scope):
            numbers.setdefault(scope, []).append(ac["number"])
    if not numbers:
        return {}
    tests, left_out = find_ac_tests(target, set(numbers))
    # An id counts positions, and the list parser also counts a nested item or a wrapped line
    # that starts with a number. The wrong test is worse evidence than none.
    for scope, written in numbers.items():
        if written != list(range(1, len(written) + 1)):
            found = [i for i in tests if i.startswith(f"AC-{scope}-")]
            for i in found:
                del tests[i]
            if found:
                sys.stderr.write(
                    f"note: the test_acN tests for {scope} were not used, because its criteria "
                    f"are numbered {', '.join(map(str, written))}. Number them 1, 2, 3, with no "
                    "other numbered lines between them, then plan again.\n")
    if left_out and any(ac["id"] not in tests for ac in acs):
        sys.stderr.write(
            f"note: {', '.join(left_out)}: the test_acN tests were not used, because the file "
            "does not name exactly one slice. Put the slice id in the file name or its "
            "docstring, then plan again.\n")
    return tests


def build_plan(source_text: str, *, spec_id: str, source_spec_path: str,
               source_hash: str, target: Path | None = None) -> dict:
    """Build the full checks.json payload from spec source text. With a target, a criterion
    that already has tests gets the command that runs them."""
    acs = extract_acs(source_text, spec_id=spec_id)
    classified = classify_acs(acs)
    tests = _tests_by_ac(acs, target) if target is not None else {}
    for entry in classified:
        if entry["id"] in tests:
            entry["family"] = "command"
            entry["command"] = ["python3", "-m", "pytest", "-q", *tests[entry["id"]]]

    checks = []
    residual = []
    for entry in classified:
        if entry["family"] == "residual_judgment":
            residual.append({
                "id": entry["id"],
                "statement": entry["statement"],
                "source_line": entry["source_line"],
                "reason": entry["reason"],
                "suggested_review": entry["suggested_review"],
            })
        else:
            checks.append({
                "id": entry["id"],
                "statement": entry["statement"],
                "family": entry["family"],
                "source_line": entry["source_line"],
                "status": "planned",
                **({"command": entry["command"]} if "command" in entry else {}),
            })

    return {
        "schema_version": SCHEMA_VERSION,
        "spec_id": spec_id,
        "source_spec_path": source_spec_path,
        "source_hash": source_hash,
        "planner_version": PLANNER_VERSION,
        "generated_at": iso_now(),
        "checks": checks,
        "residual_judgment": residual,
    }

def _cell(value) -> str:
    return " ".join(str("" if value is None else value).split()).replace("|", "\\|")


def _what_runs(check: dict) -> str:
    """The command a check runs or the path it reads, for a table cell."""
    value = check.get("command") or check.get("path")
    if not value:
        return "_to fill in_"
    return f"`{_cell(shlex.join(map(str, value)) if isinstance(value, (list, tuple)) else value)}`"


def render_plan_md(plan: dict) -> str:
    """Render the human-reviewable plan.md from a checks.json payload. `approve` renders it
    again, so hand-written entries with fields missing must not break it."""
    lines = [
        f"# Spec-oracle plan — {plan.get('spec_id')}",
        "",
        f"- **Source spec:** `{plan.get('source_spec_path')}`",
        f"- **Source hash:** `{plan.get('source_hash')}`",
        f"- **Planner version:** {plan.get('planner_version')}",
        f"- **Generated:** {plan.get('generated_at')}",
        f"- **Status:** {plan.get('approval_status', 'draft')}",
        "",
        "> Written from `checks.json` by the planner, and again by `approve`. "
        "Edit `checks.json`, not this file. A re-plan is required when the "
        "source spec hash changes.",
        "",
        "## Deterministic checks",
        "",
    ]

    if plan.get("checks"):
        lines.append("| AC | Family | Runs or reads | Source line | Statement |")
        lines.append("|---|---|---|---|---|")
        for c in plan["checks"]:
            lines.append(
                f"| {_cell(c.get('id'))} | `{_cell(c.get('family'))}` | {_what_runs(c)} | "
                f"{_cell(c.get('source_line'))} | {_cell(c.get('statement'))} |")
    else:
        lines.append("_No deterministic checks planned._")

    lines += [
        "",
        "## Residual judgment (not deterministic in v1)",
        "",
    ]

    if plan.get("residual_judgment"):
        lines.append("| AC | Source line | Reason | Suggested review |")
        lines.append("|---|---|---|---|")
        for r in plan["residual_judgment"]:
            lines.append("| " + " | ".join(_cell(r.get(k)) for k in (
                "id", "source_line", "reason", "suggested_review")) + " |")
    else:
        lines.append("_No residual-judgment ACs — every criterion is "
                     "deterministically coverable._")

    lines.append("")
    return "\n".join(lines)

def plan_target(target: Path, spec_path: Path, spec_id: str | None,
                *, source_spec_path: str | None = None) -> dict:
    """Read the spec and write plan.md + checks.json beside it."""
    if not target.exists():
        raise FileNotFoundError(f"target does not exist: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"target is not a directory: {target}")
    if not spec_path.exists():
        raise FileNotFoundError(f"spec path does not exist: {spec_path}")
    if not spec_path.is_file():
        raise IsADirectoryError(f"spec path is not a file: {spec_path}")

    source_bytes = spec_path.read_bytes()
    source_text = source_bytes.decode("utf-8", errors="replace")
    source_hash = "sha256:" + hashlib.sha256(source_bytes).hexdigest()
    resolved_id = spec_id or _spec_id_from_path(spec_path)

    plan = build_plan(
        source_text,
        spec_id=resolved_id,
        source_spec_path=source_spec_path or str(spec_path),
        source_hash=source_hash,
        target=target,
    )
    _warn_if_empty_ac_section(source_text, plan, resolved_id)

    out_dir = oracle_dir_for_spec(spec_path.parent, resolved_id, target=target)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "checks.json").write_text(json.dumps(plan, indent=2) + "\n")
    (out_dir / "plan.md").write_text(render_plan_md(plan))
    return plan

def classify_only(spec_path: Path, spec_id: str | None,
                  *, source_spec_path: str | None = None) -> dict:
    """Dry classification: return the plan payload without writing anything."""
    if not spec_path.exists():
        raise FileNotFoundError(f"spec path does not exist: {spec_path}")
    if not spec_path.is_file():
        raise IsADirectoryError(f"spec path is not a file: {spec_path}")

    source_bytes = spec_path.read_bytes()
    source_text = source_bytes.decode("utf-8", errors="replace")
    source_hash = "sha256:" + hashlib.sha256(source_bytes).hexdigest()
    resolved_id = spec_id or _spec_id_from_path(spec_path)
    plan = build_plan(
        source_text,
        spec_id=resolved_id,
        source_spec_path=source_spec_path or str(spec_path),
        source_hash=source_hash,
    )
    _warn_if_empty_ac_section(source_text, plan, resolved_id)
    return plan

def _plan_main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        prog="oracle_plan.py",
        description="Plan a spec-oracle: map a spec's ACs to check families.",
    )
    parser.add_argument("target")
    parser.add_argument("spec_path")
    parser.add_argument("--spec-id", dest="spec_id", default=None)
    args = parser.parse_args(argv)

    target = Path(args.target).resolve()
    spec_path = Path(args.spec_path).resolve()
    try:
        plan = plan_target(target, spec_path, args.spec_id,
                           source_spec_path=args.spec_path)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError,
            ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    out_dir = oracle_dir_for_spec(spec_path.parent, plan["spec_id"], target=target)
    n_checks = len(plan["checks"])
    n_residual = len(plan["residual_judgment"])
    print(
        f"servo: planned spec-oracle for {plan['spec_id']} "
        f"({n_checks} deterministic, {n_residual} residual) -> {out_dir}"
    )
    return 0

def main(argv: list | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    return _plan_main(argv)


if __name__ == "__main__":
    sys.exit(main())
