"""Bug 018: the servo-gate CI job scores only the spec-oracles of slices that are `done`.

A pull request that adds the spec-oracle of a `ready` slice scores a feature that does not exist
yet, so the gate was red by design. With `--only-done-slices` (the CI template's flag) such a
spec-oracle is left out and named on stderr. Without the flag (the Stop hook) every component is
scored, as before.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE_PY = ROOT / "skills" / "quality-gate" / "gate.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ov = _load("oracle_overlay_ci", ROOT / "skills" / "spec-oracle" / "oracle_overlay.py")
scaffold = _load("scaffold_ci", ROOT / "skills" / "init" / "init.py")


def payload_of(result):
    """The gate's JSON line, or {} when it printed none (an unknown flag on the base)."""
    lines = result.stdout.strip().splitlines()
    return json.loads(lines[-1]) if lines else {}


def spec_text(status):
    front = f"---\nstatus: {status}\n---\n" if status else ""
    return front + "# Slice\n\n## Acceptance criteria\n\n1. The file exists.\n"


class OnlyDoneSlicesTests(unittest.TestCase):
    """Ordinary (scalar) spec-oracles in an `init`-ed target."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name)
        scaffold.install(self.target, force=True)
        (self.target / "built.txt").write_text("x")

    def overlay(self, spec_id, status, path):
        """A spec-oracle for a slice with this status, whose one check wants `path`."""
        spec_dir = self.target / "docs" / "specs" / spec_id
        spec_dir.mkdir(parents=True)
        spec = spec_dir / "slice-01.md"
        spec.write_text(spec_text(status))
        out = spec_dir / "oracle" / spec_id
        out.mkdir(parents=True)
        (out / "checks.json").write_text(json.dumps({
            "schema_version": 1, "spec_id": spec_id,
            "source_spec_path": str(spec.relative_to(self.target)),
            "source_hash": ov.spec_hash(spec.read_bytes()),
            "checks": [{"id": "AC-1", "family": "file_presence", "path": path}],
            "residual_judgment": []}))
        ov.install(self.target, spec_dir, spec_id)
        ov.approve(self.target, spec_dir, spec_id)
        return spec

    def gate(self, *flags):
        result = subprocess.run([sys.executable, str(GATE_PY), str(self.target), "--json",
                                 *flags], capture_output=True, text=True, timeout=60,
                                env={**os.environ, "THRESHOLD": "0.9"})
        return result, payload_of(result)

    def ci(self):
        """The `servo-gate` job's own step, read from the shipped template, run in the target
        with the gate `init` vendored there."""
        text = (ROOT / "templates" / "servo-gate.yml").read_text()
        step = re.findall(r"^\s+run:\s*(.+)$", text, re.M)[-1].strip()
        result = subprocess.run(step, shell=True, cwd=self.target, capture_output=True,
                                text=True, timeout=60, env={**os.environ, "THRESHOLD": "0.9"})
        return result, payload_of(result)

    def test_the_ci_job_is_green_on_a_pull_request_that_adds_a_ready_slices_oracle(self):
        """The reported case, through the job's own command: the composite was below
        THRESHOLD because a `ready` slice's checks scored a feature not built yet."""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "ready", "next.txt")
        result, payload = self.ci()
        self.assertEqual((result.returncode, payload.get("composite")), (0, 1.0),
                         result.stdout + result.stderr)
        self.assertEqual(payload["not_scored"], ["spec_oracle_002_next"])
        self.assertIn("not scored: spec_oracle_002_next", result.stderr)

    def test_ci_leaves_out_the_oracle_of_a_slice_not_done(self):
        """The reported case: a pull request adds the oracle of a `ready` slice."""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "ready", "next.txt")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(payload["composite"], 1.0)
        self.assertIn("not scored: spec_oracle_002_next", result.stderr)
        self.assertIn("docs/specs/002-next/slice-01.md is `ready`, not `done`", result.stderr)
        self.assertIn("NOT held to its checks here", result.stderr)
        self.assertNotIn("spec_oracle_001_built", result.stderr)

    def test_the_stop_hook_still_scores_every_component(self):
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "ready", "next.txt")
        result, payload = self.gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(payload["composite"], 0.5)
        self.assertNotIn("not scored", result.stderr)

    def test_a_done_slice_is_held_to_its_checks(self):
        """The worker's own pull request marks its slice `done`."""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "done", "next.txt")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(payload["composite"], 0.5)
        self.assertNotIn("not scored", result.stderr)

    def test_a_status_jig_does_not_have_before_done_is_scored(self):
        """Only `draft` and `ready` are left out: a typo or another word is scored."""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "done-ish", "next.txt")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("not scored", result.stderr)

    def test_a_slice_moved_back_from_done_is_left_out_and_said_so(self):
        """Accepted with the design: CI reads the status the pull request gives, so moving a
        slice back takes its checks out here. The log says so; the Stop hook still holds it."""
        self.overlay("001-built", "done", "built.txt")
        spec = self.overlay("002-next", "done", "next.txt")
        spec.write_text(spec_text("ready"))
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("moved back from `done`, is NOT held to its checks", result.stderr)
        self.assertIn("check the status lines this pull request changes", result.stderr)
        self.assertEqual(self.gate()[0].returncode, 1)

    def test_a_spec_with_no_status_is_scored(self):
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-plain", None, "next.txt")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(payload["composite"], 0.5)

    def test_only_pending_oracles_pass_and_say_nothing_was_scored(self):
        self.overlay("002-next", "draft", "next.txt")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((payload["composite"], payload["reason"]), (None, "nothing_scored"))
        self.assertEqual(payload["not_scored"], ["spec_oracle_002_next"])
        self.assertIn("not scored: spec_oracle_002_next", result.stderr)

    def test_a_spec_other_than_the_planned_one_is_scored(self):
        """Pointing a plan at another spec marked `ready` does not take its checks out unless
        that spec is the one the plan's `source_hash` names. (A plain plan is not pinned in CI:
        a pull request that also rewrites the hash is the Limits' case.)"""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "done", "next.txt")
        plan_path = self.target / "docs/specs/002-next/oracle/002-next/checks.json"
        other = self.target / "docs/specs/002-next/other.md"
        other.write_text(spec_text("ready").replace("The file exists", "Another slice"))
        plan = json.loads(plan_path.read_text())
        plan["source_spec_path"] = str(other.relative_to(self.target))
        plan_path.write_text(json.dumps(plan))
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("not scored", result.stderr)

    def test_a_spec_changed_since_planning_is_scored(self):
        spec = self.overlay("002-next", "ready", "next.txt")
        self.overlay("001-built", "done", "built.txt")
        spec.write_text(spec_text("ready") + "2. A criterion added after planning.\n")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("not scored", result.stderr)

    def test_an_entry_it_cannot_leave_out_means_everything_is_scored(self):
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "ready", "next.txt")
        oracle = self.target / "oracle.sh"
        oracle.write_text(oracle.read_text().replace(
            '"spec_oracle_002_next:1.0"', '"spec_oracle_002_next:1.0"  # hand note'))
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("scoring every component", result.stderr)
        self.assertEqual(payload["not_scored"], [])

    def lint(self, line, before='"spec_oracle_002_next:1.0"', after=None):
        """A failing non-spec-oracle component, registered by `line`."""
        oracle = self.target / "oracle.sh"
        seed = '# SEED:start lint\nscore_lint() {\n  echo 0.0\n}\n# SEED:end lint\n\n'
        text = oracle.read_text().replace('weighted_sum="0"', seed + 'weighted_sum="0"', 1)
        if after is None:
            text = text.replace(before, before + "\n  " + line, 1)
        else:
            text = text.replace(before, after, 1)
        oracle.write_text(text)

    def test_a_component_set_another_way_means_everything_is_scored(self):
        """The third review: a component the gate cannot read for sure is never dropped."""
        for how in ("appended", "variable"):
            with self.subTest(how=how):
                self.setUp()
                self.overlay("002-next", "ready", "next.txt")
                if how == "appended":
                    self.lint("", after='weighted_sum="0"\nCOMPONENTS+=("lint:1")',
                              before='weighted_sum="0"')
                else:
                    self.lint('"lint:$W"')
                result, payload = self.gate("--only-done-slices")
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("not scored", result.stderr)

    def test_a_component_registered_while_the_oracle_runs_is_scored(self):
        """The fourth review: with every literal entry pending, the gate still runs the whole
        oracle, so a component added inside a SEED block or by a sourced file is scored."""
        (self.target / "extra.sh").write_text('COMPONENTS+=("lint:1")\n')
        cases = {"seed_block": ('# SEED:start lint\nscore_lint() {\n  echo 0.0\n}\n'
                                'COMPONENTS+=("lint:1")\n# SEED:end lint\n\n'),
                 "seed_sources": ('# SEED:start lint\nscore_lint() {\n  echo 0.0\n}\n'
                                  '. ./extra.sh\n# SEED:end lint\n\n'),
                 "top_level": ('score_lint() {\n  echo 0.0\n}\n. ./extra.sh\n\n')}
        for case, code in cases.items():
            with self.subTest(case=case):
                self.setUp()
                (self.target / "extra.sh").write_text('COMPONENTS+=("lint:1")\n')
                self.overlay("002-next", "ready", "next.txt")
                oracle = self.target / "oracle.sh"
                oracle.write_text(oracle.read_text().replace(
                    'weighted_sum="0"', code + 'weighted_sum="0"', 1))
                self.assertEqual(self.gate()[0].returncode, 1)
                result, payload = self.gate("--only-done-slices")
                self.assertEqual((result.returncode, payload.get("composite")), (1, 0.0),
                                 result.stdout + result.stderr)
                self.assertNotEqual(payload.get("reason"), "nothing_scored")

    def test_a_component_registered_after_the_driver_starts_is_scored(self):
        """The fifth review: code after `weighted_sum="0"` runs after the empty-set check, so a
        driver that is not the template's own means nothing is left out."""
        for after in ('weighted_sum="0"\n', 'missing=()\n'):
            with self.subTest(after=after):
                self.setUp()
                (self.target / "extra.sh").write_text(
                    'score_lint() {\n  echo 0.0\n}\nCOMPONENTS+=("lint:1")\n')
                self.overlay("002-next", "ready", "next.txt")
                oracle = self.target / "oracle.sh"
                oracle.write_text(oracle.read_text().replace(after, after + ". ./extra.sh\n", 1))
                result, payload = self.gate("--only-done-slices")
                self.assertEqual((result.returncode, payload.get("composite")), (1, 0.0),
                                 result.stdout + result.stderr)
                self.assertIn("scoring every component", result.stderr)

    def test_the_gates_copy_of_the_driver_is_the_templates(self):
        gate = _load("gate_ci_driver", GATE_PY)
        template = (ROOT / "templates" / "oracle.sh.template").read_text()
        self.assertEqual(gate.TEMPLATE_DRIVER, template[template.index('weighted_sum="0"\n'):])

    def test_the_plan_is_the_one_the_fragment_passes_to_the_engine(self):
        """A path in a comment, or a plan for another id, does not decide the status."""
        self.overlay("001-built", "done", "built.txt")
        self.overlay("002-next", "done", "next.txt")
        self.overlay("003-later", "ready", "later.txt")
        (self.target / "later.txt").write_text("x")
        oracle = self.target / "oracle.sh"
        oracle.write_text(oracle.read_text().replace(
            "score_spec_oracle_002_next() {",
            'score_spec_oracle_002_next() {\n'
            '  # see "docs/specs/003-later/oracle/003-later/checks.json" \\',
            1))
        result, payload = self.gate("--only-done-slices")
        self.assertNotIn("not scored: spec_oracle_002_next", result.stderr)
        self.assertEqual(payload["not_scored"], ["spec_oracle_003_later"])

    def test_ready_refuses_a_partial_ci_result(self):
        gate = _load("gate_ci", GATE_PY)
        with self.assertRaisesRegex(ValueError, "unscored"):
            gate._validate(self.target, {"run_id": "00000000-0000-4000-8000-000000000000",
                                         "kind": "gate_result", "not_scored": ["x"]}, None)

    def test_the_ci_template_passes_the_flag(self):
        text = (ROOT / "templates" / "servo-gate.yml").read_text()
        self.assertIn("python3 .servo/gate.py . --json --timeout 600 --only-done-slices", text)
        self.assertNotIn("--only-done-slices", (ROOT / "templates" / "stop-hook.sh").read_text())


