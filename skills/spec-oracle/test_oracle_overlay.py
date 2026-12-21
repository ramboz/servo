"""
AC verification tests for slice 006-03 (oracle-overlay) of `/servo-v1:spec-oracle`,
updated by slice 019-02 (colocate-artifacts, ADR-0023) for the new artifact
home under the spec's own directory tree.

Run from the repo root:
    python3 skills/spec-oracle/test_oracle_overlay.py
or via pytest:
    uvx pytest skills/spec-oracle/test_oracle_overlay.py -q

`oracle_overlay.py` compiles a checked plan into an installable oracle
component: it writes an `oracle.sh.fragment` (a `# SEED:start/end
spec_oracle_<id>` block wrapping `score_spec_oracle_<id>`), references the
shared stdlib check engine (or, opt-in, vendors a copy for clone-portability),
and splices the component into the target's `oracle.sh` as an ordinary servo
component — so `gate.py` scores it with no special-casing (slice 006-03 AC5).

Idiom mirrors `test_oracle_plan.py` / `test_checks.py`: modules are imported
by path (the `spec-oracle` dir is not an importable package); a real target
is built with `scaffold.install(...)` and driven through the stock `gate.py`
for the end-to-end pass/fail/env-error paths (the DoD's integration check).

ADR-0023 (slice 019-02): the durable artifacts (`plan.md`, `checks.json`,
`oracle.sh.fragment`, and an opt-in vendored `checks.py`) now live under
``<spec_dir>/oracle/<spec_id>/`` — resolved relative to the spec's own
directory, passed to `generate`/`install`/`uninstall`/`approve` as `spec_dir`
— instead of ``<target>/.servo/spec-oracles/<spec_id>/``. `.servo/` retains
only run-scoped state (unaffected by this slice).
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OVERLAY_PY = REPO_ROOT / "skills" / "spec-oracle" / "oracle_overlay.py"
CHECKS_PY = REPO_ROOT / "skills" / "spec-oracle" / "checks.py"
GATE_PY = REPO_ROOT / "skills" / "quality-gate" / "gate.py"
SCAFFOLD_PY = REPO_ROOT / "skills" / "init" / "init.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ov = _load("oracle_overlay", OVERLAY_PY)
scaffold = _load("scaffold", SCAFFOLD_PY)
planner = _load("oracle_plan", OVERLAY_PY.with_name("oracle_plan.py"))


def _write_plan(spec_dir: Path, spec_id: str, checks: list, residual=None) -> Path:
    """Write a checks.json plan under <spec_dir>/oracle/<id>/ (ADR-0023)."""
    out = spec_dir / "oracle" / spec_id
    out.mkdir(parents=True, exist_ok=True)
    p = out / "checks.json"
    p.write_text(json.dumps({
        "schema_version": 1, "spec_id": spec_id, "checks": checks,
        "residual_judgment": residual or [],
    }))
    return p


# ===========================================================================
# AC1 — Fragment generation
# ===========================================================================


class FragmentTests(unittest.TestCase):
    """AC1 — a valid `# SEED:start/end spec_oracle_<id>` block."""

    def test_component_name_is_shell_safe(self):
        # Hyphens in the spec id are not valid in a shell function name, so the
        # component name sanitizes them to underscores.
        self.assertEqual(ov.component_name("006-spec-oracle"),
                         "spec_oracle_006_spec_oracle")

    def test_traversal_or_degenerate_spec_id_rejected(self):
        # `/` is rejected by the slug regex; "."/".."/all-punctuation ids have
        # no shell-safe name and could escape the spec-oracle dir.
        for bad in ("..", ".", "---", "../evil", "a/b", ""):
            with self.assertRaises(ValueError):
                ov.component_name(bad)

    def test_fragment_has_seed_markers(self):
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        self.assertIn("# SEED:start spec_oracle_099_demo", frag)
        self.assertIn("# SEED:end spec_oracle_099_demo", frag)

    def test_fragment_defines_score_function(self):
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        self.assertRegex(frag, r"score_spec_oracle_099_demo\s*\(\)\s*\{")

    def test_fragment_invokes_engine_score_only(self):
        # ADR-0023 (slice 019-02): the fragment's `checks.json` path is
        # relative to the spec's own oracle dir, not
        # `.servo/spec-oracles/<id>/`. The shared engine is referenced at its
        # plugin-sibling location by default (AC3) — see
        # NoPerOverlayEngineCopyTests / VendorCopyOptInTests for the exact
        # engine-path assertions.
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        self.assertIn("--score-only", frag)
        self.assertIn("docs/specs/099-demo/oracle/099-demo/checks.json", frag)
        self.assertNotIn(".servo/spec-oracles", frag)

    def test_fragment_enforces_freeze(self):
        # The installed component runs the engine with the freeze gate on, so
        # the loop can only score an approved, unmodified overlay (006-04).
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        self.assertIn("--enforce-freeze", frag)

    def test_fragment_guards_missing_python(self):
        # A missing python3 is an environment error (rc=2), not a crash.
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        self.assertIn("command -v python3", frag)
        self.assertIn("return 2", frag)

    def test_seed_block_is_balanced(self):
        frag = ov.render_fragment(
            "099-demo", spec_oracle_dir="docs/specs/099-demo/oracle/099-demo")
        starts = re.findall(r"^# SEED:start (\S+)\s*$", frag, re.MULTILINE)
        ends = re.findall(r"^# SEED:end (\S+)\s*$", frag, re.MULTILINE)
        self.assertEqual(starts, ends)
        self.assertEqual(len(starts), 1)


class GenerateTests(unittest.TestCase):
    """AC1 — generate writes the fragment; the engine is referenced, not
    copied, by default (AC3 — see NoPerOverlayEngineCopyTests for the
    dedicated assertions)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_generate_writes_fragment(self):
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.generate(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())

    def test_generate_keeps_the_run_ledger_out_of_git(self):
        """Every oracle run appends to ledger.jsonl beside the committed checks.json.
        Tracked, it dirties the tree after each `ready check` (found in a live run)."""
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        (oracle_dir / ".gitignore").write_text("*.tmp\n")
        for _ in range(2):  # idempotent, and keeps what was there
            ov.generate(self.target, self.spec_dir, "099-demo")
        self.assertEqual((oracle_dir / ".gitignore").read_text(),
                         "*.tmp\nledger.jsonl\n/runs/\n__pycache__/\n")

    def test_generate_keeps_required_component_results_out_of_git(self):
        """Bug 011 (found by bug 010's review): a required component writes
        `<oracle_dir>/runs/<run_id>/result.json` each gated turn (gate.py). Untracked and
        not ignored, jig's turn check blocks UNCOMMITTED on it."""
        subprocess.run(["git", "init", "-q", str(self.target)], check=True)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.generate(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        result = oracle_dir / "runs" / "r1" / "result.json"
        result.parent.mkdir(parents=True)
        result.write_text("{}")
        out = subprocess.run(["git", "-C", str(self.target), "ls-files", "-o",
                              "--exclude-standard", "--", str(oracle_dir / "runs")],
                             capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), [])

    def test_generate_requires_a_plan(self):
        # No checks.json yet → generate refuses (nothing to compile).
        with self.assertRaises(FileNotFoundError):
            ov.generate(self.target, self.spec_dir, "099-demo")


