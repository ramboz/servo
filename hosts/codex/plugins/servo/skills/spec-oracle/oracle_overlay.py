"""servo spec-oracle — slice 006-03 (oracle-overlay), colocated by slice 019-02
(ADR-0023: co-locate durable spec-oracle artifacts with the spec)
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

COMPONENT_PREFIX = "spec_oracle_"
DEFAULT_WEIGHT = 1.0

_SPEC_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

_DRIVER_ANCHOR = r'(?m)^weighted_sum="0"'

_FRAGMENT_TEMPLATE = """# SEED:start __NAME__
__FN__() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "missing: python3 (spec-oracle __SPEC_ID__)" >&2
    return 2
  fi
  python3 "__ENGINE__" \\
    "__ORACLE_DIR__/checks.json" \\
    --base-dir . \\
    --ledger "__ORACLE_DIR__/ledger.jsonl" \\
    --enforce-freeze \\
    --score-only
}
# SEED:end __NAME__"""

_SHARED_ENGINE_PATH = Path(__file__).resolve().parent / "checks.py"
_REQUIRED_RUNTIME = Path(__file__).resolve().parent.parent / "quality-gate/gate.py"
if not _REQUIRED_RUNTIME.is_file():
    _REQUIRED_RUNTIME = (Path(__file__).resolve().parent.parent
                         / "servo-quality-gate/gate.py")

def _required():
    import importlib.util
    spec = importlib.util.spec_from_file_location("required_runtime", _REQUIRED_RUNTIME)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _validate_spec_id(spec_id: str) -> None:
    if not _SPEC_ID_RE.match(spec_id or ""):
        raise ValueError(
            f"invalid spec id {spec_id!r}: must match {_SPEC_ID_RE.pattern}")
    if not re.search(r"[A-Za-z0-9]", spec_id):
        raise ValueError(
            f"invalid spec id {spec_id!r}: must contain an alphanumeric character")

def component_name(spec_id: str) -> str:
    """The oracle component name for a spec id — a shell-safe identifier."""
    _validate_spec_id(spec_id)
    slug = re.sub(r"[^0-9A-Za-z]+", "_", spec_id).strip("_")
    return COMPONENT_PREFIX + slug

def render_fragment(spec_id: str, *, spec_oracle_dir: str,
                    vendor_engine: bool = False) -> str:
    """Return the `# SEED:start/end` block (the score function) for a spec id."""
    name = component_name(spec_id)
    engine = (f"{spec_oracle_dir}/checks.py" if vendor_engine
             else str(_SHARED_ENGINE_PATH))
    return (_FRAGMENT_TEMPLATE
            .replace("__NAME__", name)
            .replace("__FN__", "score_" + name)
            .replace("__SPEC_ID__", spec_id)
            .replace("__ENGINE__", engine)
            .replace("__ORACLE_DIR__", spec_oracle_dir))

def _legacy_oracle_dir(target: Path, spec_id: str) -> Path:
    """The pre-019-02 artifact location (``<target>/.servo/spec-oracles/<id>/``)."""
    return target / ".servo" / "spec-oracles" / spec_id

def oracle_dir_for_spec(spec_dir: Path, spec_id: str, *,
                        target: Optional[Path] = None) -> Path:
    """The one shared path helper: where a spec-oracle's durable artifacts"""
    _validate_spec_id(spec_id)
    new_dir = spec_dir / "oracle" / spec_id
    if target is not None and not (new_dir / "checks.json").is_file():
        legacy_dir = _legacy_oracle_dir(target, spec_id)
        if (legacy_dir / "checks.json").is_file():
            return legacy_dir
    return new_dir

