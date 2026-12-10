import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILLS = Path(__file__).resolve().parent.parent
MODALITIES = ("visual", "text", "rubric")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def judge_config():
    return {
        "transport": "copilot", "model": "pinned", "decoding_mode": "native-default",
        "runtime_version": "1.0.96-2",
    }


def fake_result():
    events = [
        {"type": "assistant.message", "data": {
            "phase": "final_answer", "model": "pinned",
            "content": '{"score":0.7,"reasoning":"fixture","strengths":[],"weaknesses":[]}',
        }},
        {"type": "result", "exitCode": 0, "sessionId": "fresh"},
    ]
    return subprocess.CompletedProcess([], 0, "\n".join(map(json.dumps, events)), "")


def version_result():
    return subprocess.CompletedProcess([], 0, "GitHub Copilot CLI 1.0.96-2.\n", "")


def cases_key(modality):
    return "screens" if modality == "visual" else "cases"


FREEZE_KWARGS = {"visual": {"acknowledge": True}, "text": {},
                 "rubric": {"reviewer": "rev", "author": "auth"}}


def one_case(modality, directory):
    if modality == "visual":
        (directory / "refs").mkdir(exist_ok=True)
        (directory / "refs" / "a.png").write_bytes(b"png")
        return {"id": "a", "reference": "refs/a.png", "weight": 1.0}
    case = {"id": "a", "source": {"type": "file", "path": "g.txt"}, "weight": 1.0}
    if modality == "text":
        return {**case, "reference": "inline reference"}
    return {**case, "statement": "Cites its source.",
            "reason": "no deterministic check family matched the criterion text"}


