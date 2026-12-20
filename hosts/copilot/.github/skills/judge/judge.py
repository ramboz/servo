#!/usr/bin/env python3
"""Authoring CLI for a judged-fidelity eval component (servo judge).

Scaffolds, freezes, and installs a project-authored ``score_judge_fidelity``
oracle component. The *project* owns the policy (cases, rubric, model, n, δ,
threshold); servo owns the mechanism (capture + judge + freeze + the runtime
``score.py``). ``--modality`` selects visual (default), text or rubric.

Subcommands:
  init <target> [--modality visual|text|rubric]
                         scaffold .servo/judge/ (runtime + config skeleton)
  capture-refs <target>  render the mockup references via capture.mjs --refs
  freeze <target>        pin + hash the definition; approval_status=approved
  install <target>       splice score_judge_fidelity into oracle.sh + manifest
  uninstall <target>     remove it (keeps the frozen artifacts)
  catalogue <target>     itemised divergence list + dispositions, NO score (028-03)
  record-reenumeration   record an independent re-enumeration verdict that the
    <target> --reviewer <id> --verdict pass|fail [--author <id>] [--note …]
                         enforced `reviewed` freeze consumes (028-03)

Python 3.9+ standard library only (ADR-0020).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# 028-02: a human-owner's deliberateness bypass for the freeze-exclusion ack
# (a JIG_*-style signal, ADR-0011). Acknowledging via env is recorded as
# self_approved — never silently upgraded to `reviewed`.
_ACK_EXCLUSIONS_ENV = "SERVO_JUDGE_ACK_EXCLUSIONS"

SKILL_DIR = Path(__file__).resolve().parent
COMMON_DIR = SKILL_DIR.parent / "_common"
# Mirrors score.py's EXIT_ENV_ERROR: oracle.sh treats rc=2 as a missing
# component → gate env_error, never a silent 0.0 (ADR-0005).
ENV_ERROR_RC = 2

# spec-oracle's `residual_judgment` reason for a criterion no deterministic check
# matched; any other or missing reason is human-residual, never eval-able.
RESIDUAL_REASON_UNMATCHED = "no deterministic check family matched the criterion text"
_TASTE_SUBSTRINGS = ("taste", "elegant", "policy", "positioning", "appropriate", "good enough")
_TASTE_WORDS = ("adr", "tone")

COMPONENT = "judge_fidelity"
DEFAULT_WEIGHT = 1.0

_FRAGMENT = """# SEED:start judge_fidelity
score_judge_fidelity() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "missing: python3 (judge)" >&2
    return 2
  fi
  python3 .servo/judge/score.py "$PWD"
}
# SEED:end judge_fidelity
"""


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_score():
    """Single source of truth for the freeze hashing — reuse score.py's helpers."""
    return _load_module("judge_score", SKILL_DIR / "score.py")


_score = _load_score()
# Reuse the fidelity_eval module _score already loaded via its own two-candidate
# probe (`score.py::_load_fidelity_eval()`), rather than loading the same
# stateless file a second time under a second module object.
_fe = _score._fe


def _eval_dir(target: Path) -> Path:
    return target / ".servo" / "judge"


def _ignore_run_output(d: Path) -> None:
    """Every judged run appends to ledger.jsonl and keeps its shots: keep them out of git,
    or jig's turn check blocks UNCOMMITTED on them (bug 011). The committed .gitignore
    gains the ledger; shots/ ignores itself (score.py does too, for older installs)."""
    ignore = d / ".gitignore"
    lines = ignore.read_text().splitlines() if ignore.is_file() else []
    if "ledger.jsonl" not in lines:
        ignore.write_text("".join(f"{line}\n" for line in lines + ["ledger.jsonl"]))
    shots = d / "shots"
    if shots.is_dir() and not (shots / ".gitignore").exists():
        (shots / ".gitignore").write_text("*\n")