def _ignore_run_files(oracle_dir: Path) -> None:
    """Every oracle run appends to ledger.jsonl, and with required checks also writes
    runs/<id>/result.json: keep both out of git, or `ready launch` refuses a dirty tree and
    a dispatcher that publishes only from a clean worktree never does, and jig's turn check
    blocks UNCOMMITTED on them (bug 011)."""
    ignore = oracle_dir / ".gitignore"
    lines = ignore.read_text().splitlines() if ignore.is_file() else []
    missing = [x for x in ("ledger.jsonl", "/runs/", "__pycache__/") if x not in lines]
    if missing:
        ignore.write_text("".join(f"{line}\n" for line in lines + missing))


def ci_runs_the_gate(target: Path) -> bool:
    """True where `init` scaffolded the servo-gate check: CI has no plugin to point at."""
    return (target / ".github" / "workflows" / "servo-gate.yml").is_file()


def approved_mode(target: Path, oracle_dir: Path) -> Optional[bool]:
    """True if the approved fragment runs the copy beside the plan, False if it runs a
    plugin, None if nothing is approved."""
    try:
        plan = json.loads((oracle_dir / "checks.json").read_text())
        fragment = (oracle_dir / "oracle.sh.fragment").read_text()
    except (OSError, ValueError):
        return None
    if not isinstance(plan, dict) or plan.get("approval_status") != "approved":
        return None
    engine = re.search(r'"([^"\n]*checks\.py)"', fragment)
    return bool(engine) and (
        (target / engine.group(1)).resolve() == (oracle_dir / "checks.py").resolve())


def generate(target: Path, spec_dir: Path, spec_id: str, *,
            vendor_engine: Optional[bool] = None, keep_copies: bool = False) -> dict:
    """Write the fragment, and a copy of the check engine where it is needed. `approve`
    takes a copy it finds as the engine in use, so one that is not needed goes."""
    _validate_spec_id(spec_id)
    oracle_dir = oracle_dir_for_spec(spec_dir, spec_id, target=target)
    checks_json = oracle_dir / "checks.json"
    if not checks_json.is_file():
        raise FileNotFoundError(
            f"no plan to compile: {checks_json} not found "
            f"(run the spec-oracle planner first)")
    if vendor_engine is None:  # a new generate needs a new approval: choose afresh
        vendor_engine = ci_runs_the_gate(target)

    try:
        rel_oracle_dir = oracle_dir.resolve().relative_to(target.resolve())
    except ValueError:
        rel_oracle_dir = oracle_dir.resolve()

    fragment_path = oracle_dir / "oracle.sh.fragment"
    fragment_path.write_text(
        render_fragment(spec_id, spec_oracle_dir=str(rel_oracle_dir),
                        vendor_engine=vendor_engine) + "\n")

    _ignore_run_files(oracle_dir)
    result = {"fragment": fragment_path}
    copies = {oracle_dir / "checks.py": _SHARED_ENGINE_PATH,
              oracle_dir / "gate.py": _REQUIRED_RUNTIME}
    for copy, source in copies.items():
        if not vendor_engine:
            copy.unlink(missing_ok=True)
        elif not (keep_copies and copy.is_file()):
            shutil.copyfile(source, copy)
    if vendor_engine:
        result["checks_py"] = oracle_dir / "checks.py"

    return result

