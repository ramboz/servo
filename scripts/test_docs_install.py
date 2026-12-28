"""Regression guards for Servo's public install and contributor docs."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
CONTRIBUTING = ROOT / "CONTRIBUTING.md"


class PublicInstallDocsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.readme = README.read_text(encoding="utf-8")

    def test_readme_says_that_this_is_a_beta_and_which_one(self) -> None:
        """The lean servo has a version of its own, in check/VERSION. `main` has the old one."""
        version = (ROOT / "check" / "VERSION").read_text(encoding="utf-8").strip()
        self.assertIn(f"This is a beta, `v{version}`, from the branch `v1-lean`.", self.readme)
        self.assertIn("](https://github.com/ramboz/servo/tree/main)", self.readme)

    def test_clone_commands_name_the_released_tag(self) -> None:
        """GH-100: a clone of a moving branch reports a version it does not match."""
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
        trial = (ROOT / "docs" / "v1-field-trial.md").read_text(encoding="utf-8")
        refs = re.findall(r"git clone -b (\S+) https://github.com/ramboz/servo", trial)
        self.assertEqual(refs, [f"v{version}"])
        self.assertEqual(re.findall(r"version `(\S+)`, tag\s+`(\S+)`", trial),
                         [(version, f"v{version}")])

    def test_readme_does_not_promote_maintainer_install_paths(self) -> None:
        for stale in (
            "Host-explicit release zip install",
            "scripts/scaffold_runtime.py",
            "scripts/build_release_zip.py",
            "scripts/verify_install_surfaces.sh",
            "<absolute-path-to-checkout>",
        ):
            with self.subTest(stale=stale):
                self.assertNotIn(stale, self.readme)

    def test_packaged_readme_links_survive_without_repository_docs(self) -> None:
        self.assertNotIn("](docs/", self.readme)
        self.assertNotIn("](CONTRIBUTING.md)", self.readme)
        self.assertNotIn("](LICENSE)", self.readme)


class ContributorDocsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contributing = CONTRIBUTING.read_text(encoding="utf-8")

    def test_claude_md_only_points_to_the_agent_guide(self) -> None:
        self.assertEqual((ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")

    def test_local_ci_has_one_canonical_entry_point(self) -> None:
        self.assertIn("python3 scripts/ci_check.py", self.contributing)

    def test_claude_local_development_loads_the_generated_package(self) -> None:
        self.assertIn('claude --plugin-dir "$(pwd)/hosts/claude"', self.contributing)
        self.assertNotIn("/plugin marketplace add .", self.contributing)

    def test_maintainer_docs_own_package_and_release_details(self) -> None:
        for text in (
            "scripts/build_host_packages.py",
            "scripts/build_release_zip.py --host claude",
            "scripts/build_release_zip.py --host codex",
            "servo-claude-v<version>.zip",
            "servo-codex-v<version>.zip",
        ):
            with self.subTest(text=text):
                self.assertIn(text, self.contributing)


if __name__ == "__main__":
    unittest.main()