# ===========================================================================
# AC1 — colocated artifact path (slice 019-02 / ADR-0023)
# ===========================================================================


class ColocatedArtifactPathTests(unittest.TestCase):
    """AC1 — plan/generate/install/approve read/write `plan.md`, `checks.json`,
    `oracle.sh.fragment` under `<spec_dir>/oracle/<spec_id>/` (resolved
    relative to the spec path, not the target), via one shared path helper."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        scaffold.install(self.target, force=True)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_shared_helper_resolves_spec_relative_dir(self):
        # `oracle_overlay.py` exposes the one shared path helper both it and
        # `oracle_plan.py` call — no independent path recomputation.
        expected = self.spec_dir / "oracle" / "099-demo"
        self.assertEqual(ov.oracle_dir_for_spec(self.spec_dir, "099-demo"), expected)

    def test_generate_writes_under_spec_dir_not_target_servo(self):
        ov.generate(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())
        self.assertFalse((self.target / ".servo" / "spec-oracles").exists())

    def test_install_writes_under_spec_dir(self):
        ov.install(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())
        self.assertFalse((self.target / ".servo" / "spec-oracles").exists())

    def test_approve_reads_and_writes_under_spec_dir(self):
        (self.target / "x").write_text("hi")
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")
        checks_json = self.spec_dir / "oracle" / "099-demo" / "checks.json"
        plan = json.loads(checks_json.read_text())
        self.assertEqual(plan["approval_status"], "approved")

    def test_spec_dir_can_differ_from_target(self):
        # The oracle dir is spec-relative, independent of the target root —
        # e.g. specs living outside the scaffolded target.
        other_root = Path(tempfile.mkdtemp())
        try:
            other_spec_dir = other_root / "docs" / "specs" / "042-elsewhere"
            other_spec_dir.mkdir(parents=True)
            _write_plan(other_spec_dir, "042-elsewhere",
                        [{"id": "AC-1", "family": "file_presence", "path": "x"}])
            ov.generate(self.target, other_spec_dir, "042-elsewhere")
            oracle_dir = other_spec_dir / "oracle" / "042-elsewhere"
            self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())
        finally:
            __import__("shutil").rmtree(other_root, ignore_errors=True)


class SpecIdValidationIsCentralizedTests(unittest.TestCase):
    """`oracle_dir_for_spec` (the one shared path-construction chokepoint)
    rejects a malformed / path-traversal-shaped `spec_id` itself, so every
    caller is protected regardless of whether it separately validates —
    closing the gap where `oracle_plan.py`'s `--spec-id` reached
    `oracle_dir_for_spec` with no guard against e.g. `../../../tmp/evil`."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_rejects_traversal_spec_id(self):
        with self.assertRaises(ValueError):
            ov.oracle_dir_for_spec(self.spec_dir, "../../../tmp/evil")

    def test_rejects_dot_dot_spec_id(self):
        with self.assertRaises(ValueError):
            ov.oracle_dir_for_spec(self.spec_dir, "..")

    def test_accepts_ordinary_spec_id(self):
        # Sanity: the guard doesn't reject legitimate ids.
        result = ov.oracle_dir_for_spec(self.spec_dir, "099-demo")
        self.assertEqual(result, self.spec_dir / "oracle" / "099-demo")


# ===========================================================================
# AC2 — spec_id no longer restates the spec's own path
# ===========================================================================