def install(target: Path, spec_dir: Path, spec_id: str,
           weight: float = DEFAULT_WEIGHT, *, vendor_engine: Optional[bool] = None,
           enable_required: bool = False) -> bool:
    """Splice the overlay component into ``<target>/oracle.sh``; return whether it runs
    a copy of the engine kept in the repo."""
    _validate_spec_id(spec_id)
    oracle = target / "oracle.sh"
    if not oracle.is_file():
        raise FileNotFoundError(
            f"oracle.sh not found: {oracle} (scaffold the target first)")

    oracle_dir = oracle_dir_for_spec(spec_dir, spec_id, target=target)
    # An explicit choice wins, then what was approved, then whether CI needs the copy.
    approved = approved_mode(target, oracle_dir)
    if vendor_engine is None:
        vendor_engine = ci_runs_the_gate(target) if approved is None else approved
    required = _required()
    plan = required.load(oracle_dir / "checks.json")
    mode = required.policy_mode(plan)
    opted_in = required.enabled(target)
    if enable_required:
        if mode is None:
            raise ValueError("--enable-required needs explicit approved policy")
        _install_required(target, oracle_dir, spec_id, plan, weight, vendor_engine)
        return vendor_engine
    if mode is not None or opted_in:
        raise ValueError("explicit install --enable-required required; no downgrade")
    # Installing must not swap an approved copy for a newer plugin's: `generate` does that.
    generate(target, spec_dir, spec_id, vendor_engine=vendor_engine,
             keep_copies=approved is True)
    try:
        rel_oracle_dir = oracle_dir.resolve().relative_to(target.resolve())
    except ValueError:
        rel_oracle_dir = oracle_dir.resolve()

    name = component_name(spec_id)
    fragment = render_fragment(spec_id, spec_oracle_dir=str(rel_oracle_dir),
                               vendor_engine=vendor_engine)
    text = oracle.read_text()

    block_re = re.compile(
        r"# SEED:start " + re.escape(name) + r"\n.*?# SEED:end "
        + re.escape(name) + r"\n", re.DOTALL)
    if block_re.search(text):
        text = block_re.sub(lambda _m: fragment.rstrip() + "\n", text, count=1)
    else:
        text, n = re.subn(
            _DRIVER_ANCHOR,
            lambda m: fragment.rstrip() + "\n\n" + m.group(0),
            text, count=1)
        if n == 0:
            raise ValueError(
                "could not find the driver-loop anchor in oracle.sh; "
                "is this a servo-scaffolded oracle?")

    entry = f'"{name}:{weight}"'
    entry_re = re.compile(r'"' + re.escape(name) + r':[^"]*"')
    if entry_re.search(text):
        text = entry_re.sub(lambda _m: entry, text, count=1)
    else:
        text, n = re.subn(r"COMPONENTS=\(\s*\n",
                          lambda _m: f'COMPONENTS=(\n  {entry}\n', text, count=1)
        if n == 0:
            raise ValueError("could not find COMPONENTS=( in oracle.sh")

    oracle.write_text(text)
    return vendor_engine

