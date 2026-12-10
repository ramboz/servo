"""T6 (refusal battery) and T7 (judge replay): zero model calls, zero spend.

Every external command goes through an injected `run(argv, cwd, env) -> (rc, out, err)`
so the logic is unit-testable and a dry-run never executes anything.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
GOAL = "g1"


def subprocess_run(argv, cwd=None, env=None):
    p = subprocess.run(argv, cwd=cwd, env={**os.environ, **(env or {})},
                       capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout, p.stderr


# ---------------------------------------------------------------- T6

from t6 import T6_CASES, run_t6, run_t6_control  # noqa: E402,F401


# ---------------------------------------------------------------- T7

FIELD_REPORT = {"home": [0.7998], "settings": [0.7998]}  # ADR-0033: 0.7998 vs 0.80


def _config(version=2, ignore=None) -> dict:
    cfg = {
        "schema_version": version, "approval_status": "draft",
        "viewport": {"width": 392, "height": 812, "deviceScaleFactor": 2},
        "app_url": "http://localhost:4173/",
        "judge": {"model": "recorded", "temperature": 0.0, "max_tokens": 1024},
        "samples": {"n": 1, "k": 1.0, "delta": 0.03}, "threshold": 0.8,
        "dimensions": [{"id": "layout", "description": "section order", "weight": 1.0}],
        "ignore": ignore if ignore is not None else [{"id": "chrome", "reason": "OS frame"}],
        "screens": [{"id": "home", "reference": "refs/home.png", "weight": 1.0},
                    {"id": "settings", "reference": "refs/settings.png", "weight": 1.0}],
    }
    if version == 1:
        cfg.pop("dimensions")
        cfg.pop("ignore")
        cfg["rubric"] = "built backwards to pass"
    return cfg


# The reduced arm ships `skills/judge`; the v0.14.0 arm only has `skills/design-eval`.
ARMS_SKILL = (("judge", "judge.py", "SERVO_JUDGE_FAKE_SCORES", ".servo/judge"),
              ("design-eval", "design_eval.py", "SERVO_DESIGN_EVAL_FAKE_SCORES",
               ".servo/design-eval"))


def judge_dir(arm_root: Path) -> Path:
    arm_root = Path(arm_root).resolve()
    for name, *_ in ARMS_SKILL:
        d = arm_root / "skills" / name
        if (d / "score.py").is_file():
            return d
    raise FileNotFoundError(f"no judge or design-eval skill under {arm_root}/skills")


def _arm(skill: Path) -> tuple[str, str, str]:
    """(cli script, fake-scores env var, eval dir relative to the target) for the arm's skill."""
    for name, script, env, evaldir in ARMS_SKILL:
        if skill.name == name:
            return script, env, evaldir
    raise FileNotFoundError(f"unknown judge skill {skill}")


def _build(skill: Path, tmp: Path, cfg: dict) -> Path:
    target = tmp / "t"
    d = target / _arm(skill)[2]
    (d / "refs").mkdir(parents=True)
    for f in [*skill.glob("*.py"), *(skill.parent / "_common").glob("*.py")]:
        if not f.name.startswith("test_"):
            shutil.copy(f, d / f.name)
    (d / "refs" / "home.png").write_bytes(b"\x89PNG-home")
    (d / "refs" / "settings.png").write_bytes(b"\x89PNG-settings")
    (d / "config.json").write_text(json.dumps(cfg, indent=2))
    return target


def _freeze(skill: Path, target: Path, run) -> int:
    return run([PY, str(skill / _arm(skill)[0]), "freeze", str(target),
                "--acknowledge-exclusions"], str(target), {})[0]


def _score(skill: Path, target: Path, fake: dict | None, run, transport_env=None):
    _, env_var, evaldir = _arm(skill)
    env = {env_var: json.dumps(fake)} if fake else {}
    env.update(transport_env or {})
    d = target / evaldir
    return run([PY, str(d / "score.py"), str(target)], str(target), env)


def run_t7_replay(arm_root: Path, run=subprocess_run, work: Path | None = None) -> list[dict]:
    skill = judge_dir(arm_root)
    cases = []

    def case(name, ok, **kw):
        cases.append({"case": name, "ok": bool(ok), **kw})

    with tempfile.TemporaryDirectory(dir=work) as t:
        tg = _build(skill, Path(t), _config())
        _freeze(skill, tg, run)
        rc, out, err = _score(skill, tg, FIELD_REPORT, run)
        case("adr0033_field_report_0.7998", rc == 0 and out.strip() == "0.7998"
             and "within noise" in err and "FAKE SCORES" in err, exit=rc, composite=out.strip())
        # tampered reference goes stale
        (tg / _arm(skill)[2] / "refs/home.png").write_bytes(b"tampered")
        rc, _, err = _score(skill, tg, FIELD_REPORT, run)
        case("tampered_reference_stale", rc == 2 and "stale" in err, exit=rc)
    with tempfile.TemporaryDirectory(dir=work) as t:
        tg = _build(skill, Path(t), _config(version=1))
        _freeze(skill, tg, run)
        rc, _, _ = _score(skill, tg, FIELD_REPORT, run)
        case("legacy_v1_rubric_refused", rc == 2, exit=rc)
    with tempfile.TemporaryDirectory(dir=work) as t:
        tg = _build(skill, Path(t), _config(ignore=[{"id": "carve-out"}]))
        rc = _freeze(skill, tg, run)
        rc2, _, _ = _score(skill, tg, FIELD_REPORT, run)
        case("ignore_without_reason_refused", rc != 0 or rc2 == 2, exit=rc2)
    with tempfile.TemporaryDirectory(dir=work) as t:
        cfg = _config()
        cfg["judge"]["transport"] = "copilot"
        tg = _build(skill, Path(t), cfg)
        _freeze(skill, tg, run)
        rc, _, _ = _score(skill, tg, FIELD_REPORT, run)
        case("fake_scores_refused_under_copilot_transport", rc == 2, exit=rc,
             note="verify against arm; assumed contract")
    return cases + static_contract_cases(skill)


def static_contract_cases(skill: Path) -> list[dict]:
    sys.path.insert(0, str(skill))
    try:
        import importlib
        sc = importlib.import_module("static_contract")
    finally:
        sys.path.pop(0)

    def policy(prop, norm, comparison, units, tol="0"):
        return {"id": "r", "element": "el", "property": prop, "normalizer": norm,
                "comparison": comparison, "units": units, "tolerance": tol}

    def row(prop, expected, actual_raw, visible=True):
        core = {"policy": [policy(prop, "text-content-exact-v0", "exact", "text")],
                "inventory": ["r"], "facts": [{"id": "r", "value": expected}]}
        obs = {"error": None, "elements": {"el": {"count": 1, "visible": visible,
                                                  "raw": actual_raw}}}
        return sc.compare(core, obs, None)[0]["status"]

    ok = row("text", "Pay", {"text": "Pay", "textVisible": True})
    bad = row("text", "Pay", {"text": "Cancel", "textVisible": True})
    hidden = row("text", "Pay", {"text": "Pay", "textVisible": True}, visible=False)
    return [{"case": "static_text_pass", "ok": ok == "pass", "status": ok},
            {"case": "static_text_fail", "ok": bad == "fail", "status": bad},
            {"case": "static_hidden_not_pass", "ok": hidden != "pass", "status": hidden}]