class SpecIdNoLongerDuplicatesPathTests(unittest.TestCase):
    """AC2 — since artifacts live inside the spec's own directory, a bare
    slice fragment (e.g. `015-01`) suffices as spec_id; nothing requires it to
    restate the full spec path (e.g. `015-01-typed-cross-reference-schema`)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "015-typed-refs"
        self.spec_dir.mkdir(parents=True)
        scaffold.install(self.target, force=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bare_slice_fragment_is_a_valid_spec_id(self):
        _write_plan(self.spec_dir, "015-01",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.install(self.target, self.spec_dir, "015-01")
        oracle_dir = self.spec_dir / "oracle" / "015-01"
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())
        self.assertIn("# SEED:start spec_oracle_015_01",
                      (self.target / "oracle.sh").read_text())

    def test_full_path_style_id_still_accepted_but_not_required(self):
        # The old, longer style remains a legal spec_id (no format is
        # enforced beyond the existing shell-safe slug rule) — AC2 only
        # removes the *need* to duplicate the path, not the ability to.
        long_id = "015-01-typed-cross-reference-schema"
        _write_plan(self.spec_dir, long_id,
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.install(self.target, self.spec_dir, long_id)
        oracle_dir = self.spec_dir / "oracle" / long_id
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())


# ===========================================================================
# AC3 — checks.py referenced, not copied, where no servo-gate workflow needs it
# ===========================================================================


class CiEngineTests(unittest.TestCase):
    """GH-93: the servo-gate check that `init` scaffolds runs where there is no plugin."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name) / "proj"
        self.target.mkdir()
        scaffold.install(self.target, force=False)
        (self.target / "oracle.sh").write_text(scaffold._render_oracle([]))
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def plugin_copy(self):
        plugin = Path(self.tmp.name) / "plugin"
        for folder in ("skills", "templates"):
            shutil.copytree(REPO_ROOT / folder, plugin / folder,
                            ignore=shutil.ignore_patterns("test_*", "__pycache__"))
        return plugin

    def gate(self, target):
        done = subprocess.run([sys.executable, ".servo/gate.py", ".", "--json"], cwd=target,
                              capture_output=True, text=True)
        return done.returncode, json.loads(done.stdout)["composite"]

    def cli(self, command, *extra, plugin=REPO_ROOT):
        result = subprocess.run(
            [sys.executable, str(plugin / "skills/spec-oracle/oracle_overlay.py"), command,
             str(self.target), str(self.spec_dir), "099-demo", *extra],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_default_install_scores_on_a_machine_without_the_plugin(self):
        plugin = self.plugin_copy()
        result = self.cli("install", plugin=plugin)
        self.cli("approve", plugin=plugin)
        self.assertNotIn("warning", result.stderr)
        plugin.rename(plugin.with_name("gone"))
        clone = Path(self.tmp.name) / "ci"
        shutil.copytree(self.target, clone)
        self.assertEqual(self.gate(clone), (1, 0.0))
        self.assertNotIn(str(plugin), (clone / "oracle.sh").read_text())

    def test_install_keeps_the_approved_copy_of_the_engine(self):
        """A newer plugin must not replace reviewed code: only `generate` takes its engine."""
        self.cli("install")
        self.cli("approve")
        newer = self.plugin_copy()
        for rel in ("skills/spec-oracle/checks.py", "skills/quality-gate/gate.py"):
            with (newer / rel).open("a") as fh:
                fh.write("\n# newer\n")
        copies = [self.oracle_dir / "checks.py", self.oracle_dir / "gate.py"]
        before = [c.read_bytes() for c in copies]
        self.cli("install", plugin=newer)
        self.assertEqual([c.read_bytes() for c in copies], before)
        self.assertEqual(self.gate(self.target), (1, 0.0))
        self.cli("generate", plugin=newer)
        self.assertTrue(all(c.read_text().endswith("# newer\n") for c in copies))

    def test_an_approved_copy_is_kept_without_the_workflow(self):
        self.cli("install", "--vendor-engine")
        self.cli("approve")
        (self.target / ".github/workflows/servo-gate.yml").unlink()
        self.cli("install")
        self.assertNotIn(str(REPO_ROOT), (self.target / "oracle.sh").read_text())

    def test_the_opt_out_leaves_no_copy_behind(self):
        """`approve` reads the mode from the files: a leftover copy would be approved."""
        self.cli("generate")
        self.assertTrue((self.oracle_dir / "gate.py").is_file())
        self.cli("generate", "--no-vendor-engine")
        self.cli("approve")
        self.assertFalse((self.oracle_dir / "checks.py").exists())
        self.assertFalse((self.oracle_dir / "gate.py").exists())
        self.assertIn("warning", self.cli("install").stderr)

    def test_a_spec_named_like_the_plugins_folder_keeps_its_mode(self):
        _write_plan(self.spec_dir, "spec-oracle",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.generate(self.target, self.spec_dir, "spec-oracle", vendor_engine=False)
        ov.approve(self.target, self.spec_dir, "spec-oracle")
        self.assertFalse(ov.install(self.target, self.spec_dir, "spec-oracle"))

    def test_install_keeps_the_approved_mode_and_warns(self):
        """An approval from before this change pinned the fragment that names the plugin:
        installing again must not swap reviewed bytes, but must say CI cannot pass."""
        self.cli("generate", "--no-vendor-engine")
        self.cli("approve")
        before = (self.oracle_dir / "oracle.sh.fragment").read_bytes()
        self.assertIn("servo-gate check can only fail", self.cli("install").stderr)
        self.assertEqual((self.oracle_dir / "oracle.sh.fragment").read_bytes(), before)
        self.cli("generate")  # the way out the warning names
        self.cli("approve")
        self.assertNotIn("warning", self.cli("install").stderr)
        self.assertNotIn(str(REPO_ROOT), (self.target / "oracle.sh").read_text())


class NoPerOverlayEngineCopyTests(unittest.TestCase):
    """AC3 (default path) — no `checks.py` is written under the spec's oracle
    dir; the fragment references the shared, plugin-sibling `checks.py`."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_generate_does_not_copy_checks_py(self):
        ov.generate(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertFalse((oracle_dir / "checks.py").exists())

    def test_fragment_references_shared_engine_path(self):
        ov.generate(self.target, self.spec_dir, "099-demo")
        fragment = (self.spec_dir / "oracle" / "099-demo"
                    / "oracle.sh.fragment").read_text()
        # Resolved the same way oracle_overlay.py resolves its own sibling
        # engine: a path ending in skills/spec-oracle/checks.py.
        self.assertIn("skills/spec-oracle/checks.py", fragment)

    def test_install_does_not_copy_checks_py_by_default(self):
        oracle = self.target / "oracle.sh"
        oracle.write_text(scaffold._render_oracle([]))
        ov.install(self.target, self.spec_dir, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertFalse((oracle_dir / "checks.py").exists())


class VendorCopyOptInTests(unittest.TestCase):
    """AC3 (opt-in) — `--vendor-engine` (`vendor_engine=True`) still copies
    `checks.py` alongside the plan, for the documented clone-portability case
    (a Routine/CI that clones the repo without the servo plugin installed)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_generate_with_vendor_flag_copies_checks_py(self):
        ov.generate(self.target, self.spec_dir, "099-demo", vendor_engine=True)
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        copied = oracle_dir / "checks.py"
        self.assertTrue(copied.is_file())
        body = copied.read_text()
        self.assertIn("def run_checks", body)
        self.assertIn("--score-only", body)

    def test_fragment_references_local_copy_when_vendored(self):
        ov.generate(self.target, self.spec_dir, "099-demo", vendor_engine=True)
        fragment = (self.spec_dir / "oracle" / "099-demo"
                    / "oracle.sh.fragment").read_text()
        self.assertIn("docs/specs/099-demo/oracle/099-demo/checks.py", fragment)

    def test_install_with_vendor_flag_via_cli(self):
        oracle = self.target / "oracle.sh"
        oracle.write_text(scaffold._render_oracle([]))
        res = subprocess.run(
            [sys.executable, str(OVERLAY_PY), "install", str(self.target),
             str(self.spec_dir), "099-demo", "--vendor-engine"],
            capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "checks.py").is_file())


# ===========================================================================
# AC2 — Install (splice into oracle.sh without disturbing the baseline)
# ===========================================================================


def _seed_placeholder(oracle: Path) -> None:
    """Inject a controllable `placeholder` baseline component (mirrors
    test_init.py) so install can be shown not to disturb it."""
    text = oracle.read_text()
    text, n = re.subn(r"COMPONENTS=\(\s*\n",
                      'COMPONENTS=(\n  "placeholder:1.0"\n', text, count=1)
    assert n == 1, "could not seed COMPONENTS"
    seed = ('\n# SEED:start placeholder\n'
            'score_placeholder() {\n'
            '  echo "${PLACEHOLDER_SCORE:-1.0}"\n'
            '}\n'
            '# SEED:end placeholder\n')
    text, n2 = re.subn(r'(weighted_sum="0")', seed + r"\1", text, count=1)
    assert n2 == 1, "could not seed SEED block"
    oracle.write_text(text)


class InstallTests(unittest.TestCase):
    """AC2 — install adds the component without disturbing baseline ones."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        self.oracle = self.target / "oracle.sh"
        self.oracle.write_text(scaffold._render_oracle([]))
        _seed_placeholder(self.oracle)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_install_adds_component_and_keeps_baseline(self):
        ov.install(self.target, self.spec_dir, "099-demo")
        text = self.oracle.read_text()
        # Baseline placeholder is untouched.
        self.assertIn("# SEED:start placeholder", text)
        self.assertIn('"placeholder:1.0"', text)
        # Overlay component added.
        self.assertIn("# SEED:start spec_oracle_099_demo", text)
        self.assertIn('"spec_oracle_099_demo:1.0"', text)

    def test_install_is_idempotent(self):
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.install(self.target, self.spec_dir, "099-demo")
        text = self.oracle.read_text()
        self.assertEqual(text.count("# SEED:start spec_oracle_099_demo"), 1)
        self.assertEqual(text.count('"spec_oracle_099_demo:'), 1)

    def test_custom_weight(self):
        ov.install(self.target, self.spec_dir, "099-demo", weight=0.25)
        self.assertIn('"spec_oracle_099_demo:0.25"', self.oracle.read_text())

    def test_install_requires_oracle(self):
        bare = Path(tempfile.mkdtemp())
        try:
            bare_spec_dir = bare / "docs" / "specs" / "099-demo"
            _write_plan(bare_spec_dir, "099-demo",
                        [{"id": "AC-1", "family": "file_presence", "path": "x"}])
            with self.assertRaises(FileNotFoundError):
                ov.install(bare, bare_spec_dir, "099-demo")
        finally:
            __import__("shutil").rmtree(bare, ignore_errors=True)

    def test_installed_oracle_is_valid_bash(self):
        ov.install(self.target, self.spec_dir, "099-demo")
        res = subprocess.run(["bash", "-n", str(self.oracle)],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


# ===========================================================================
# AC6 — Uninstall (remove component, keep plan/check artifacts)
# ===========================================================================


class UninstallTests(unittest.TestCase):
    """AC6 — uninstall removes the component but keeps the artifacts."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        self.oracle = self.target / "oracle.sh"
        self.oracle.write_text(scaffold._render_oracle([]))
        _seed_placeholder(self.oracle)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])
        ov.install(self.target, self.spec_dir, "099-demo")

    def tearDown(self):
        self.tmp.cleanup()

    def test_uninstall_removes_block_and_entry(self):
        ov.uninstall(self.target, "099-demo")
        text = self.oracle.read_text()
        self.assertNotIn("# SEED:start spec_oracle_099_demo", text)
        self.assertNotIn('"spec_oracle_099_demo:', text)

    def test_uninstall_keeps_baseline(self):
        ov.uninstall(self.target, "099-demo")
        text = self.oracle.read_text()
        self.assertIn("# SEED:start placeholder", text)
        self.assertIn('"placeholder:1.0"', text)

    def test_uninstall_keeps_plan_artifacts(self):
        # ADR-0023 (slice 019-02): the artifacts live under the spec's own
        # oracle dir now, not `.servo/spec-oracles/<id>/`; uninstall never
        # touches `.servo/` (AC4) and leaves the spec-dir artifacts intact.
        ov.uninstall(self.target, "099-demo")
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "checks.json").is_file())
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())

    def test_oracle_valid_bash_after_uninstall(self):
        ov.uninstall(self.target, "099-demo")
        res = subprocess.run(["bash", "-n", str(self.oracle)],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


# ===========================================================================
# AC1/AC2/AC3/AC4 — approve: negative controls + source/artifact hashes
# ===========================================================================


class ApproveTests(unittest.TestCase):
    """`approve` records the freeze state: it verifies the source spec is
    unchanged, runs each check's negative control and refuses if a check
    cannot be made to fail (AC4), then records artifact hashes and flips
    `approval_status` to approved (AC1)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        # A real servo-scaffolded target (oracle.sh + install.json) so the
        # approved-overlay gate run has the manifest it requires.
        scaffold.install(self.target, force=True)
        (self.target / "present.txt").write_text("x")
        # A falsifiable check: its negative control points at an absent path,
        # which must turn the passing file_presence check into a failure.
        _write_plan(self.spec_dir, "099-demo", [
            {"id": "AC-1", "family": "file_presence", "path": "present.txt",
             "negative_control": {"path": "definitely-absent.txt"}},
        ])
        ov.install(self.target, self.spec_dir, "099-demo")

    def tearDown(self):
        self.tmp.cleanup()

    def _plan(self) -> dict:
        return json.loads(
            (self.spec_dir / "oracle" / "099-demo"
             / "checks.json").read_text())

    def test_approve_sets_status_and_records_hashes(self):
        ov.approve(self.target, self.spec_dir, "099-demo")
        plan = self._plan()
        self.assertEqual(plan["approval_status"], "approved")
        self.assertIn("oracle.sh.fragment", plan["approved_artifacts"])
        # `init` added the servo-gate workflow, so the engine is copied and pinned too.
        self.assertEqual(plan["approved_artifacts"]["checks.py"],
                         "sha256:" + hashlib.sha256(CHECKS_PY.read_bytes()).hexdigest())
        self.assertTrue(
            plan["approved_artifacts"]["oracle.sh.fragment"].startswith("sha256:"))
        # The approved checks are tripwire-pinned too (review hardening).
        self.assertIn("approved_content_hash", plan)

    def test_approve_writes_plan_md_from_the_approved_checks(self):
        """GH-98: checks filled in by hand, and the file made for review still said 1 of 2."""
        plan_md = self.spec_dir / "oracle/099-demo/plan.md"
        _write_plan(self.spec_dir, "099-demo", [  # written by hand: fields are missing
            {"id": "AC-1", "family": "command", "command": ["sh", "-c", "exit 0 | cat"],
             "statement": "a | b\nc"},
            {"id": "AC-2", "family": "file_presence", "path": "present.txt"},
        ], residual=[{"id": "AC-3"}])
        plan_md.write_text("stale\n")
        ov.approve(self.target, self.spec_dir, "099-demo")
        text = plan_md.read_text()
        self.assertNotIn("stale", text)
        self.assertIn("**Status:** approved", text)
        self.assertIn("| AC-1 | `command` | `sh -c 'exit 0 \\| cat'` |  | a \\| b c |", text)
        self.assertIn("| AC-2 | `file_presence` | `present.txt` |", text)
        self.assertIn("| AC-3 |", text.partition("## Residual judgment")[2])

    def test_a_plan_md_that_cannot_be_written_stops_the_approval(self):
        plan_md = self.spec_dir / "oracle/099-demo/plan.md"
        plan_md.unlink(missing_ok=True)
        plan_md.mkdir()
        with self.assertRaises(OSError):
            ov.approve(self.target, self.spec_dir, "099-demo")
        self.assertNotIn("approval_status", self._plan())

    def test_a_refused_approval_leaves_plan_md_alone(self):
        plan_md = self.spec_dir / "oracle/099-demo/plan.md"
        _write_plan(self.spec_dir, "099-demo", [{"id": "AC-1", "family": "command"}])
        plan_md.write_text("as it was\n")
        with self.assertRaises(ValueError):
            ov.approve(self.target, self.spec_dir, "099-demo")
        self.assertEqual(plan_md.read_text(), "as it was\n")

    def test_approve_refuses_non_falsifiable_negative_control(self):
        # Negative control that does NOT flip the check to failing → the check
        # is not falsifiable → approval refused (AC4).
        _write_plan(self.spec_dir, "099-demo", [
            {"id": "AC-1", "family": "file_presence", "path": "present.txt",
             "negative_control": {"path": "present.txt"}},  # still present → passes
        ])
        with self.assertRaises(ValueError):
            ov.approve(self.target, self.spec_dir, "099-demo")
        self.assertNotEqual(self._plan().get("approval_status"), "approved")

    def test_approve_refuses_a_check_that_cannot_run(self):
        """W18 live finding: the planner leaves checks `planned`, and approve froze one with
        no `path`. The engine then exits 2 on every oracle run and the gate fails open.
        Approve now runs each check once and refuses any environment error."""
        for check in (
            {"id": "AC-1", "family": "file_presence", "status": "planned"},  # never elaborated
            {"id": "AC-1", "family": "no_such_family", "path": "present.txt"},
        ):
            _write_plan(self.spec_dir, "099-demo", [check])
            with self.assertRaises(ValueError) as caught:
                ov.approve(self.target, self.spec_dir, "099-demo")
            self.assertIn("AC-1", str(caught.exception))
            self.assertIn("elaborate", str(caught.exception))
            self.assertNotEqual(self._plan().get("approval_status"), "approved")

    def test_approve_accepts_a_check_that_fails_today(self):
        """The work is not done yet at approval: a failing check is the normal start."""
        _write_plan(self.spec_dir, "099-demo", [
            {"id": "AC-1", "family": "file_presence", "path": "not-built-yet.txt"}])
        ov.approve(self.target, self.spec_dir, "099-demo")
        self.assertEqual(self._plan()["approval_status"], "approved")

    def test_approve_refuses_changed_source(self):
        spec = self.target / "spec.md"
        spec.write_text("# spec\n")
        digest = "sha256:" + hashlib.sha256(spec.read_bytes()).hexdigest()
        d = self.spec_dir / "oracle" / "099-demo"
        plan = json.loads((d / "checks.json").read_text())
        plan["source_spec_path"] = "spec.md"
        plan["source_hash"] = digest
        (d / "checks.json").write_text(json.dumps(plan))
        spec.write_text("# spec CHANGED\n")  # diverge from the recorded hash
        with self.assertRaises(ValueError):
            ov.approve(self.target, self.spec_dir, "099-demo")

    def test_approved_overlay_scores_through_gate(self):
        # The freeze gate is satisfied after approval, so the frozen component
        # scores normally.
        ov.approve(self.target, self.spec_dir, "099-demo")
        res = subprocess.run(
            [sys.executable, str(GATE_PY), str(self.target), "--json"],
            capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class SpecStatusTests(unittest.TestCase):
    """GH-117: a slice keeps its `status:` in the file that `approve` compares with the plan."""

    SPEC = ("---\nstatus: ready\nowner: ana\n---\n# Slice\n\nstatus: ready\n\n"
            "## Acceptance Criteria\n\n1. `present.txt` exists\n")

    def _approves(self, planned: str, now: str, *, whole_file_hash: bool = False) -> bool:
        """Plan one spec text and approve with another. Up to 1.0.0-beta.4 the planner
        recorded the hash of the whole file."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            spec = target / "docs/specs/001-x/slice-01-x.md"
            spec.parent.mkdir(parents=True)
            spec.write_bytes(planned.encode())
            planner.plan_target(target, spec, "001-01",
                                source_spec_path=str(spec.relative_to(target)))
            checks_json = spec.parent / "oracle/001-01/checks.json"
            plan = json.loads(checks_json.read_text())
            plan["checks"] = [{"id": "AC-1", "family": "file_presence", "path": "present.txt"}]
            if whole_file_hash:
                plan["source_hash"] = "sha256:" + hashlib.sha256(planned.encode()).hexdigest()
            checks_json.write_text(json.dumps(plan))
            ov.generate(target, spec.parent, "001-01")
            spec.write_bytes(now.encode())
            try:
                ov.approve(target, spec.parent, "001-01")
            except ValueError as exc:
                self.assertIn("source spec changed since planning", str(exc))
                return False
            return True

    def _status(self, value: str, spec: str = SPEC) -> str:
        return spec.replace("status: ready", f"status: {value}", 1)

    def test_a_new_status_is_not_a_changed_spec(self):
        for old in (False, True):
            for before, after in (("ready", "done"), ("draft", "ready"), ("done", "draft"),
                                  ("ready", "ready")):
                for eol in ("\n", "\r\n"):
                    spec = self.SPEC.replace("\n", eol)
                    with self.subTest(beta4_plan=old, before=before, after=after, eol=eol):
                        self.assertTrue(self._approves(
                            self._status(before, spec), self._status(after, spec),
                            whole_file_hash=old))

    def test_a_new_plan_takes_a_status_jig_does_not_know(self):
        self.assertTrue(self._approves(self._status("IN_PROGRESS  # a note"),
                                       self._status("shipped")))

    def test_an_old_plan_under_another_status_holds_while_the_spec_is_the_same(self):
        spec = self._status("IN_PROGRESS")
        self.assertTrue(self._approves(spec, spec, whole_file_hash=True))
        self.assertFalse(self._approves(spec, self._status("done"), whole_file_hash=True))

    def test_other_frontmatter_does_not_hide_the_status(self):
        spec = self.SPEC.replace(
            "owner: ana", "depends_on:\n  - 001-02\n- x\n# arch_review: true\n#   note\nempty:")
        self.assertTrue(self._approves(spec, self._status("done", spec)))

    def test_any_other_change_still_needs_a_new_plan(self):
        done = self._status("done")
        changed = {
            "a criterion": done.replace("exists", "is there"),
            "other frontmatter": done.replace("owner: ana", "owner: bob"),
            "a status line in the body": done.replace("\n\nstatus: ready", "\n\nstatus: done"),
            "only the body's status": self.SPEC.replace("\n\nstatus: ready", "\n\nstatus: done"),
            "a new frontmatter key": done.replace("owner:", "size: L\nowner:"),
            "a nested status": done.replace("owner: ana", "owner:\n  status: done"),
            "a second status": done.replace("owner:", "status: done\nowner:"),
            "no status": self.SPEC.replace("status: ready\n", "", 1),
            "no frontmatter": self.SPEC[self.SPEC.index("# Slice"):],
            "text above the frontmatter": "\n" + done,
            "a space at the end": done + " ",
        }
        for old in (False, True):
            for name, now in changed.items():
                with self.subTest(name, beta4_plan=old):
                    self.assertNotEqual(now, self.SPEC)
                    self.assertFalse(self._approves(self.SPEC, now, whole_file_hash=old))

    def test_only_one_status_in_real_frontmatter_is_left_out(self):
        for spec in ("# Slice\n\nstatus: ready\n\n## Acceptance Criteria\n\n1. ok\n",
                     "---\nstatus: ready\n\n## Acceptance Criteria\n\n1. ok\n",
                     # `---` as a rule above and below a criterion that holds a status line
                     "---\n\n## Acceptance Criteria\n\n1. it says\nstatus: ready\n\n---\nend\n",
                     "---\n## Acceptance Criteria\n1. it says\nstatus: ready\n---\nend\n",
                     "---\n  **Acceptance Criteria**\n  1. it says\nstatus: ready\n---\nend\n",
                     "---\nstatus: ready\nstatus: draft\n---\n\n## Acceptance Criteria\n\n1. ok\n",
                     "---\nci:\n  status: ready\n---\n\n## Acceptance Criteria\n\n1. ok\n"):
            for old in (False, True):
                with self.subTest(spec, beta4_plan=old):
                    self.assertTrue(self._approves(spec, spec, whole_file_hash=old))
                    self.assertFalse(self._approves(spec, self._status("done", spec),
                                                    whole_file_hash=old))


# ===========================================================================
# AC3 / AC4 / AC5 — end-to-end through a scaffolded target + stock gate.py
# ===========================================================================


class GateIntegrationTests(unittest.TestCase):
    """The overlay installs into a real servo-scaffolded target and is scored
    by the stock `gate.py` with no special-casing (AC5); the composite reflects
    the check summary score (AC3), env errors surface as rc=2 (AC3), and a run
    appends evidence to the ledger (AC4)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        # A real servo-scaffolded target (empty → no baseline component), so
        # the composite is exactly the overlay's score.
        scaffold.install(self.target, force=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _gate(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(GATE_PY), str(self.target), "--json"],
            capture_output=True, text=True)

    def test_pass_path(self):
        (self.target / "present.txt").write_text("x")
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence",
                      "path": "present.txt"}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")  # freeze gate must pass to score
        res = self._gate()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_fail_path(self):
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence",
                      "path": "absent.txt"}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")  # freeze gate must pass to score
        res = self._gate()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_env_error_path(self):
        # A check that cannot be evaluated at run time → score fn returns 2 → oracle rc=2.
        # (A check missing its command is now refused at approval instead.)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "command",
                      "command": ["/nonexistent/servo-test-binary"]}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")  # freeze gate must pass to score
        res = self._gate()
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def test_ledger_appended_on_run(self):
        (self.target / "present.txt").write_text("x")
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence",
                      "path": "present.txt"}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")
        self._gate()
        ledger = (self.spec_dir / "oracle" / "099-demo" / "ledger.jsonl")
        self.assertTrue(ledger.is_file(), "oracle run should append a ledger")
        rows = [json.loads(ln) for ln in ledger.read_text().splitlines()
                if ln.strip()]
        self.assertTrue(any(r.get("check_id") == "AC-1" for r in rows))

    def test_gate_json_reports_composite(self):
        (self.target / "present.txt").write_text("x")
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence",
                      "path": "present.txt"}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")  # freeze gate must pass to score
        res = self._gate()
        payload = json.loads(res.stdout)
        # gate.py saw the overlay as an ordinary component and scored it; its
        # --json payload reports the weighted composite (key: "composite").
        self.assertEqual(payload.get("composite"), 1.0)
        self.assertEqual(payload.get("status"), "pass")


# ===========================================================================
# AC4 — .servo/ holds only ephemeral state
# ===========================================================================


class ServoDirHoldsNoDurableSpecOracleArtifactsTests(unittest.TestCase):
    """AC4 — after generate/install/approve/uninstall + a scored gate run,
    nothing new is written under `<target>/.servo/spec-oracles/`; `.servo/`
    only ever gains run-scoped state — the ledger now lives in the spec's own
    oracle dir too, per this slice's colocation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        scaffold.install(self.target, force=True)
        (self.target / "present.txt").write_text("x")
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence",
                      "path": "present.txt"}])

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_lifecycle_writes_nothing_under_servo_spec_oracles(self):
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")
        subprocess.run([sys.executable, str(GATE_PY), str(self.target), "--json"],
                       capture_output=True, text=True)
        ov.uninstall(self.target, "099-demo")
        self.assertFalse((self.target / ".servo" / "spec-oracles").exists())

    def test_generate_alone_writes_nothing_under_servo_spec_oracles(self):
        ov.generate(self.target, self.spec_dir, "099-demo")
        self.assertFalse((self.target / ".servo" / "spec-oracles").exists())