def _install_required(target, oracle_dir, spec_id, plan, weight, vendor_engine):
    """Preflight everything before changing any installation artifact."""
    runtime = _required()
    runtime.finite(weight)
    if weight < 0:
        raise ValueError("negative weight")
    name = component_name(spec_id)
    entry = plan.get("approved_required_binding")
    if not isinstance(entry, dict) or entry.get("component") != name:
        raise ValueError("required binding unapproved")
    runtime.validate_binding(entry, plan, _load_engine().plan_content_hash(plan), target)
    expected_engine = (oracle_dir / "checks.py" if vendor_engine else _SHARED_ENGINE_PATH)
    if entry["evaluator"]["path"] != runtime.policy_path(expected_engine, target):
        raise ValueError("evaluator install mode differs from approval; "
                         "generate and approve again to change it")
    text = (target / "oracle.sh").read_text()
    runtime.quality_components(text)
    if runtime.enabled(target):
        policy, _ = runtime.installed_policy(target)
        if not text.endswith(runtime.DRIVER):
            raise ValueError("unsupported customized required driver")
        prefix = text[:-len(runtime.DRIVER)]
        if runtime.driver_identity(prefix) != policy["driver_prefix_hash"]:
            raise ValueError("unsupported customized required driver")
    else:
        templates = Path(__file__).resolve().parents[2] / "templates"
        if not templates.is_dir():
            templates = Path(__file__).resolve().parents[2] / "servo/templates"
        template = (templates / "oracle.sh.template").read_text()

        def normalize(value):
            value = re.sub(r"^COMPONENTS=\(.*?^\)", "COMPONENTS=()", value,
                           flags=re.S | re.M)
            value = re.sub(r"^# SEED:start [^\n]+\n.*?^# SEED:end [^\n]+",
                           "", value, flags=re.S | re.M)
            value = value.replace("{{COMPONENTS_LIST}}", "").replace("{{SEED_BLOCKS}}", "")
            value = re.sub(r"^# \(no SEED blocks.*\n", "", value, flags=re.M)
            value = value.replace("no signals detected — populate # SEED: blocks manually",
                                  "{{NO_COMPONENTS_MESSAGE}}")
            value = value.replace("no components registered", "{{NO_COMPONENTS_MESSAGE}}")
            runtime.threshold_default(value)
            value = re.sub(r'^THRESHOLD="\$\{THRESHOLD:-[^}\n]*\}"$',
                           'THRESHOLD="${THRESHOLD:-<numeric-default>}"', value, flags=re.M)
            return "\n".join(line for line in value.splitlines() if line.strip())
        if normalize(text) != normalize(template):
            raise ValueError("unsupported customized oracle driver; keep canonical driver")
        seed_spans = [match.span() for match in re.finditer(
            r"^# SEED:start [^\n]+\n.*?^# SEED:end [^\n]+", text, re.S | re.M)]
        anchors = [match for match in re.finditer(_DRIVER_ANCHOR, text)
                   if not any(start <= match.start() < end for start, end in seed_spans)]
        if len(anchors) != 1:
            raise ValueError("unsupported oracle driver boundary")
        prefix = text[:anchors[0].start()]
        policy = {"schema_version": 1, "kind": "required_policy", "components": [],
                  "runtime_hash": runtime.file_hash(_REQUIRED_RUNTIME),
                  "driver_prefix_hash": runtime.driver_identity(prefix)}
    fragment = (oracle_dir / "oracle.sh.fragment").read_text().rstrip()
    block = re.compile(r"# SEED:start " + re.escape(name)
                       + r"\n.*?# SEED:end " + re.escape(name), re.S)
    if block.search(prefix):
        prefix = block.sub(lambda _: fragment, prefix)
    else:
        prefix = prefix.rstrip() + "\n\n" + fragment + "\n\n"
    entry_re = re.compile(r'"' + re.escape(name) + r':[^"]*"')
    replacement = f'"{name}:{weight}"'
    if entry_re.search(prefix):
        prefix = entry_re.sub(lambda _: replacement, prefix)
    else:
        prefix = prefix.replace("COMPONENTS=(\n", "COMPONENTS=(\n  " + replacement + "\n", 1)
    policy["components"] = sorted(
        [e for e in policy["components"] if e["component"] != name]
        + ([entry] if entry["enabled"] else []), key=lambda e: e["component"])
    policy["runtime_hash"] = runtime.file_hash(_REQUIRED_RUNTIME)
    manifest_path = target / ".servo/install.json"
    manifest = runtime.load(manifest_path)
    manifest["required_policy"] = {"schema_version": 1,
                                   "hash": runtime.digest(runtime.canonical(policy))}
    shutil.copyfile(_REQUIRED_RUNTIME, target / ".servo/gate.py")
    (target / ".servo/required-policy.json").write_bytes(runtime.canonical(policy))
    (target / "oracle.sh").write_text(prefix + runtime.DRIVER)
    manifest_path.write_bytes(runtime.canonical(manifest))

def uninstall(target: Path, spec_id: str) -> None:
    """Remove the overlay component from ``oracle.sh``, keeping the artifacts."""
    _validate_spec_id(spec_id)
    oracle = target / "oracle.sh"
    if not oracle.is_file():
        raise FileNotFoundError(f"oracle.sh not found: {oracle}")

    name = component_name(spec_id)
    runtime = _required()
    if runtime.enabled(target):
        policy, _ = runtime.installed_policy(target)
        if any(e["component"] == name for e in policy["components"]):
            raise ValueError("still-required component; disable, review, approve and install first")
    text = oracle.read_text()
    block_re = re.compile(
        r"# SEED:start " + re.escape(name) + r"\n.*?# SEED:end "
        + re.escape(name) + r"\n", re.DOTALL)
    text = block_re.sub("", text)
    text = re.sub(r'[ \t]*"' + re.escape(name) + r':[^"]*"\n', "", text)
    oracle.write_text(text)

