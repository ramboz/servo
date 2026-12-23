"""
servo init — slices 001-01..001-03

Probe a target project for tests / lint / CI / language signals and drop a
tailored `oracle.sh` + `.servo/install.json` into the target. Components are
composed from per-signal fragments under the runtime's `templates/components/`.

Usage:
    python3 init.py <target> [--force]      # install
    python3 init.py detect <target>         # print detection JSON

An executing Copilot helper owns its `.github` runtime regardless of unrelated
host environment variables. Source/Claude/Codex helpers retain CLAUDE_PLUGIN_ROOT
and the script-parent fallback. Native package metadata lives one parent above
the runtime, in `.plugin/plugin.json`.

Per ADR-0001, test-framework detection prefers jig's `tdd-loop/tdd.py` (via
subprocess) when present at `${CLAUDE_PLUGIN_ROOT}/jig/skills/tdd-loop/tdd.py`,
falling back to the built-in detector below.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SERVO_VERSION = "0.1.0"

# Default composite-score gate. Matches the value baked into
# `templates/oracle.sh.template`. Surfaced as a Threshold decision in
# every scaffolded `<target>/.servo/refinement-todo.md` so the user is
# forced to confirm or tune it.
DEFAULT_THRESHOLD = 0.5

# Default weight per component. Test runners are weighted heavier than lint
# since they're a stronger correctness signal. These are servo's defaults;
# slice 001-04 surfaces them as a refinement-todo so the user can tune.
DEFAULT_WEIGHTS = {
    "pytest": 1.0,
    "vitest": 1.0,
    "jest": 1.0,
    "node_test": 1.0,
    "cargo": 1.0,
    "go": 1.0,
    "eslint": 0.5,
    "ruff": 0.5,
}

# Component classification for the manifest's `signals` summary.
TEST_COMPONENTS = {"pytest", "vitest", "jest", "node_test", "cargo", "go"}
LINT_COMPONENTS = {"eslint", "ruff"}


def plugin_root() -> Path:
    """Runtime authority (historical name); native package metadata is separate."""
    executing_root = Path(__file__).resolve().parents[2]
    if executing_root.name == ".github":
        return executing_root
    env_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if env_root:
        return Path(env_root).resolve()
    return executing_root


def _templates_root() -> Path:
    """Locate the templates directory in both plugin/source and scaffold modes.

    Scaffold mode (007-03/007-04): this file is vendored to
    `<target>/.claude/skills/servo-init/init.py`, and templates are
    vendored alongside it at `<target>/.claude/servo/templates` (the contract's
    `runtime_root/templates`). `parents[2]` is then `<target>/.claude`, so the
    vendored templates live at `parents[2]/servo/templates`.

    Plugin/source/native mode: that vendored directory does not exist, so we
    fall back to the historical `plugin_root()/templates` location. This keeps the
    bare-positional oracle-install behavior byte-for-byte unchanged in the
    source checkout (where CLAUDE_PLUGIN_ROOT may be set or fall back to
    `parents[2]`, the repo root).
    """
    vendored = Path(__file__).resolve().parents[2] / "servo" / "templates"
    if vendored.is_dir():
        return vendored
    return plugin_root() / "templates"


def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _availability_marker_path() -> Path:
    state_home = os.environ.get("XDG_STATE_HOME")
    if state_home:
        return Path(state_home).expanduser() / "servo-v1" / "available.json"
    return Path.home() / ".local" / "state" / "servo-v1" / "available.json"


def _plugin_manifest_version(root: Path) -> str | None:
    # `root` is the runtime (where templates/helpers live), not necessarily
    # the package (where its host manifest lives).
    native = root.name == ".github"
    manifest = (
        root.parent / ".plugin" / "plugin.json"
        if native else root / ".claude-plugin" / "plugin.json"
    )
    if not manifest.is_file():
        return None
    try:
        payload = json.loads(manifest.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(
            f"servo: could not read plugin version for availability marker: {exc}",
            file=sys.stderr,
        )
        return None
    if not isinstance(payload, dict) or (native and payload.get("name") != "servo-v1"):
        print(
            "servo: plugin manifest does not identify servo; skipping availability marker",
            file=sys.stderr,
        )
        return None
    version = payload.get("version")
    if isinstance(version, str) and version:
        return version
    print(
        "servo: plugin manifest missing version; skipping availability marker",
        file=sys.stderr,
    )
    return None


def _write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def _write_availability_marker(source_kind: str) -> None:
    """Best-effort ADR-0013 marker for source/release/native runtime runs.

    Vendored project-local init helpers deliberately skip this marker:
    they may only be usable inside one target project, while the global marker
    means "servo has been observed as an installable runtime on this machine."
    """
    root = plugin_root()
    version = _plugin_manifest_version(root)
    if version is None:
        return
    payload = {
        "schema_version": 1,
        "plugin_name": "servo-v1",
        "source_kind": source_kind,
        "source_path": str(root),
        "source_version": version,
        "updated_at": iso_now(),
    }
    try:
        _write_json_atomic(_availability_marker_path(), payload)
    except OSError as exc:
        print(
            f"servo: could not write availability marker: {exc}",
            file=sys.stderr,
        )


# ---------------------------------------------------------------------------
# Signal detection
# ---------------------------------------------------------------------------

def _detect_pytest(target: Path) -> bool:
    pyproject = target / "pyproject.toml"
    if pyproject.exists() and "[tool.pytest" in pyproject.read_text(errors="replace"):
        return True
    if (target / "pytest.ini").exists():
        return True
    setup_cfg = target / "setup.cfg"
    if setup_cfg.exists() and "[tool:pytest]" in setup_cfg.read_text(errors="replace"):
        return True
    return False


def _detect_ruff(target: Path) -> bool:
    pyproject = target / "pyproject.toml"
    if pyproject.exists() and "[tool.ruff" in pyproject.read_text(errors="replace"):
        return True
    return (target / "ruff.toml").exists() or (target / ".ruff.toml").exists()


def _read_package_json(target: Path) -> dict | None:
    pkg = target / "package.json"
    if not pkg.exists():
        return None
    try:
        return json.loads(pkg.read_text(errors="replace"))
    except (json.JSONDecodeError, OSError):
        return None


def _pkg_has_dep(pkg: dict, name: str) -> bool:
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        deps = pkg.get(section) or {}
        if name in deps:
            return True
    return False


def _detect_vitest(target: Path) -> bool:
    pkg = _read_package_json(target)
    if pkg and _pkg_has_dep(pkg, "vitest"):
        return True
    return (target / "vitest.config.ts").exists() or (target / "vitest.config.js").exists()


def _detect_jest(target: Path) -> bool:
    pkg = _read_package_json(target)
    if pkg:
        if _pkg_has_dep(pkg, "jest"):
            return True
        if "jest" in pkg:
            return True
    return (target / "jest.config.js").exists() or (target / "jest.config.ts").exists()


def _script_invokes_node_test(cmd: str) -> bool:
    """True if a package.json script string invokes Node's built-in runner.

    Matches an invocation of the `node` binary carrying the boolean `--test`
    flag anywhere in the (possibly `&&`-chained, env-prefixed) command, e.g.
    `node --test`, `NODE_OPTIONS=… node --test glob`, `/usr/bin/node --test`.
    The exact-token check on `--test` avoids false positives like
    `eslint --test-only`.
    """
    tokens = cmd.split()
    if "--test" not in tokens:
        return False
    return any(tok == "node" or tok.endswith("/node") for tok in tokens)


def _detect_node_test(target: Path) -> bool:
    """Node's built-in test runner (`node --test`) declared in a package.json
    script. Unlike vitest/jest it ships with Node itself, so there is no
    dependency to key off — the signal lives in the `scripts` block.
    """
    pkg = _read_package_json(target)
    if not pkg:
        return False
    scripts = pkg.get("scripts")
    if not isinstance(scripts, dict):
        return False
    return any(
        isinstance(cmd, str) and _script_invokes_node_test(cmd)
        for cmd in scripts.values()
    )


def _detect_eslint(target: Path) -> bool:
    candidates = [
        ".eslintrc.json", ".eslintrc.js", ".eslintrc.cjs",
        ".eslintrc.yml", ".eslintrc.yaml", ".eslintrc",
        "eslint.config.js", "eslint.config.mjs",
    ]
    if any((target / name).exists() for name in candidates):
        return True
    pkg = _read_package_json(target)
    if pkg and "eslintConfig" in pkg:
        return True
    return False


def _detect_cargo(target: Path) -> bool:
    return (target / "Cargo.toml").exists()


def _detect_go(target: Path) -> bool:
    return (target / "go.mod").exists()


BUILTIN_DETECTORS = {
    "pytest": _detect_pytest,
    "vitest": _detect_vitest,
    "jest": _detect_jest,
    "node_test": _detect_node_test,
    "cargo": _detect_cargo,
    "go": _detect_go,
    "eslint": _detect_eslint,
    "ruff": _detect_ruff,
}


def _jig_tdd_detect(target: Path) -> tuple[str | None, str]:
    """If jig is co-installed, ask its tdd.py for the test framework name.

    Returns `(framework_name, status)` where status is one of:
      - 'absent'   — jig's tdd.py is not on disk
      - 'success'  — jig returned a framework name in servo's vocabulary
      - 'failed'   — jig exists but call failed (timeout / non-zero exit /
                     malformed JSON / no framework key)
      - 'unknown'  — jig returned a framework outside servo's vocabulary

    The non-absent failure modes emit a stderr breadcrumb so a silent jig
    regression doesn't degrade installs invisibly. Per refinement-todo:
    file-existence is not the same as a usable call.
    """
    jig_tdd = plugin_root() / "jig" / "skills" / "tdd-loop" / "tdd.py"
    if not jig_tdd.exists():
        return None, "absent"
    try:
        result = subprocess.run(
            [sys.executable, str(jig_tdd), "detect", str(target)],
            capture_output=True, text=True, timeout=5,
        )
    except subprocess.TimeoutExpired:
        print("servo: jig detector timed out after 5s — using built-in",
              file=sys.stderr)
        return None, "failed"
    except OSError as exc:
        print(f"servo: jig detector OSError ({exc}) — using built-in",
              file=sys.stderr)
        return None, "failed"
    if result.returncode != 0:
        print(f"servo: jig detector exited rc={result.returncode} — using built-in",
              file=sys.stderr)
        return None, "failed"
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print("servo: jig detector returned malformed JSON — using built-in",
              file=sys.stderr)
        return None, "failed"
    # Tolerate jig schema drift: accept any of three plausible key shapes.
    name = data.get("framework") or data.get("runner") or data.get("name")
    if not isinstance(name, str):
        print("servo: jig detector returned no framework name — using built-in",
              file=sys.stderr)
        return None, "failed"
    normalized = name.lower().strip()
    if normalized in TEST_COMPONENTS:
        return normalized, "success"
    print(f"servo: jig detector returned unknown framework {name!r} — using built-in",
          file=sys.stderr)
    return None, "unknown"


def detect_signals(target: Path) -> dict:
    """Return the full detection payload for `detect_audit` / install.json.

    Calls `_jig_tdd_detect` exactly once; the returned status drives both
    component selection and the manifest's `detector` field (which reports
    the detector actually *used*, not merely "present on disk").

    Also exposes `ambiguous_tests` — the full list of test-framework configs
    found via built-in detection — so slice 001-04 can flag projects that
    have configs for more than one test runner.
    """
    # Enumerate built-in test-framework matches first so ambiguity stays
    # measurable independently of which detector ran.
    builtin_test_frameworks = [
        name for name in ("pytest", "vitest", "jest", "node_test", "cargo", "go")
        if BUILTIN_DETECTORS[name](target)
    ]

    jig_framework, jig_status = _jig_tdd_detect(target)
    if jig_framework is not None:
        primary_test = jig_framework
    elif builtin_test_frameworks:
        primary_test = builtin_test_frameworks[0]
    else:
        primary_test = None

    components: list[str] = []
    if primary_test:
        components.append(primary_test)

    # Lint — multiple linters can coexist; never routed through jig.
    for name in ("eslint", "ruff"):
        if BUILTIN_DETECTORS[name](target):
            components.append(name)

    ambiguous_tests = builtin_test_frameworks if len(builtin_test_frameworks) > 1 else []

    return {
        "signals": {
            "tests": any(c in TEST_COMPONENTS for c in components),
            "lint": any(c in LINT_COMPONENTS for c in components),
            "ci": _detect_ci(target),
            "language": _detect_language(target),
        },
        "components": components,
        "weights": {name: DEFAULT_WEIGHTS.get(name, 1.0) for name in components},
        "detector": "jig" if jig_status == "success" else "built-in",
        "ambiguous_tests": ambiguous_tests,
    }


def detect_components(target: Path) -> list[str]:
    """Convenience wrapper — return only the components list."""
    return detect_signals(target)["components"]


def _detect_ci(target: Path) -> bool:
    if (target / ".github" / "workflows").is_dir():
        return True
    return (target / ".gitlab-ci.yml").exists() or (target / ".circleci" / "config.yml").exists()


def _detect_language(target: Path) -> str | None:
    """Coarse language hint from the highest-signal config file present."""
    if (target / "pyproject.toml").exists() or any(target.glob("*.py")):
        return "python"
    if (target / "package.json").exists() or any(target.glob("*.ts")) or any(target.glob("*.js")):
        return "javascript"
    if (target / "Cargo.toml").exists():
        return "rust"
    if (target / "go.mod").exists():
        return "go"
    return None


# ---------------------------------------------------------------------------
# Oracle assembly
# ---------------------------------------------------------------------------

def _load_template() -> str:
    return (_templates_root() / "oracle.sh.template").read_text()


def _load_fragment(component: str) -> str:
    path = _templates_root() / "components" / f"{component}.sh.fragment"
    if not path.exists():
        raise FileNotFoundError(f"missing fragment for component {component!r}: {path}")
    return path.read_text()


def _render_oracle(components: list[str]) -> str:
    template = _load_template()
    if components:
        components_list = "\n".join(
            f'  "{name}:{DEFAULT_WEIGHTS.get(name, 1.0)}"' for name in components
        )
        seed_blocks = "\n".join(_load_fragment(name).rstrip() for name in components)
        no_components_msg = "no components registered"
    else:
        components_list = "  # (no components — no signals detected)"
        seed_blocks = "# (no SEED blocks — populate manually using the conventions in README.md)"
        no_components_msg = "no signals detected — populate # SEED: blocks manually"
    return (template
            .replace("{{COMPONENTS_LIST}}", components_list)
            .replace("{{SEED_BLOCKS}}", seed_blocks)
            .replace("{{NO_COMPONENTS_MESSAGE}}", no_components_msg))


# ---------------------------------------------------------------------------
# Refinement-todo emission (slice 001-04)
# ---------------------------------------------------------------------------

def _render_refinement_todo(audit: dict) -> str:
    """Build the target-side `<target>/.servo/refinement-todo.md` content.

    Categories (only those that apply are emitted):
      - Threshold       — always (every install picks a default the user must confirm).
      - Weights         — when ≥2 components, since equal weights are a guess.
      - Ambiguous test runner — when ≥2 built-in test-framework configs were found.

    Format mirrors jig's refinement-todo convention: `## <name>` heading,
    `**Deferred:**` reason, `**Resolution trigger:**` line.
    """
    parts: list[str] = [
        "# Refinement TODO",
        "",
        "Open decisions servo couldn't infer from your project. Each has a "
        "resolution trigger — the moment in your workflow when you'll know "
        "enough to close it. Mirrors jig's refinement-todo format.",
        "",
        "---",
        "",
        "## Threshold",
        "",
        f"**Deferred:** default `THRESHOLD={DEFAULT_THRESHOLD}` chosen by servo "
        "without project-specific data.",
        "",
        "**Resolution trigger:** first time the oracle gate misfires — edit "
        "the `THRESHOLD` default at the top of `oracle.sh` to match observed quality.",
        "",
    ]

    components = audit.get("components", [])
    if len(components) >= 2:
        weights = audit.get("weights", {})
        weight_lines = "\n".join(
            f"- `{name}`: `{weights.get(name, 1.0)}`" for name in components
        )
        parts.extend([
            "## Weights",
            "",
            "**Deferred:** equal weights applied — tune to reflect project priorities.",
            "",
            "**Resolution trigger:** first time the composite score doesn't reflect "
            "your priority ordering. Edit the `COMPONENTS=(\"<name>:<weight>\")` "
            "entries in `oracle.sh`.",
            "",
            "Current weights:",
            "",
            weight_lines,
            "",
        ])

    ambiguous = audit.get("ambiguous_tests", [])
    if ambiguous:
        picked = components[0] if components else None
        amb_lines = "\n".join(
            f"- `{name}`{' (selected)' if name == picked else ''}" for name in ambiguous
        )
        parts.extend([
            "## Ambiguous test runner",
            "",
            f"**Deferred:** detected configs for multiple test runners: "
            f"{', '.join(ambiguous)}. Servo picked `{picked}`.",
            "",
            "**Resolution trigger:** confirm which runner is authoritative; "
            "remove the unused config or merge into a single runner.",
            "",
            amb_lines,
            "",
        ])

    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# Install / detect commands
# ---------------------------------------------------------------------------

# v1 stamps this into install.json; a v0.x install.json never carries it.
SERVO_LINE = "servo-v1"
# Paths only the v0.x plugin writes under `.servo/` (v1 keeps run records as
# `.servo/runs/<id>.jsonl` and has no triage, campaign or dispatch state).
_V0_ONLY_PATHS = (
    "triage", "campaigns", "dispatch", "suitability", "readiness", "plans",
    "design" "-eval", "content" "-fidelity", "quarantine", "native-ledger.json",
    "required_runtime.py", "hooks/meta-judge.sh", "hooks/copilot_hook_adapter.py",
)


class V0ScaffoldPresent(FileExistsError):
    """The target already holds a v0.x servo scaffold."""


def v0_scaffold_markers(target: Path) -> list[str]:
    servo = target / ".servo"
    if not servo.is_dir():
        return []
    found = [f".servo/{rel}" for rel in _V0_ONLY_PATHS if (servo / rel).exists()]
    runs = servo / "runs"
    if runs.is_dir():
        found += [
            f".servo/runs/{state.parent.name}/state.json"
            for state in sorted(runs.glob("*/state.json"))
        ]
    manifest = servo / "install.json"
    if manifest.is_file():
        try:
            payload = json.loads(manifest.read_text(errors="replace"))
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or payload.get("servo_line") != SERVO_LINE:
            found.append(".servo/install.json (no servo_line=servo-v1 stamp)")
    return found


# Seconds. Only a backstop: the gate stops a slow oracle first, at ledger.gate_timeout()
# (25, or the repo's own gate_timeout_seconds), and the hook then blocks the stop. A hook
# the host itself cuts off blocks nothing.
HOOK_TIMEOUT = 600
CLAUDE_HOOK_COMMAND = 'sh "$CLAUDE_PROJECT_DIR/.servo/stop-hook.sh"'
CLAUDE_HOOK = {"hooks": [{"type": "command", "command": CLAUDE_HOOK_COMMAND,
                          "timeout": HOOK_TIMEOUT}]}
COPILOT_HOOKS = {"version": 1, "hooks": {
    "agentStop": [{"type": "command", "bash": "sh .servo/stop-hook.sh", "cwd": ".",
                   "timeoutSec": HOOK_TIMEOUT}],
    # Refuses a patch that moves a file (bug 024). One that times out would let it through.
    "preToolUse": [{"type": "command", "bash": "sh .servo/patch-hook.sh", "cwd": ".",
                    "matcher": "apply_patch", "timeoutSec": HOOK_TIMEOUT}]}}


def _register_claude_hook(target: Path) -> bool:
    """Merge servo's Stop hook into the project's shared `.claude/settings.json` (the
    committed file, so worktrees and fresh clones get it). Never rewrites a file it
    cannot parse: prints the exact entry instead."""
    path = target / ".claude" / "settings.json"
    try:
        settings = json.loads(path.read_text()) if path.exists() else {}
        hooks = settings.setdefault("hooks", {})
        stop = hooks.setdefault("Stop", [])
        known = [h.get("command", "") for g in stop for h in g.get("hooks", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        print(f"servo: {path} is not a JSON object; left it unchanged. Add this to its "
              '"hooks" yourself:\n' + json.dumps({"Stop": [CLAUDE_HOOK]}, indent=2),
              file=sys.stderr)
        return False
    if not any(".servo/stop-hook.sh" in c for c in known):
        stop.append(CLAUDE_HOOK)
        _write_json_atomic(path, settings)
    return True


def _register_copilot_hook(target: Path) -> bool:
    path = target / ".github" / "hooks" / "servo-stop.json"
    try:
        data = json.loads(path.read_text()) if path.exists() else {"version": 1}
        before, hooks = json.dumps(data), data.setdefault("hooks", {})
        for event, (own,) in COPILOT_HOOKS["hooks"].items():  # an older servo wrote only one
            known = hooks.setdefault(event, [])
            if not any(own["bash"].split()[-1] in str(h.get("bash") or h.get("command"))
                       for h in known):
                known.append(own)
    except (OSError, ValueError, AttributeError, TypeError):
        print(f"servo: {path} is not a JSON object; left it unchanged. Add this to its "
              '"hooks" yourself:\n' + json.dumps(COPILOT_HOOKS["hooks"], indent=2),
              file=sys.stderr)
        return False
    if json.dumps(data) != before:
        _write_json_atomic(path, data)
    return True


def register_hooks(target: Path) -> list:
    """Register `.servo/stop-hook.sh` with Claude (`Stop`) and Copilot (`agentStop`).
    A Copilot-native runtime writes no Claude tree. Codex is not registered: unattended
    Codex is refused by `ready launch`."""
    done = []
    if plugin_root().name != ".github" and _register_claude_hook(target):
        done.append(".claude/settings.json")
    if _register_copilot_hook(target):
        done.append(".github/hooks/servo-stop.json")
    return done


def install(target: Path, *, force: bool, register: bool = True) -> list:
    if not target.exists():
        raise FileNotFoundError(f"target does not exist: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"target is not a directory: {target}")

    markers = v0_scaffold_markers(target)
    if markers and not force:
        raise V0ScaffoldPresent(
            "v0_scaffold_present: target already holds a v0.x servo scaffold ("
            + ", ".join(markers[:4])
            + "); nothing was written. v1 and v0.x must not share one .servo/. "
            "Use a fresh target or pass --force to take it over deliberately"
        )

    oracle_dst = target / "oracle.sh"
    manifest_dst = target / ".servo" / "install.json"

    # Never let --force erase an opt-in (even an inconsistent or empty one).
    if ((target / ".servo/required-policy.json").exists()
            or (oracle_dst.exists()
                and "# SERVO_REQUIRED_DRIVER:" in oracle_dst.read_text(errors="replace"))
            or (manifest_dst.exists()
                and '"required_policy"' in manifest_dst.read_text(errors="replace"))):
        raise FileExistsError(
            "required policy installed; revise, review and reapprove overlays, "
            "not --force re-scaffold")

    if oracle_dst.exists() and not force:
        raise FileExistsError(
            f"oracle.sh already present at {oracle_dst}; re-run with --force to overwrite"
        )

    audit = detect_signals(target)
    oracle_text = _render_oracle(audit["components"])
    try:  # the repo's own setting outlives a --force re-scaffold
        kept = {"gate_timeout_seconds":
                json.loads(manifest_dst.read_text())["gate_timeout_seconds"]}
    except (OSError, ValueError, KeyError, TypeError):
        kept = {}

    oracle_dst.write_text(oracle_text)
    mode = oracle_dst.stat().st_mode
    oracle_dst.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    manifest = {
        "servo_version": SERVO_VERSION,
        "servo_line": SERVO_LINE,
        "timestamp": iso_now(),
        "installed_tier": "tier-0",
        "signals": audit["signals"],
        "components": audit["components"],
        **kept,
    }
    manifest_dst.parent.mkdir(parents=True, exist_ok=True)
    manifest_dst.write_text(json.dumps(manifest, indent=2) + "\n")

    # Slice 001-04: emit the refinement-todo alongside the manifest. Always
    # overwrites — `--force` re-scaffold yields a fresh file, no merge logic.
    refinement_dst = target / ".servo" / "refinement-todo.md"
    refinement_dst.write_text(_render_refinement_todo(audit))

    _install_runtime_files(target)
    registered = register_hooks(target) if register else []
    manifest["hooks_registered"] = registered
    manifest_dst.write_text(json.dumps(manifest, indent=2) + "\n")
    _write_availability_marker("init")
    return registered


def _sibling_source(skill: str, filename: str) -> Path:
    here = Path(__file__).resolve().parent.parent
    for name in (skill, f"servo-{skill}"):
        if (here / name / filename).is_file():
            return here / name / filename
    raise FileNotFoundError(f"{skill}/{filename} not found next to the init skill")


def _gate_source() -> Path:
    return _sibling_source("quality-gate", "gate.py")


# What servo writes under `.servo/` while it runs: records of one machine, not setup. A
# tracked one changes with every run, and `ready launch` then refuses `dirty_tree`.
RUN_PATHS = ("/ready/", "/runs/", "/gate-runs/", "/judge/ledger.jsonl", "/judge/shots/",
             "__pycache__/")


def _ignore_run_files(servo: Path) -> None:
    """Keep run records out of git (GH-99). Adds to the file; never drops a line of it."""
    ignore = servo / ".gitignore"
    try:
        if ignore.is_symlink():  # git does not read one
            raise OSError("it is a symbolic link")
        lines = ignore.read_text().splitlines() if ignore.exists() else []
        ignore.write_text("".join(
            f"{line}\n" for line in lines + [p for p in RUN_PATHS if p not in lines]))
    except (OSError, UnicodeDecodeError) as exc:
        print(f"servo: could not add to {ignore} ({exc}). Ignore these paths under .servo/ "
              f"yourself: {' '.join(RUN_PATHS)}", file=sys.stderr)


# How long a Claude worker may run unattended (`ready launch` reads it). The owner adds the
# test commands a worker may run (`allowed_commands`); what it may edit is the approved
# mutation perimeter (bug 008). ready.py shows the same text when it is missing.
LAUNCH_POLICY = {"timeout_minutes": 40}


def _install_runtime_files(target: Path) -> None:
    """Vendor the gate, the Stop hook and the CI required check (ADR-0044/0045)."""
    servo = target / ".servo"
    _ignore_run_files(servo)
    policy = servo / "launch.json"
    if not policy.exists() and not policy.is_symlink():
        policy.write_text(json.dumps(LAUNCH_POLICY, indent=2) + "\n")
    gate = servo / "gate.py"
    shutil.copyfile(_gate_source(), gate)
    # The Stop hook imports the run ledger from beside the gate (spend and repeat-failure).
    shutil.copyfile(_sibling_source("ready", "ledger.py"), servo / "ledger.py")
    for name in ("stop-hook.sh", "patch-hook.sh"):
        hook = servo / name
        shutil.copyfile(_templates_root() / name, hook)
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    workflow = target / ".github" / "workflows" / "servo-gate.yml"
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text((_templates_root() / "servo-gate.yml").read_text())


def detect_audit(target: Path) -> dict:
    if not target.exists():
        raise FileNotFoundError(f"target does not exist: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"target is not a directory: {target}")
    return detect_signals(target)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _install_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="init.py",
        description="Scaffold a servo Tier-0 install into a target project.",
    )
    parser.add_argument("target", nargs="?")
    parser.add_argument("--target", dest="target_opt")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-register-hooks", dest="register", action="store_false",
                        help="write .servo/stop-hook.sh but do not register it with the "
                             "hosts (.claude/settings.json, .github/hooks/)")
    args = parser.parse_args(argv)
    args.target = args.target_opt or args.target
    if not args.target:
        parser.error("a target is required (positional or --target)")

    target = Path(args.target).resolve()
    try:
        registered = install(target, force=args.force, register=args.register)
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"servo: installed tier-0 at {target}")
    if registered:
        print(f"servo: Stop hook registered in {', '.join(registered)}; it gates only "
              "runs `ready launch` started. Commit them. Opt out: --no-register-hooks")
    elif not args.register:
        print("servo: Stop hook not registered (--no-register-hooks); register "
              ".servo/stop-hook.sh as the host's Stop/agentStop hook yourself")
    return 0


def _detect_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="init.py detect",
        description="Probe a target for signals and print the audit JSON.",
    )
    parser.add_argument("target")
    args = parser.parse_args(argv)

    target = Path(args.target).resolve()
    try:
        audit = detect_audit(target)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(audit, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    # Subcommand dispatch is intentionally hand-rolled instead of argparse
    # subparsers: the bare-positional install form `init.py <target>`
    # was the 001-01 contract and breaking it for a `init.py install
    # <target>` migration would be hostile. Tradeoff: a target literally
    # named `detect` would mis-route, but targets are filesystem paths and
    # such a name would fail both pathways anyway.
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "detect":
        return _detect_main(argv[1:])
    return _install_main(argv)


if __name__ == "__main__":
    sys.exit(main())