def init(target: Path, *, transport=None, model=None, decoding_mode=None,
         modality: str = "visual") -> Path:
    """Scaffold ``.servo/judge/`` with the runtime + a config skeleton.

    Copies ``fidelity_eval.py`` from ``skills/_common/`` alongside the
    existing ``score.py``/``capture.mjs``/``capture_lib.mjs`` copies — ``score.py``'s two-candidate
    import probe (ADR-0024) resolves it from this same-directory copy once
    installed in an arbitrary target."""
    d = _eval_dir(target)
    cfg = d / "config.json"
    example = SKILL_DIR / "templates" / "config.example.json"
    if modality not in _score._MODALITIES:
        raise _fe.EnvError(f"unknown modality {modality!r}")
    if modality != "visual":
        example = SKILL_DIR / "templates" / f"config.{modality}.example.json"
    requested = any(value is not None for value in (transport, model, decoding_mode))
    config = None
    if requested:
        if cfg.exists():
            raise _fe.EnvError("Refusing to overwrite an existing eval definition")
        config = json.loads(example.read_text())
        if transport == "copilot":
            config["judge"] = _fe.copilot_definition(
                model, decoding_mode, "SERVO_JUDGE_COPILOT_BIN",
            )
        else:
            if decoding_mode is not None or transport not in (None, "api", "cli"):
                raise _fe.EnvError("native-default decoding requires Copilot transport")
            if transport is not None:
                config["judge"]["transport"] = transport
            if model is not None:
                config["judge"]["model"] = model
    for sub in ("", "refs", "setups", "shots") if modality == "visual" else ("", "refs"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    _ignore_run_output(d)
    for runtime, src_dir in (
        ("score.py", SKILL_DIR), ("capture.mjs", SKILL_DIR),
        ("capture_lib.mjs", SKILL_DIR), ("fidelity_eval.py", COMMON_DIR),
        ("copilot_eval.py", COMMON_DIR),
    ):
        src = src_dir / runtime
        if src.is_file():
            shutil.copyfile(src, d / runtime)
    if config is not None:
        cfg.write_text(json.dumps(config, indent=2) + "\n")
    elif not cfg.is_file() and example.is_file():
        shutil.copyfile(example, cfg)
    return d


def capture_refs(target: Path) -> int:
    """Render the mockup references via ``capture.mjs --refs`` (Playwright).

    A missing ``node`` returns the env-error rc rather than escaping as an
    uncaught ``FileNotFoundError`` traceback — mirroring ``score.capture_app``,
    which already converts the same failure into an ``EnvError``. servo ships no
    browser, so "node absent" is an ordinary environment outcome, not a crash.
    """
    d = _eval_dir(target)
    try:
        proc = subprocess.run(["node", str(d / "capture.mjs"), "--refs"], cwd=str(d))
    except FileNotFoundError as e:
        print(f"capture-refs: node unavailable: {e}", file=sys.stderr)
        return ENV_ERROR_RC
    return proc.returncode


_REENUM_FILE = "reenumeration.json"  # 028-03: the recorded re-enumeration verdict


def _reenumeration_fingerprint(config: dict, base_dir: Path) -> str:
    """Bind a verdict to the WHOLE thing the reviewer attested against — not just the
    catalogue (craft/arch review): the frozen policy (dimensions/ignore/catalogue via
    `definition_hash`) AND the reference image *content* (`artifact_hashes`). So a
    reference swap, a disposition re-file (scored→ignored), or a catalogue edit after
    the verdict all stale it — the reviewer never saw the changed thing."""
    return _fe.sha256_text(
        _score.definition_hash(config) + "|"
        + json.dumps(_score.artifact_hashes(config, base_dir), sort_keys=True))


def record_reenumeration(target: Path, *, reviewer: str, author: str, verdict: str,
                         note: str = None) -> dict:
    """Record an independent re-enumeration verdict (028-03 / ADR-0033 §3): a reviewer
    DISTINCT from the author looked at the reference, re-enumerated the divergences, and
    judged whether the catalogue is complete (`pass`) or thin/missing an item (`fail`).
    ``author`` is **required** and must differ from ``reviewer`` — distinctness is
    proven by the record itself (not an optional freeze-time flag), so a self-review is
    rejected at the source. Bound to the policy + reference fingerprint. This is the
    evidence the enforced `reviewed` freeze consumes (an ADR-frame-critique analogue)."""
    if verdict not in ("pass", "fail"):
        raise _score.EnvError(f"verdict must be 'pass' or 'fail', got {verdict!r}")
    if not reviewer or not author:
        raise _score.EnvError(
            "record-reenumeration requires both --reviewer and --author (the eval "
            "author, distinct from the reviewer) — distinctness is proven by the "
            "record, not a freeze-time flag.")
    if reviewer == author:
        raise _score.EnvError(
            "the re-enumeration reviewer must be DISTINCT from the author — a self-review "
            "does not earn `reviewed` (ADR-0033).")
    d = _eval_dir(target)
    config = json.loads((d / "config.json").read_text())
    rec = {"reviewer": reviewer, "author": author, "verdict": verdict, "note": note,
           "fingerprint": _reenumeration_fingerprint(config, d), "at": _fe.iso_now()}
    (d / _REENUM_FILE).write_text(json.dumps(rec, indent=2) + "\n")
    return rec


def _check_reenumeration(d: Path, config: dict, *, reviewer: str, author: str) -> None:
    """Enforce `reviewed` (028-03): a recorded `pass` verdict must exist, name THIS
    reviewer, prove distinctness FROM THE RECORD (both `reviewer` + `author` present and
    different — unconditional, not gated on the optional freeze flag), attest a
    **non-empty** catalogue, and match the current policy+reference fingerprint. Any
    miss fails closed (→ self_approved is the honest fallback)."""
    if not config.get("catalogue"):
        raise _score.EnvError(
            "`reviewed` requires a non-empty `catalogue` — the omission-path defense is "
            "meaningless with nothing enumerated to re-check (ADR-0033 §3). An empty "
            "catalogue can be self_approved, never reviewed.")
    rec_path = d / _REENUM_FILE
    if not rec_path.is_file():
        raise _score.EnvError(
            "`reviewed` requires a recorded independent re-enumeration verdict — run "
            "`judge.py record-reenumeration --reviewer <id> --author <id> "
            "--verdict pass` (a reviewer DISTINCT from the author who re-enumerated the "
            "reference and confirmed the catalogue is complete), then freeze. Or use "
            "--acknowledge-exclusions for self_approved (auditability only). ADR-0033 §3.")
    rec = json.loads(rec_path.read_text())
    # Distinctness is proven by the RECORD (unconditional), never by the optional flag.
    if not rec.get("reviewer") or not rec.get("author"):
        raise _score.EnvError(
            "the re-enumeration record lacks a reviewer/author identity — cannot prove "
            "distinctness; re-record with record-reenumeration --reviewer <id> --author <id>.")
    if rec["reviewer"] == rec["author"]:
        raise _score.EnvError(
            "the recorded re-enumeration is a self-review (reviewer == author) — it does "
            "not earn `reviewed` (ADR-0033).")
    if rec["reviewer"] != reviewer:
        raise _score.EnvError(
            f"--reviewer {reviewer!r} does not match the recorded re-enumeration reviewer "
            f"{rec['reviewer']!r} — re-record or fix the flag.")
    if author is not None and rec["author"] != author:  # optional freeze-time cross-check
        raise _score.EnvError(
            f"recorded re-enumeration author {rec['author']!r} ≠ --author {author!r}.")
    if rec.get("verdict") != "pass":
        raise _score.EnvError(
            f"the recorded re-enumeration verdict is {rec.get('verdict')!r}, not `pass` — "
            "the reviewer found the catalogue thin or an uncatalogued divergence. Fix the "
            "catalogue and re-review; do not ship `reviewed`.")
    if rec.get("fingerprint") != _reenumeration_fingerprint(config, d):
        raise _score.EnvError(
            "the policy or a reference changed since the re-enumeration verdict was "
            "recorded — the verdict is stale. Re-run record-reenumeration against the "
            "current eval.")


def classify_case(case: dict) -> str:
    """``eval-able`` only for an UNMATCHED-reasoned case whose statement does not read
    as taste/policy/ADR-shaped; a taste, unknown or missing reason is
    ``human-residual`` (fail closed)."""
    text = str(case.get("statement", "")).lower()
    taste = any(w in text for w in _TASTE_SUBSTRINGS) or any(
        re.search(r"\b" + w + r"\b", text) for w in _TASTE_WORDS)
    if case.get("reason") == RESIDUAL_REASON_UNMATCHED and not taste:
        return "eval-able"
    return "human-residual"


def _require_curated_rubric(config: dict, reviewer, author) -> None:
    """A rubric eval scores only eval-able criteria (taste is marked `skip_case` for a
    human) and is approved by a reviewer distinct from its author, never `self`."""
    scored = [c for c in config["cases"] if c.get("category") != "skip_case"]
    if not scored:
        raise _score.EnvError("a rubric eval needs at least one scored (non skip_case) case")
    residual = [c.get("id") for c in scored if classify_case(c) != "eval-able"]
    if residual:
        raise _score.EnvError(
            f"human-residual case(s) cannot be scored by a model: {residual} — a taste, "
            "unknown or missing `reason` is residual; mark it `skip_case` for a human")
    if not reviewer or not author or reviewer == author or "self" in (reviewer, author):
        raise _score.EnvError(
            "a rubric eval needs --reviewer and --author naming two distinct parties "
            "(not `self`); a self-approved rubric is not accepted")


def freeze(target: Path, *, acknowledge: bool = False, reviewer: str = None,
           author: str = None) -> dict:
    """Pin + hash the definition (model/n/δ/threshold/screens) plus the structured
    policy (dimensions + ignore) + reference + setup files; set
    ``approval_status: approved`` (ADR-0005 clause 2). Refuses a legacy v1
    free-text-`rubric` config with a re-author message (028-01 / ADR-0033).

    028-02: surfaces the exclusion list and refuses unless the exclusions are
    acknowledged — by a distinct ``reviewer`` (→ ``approval_provenance: reviewed``,
    the prevention path) or a human owner via ``acknowledge`` /
    ``SERVO_JUDGE_ACK_EXCLUSIONS`` (→ ``self_approved``, auditability-only)."""
    d = _eval_dir(target)
    cfg_path = d / "config.json"
    if not cfg_path.is_file():
        raise FileNotFoundError(f"no config to freeze: {cfg_path}")
    config = json.loads(cfg_path.read_text())
    _fe.validate_copilot_definition(config, "SERVO_JUDGE_COPILOT_BIN")
    modality = _score.modality_of(config)
    visual = modality == "visual"
    if not config.get(_score._SHAPES[modality][0]):
        raise _score.EnvError(f"nothing to freeze: the {modality} eval has no "
                              f"{_score._SHAPES[modality][0]}")
    if not visual:
        for case in config[_score._SHAPES[modality][0]]:
            _score._weight(case)            # a non-numeric weight is refused before it is pinned
    if visual:
        _score._require_schema_v2(config)   # 028-01: no v1 rubric freezes
        _score._validate_policy(config)     # 028-01: dimensions/ignore well-formed
        _score._validate_catalogue(config)  # 028-03: every catalogued divergence disposed
    elif not str(config.get("rubric", "")).strip():
        raise _score.EnvError("a text/rubric eval needs a non-empty `rubric` before freeze")
    elif modality == "rubric":
        _require_curated_rubric(config, reviewer, author)
    # 028-02 (ADR-0033 §4): SURFACE the exclusion list to an approver, and refuse to
    # stamp `approved` unless a distinct reviewer signed off (→ prevention) or a human
    # owner acknowledged it (→ self_approved / auditability-only). A self-ack is never
    # silently upgraded to `reviewed`.
    if modality == "rubric":
        provenance, approved_by = "reviewed", reviewer
    elif not visual:
        provenance, approved_by = "not_applicable", reviewer or "self"
    else:
        print(_score._exclusion_summary(config), file=sys.stderr)
        env_ack = os.environ.get(_ACK_EXCLUSIONS_ENV, "").lower() in ("1", "true", "yes", "on")
        if reviewer:
            # 028-03: `reviewed` is ENFORCED, not asserted — it requires a recorded
            # independent re-enumeration verdict (verdict=pass) by a reviewer DISTINCT
            # from the author, tied to THIS catalogue. This retires 028-02's honor-system.
            _check_reenumeration(d, config, reviewer=reviewer, author=author)
            provenance, approved_by = "reviewed", reviewer
        elif acknowledge or env_ack:
            provenance, approved_by = "self_approved", "self"
        else:
            raise _score.EnvError(
                "freeze refused: the exclusion list above was not acknowledged. Re-run "
                "with --reviewer <id> (a party distinct from the author who has reviewed "
                "the exclusions — the prevention path, ADR-0033) OR "
                "--acknowledge-exclusions / SERVO_JUDGE_ACK_EXCLUSIONS=1 (a human "
                "owner accepting them; recorded as self_approved / auditability-only).")
    for s in config.get(_score._SHAPES[modality][0], []):
        rels = (s.get("reference"), s.get("setup")) if visual else (s.get("reference"),)
        for rel in rels:
            # a text reference may be inline prose: only a path-shaped one must exist
            if rel and (visual or _score.looks_like_path(rel)):
                if not _score.contained(d, rel).is_file():
                    raise FileNotFoundError(
                        f"case {s['id']!r}: missing {rel} — "
                        "capture references / write the setup first")
    config["hashes"] = _score.artifact_hashes(config, d)
    config["approved_content_hash"] = _score.definition_hash(config)
    config["approval_status"] = "approved"
    config["approval_provenance"] = provenance
    config["approved_by"] = approved_by
    config["approved_at"] = _fe.iso_now()
    unpriced = config.get("judge", {}).get("transport") == "copilot"
    if unpriced:
        _fe.sync_installed_cost(target, COMPONENT, unpriced=True)
    cfg_path.write_text(json.dumps(config, indent=2) + "\n")
    if not unpriced:
        _fe.sync_installed_cost(target, COMPONENT, unpriced=False)
    return config


def install(target: Path, weight: float = DEFAULT_WEIGHT) -> None:
    """Splice ``score_judge_fidelity`` into ``oracle.sh`` + register it.

    Idempotent (mirrors oracle_overlay.install): an existing SEED block is
    replaced and the COMPONENTS weight refreshed; baseline components untouched.
    Delegates the splice/registration mechanics to the shared module
    (ADR-0024) so a second caller (text modality) can reuse the same
    regex logic under its own component name.
    """
    oracle = target / "oracle.sh"
    if not oracle.is_file():
        raise FileNotFoundError(f"oracle.sh not found: {oracle} (scaffold the target first)")
    cfg = _eval_dir(target) / "config.json"
    config = json.loads(cfg.read_text()) if cfg.is_file() else {}
    if config.get("approval_status") != "approved":
        raise _fe.EnvError("cannot install an unapproved eval definition — run `freeze` first")
    unpriced = config.get("judge", {}).get("transport") == "copilot"
    if unpriced:
        _fe.validate_unpriced_registration(target)
    init(target)  # ensure runtime is present (won't clobber an existing config.json)
    if unpriced:
        _fe.register_manifest(target, COMPONENT, unpriced=True)

    text = oracle.read_text()
    text = _fe.splice_component(text, COMPONENT, _FRAGMENT)
    text = _fe.splice_components_entry(text, COMPONENT, weight)
    oracle.write_text(text)
    _fe.register_manifest(target, COMPONENT, unpriced=unpriced)


def uninstall(target: Path) -> None:
    """Remove the SEED block + COMPONENTS entry and deregister from the install
    manifest; keep the frozen artifacts. Symmetric with ``install`` (which both
    splices and registers), so ``.servo/install.json`` never lists a component
    that is no longer in ``oracle.sh``."""
    oracle = target / "oracle.sh"
    if not oracle.is_file():
        raise FileNotFoundError(f"oracle.sh not found: {oracle}")
    text = oracle.read_text()
    text = _fe.unsplice_component(text, COMPONENT)
    oracle.write_text(text)
    _fe.deregister_manifest(target, COMPONENT)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="judge.py", description="Author a design-fidelity eval component.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("init", "capture-refs", "freeze", "install", "uninstall",
                 "catalogue", "record-reenumeration"):
        sp = sub.add_parser(name)
        sp.add_argument("target", type=Path)
        if name == "init":
            sp.add_argument("--transport", choices=("api", "cli", "copilot"))
            sp.add_argument("--model")
            sp.add_argument("--modality", choices=_score._MODALITIES, default="visual")
            sp.add_argument("--decoding-mode", choices=("native-default",))
        if name == "install":
            sp.add_argument("--weight", type=float, default=DEFAULT_WEIGHT)
        if name == "freeze":
            # 028-02/03: acknowledge / review the surfaced exclusion list.
            sp.add_argument("--acknowledge-exclusions", action="store_true",
                            help="human owner accepts the exclusions (→ self_approved)")
            sp.add_argument("--reviewer", default=None,
                            help="id of the distinct reviewer whose recorded "
                                 "re-enumeration verdict earns reviewed (028-03)")
            sp.add_argument("--author", default=None,
                            help="id of the eval author (must differ from --reviewer)")
        if name == "record-reenumeration":
            sp.add_argument("--reviewer", required=True)
            sp.add_argument("--author", required=True,
                            help="the eval author (must differ from --reviewer); "
                                 "distinctness is proven by this record")
            sp.add_argument("--verdict", required=True, choices=("pass", "fail"))
            sp.add_argument("--note", default=None)
    args = parser.parse_args(argv)
    target = args.target.resolve()

    if args.cmd == "init":
        try:
            init(
                target, transport=args.transport, model=args.model,
                decoding_mode=args.decoding_mode, modality=args.modality,
            )
        except _fe.EnvError as exc:
            print(f"judge: init refused: {exc}", file=sys.stderr)
            return ENV_ERROR_RC
        print(f"scaffolded {_eval_dir(target)}")
    elif args.cmd == "capture-refs":
        return capture_refs(target)
    elif args.cmd == "freeze":
        # 028-02: a refusal (unacknowledged exclusions) or a missing reference is an
        # expected, guided outcome — surface it as a clean line + rc 2, not a
        # traceback (mirrors the `advisory` branch below).
        try:
            cfg = freeze(target, acknowledge=args.acknowledge_exclusions,
                         reviewer=args.reviewer, author=args.author)
        except (_score.StaleError, _score.EnvError, FileNotFoundError) as e:
            print(f"judge: freeze refused — {e}", file=sys.stderr)
            return ENV_ERROR_RC
        print(f"frozen (approval_status=approved, "
              f"approval_provenance={cfg.get('approval_provenance')})")
    elif args.cmd == "catalogue":
        # 028-03 AC1: the enumerate-first, itemised divergence list — NO scalar.
        try:
            config = json.loads((_eval_dir(target) / "config.json").read_text())
        except (OSError, ValueError) as e:
            print(f"judge: catalogue unavailable — {e}", file=sys.stderr)
            return ENV_ERROR_RC
        print(_score.catalogue_report(config))
    elif args.cmd == "record-reenumeration":
        try:
            rec = record_reenumeration(target, reviewer=args.reviewer,
                                       verdict=args.verdict, author=args.author,
                                       note=args.note)
        except (_score.EnvError, OSError, ValueError) as e:
            print(f"judge: record-reenumeration failed — {e}", file=sys.stderr)
            return ENV_ERROR_RC
        print(f"recorded re-enumeration: reviewer={rec['reviewer']} verdict={rec['verdict']}")
    elif args.cmd == "install":
        try:
            install(target, args.weight)
        except _fe.EnvError as exc:
            print(f"judge: install refused: {exc}", file=sys.stderr)
            return ENV_ERROR_RC
        print(f"installed {COMPONENT} (weight {args.weight})")
    elif args.cmd == "uninstall":
        uninstall(target)
        print(f"uninstalled {COMPONENT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