# ===========================================================================
# AC5 — migration path for existing `.servo/spec-oracles/<id>/` installs
# ===========================================================================


class ExistingOverlayMigrationTests(unittest.TestCase):
    """AC5 — a target that already has `.servo/spec-oracles/<id>/` from
    before this slice is not broken: the chosen approach is a soft
    read-fallback — `oracle_dir_for_spec` falls back to the legacy
    `.servo/spec-oracles/<id>/` location when the new spec-relative location
    is absent, so an old installed `oracle.sh`'s SEED block keeps working
    without a forced migration step."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        scaffold.install(self.target, force=True)
        # Simulate a pre-019-02 install: artifacts under .servo/spec-oracles/.
        self.legacy_dir = self.target / ".servo" / "spec-oracles" / "099-demo"
        self.legacy_dir.mkdir(parents=True)
        (self.legacy_dir / "checks.json").write_text(json.dumps({
            "schema_version": 1, "spec_id": "099-demo",
            "checks": [{"id": "AC-1", "family": "file_presence", "path": "x"}],
            "residual_judgment": [],
        }))

    def tearDown(self):
        self.tmp.cleanup()

    def test_oracle_dir_for_spec_falls_back_to_legacy_location(self):
        # No new-location checks.json exists; the helper must resolve to the
        # legacy .servo/spec-oracles/<id>/ dir rather than a fresh, empty
        # spec-relative dir with nothing in it.
        resolved = ov.oracle_dir_for_spec(self.spec_dir, "099-demo", target=self.target)
        self.assertEqual(resolved, self.legacy_dir)

    def test_generate_still_works_against_legacy_location(self):
        # generate can compile a fragment for a legacy-location plan without
        # requiring a migration step first.
        ov.generate(self.target, self.spec_dir, "099-demo")
        self.assertTrue((self.legacy_dir / "oracle.sh.fragment").is_file())

    def test_new_location_takes_precedence_once_present(self):
        # Once the spec-relative location has its own checks.json (e.g. after
        # a re-plan with this slice's oracle_plan.py), it wins over the
        # legacy fallback.
        new_dir = self.spec_dir / "oracle" / "099-demo"
        new_dir.mkdir(parents=True)
        (new_dir / "checks.json").write_text(json.dumps({
            "schema_version": 1, "spec_id": "099-demo",
            "checks": [], "residual_judgment": [],
        }))
        resolved = ov.oracle_dir_for_spec(self.spec_dir, "099-demo", target=self.target)
        self.assertEqual(resolved, new_dir)


# ===========================================================================
# Slice 019-05 — single-to-multi-component upgrade
# ===========================================================================


class SingleToMultiComponentUpgradeTests(unittest.TestCase):
    """AC #4 — `install` splicing a second component into a freshly
    scaffolded single-component `oracle.sh` still finds the `COMPONENTS=(`
    anchor and `# SEED:` markers (the single-component runtime branch does
    not disturb the regexes `install` relies on), and the resulting
    oracle.sh correctly falls onto the multi-component weighted-average
    branch."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        scaffold.install(self.target, force=True)
        # Seed a single real component (mirrors test_init.py's
        # placeholder-seeding convention) so the target starts with exactly
        # one COMPONENTS entry before the overlay adds a second.
        oracle = self.target / "oracle.sh"
        text = oracle.read_text()
        text, n = re.subn(
            r"COMPONENTS=\(\s*\n", 'COMPONENTS=(\n  "placeholder:1.0"\n', text, count=1)
        assert n == 1, "could not seed a baseline placeholder component"
        text, n2 = re.subn(
            r'(weighted_sum="0")',
            "\n# SEED:start placeholder\n"
            "score_placeholder() {\n"
            '  echo "${PLACEHOLDER_SCORE:-1.0}"\n'
            "}\n"
            "# SEED:end placeholder\n"
            r"\1",
            text, count=1)
        assert n2 == 1, "could not insert baseline placeholder SEED block"
        oracle.write_text(text)

    def tearDown(self):
        self.tmp.cleanup()

    def test_install_finds_anchors_on_single_component_oracle(self):
        oracle_before = (self.target / "oracle.sh").read_text()
        self.assertEqual(oracle_before.count('"placeholder:1.0"'), 1)
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "present.txt"}])
        # Must not raise — the COMPONENTS=( and SEED-block anchors must
        # still be present verbatim in the single-component template.
        ov.install(self.target, self.spec_dir, "099-demo")
        oracle_after = (self.target / "oracle.sh").read_text()
        self.assertIn("# SEED:start spec_oracle_099_demo", oracle_after)
        self.assertRegex(oracle_after, r'"spec_oracle_099_demo:[0-9.]+"')
        self.assertIn('"placeholder:1.0"', oracle_after,
                      "baseline component must survive the splice")

    def test_upgraded_oracle_takes_weighted_average_branch(self):
        (self.target / "present.txt").write_text("x")
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "present.txt"}])
        ov.install(self.target, self.spec_dir, "099-demo")
        ov.approve(self.target, self.spec_dir, "099-demo")
        env = os.environ.copy()
        env["PLACEHOLDER_SCORE"] = "0.0"
        result = subprocess.run(
            ["bash", str(self.target / "oracle.sh")],
            capture_output=True, text=True,
            env=env,
            cwd=str(self.target),
        )
        # placeholder=0.0 (weight 1.0) + spec-oracle=1.0 (weight 1.0),
        # equally weighted -> composite 0.5. Proves the two-component
        # oracle takes the weighted-average branch, not the single-score
        # direct-compare branch.
        self.assertIn("composite=0.5", result.stdout,
                      f"expected a weighted-average composite: {result.stdout!r}")