class NativeTransportTests(unittest.TestCase):
    def setUp(self):
        self.score = load("native_score", SKILLS / "judge" / "score.py")
        self.cli = load("native_cli", SKILLS / "judge" / "judge.py")

    def test_native_score_injection_is_refused_in_every_modality(self):
        for modality in MODALITIES:
            with self.subTest(modality=modality), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                config = {
                    "schema_version": 2, "modality": modality, "judge": judge_config(),
                    "rubric": "fixture", "samples": {"n": 1}, "threshold": 0.8,
                    "cases": [{"id": "fixture", "source": {"type": "file", "path": "g.txt"},
                               "reference": "public"}],
                    "screens": [{"id": "fixture", "reference": "ref.png", "weight": 1.0}],
                    "dimensions": [{"id": "color", "description": "fixture", "weight": 1.0}],
                    "ignore": [], "approval_status": "approved",
                }
                config["hashes"] = self.score.artifact_hashes(config, directory)
                config["approved_content_hash"] = self.score.definition_hash(config)
                (directory / "config.json").write_text(json.dumps(config))
                with mock.patch.dict(os.environ, {
                    self.score._FAKE_SCORES_ENV: '{"fixture":[1.0]}',
                }, clear=True), self.assertRaisesRegex(self.score.EnvError, "inject|fake"):
                    self.score.score(directory)

    def test_installed_presets_sync_pricing_on_refreeze_not_only_reinstall(self):
        module = self.cli
        for modality in MODALITIES:
            with self.subTest(modality=modality), tempfile.TemporaryDirectory() as temporary:
                target = Path(temporary)
                (target / "oracle.sh").write_text(
                    '#!/bin/bash\nCOMPONENTS=(\n)\nweighted_sum="0"\n',
                )
                manifest = target / ".servo" / "install.json"
                manifest.parent.mkdir()
                manifest.write_text('{"components":[]}')
                directory = module.init(target, modality=modality)
                config_path = directory / "config.json"
                config = json.loads(config_path.read_text())
                config[cases_key(modality)] = [one_case(modality, directory)]
                if modality != "visual":
                    config.setdefault("rubric", "fixture")
                config_path.write_text(json.dumps(config))
                kwargs = FREEZE_KWARGS[modality]
                module.freeze(target, **kwargs)
                module.install(target)
                self.assertNotIn("unpriced_components", json.loads(manifest.read_text()))
                config["judge"] = judge_config()
                config_path.write_text(json.dumps(config))
                with mock.patch.dict("os.environ", {}, clear=True), \
                        mock.patch("shutil.which", return_value="/fake/copilot"), \
                        mock.patch("subprocess.run", return_value=version_result()):
                    module.freeze(target, **kwargs)
                    self.assertEqual(
                        json.loads(manifest.read_text())["unpriced_components"], [module.COMPONENT],
                    )
                    invalid = json.loads(config_path.read_text())
                    invalid["judge"]["temperature"] = 0.0
                    config_path.write_text(json.dumps(invalid))
                    before = config_path.read_bytes()
                    with self.assertRaises(module._fe.EnvError):
                        module.freeze(target, **kwargs)
                    self.assertEqual(config_path.read_bytes(), before)
                config = json.loads(config_path.read_text())
                config["judge"] = {"transport": "api", "model": "old", "temperature": 0.0}
                config_path.write_text(json.dumps(config))
                module.freeze(target, **kwargs)
                self.assertNotIn("unpriced_components", json.loads(manifest.read_text()))

    def test_native_installer_registers_unknown_usd_and_uninstall_clears_it(self):
        module = self.cli
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            (target / "oracle.sh").write_text('#!/bin/bash\nCOMPONENTS=(\n)\nweighted_sum="0"\n')
            manifest = target / ".servo" / "install.json"
            manifest.parent.mkdir()
            manifest.write_text('{"components":[]}')
            directory = module.init(target)
            config_path = directory / "config.json"
            config = json.loads(config_path.read_text())
            config["judge"] = judge_config()
            config["screens"] = [one_case("visual", directory)]
            config_path.write_text(json.dumps(config))
            with mock.patch.dict("os.environ", {}, clear=True), \
                    mock.patch("shutil.which", return_value="/fake/copilot"), \
                    mock.patch("subprocess.run", return_value=version_result()):
                module.freeze(target, acknowledge=True)
            module.install(target)
            self.assertEqual(
                json.loads(manifest.read_text())["unpriced_components"], [module.COMPONENT],
            )
            module.uninstall(target)
            self.assertNotIn("unpriced_components", json.loads(manifest.read_text()))

    def test_unpriced_manifest_registration_is_symmetric_and_preserves_old_shape(self):
        harness = load("native_registration", SKILLS / "_common" / "fidelity_eval.py")
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            manifest = target / ".servo" / "install.json"
            manifest.parent.mkdir()
            manifest.write_text(
                json.dumps({"components": ["baseline"], "signals": {"tests": True}}),
            )
            harness.register_manifest(target, "native", unpriced=True)
            data = json.loads(manifest.read_text())
            self.assertEqual(data["unpriced_components"], ["native"])
            harness.register_manifest(target, "native", unpriced=True)
            self.assertEqual(json.loads(manifest.read_text())["unpriced_components"], ["native"])
            harness.register_manifest(target, "native")
            self.assertNotIn("unpriced_components", json.loads(manifest.read_text()))
            harness.register_manifest(target, "native", unpriced=True)
            harness.deregister_manifest(target, "native")
            self.assertEqual(json.loads(manifest.read_text()), {
                "components": ["baseline"], "signals": {"tests": True},
            })

    def test_installed_native_text_component_scores_and_rejects_definition_drift(self):
        module = self.cli
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binary = root / "fake-copilot"
            binary.write_text(
                "#!/usr/bin/env python3\n"
                "import json,sys\n"
                "if '--version' in sys.argv:\n"
                " print('GitHub Copilot CLI 1.0.96-2.')\n"
                "else:\n"
                " print(json.dumps({'type':'assistant.message','data':"
                "{'content':'{\"score\":0.7}','model':'pinned','phase':'final_answer'}}))\n"
                " print(json.dumps({'type':'result','exitCode':0,'sessionId':'fresh'}))\n"
            )
            binary.chmod(0o755)
            with mock.patch.dict(os.environ, {"SERVO_JUDGE_COPILOT_BIN": str(binary)}):
                directory = module.init(
                    root, transport="copilot", model="pinned",
                    decoding_mode="native-default", modality="text",
                )
                (directory / "candidate.txt").write_text("public fixture")
                (directory / "refs" / "ref.txt").write_text("public fixture")
                config_path = directory / "config.json"
                config = json.loads(config_path.read_text())
                config["cases"] = [{
                    "id": "fixture", "reference": "refs/ref.txt",
                    "source": {"type": "file", "path": "candidate.txt"},
                }]
                config_path.write_text(json.dumps(config))
                module.freeze(root)
                result = subprocess.run(
                    [sys.executable, str(directory / "score.py"), str(root)],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(float(result.stdout.strip()), 0.7)
                approved = json.loads(config_path.read_text())
                approved["judge"]["runtime_version"] = "1.0.97-1"
                config_path.write_text(json.dumps(approved))
                stale = subprocess.run(
                    [sys.executable, str(directory / "score.py"), str(root)],
                    capture_output=True, text=True,
                )
                self.assertEqual(stale.returncode, 2)
                self.assertNotIn("0.7", stale.stdout)

    def test_visual_and_text_judges_dispatch_native(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "shots"
            directory.mkdir()
            first, second = directory / "first.png", directory / "second.png"
            first.write_bytes(b"first image")
            second.write_bytes(b"second image")
            config = {"judge": judge_config(), "rubric": "fixture"}
            for call in (
                lambda: self.score.judge(first, second, config),
                lambda: self.score.judge_text("candidate", "reference", config),
            ):
                with mock.patch.dict("os.environ", {}, clear=True), \
                        mock.patch("shutil.which", return_value="/fake/copilot"), \
                        mock.patch("subprocess.run", side_effect=[version_result(), fake_result()]):
                    self.assertEqual(call(), 0.7)

    def test_native_initialization_is_explicit_and_vendors_helper(self):
        module = self.cli
        for modality in MODALITIES:
            with self.subTest(modality=modality), tempfile.TemporaryDirectory() as temporary, \
                    mock.patch.dict("os.environ", {}, clear=True), \
                    mock.patch("shutil.which", return_value="/fake/copilot"), \
                    mock.patch("subprocess.run", return_value=version_result()):
                directory = module.init(
                    Path(temporary), transport="copilot", model="pinned",
                    decoding_mode="native-default", modality=modality,
                )
                config = json.loads((directory / "config.json").read_text())
                self.assertEqual(config["judge"], judge_config())
                self.assertTrue((directory / "copilot_eval.py").is_file())
                with self.assertRaises(module._fe.EnvError):
                    module.init(
                        Path(temporary), transport="copilot", model="changed",
                        decoding_mode="native-default", modality=modality,
                    )


if __name__ == "__main__":
    unittest.main()
