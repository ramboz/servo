"""Guards for the jig pins and the strictness of the jig-check CI job (spec 051-01)."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "jig-check.yml"
SETTINGS = ROOT / ".claude" / "settings.json"
AGENTS = ROOT / "AGENTS.md"


def workflow_pin() -> tuple[str, str]:
    match = re.search(
        r"^\s*JIG_REF:\s*([0-9a-f]{40})\s*#\s*tag\s+(\S+)\s*$",
        WORKFLOW.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if match is None:
        raise AssertionError("jig-check.yml has no `JIG_REF: <sha>  # tag <tag>` line")
    return match.group(1), match.group(2)


def run_lines() -> list[str]:
    return [
        line.strip()[len("run:") :].strip()
        for line in WORKFLOW.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("run:") and '"$JIG"' in line
    ]


class JigPinTests(unittest.TestCase):
    def test_workflow_and_marketplace_name_the_same_tag(self) -> None:
        _, tag = workflow_pin()
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        ref = settings["extraKnownMarketplaces"]["jig-v3"]["source"]["ref"]
        self.assertEqual(ref, tag)

    def test_pin_is_beta12(self) -> None:
        self.assertEqual(
            workflow_pin(),
            ("0e083e089d4c5b48b396dfac7ca62684c3526b97", "v3.0.0-beta.12"),
        )

    def test_agents_install_lines_name_the_tag(self) -> None:
        _, tag = workflow_pin()
        text = AGENTS.read_text(encoding="utf-8")
        refs = re.findall(r"ramboz/jig#(\S+?)`", text)
        self.assertEqual(len(refs), 2, refs)
        self.assertEqual(set(refs), {tag})


class JigCheckStrictTests(unittest.TestCase):
    def test_lint_then_strict_pr_check(self) -> None:
        runs = run_lines()
        self.assertEqual(
            runs,
            ['python3 "$JIG" lint', 'python3 "$JIG" check --pr --strict'],
        )


if __name__ == "__main__":
    unittest.main()
