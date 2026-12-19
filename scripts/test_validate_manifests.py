"""Guards for dual-host manifest and release-please coherence."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_manifests  # noqa: E402


class ManifestValidationTests(unittest.TestCase):
    def test_validator_accepts_committed_tree(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_manifests.py")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("four plugin manifests agree", proc.stdout)

    def test_claude_marketplace_installs_the_released_tag(self) -> None:
        """GH-100: from a branch, one version number was installed from two commits."""
        source = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())[
            "plugins"][0]["source"]
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        self.assertEqual(source["ref"], f"v{version}")

    def test_validator_rejects_a_ref_that_is_not_the_version_tag(self) -> None:
        for ref in ("v1-poc", "v1.0.0-beta.2"):  # a branch; a release that forgot the ref
            with self.subTest(ref=ref), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for rel in (*validate_manifests.MANIFESTS,
                            *(rel for rel, _ in validate_manifests.MARKETPLACES),
                            validate_manifests.COPILOT_MARKETPLACE):
                    (root / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / rel, root / rel)
                self.assertEqual(validate_manifests.validate(root), [])
                path = root / ".claude-plugin" / "marketplace.json"
                data = json.loads(path.read_text())
                data["plugins"][0]["source"]["ref"] = ref
                path.write_text(json.dumps(data))
                self.assertIn("source.ref must be", " ".join(validate_manifests.validate(root)))

    def test_release_please_tracks_every_manifest(self) -> None:
        config = json.loads((ROOT / ".github" / "release-please-config.json").read_text())
        paths = {
            item["path"]
            for item in config["packages"]["."]["extra-files"]
            if item.get("type") == "json" and item.get("jsonpath") == "$.version"
        }
        self.assertEqual(
            paths,
            {
                ".claude-plugin/plugin.json",
                ".codex-plugin/plugin.json",
                "hosts/claude/.claude-plugin/plugin.json",
                "hosts/codex/plugins/servo/.codex-plugin/plugin.json",
                "hosts/copilot/.plugin/plugin.json",
            },
        )

    def test_copilot_manifest_version_locks_to_canonical(self) -> None:
        # AC3: release-please bumps hosts/copilot/.plugin/plugin.json in lockstep
        # with the other manifests, so its version must equal the canonical
        # Claude version. (A hand-edit or a stale copilot bump fails here.)
        canonical = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        copilot = json.loads(
            (ROOT / "hosts" / "copilot" / ".plugin" / "plugin.json").read_text()
        )["version"]
        self.assertEqual(copilot, canonical)

    def test_release_workflow_ships_copilot_artifact(self) -> None:
        # AC4: the release `package` job must build, smoke-test, and upload the
        # copilot zip (release-please config alone does not produce the archive).
        release = (ROOT / ".github" / "workflows" / "release.yml").read_text()
        self.assertIn("--host copilot", release)
        self.assertIn("servo-copilot-v", release)

    def test_root_codex_marketplace_points_to_committed_plugin(self) -> None:
        marketplace = json.loads(
            (ROOT / ".agents" / "plugins" / "marketplace.json").read_text()
        )
        source = marketplace["plugins"][0]["source"]
        self.assertEqual(
            source,
            {"source": "local", "path": "./hosts/codex/plugins/servo"},
        )

    def test_copilot_marketplace_descriptor_uses_relative_string_source(self) -> None:
        # AC5 (bug 035): Copilot's own marketplace descriptor lives at its
        # higher-precedence path and carries a relative-string source, not the
        # git-subdir object dialect Copilot rejects.
        marketplace = json.loads(
            (ROOT / ".github" / "plugin" / "marketplace.json").read_text()
        )
        entry = next(e for e in marketplace["plugins"] if e.get("name") == "servo-v1")
        self.assertEqual(entry["source"], "./hosts/copilot")
        self.assertEqual(validate_manifests._copilot_marketplace_errors(marketplace), [])

    def test_copilot_marketplace_rejects_object_source(self) -> None:
        # AC5 (teeth): an object source (Claude's dialect) is flagged for Copilot.
        bad = {
            "name": "servo-v1",
            "owner": {"name": "ramboz"},
            "plugins": [
                {"name": "servo-v1", "source": {"source": "git-subdir", "path": "hosts/copilot"}}
            ],
        }
        self.assertTrue(validate_manifests._copilot_marketplace_errors(bad))


if __name__ == "__main__":
    unittest.main()