class OnlyDoneSlicesRequiredTests(unittest.TestCase):
    """A required-policy spec-oracle: its required checks are left out with it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name)
        self.cli("init/init.py", str(self.target))
        oracle = self.target / "oracle.sh"
        text = oracle.read_text().replace("COMPONENTS=(\n", 'COMPONENTS=(\n  "baseline:1"\n')
        text = text.replace('weighted_sum="0"', "# SEED:start baseline\nscore_baseline() {\n"
                            "  echo 1.0\n}\n# SEED:end baseline\n\nweighted_sum=\"0\"")
        oracle.write_text(text)
        self.spec = self.target / "spec"
        self.out = self.spec / "oracle" / "demo"
        self.out.mkdir(parents=True)

    def cli(self, helper, *args, env=None):
        return subprocess.run([sys.executable, str(ROOT / "skills" / helper), *args],
                              capture_output=True, text=True, timeout=60,
                              env={**(env or os.environ),
                                   "XDG_STATE_HOME": str(self.target / "state")})

    def install(self, status):
        source = self.spec / "spec.md"
        source.write_text(spec_text(status))
        (self.out / "checks.json").write_text(json.dumps({
            "schema_version": 1, "spec_id": "demo", "source_spec_path": "spec/spec.md",
            "source_hash": ov.spec_hash(source.read_bytes()),
            "required_policy": {"schema_version": 1, "enabled": True},
            "checks": [{"id": "assertion", "family": "command", "required": True,
                        "command": [sys.executable, "-c",
                                    "from pathlib import Path; "
                                    "raise SystemExit(0 if Path('subject').exists() else 1)"],
                        "evaluator_artifacts": []}],
            "residual_judgment": []}))
        for step in (("generate",), ("approve",), ("install", "--enable-required")):
            result = self.cli("spec-oracle/oracle_overlay.py", step[0], str(self.target),
                              str(self.spec), "demo", *step[1:])
            self.assertEqual(result.returncode, 0, result.stderr)

    def gate(self, *flags):
        env = {k: v for k, v in os.environ.items() if k != "THRESHOLD"}
        result = self.cli("quality-gate/gate.py", str(self.target), "--json", *flags, env=env)
        return result, payload_of(result)

    def test_ci_leaves_out_a_ready_slices_required_checks(self):
        self.install("ready")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual([c["component"] for c in payload["components"]], ["baseline"])
        self.assertEqual(payload["required"]["failed"], [])
        self.assertIn("not scored: spec_oracle_demo (spec/spec.md is `ready`", result.stderr)

    def test_the_stop_hook_still_holds_the_required_checks(self):
        self.install("ready")
        result, payload = self.gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(payload["required"]["failed"], ["assertion"])

    def test_a_done_slice_keeps_its_required_veto_in_ci(self):
        self.install("done")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(payload["required"]["failed"], ["assertion"])
        (self.target / "subject").touch()
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def drop_baseline(self):
        oracle = self.target / "oracle.sh"
        oracle.write_text(oracle.read_text().replace('  "baseline:1"\n', ""))

    def test_nothing_scored_passes_only_with_every_pin_intact(self):
        self.drop_baseline()
        self.install("ready")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((payload["schema_version"], payload["reason"], payload["not_scored"]),
                         (2, "nothing_scored", ["spec_oracle_demo"]))
        runtime = self.target / ".servo/gate.py"
        runtime.write_text(runtime.read_text() + "\n# changed\n")
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_a_pending_components_approval_is_still_verified(self):
        """Left out is not unchecked: an edited approved plan still refuses."""
        self.install("ready")
        plan = json.loads((self.out / "checks.json").read_text())
        plan["checks"][0]["command"] = ["true"]
        (self.out / "checks.json").write_text(json.dumps(plan))
        result, payload = self.gate("--only-done-slices")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_the_pinned_spec_decides_not_the_plans(self):
        """The review's case: a `done` slice's plan pointed at another spec marked `ready`."""
        self.install("done")
        other = self.spec / "other.md"
        other.write_text(spec_text("ready"))
        plan = json.loads((self.out / "checks.json").read_text())
        plan["source_spec_path"] = "spec/other.md"
        plan["source_hash"] = ov.spec_hash(other.read_bytes())
        (self.out / "checks.json").write_text(json.dumps(plan))
        result, payload = self.gate("--only-done-slices")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("not scored", result.stderr)

    def test_the_driver_cannot_be_told_to_skip_by_the_callers_environment(self):
        """Only the gate's flag leaves anything out: a variable inherited by a Stop-hook gate
        run does not."""
        self.install("ready")
        env = {**os.environ, "SERVO_GATE_ONLY_DONE": "1"}
        env.pop("THRESHOLD", None)
        result = self.cli("quality-gate/gate.py", str(self.target), "--json", env=env)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