def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()

def _sha256_file(path: Path) -> str:
    return _sha256(path.read_bytes())

# Only `key:`, `- item`, `# comment` and indented lines, and no numbered item: `---` rules around
# a criterion are not frontmatter.
_FRONTMATTER_RE = re.compile(
    rb"\A---[ \t]*\r?\n((?:(?:[\w-]+:|- |#|[ \t]+(?!\d+[.)])\S)[^\r\n]*\r?\n)*?)---[ \t]*\r?$",
    re.MULTILINE)
_STATUS_LINE_RE = re.compile(rb"^status:[^\r\n]*", re.MULTILINE)

def _with_status(source: bytes, value: bytes) -> bytes:
    """The spec with this `status:` in its frontmatter; as it is unless it has exactly one."""
    front = _FRONTMATTER_RE.match(source)
    lines = list(_STATUS_LINE_RE.finditer(source, *front.span(1))) if front else []
    if len(lines) != 1:
        return source
    return source[:lines[0].start()] + b"status:" + value + source[lines[0].end():]

def spec_hash(source: bytes) -> str:
    """What a plan records of its spec. The frontmatter `status:` is left out: a slice that
    moves from `ready` to `done` asks for nothing new (bug 014)."""
    return _sha256(_with_status(source, b""))

def _same_spec(source: bytes, planned_hash: str) -> bool:
    """Up to 1.0.0-beta.4 a plan recorded the hash of the whole file, as a plan written by
    hand may still do. So try the file as it is, and with each status that jig allows."""
    return planned_hash in (spec_hash(source), _sha256(source), *(
        _sha256(_with_status(source, b" " + status)) for status in (b"draft", b"ready", b"done")))