# ===========================================================================
# CLI
# ===========================================================================


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.target = Path(self.tmp.name)
        self.spec_dir = self.target / "docs" / "specs" / "099-demo"
        self.spec_dir.mkdir(parents=True)
        self.oracle = self.target / "oracle.sh"
        self.oracle.write_text(scaffold._render_oracle([]))
        _write_plan(self.spec_dir, "099-demo",
                    [{"id": "AC-1", "family": "file_presence", "path": "x"}])

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(OVERLAY_PY), *[str(a) for a in args]],
            capture_output=True, text=True)

    def test_generate_via_cli(self):
        res = self._run("generate", self.target, self.spec_dir, "099-demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        oracle_dir = self.spec_dir / "oracle" / "099-demo"
        self.assertTrue((oracle_dir / "oracle.sh.fragment").is_file())

    def test_approve_via_cli(self):
        self._run("install", self.target, self.spec_dir, "099-demo")
        res = self._run("approve", self.target, self.spec_dir, "099-demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        plan = json.loads(
            (self.spec_dir / "oracle" / "099-demo"
             / "checks.json").read_text())
        self.assertEqual(plan["approval_status"], "approved")

    def test_install_then_uninstall_via_cli(self):
        res = self._run("install", self.target, self.spec_dir, "099-demo")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("# SEED:start spec_oracle_099_demo",
                      self.oracle.read_text())
        res2 = self._run("uninstall", self.target, "099-demo")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertNotIn("# SEED:start spec_oracle_099_demo",
                         self.oracle.read_text())


if __name__ == "__main__":
    unittest.main()
