"""Finite APP observation policy, not a CSS parser or visual-quality evaluator."""

import importlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class FamilyTests(unittest.TestCase):
    def test_explicit_app_family_grammar_and_unchanged_c0_representation(self):
        app = importlib.import_module("static_contract")
        self.assertEqual(
            app.family(" SYSTEM-UI , sans-serif "),
            [{"kind": "generic", "value": "system-ui"}, {"kind": "generic", "value": "sans-serif"}],
        )
        self.assertEqual(app.family('"Inter", sans-serif'), app.family("'Inter', sans-serif"))
        self.assertEqual(app.family('"A  B", monospace')[0]["value"], "A  B")
        self.assertEqual(app.family("A \t B, monospace")[0]["value"], "A B")
        self.assertNotEqual(app.family("system-ui"), app.family('"system-ui"'))
        self.assertNotEqual(app.family("Menlo, Consolas"), app.family("Consolas, Menlo"))
        self.assertNotEqual(app.family("Menlo"), app.family("menlo"))
        self.assertEqual(
            app.family('ui-monospace, SFMono-Regular, -apple-system, "system-ui"'),
            [
                {"kind": "generic", "value": "ui-monospace"},
                {"kind": "named", "value": "SFMono-Regular"},
                {"kind": "named", "value": "-apple-system"},
                {"kind": "named", "value": "system-ui"},
            ],
        )
        for name in app.GENERICS:
            self.assertEqual(app.family(name), [{"kind": "generic", "value": name}])
        for value in (
            "",
            "system-ui,",
            '"A,B"',
            '"A\\B"',
            '"É"',
            "Inter/*x*/",
            "generic(fangsong)",
            "inherit",
            "INITIAL",
            "unset",
            "revert",
            "revert-layer",
            "default",
            "emoji",
            "A inherit",
            "--variable",
            "-1font",
            "A\nB",
        ):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "family"):
                app.family(value)
        for value in ("inherit", "default", "emoji"):
            self.assertEqual(app.family('"' + value + '"'), [{"kind": "named", "value": value}])


class ComparisonTests(unittest.TestCase):
    def test_missing_observation_flags_are_unknown_not_success_or_absence(self):
        app = importlib.import_module("static_contract")
        for prop, expected, raw in (
            ("presence", True, {}),
            ("text", "Stable", {"text": "Stable"}),
        ):
            core = {
                "policy": [
                    {
                        "id": "one",
                        "element": "element",
                        "property": prop,
                        "normalizer": "explicit-unit-test",
                        "comparison": "exact",
                        "units": "boolean" if prop == "presence" else "text",
                        "tolerance": "0",
                    }
                ],
                "inventory": ["one"],
                "facts": [{"id": "one", "value": expected}],
            }
            node = {"count": 1, "raw": raw}
            if prop == "text":
                node["visible"] = True
            observed = {"elements": {"element": node}, "error": None}
            with self.subTest(prop=prop):
                self.assertEqual(app.compare(core, observed, None)[0]["status"], "unknown")

    def test_exact_empty_text_on_visible_box_does_not_require_ghost_ink(self):
        app = importlib.import_module("static_contract")
        core = {
            "policy": [
                {
                    "id": "empty-text",
                    "element": "marker",
                    "property": "text",
                    "normalizer": "text-content-exact-v0",
                    "comparison": "exact",
                    "units": "text",
                    "tolerance": "0",
                }
            ],
            "inventory": ["empty-text"],
            "facts": [{"id": "empty-text", "value": ""}],
        }
        observation = {
            "error": None,
            "elements": {
                "marker": {
                    "count": 1,
                    "visible": True,
                    "raw": {"text": "", "textVisible": False},
                }
            },
        }
        result = app.compare(core, observation, None)
        self.assertEqual(result[0]["status"], "pass")
        self.assertEqual(result[0]["actual"], "")
        observation["elements"]["marker"]["visible"] = False
        self.assertEqual(app.compare(core, observation, None)[0]["status"], "fail")

    def test_finite_inventory_visible_failures_and_unknowns_without_same_value_guard(self):
        app = importlib.import_module("static_contract")
        rows = [
            {
                "id": "caption-presence",
                "element": "caption",
                "property": "presence",
                "normalizer": "unique-scoped-presence-v0",
                "comparison": "present",
                "units": "boolean",
                "tolerance": "0",
            },
            {
                "id": "caption-text",
                "element": "caption",
                "property": "text",
                "normalizer": "text-content-exact-v0",
                "comparison": "exact",
                "units": "text",
                "tolerance": "0",
            },
        ]
        core = {
            "policy": rows,
            "inventory": [r["id"] for r in rows],
            "facts": [
                {"id": "caption-presence", "value": True},
                {"id": "caption-text", "value": "Independent"},
            ],
        }
        raw = {
            "elements": {
                "caption": {
                    "count": 1,
                    "visible": True,
                    "raw": {"text": "Changed", "textVisible": True},
                }
            },
            "error": None,
        }
        result = app.compare(core, raw, None)
        self.assertEqual([r["status"] for r in result], ["pass", "fail"])
        self.assertEqual(result[1]["actual"], "Changed")
        raw["elements"]["caption"]["visible"] = False
        self.assertTrue(all(r["status"] == "fail" for r in app.compare(core, raw, None)))
        raw["elements"]["caption"]["count"] = 0
        self.assertTrue(all(r["status"] == "fail" for r in app.compare(core, raw, None)))
        raw["elements"]["caption"]["count"] = 2
        self.assertTrue(all(r["status"] == "unknown" for r in app.compare(core, raw, None)))
        raw["elements"]["caption"].update(count=1, visible=True)
        raw["error"] = "unlisted resource"
        self.assertEqual([r["status"] for r in app.compare(core, raw, None)], ["unknown", "fail"])
        core["inventory"].append("unobserved")
        with self.assertRaisesRegex(ValueError, "inventory"):
            app.compare(core, raw, None)