def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _load_module(name: str, path: Path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _load_engine():
    """Import the sibling check engine for the negative-control runner."""
    return _load_module("checks_engine", _SHARED_ENGINE_PATH)

def approve(target: Path, spec_dir: Path, spec_id: str) -> dict:
    """Freeze the overlay: verify source fidelity, prove every negative control"""
    _validate_spec_id(spec_id)
    oracle_dir = oracle_dir_for_spec(spec_dir, spec_id, target=target)
    checks_json = oracle_dir / "checks.json"
    if not checks_json.is_file():
        raise FileNotFoundError(f"no plan to approve: {checks_json}")
    runtime = _required()
    plan = runtime.load(checks_json)
    mode = runtime.policy_mode(plan)

    source_path = plan.get("source_spec_path")
    source_hash = plan.get("source_hash")
    if source_path and source_hash:
        src = target / source_path
        if not src.is_file():
            raise ValueError(f"source spec missing: {source_path}; re-plan first")
        if not _same_spec(src.read_bytes(), source_hash):
            raise ValueError(
                f"source spec changed since planning ({source_path}); "
                f"re-plan before approving")

    engine = _load_engine()
    for check in plan.get("checks", []):
        # A check the engine can never run (never elaborated, unknown family) makes every
        # oracle run exit 2, and the gate fails open on that (W18 live run).
        problem = engine.elaboration_error(check)
        if problem:
            raise ValueError(f"check {check.get('id')!r} cannot run ({problem}); "
                             f"elaborate it in checks.json before approving")
        control = check.get("negative_control")
        if isinstance(control, dict):
            mutated = {**check, **control}
            mutated.pop("negative_control", None)
            evidence = engine.run_check(mutated, target)
            if evidence.get("status") != "fail":
                raise ValueError(
                    f"negative control for {check.get('id')!r} did not fail "
                    f"(status={evidence.get('status')!r}); the check is not "
                    f"falsifiable — fix the control before approving")

    artifacts = {}
    fragment = oracle_dir / "oracle.sh.fragment"
    if not fragment.is_file():
        raise FileNotFoundError(
            "missing generated artifact oracle.sh.fragment; "
            "run install/generate first")
    artifacts["oracle.sh.fragment"] = _sha256_file(fragment)
    vendored_engine = oracle_dir / "checks.py"
    if vendored_engine.is_file():
        artifacts["checks.py"] = _sha256_file(vendored_engine)

    plan["approved_artifacts"] = artifacts
    plan["approved_content_hash"] = engine.plan_content_hash(plan)
    if mode is not None:
        engine_path = vendored_engine if vendored_engine.is_file() else _SHARED_ENGINE_PATH
        runtime_path = (oracle_dir / "gate.py" if vendored_engine.is_file()
                        else _REQUIRED_RUNTIME)
        plan["approved_required_binding"] = runtime.binding(
            plan, component_name(spec_id), checks_json, engine_path,
            runtime_path, fragment, target,
            threshold=runtime.threshold_default((target / "oracle.sh").read_text()))
    plan["approval_status"] = "approved"
    plan["approved_at"] = _iso_now()
    # The planner imports this module, so it is loaded only here. plan.md goes first: a plan
    # that cannot be shown for review is not approved.
    plan_md = _load_module("oracle_plan", Path(__file__).with_name("oracle_plan.py")
                           ).render_plan_md(plan)
    (oracle_dir / "plan.md").write_text(plan_md)
    checks_json.write_text(json.dumps(plan, indent=2) + "\n")
    return plan

def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="oracle_overlay.py",
        description="Install a spec-oracle as an oracle.sh component.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("generate", "install", "approve"):
        sp = sub.add_parser(cmd)
        sp.add_argument("target")
        sp.add_argument("spec_dir")
        sp.add_argument("spec_id")
        if cmd == "install":
            sp.add_argument("--weight", type=float, default=DEFAULT_WEIGHT)
            sp.add_argument("--enable-required", action="store_true")
        if cmd in ("generate", "install"):
            sp.add_argument("--vendor-engine", dest="vendor_engine",
                            action=argparse.BooleanOptionalAction, default=None,
                            help="copy checks.py beside the plan, or point at this "
                                 "machine's plugin. Default: copy when the repo has the "
                                 "servo-gate workflow; install keeps what was approved")
    sp = sub.add_parser("uninstall")
    sp.add_argument("target")
    sp.add_argument("spec_id")
    args = parser.parse_args(argv)

    target = Path(args.target)
    try:
        if args.cmd == "generate":
            spec_dir = Path(args.spec_dir)
            paths = generate(target, spec_dir, args.spec_id,
                             vendor_engine=args.vendor_engine)
            print(f"servo: generated overlay for {args.spec_id} -> "
                  f"{paths['fragment'].parent}")
        elif args.cmd == "install":
            spec_dir = Path(args.spec_dir)
            vendored = install(target, spec_dir, args.spec_id, args.weight,
                               vendor_engine=args.vendor_engine,
                               enable_required=args.enable_required)
            if ci_runs_the_gate(target) and not vendored:
                print(f"warning: {args.spec_id} runs the plugin at {_SHARED_ENGINE_PATH}, "
                      "which CI does not have, so the servo-gate check can only fail. Run "
                      "generate, approve and install again.",
                      file=sys.stderr)
            print(f"servo: installed component {component_name(args.spec_id)} "
                  f"into {target / 'oracle.sh'}")
        elif args.cmd == "uninstall":
            uninstall(target, args.spec_id)
            print(f"servo: removed component {component_name(args.spec_id)} "
                  f"from {target / 'oracle.sh'} (artifacts kept)")
        elif args.cmd == "approve":
            spec_dir = Path(args.spec_dir)
            approve(target, spec_dir, args.spec_id)
            print(f"servo: approved spec-oracle {args.spec_id} "
                  f"(frozen — re-plan to change)")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
