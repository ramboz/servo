#!/usr/bin/env python3
"""Runtime scorer for a frozen judged-fidelity eval (servo judge).

Copied into a target's ``.servo/judge/`` by ``judge.py install`` and invoked by
the ``score_<name>`` oracle.sh component. The frozen ``config.json`` carries a
``modality`` parameter:

- ``visual`` (default): screenshots the running app per screen and judges it
  against a frozen reference image with a vision model;
- ``text``: gathers the generated text per case (file or command, once per run)
  and judges it against a frozen reference text with a text model;
- ``rubric``: like ``text`` but with no reference — the candidate is judged
  against the inline rubric alone; ``category: skip_case`` cases are excluded.

It judges ``n`` times and prints a conservative lower-bound composite in
``[0.0, 1.0]`` (the oracle.sh contract).

Honesty (servo ADR-0005 / ADR-0006):
- a changed rubric / dataset / model / n / δ / threshold refuses as **stale**
  (exit 2) — never scores against a definition the author did not approve;
- a missing key / unreachable judge / browser failure is an **env_error**
  (exit 2), *never* a silent ``0.0`` (which would read as a real quality fail);
- the *definition* is frozen and hashed; the *sampled scores* are not — that is
  the whole point of the n-sample lower bound.

Python 3.9+ standard library only (servo constraint, ADR-0020).
"""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time  # noqa: F401 — re-exposed as `score.time` for test monkeypatching (see _post_with_retry)
import urllib.error
import urllib.request
from pathlib import Path

EXIT_OK = 0
EXIT_ENV_ERROR = 2  # → oracle.sh treats rc=2 as a missing component → gate env_error
_FAKE_SCORES_ENV = "SERVO_JUDGE_FAKE_SCORES"  # test/offline hook (no API/browser)
# 027-02: capture-provider selector (env overrides config, mirroring
# SERVO_JUDGE_CLAUDE_BIN). Environmental, never frozen (ADR-0031/0032 §6).
_CAPTURE_TRANSPORT_ENV = "SERVO_JUDGE_CAPTURE_TRANSPORT"
_DEFAULT_CAPTURE_TRANSPORT = "web"

# Visual case shape, passed to the shared module's generalized
# definition_hash/artifact_hashes/validate_freeze (ADR-0024). The structured
# scoring policy (`dimensions` + `ignore`) and `viewport` are pinned into the
# frozen definition (ADR-0033), so editing a scored dimension or an exclusion
# re-freezes; a v1 free-text-`rubric` config goes stale and is refused outright.
_SCHEMA_VERSION = 2
_MODALITIES = ("visual", "text", "rubric")
# Per modality: (cases key, per-case fields pinned by value, per-case files
# hashed by content, extra top-level pinned fields). `source` names how to obtain
# a moving target, so it is pinned by value but never content-hashed.
_SHAPES = {
    "visual": ("screens", ("reference", "setup"), ("reference", "setup"),
               ("viewport", "dimensions", "ignore", "catalogue")),
    "text": ("cases", ("reference", "source"), ("reference",), ("modality",)),
    "rubric": ("cases", ("source", "category", "reason", "statement"), (), ("modality",)),
}


def modality_of(config: dict) -> str:
    m = config.get("modality", "visual")
    if m not in _MODALITIES:
        raise EnvError(f"unknown modality {m!r} (expected {', '.join(_MODALITIES)})")
    return m


def _load_fidelity_eval():
    """Two-candidate probe (servo ADR-0024 / 020-01 Assumption A1): this file
    is copied by ``judge.py::init()`` into an arbitrary target's
    ``.servo/judge/`` and must resolve its sibling shared module there,
    independent of CWD or how it was invoked (mirrors this file's own
    ``__file__``-relative ``base_dir`` resolution in ``main()`` below).

    - source layout: ``skills/judge/score.py`` next to
      ``skills/_common/fidelity_eval.py`` (one directory up, then across);
    - copied-target layout: both files copied flat into the same directory
      (``.servo/judge/score.py`` + ``.servo/judge/fidelity_eval.py``).
    """
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / "_common" / "fidelity_eval.py", here / "fidelity_eval.py"):
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("fidelity_eval", candidate)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise ModuleNotFoundError(
        "fidelity_eval.py not found next to score.py nor at ../_common/fidelity_eval.py")


_fe = _load_fidelity_eval()

EnvError = _fe.EnvError
StaleError = _fe.StaleError
sha256_text = _fe.sha256_text
salient_stderr = _fe.salient_stderr
sha256_file = _fe.sha256_file



def definition_hash(config: dict) -> str:
    key, pin, _files, extra = _SHAPES[modality_of(config)]
    return _fe.definition_hash(config, key, pin, extra)


def artifact_hashes(config: dict, base_dir: Path) -> dict:
    key, _pin, files, _extra = _SHAPES[modality_of(config)]
    return _fe.artifact_hashes(config, base_dir, key, files)


def validate_freeze(config: dict, base_dir: Path) -> None:
    key, pin, _files, extra = _SHAPES[modality_of(config)]
    _fe.validate_freeze(config, base_dir, key, pin, extra)


def aggregate_lower_bound(samples, k: float) -> float:
    return _fe.aggregate_lower_bound(samples, k)


# --------------------------------------------------------------------------- #
# Capture + judge (the live path; bypassed by the fake-scores hook)
# --------------------------------------------------------------------------- #

# 026-01 / ADR-0031: the preflight. Runs on the machine that actually fails —
# CI, a Routine, a detached loop — where no human is present to be asked.
_PREFLIGHT_SPECIFIER = "playwright"  # 026-02 is DEFERRED; this is the specifier.


def preflight_capture(base_dir: Path, specifier: str = _PREFLIGHT_SPECIFIER) -> None:
    """Probe node + the browser library before spawning capture; raise EnvError
    with an actionable remedy naming this machine's exact fix.

    FAILS OPEN (AC1/AC6): "library absent" is reported only on a token-confirmed
    MODULE_NOT_FOUND. Any other non-zero exit proceeds to capture, so a quirk
    such as NODE_OPTIONS=--input-type=module (which makes `require` undefined)
    can never be misreported as a missing library on a machine where capture
    would have succeeded. Performs NO browser launch (AC2/AC3).
    """
    if shutil.which("node") is None:
        raise EnvError(
            "node is not on PATH — the judge captures screenshots with "
            "Playwright, which needs Node. Install Node, or set the capture "
            "component aside.")
    try:
        probe = subprocess.run(
            ["node", "-e", f"require.resolve({specifier!r})"],
            capture_output=True, text=True, timeout=30,
            cwd=str(base_dir),   # AC1: match capture_app's spawn, so CJS resolution
        )                        # walks the same chain as capture.mjs's ESM import
    except (OSError, subprocess.SubprocessError):
        return                   # fail open — let capture be authoritative
    if probe.returncode != 0 and "MODULE_NOT_FOUND" in (probe.stderr or ""):
        raise EnvError(
            f"{specifier!r} is not installed in this project — the judge uses "
            f"the target's Playwright. Run:  npm i -D {specifier} && "
            f"npx playwright install chromium")


_ATTEST_MARKER = "##servo-capture:"


def parse_attestation(stdout: str) -> dict | None:
    """First marker line only — never `_extract_json` (026-03 AC1a).

    `capture.mjs` runs the ADOPTER's setup module in-process, so their
    `console.log` shares this stdout. Non-matching lines are DISCARDED, not
    treated as failure, so a rich setup script cannot decay provenance to
    `not_attested` and misattribute their logging to a Playwright problem.
    """
    for line in (stdout or "").splitlines():
        idx = line.find(_ATTEST_MARKER)
        if idx == -1:
            continue
        try:
            payload = json.loads(line[idx + len(_ATTEST_MARKER):])
        except (ValueError, TypeError):
            return None
        # An adopter can echo the marker (AC1a anticipates it). A non-object
        # payload would make `.get` raise AttributeError, which is NOT in
        # main()'s catch tuple — a raw traceback and a failed score, violating
        # AC4's "provenance is never load-bearing".
        return payload if isinstance(payload, dict) else None
    return None


def _run_stamp() -> str:
    """A per-run, filesystem-safe, human-sortable token for shot filenames.

    027-01 AC1: shots must be RETAINED, not clobbered — so each run's screenshot
    needs a unique name. Microsecond resolution makes two back-to-back `score()`
    calls collide-free without a new import; shots are unfrozen outputs (027-01
    DoR: no ADR, not part of the frozen definition), so a wall-clock stamp is
    fine. Kept human-readable on purpose — the point of retention is that an
    operator can open the exact image behind a low score.
    """
    t = time.time()
    return time.strftime("%Y%m%dT%H%M%S", time.localtime(t)) + f"-{int((t % 1) * 1e6):06d}"


def _shot_out_path(base_dir: Path, screen: dict, run_id: str | None) -> Path:
    """The retained, stamped shot path for a screen (027-01): stays DIRECTLY under
    ``shots/`` (path depth unchanged → preserves the `_judge_cli` cwd contract)."""
    stamp = run_id or _run_stamp()
    out = base_dir / "shots" / f"app-{screen['id']}-{stamp}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not (out.parent / ".gitignore").exists():  # out of git (bug 011)
        (out.parent / ".gitignore").write_text("*\n")
    return out


def _run_capture_subprocess(base_dir: Path, screen: dict, run_id: str | None,
                            command_prefix: list, *, label: str) -> tuple[Path, dict | None]:
    """Shared capture spawn for the subprocess-backed providers (web + command).

    Runs ``[*command_prefix, "--screen", <id>, "--out", <shot_path>]`` from the
    eval dir, consumes the PNG the command writes to ``--out``, and returns
    ``(png, attestation)``. One contract, two providers — the only difference is
    the leading argv (``node capture.mjs`` for web; the project command for the
    escape hatch), so retention (027-01), the `_judge_cli` cwd contract, salient
    stderr surfacing (026-01), and attestation parsing (026-03) are shared and
    identical across providers.
    """
    out = _shot_out_path(base_dir, screen, run_id)
    cmd = [*command_prefix, "--screen", screen["id"], "--out", str(out)]
    try:
        proc = subprocess.run(cmd, cwd=str(base_dir), capture_output=True, text=True, timeout=180)
    except FileNotFoundError as e:
        raise EnvError(f"{label} unavailable for capture: {e}") from e
    except subprocess.TimeoutExpired:
        raise EnvError(f"capture timed out for screen {screen['id']!r}") from None
    if proc.returncode != 0 or not out.is_file():
        # 026-01 AC4: salient-line surfacing, not a blind head slice. Applied to
        # subprocess stderr ONLY (AC4a) — the judge path at _judge_cli keeps
        # `[:200]` deliberately, since these predicates parse node's grammar.
        raise EnvError(
            f"capture failed for screen {screen['id']!r}: {salient_stderr(proc.stderr)}")
    return out, parse_attestation(proc.stdout)


def _capture_web(base_dir: Path, screen: dict, run_id: str | None = None,
                 config: dict | None = None) -> tuple[Path, dict | None]:
    """The **web** capture provider (027-02): the original Playwright path, spawning
    ``node capture.mjs``. `config` is accepted for the uniform provider signature
    and ignored — web needs nothing from it.
    """
    return _run_capture_subprocess(
        base_dir, screen, run_id,
        ["node", str(base_dir / "capture.mjs")], label="node/playwright")


def _capture_command(base_dir: Path, screen: dict, run_id: str | None = None,
                     config: dict | None = None) -> tuple[Path, dict | None]:
    """The **custom-command** capture provider (027-03): the escape hatch for any
    non-web stack. Runs the project's ``capture.command`` argv, appending
    ``--screen <id> --out <path>``. The command owns state + framing (ADR-0032
    §4/§5); servo passes only id + out and consumes the PNG. Failure fails closed
    to `EnvError`. A command that emits no ``##servo-capture:`` line is honestly
    recorded as `not_attested` (via the shared attestation parse).
    """
    command = _capture_command_argv(config or {})
    return _run_capture_subprocess(
        base_dir, screen, run_id, list(command), label="capture command")


def _capture_command_argv(config: dict) -> list:
    """The project's ``capture.command`` argv, validated. Missing / empty / non-list
    fails **closed** to `EnvError` (→ rc 2) — never a silent fall-through."""
    command = (config.get("capture") or {}).get("command")
    if not command or not isinstance(command, list):
        raise EnvError(
            "capture.transport is 'command' but capture.command is missing or empty "
            "(expected a non-empty argv list)")
    return command


# The capture-provider seam: ``fn(base_dir, screen, run_id, config)`` returns
# (png, attestation). `command` is the escape hatch for any non-web stack.
_CAPTURE_PROVIDERS = {"web": _capture_web, "command": _capture_command}


def _resolve_capture_transport(config: dict) -> str:
    """Which capture provider to use, by precedence: the
    ``SERVO_JUDGE_CAPTURE_TRANSPORT`` env var, then ``config.capture.transport``,
    then the ``"web"`` default. Name resolution only — validity is checked at
    dispatch (`capture_app`) / run start (`score`), so an unknown name fails
    closed rather than silently defaulting to web."""
    return (
        os.environ.get(_CAPTURE_TRANSPORT_ENV)
        or (config.get("capture") or {}).get("transport")
        or _DEFAULT_CAPTURE_TRANSPORT
    )


def capture_app(base_dir: Path, screen: dict, run_id: str | None = None,
                provider: str = _DEFAULT_CAPTURE_TRANSPORT,
                config: dict | None = None) -> tuple[Path, dict | None]:
    """Screenshot the app at the screen's seeded state; return (png, attestation).

    027-02: dispatches to the selected capture provider. `provider` defaults to
    ``"web"`` so the standalone callers (and tests) that pass only
    ``(base_dir, screen[, run_id])`` keep the original behaviour. An unknown
    provider fails **closed** to `EnvError` (→ rc 2 env_error) — never a silent
    fall-through to web. 027-03: `config` is threaded to providers that need it
    (the command provider reads ``capture.command``); web ignores it.
    """
    fn = _CAPTURE_PROVIDERS.get(provider)
    if fn is None:
        known = ", ".join(sorted(_CAPTURE_PROVIDERS))
        raise EnvError(f"unknown capture provider {provider!r} (known: {known})")
    return fn(base_dir, screen, run_id, config)


# --------------------------------------------------------------------------- #
# 028-01 (ADR-0033): the structured scoring policy — dimensions (what is scored)
# and ignore (discrete, reason-bearing exclusions) replace the single free-text
# `rubric`. The judge PROMPT is assembled from the structure, so there is no
# second free-text channel where an unreviewed instruction can hide. This is the
# ADR-0033 Kill-criteria FALLBACK shape: a single holistic score under a
# structured instruction; per-dimension SUB-scoring is a deferred follow-up (see
# docs/refinement-todo.md) pending a live-judge probe that per-dimension judging
# is not noisier than holistic.
# --------------------------------------------------------------------------- #

def _require_schema_v2(config: dict) -> None:
    """Refuse a legacy v1 (free-text `rubric`) config with a clear re-author message
    (ADR-0033 §5 force-re-author). Belt-and-braces with the freeze hash, which also
    goes stale on a v1 config now that `dimensions`/`ignore` are pinned — but this
    fires first with an actionable message rather than an opaque staleness error."""
    if int(config.get("schema_version", 1)) < _SCHEMA_VERSION or "rubric" in config:
        raise EnvError(
            "this is a legacy v1 free-text-`rubric` visual-judge config — the judge "
            "now requires a structured schema_version 2 policy (`dimensions` + "
            "`ignore: [{id, reason}]`). Re-author the config into the split and "
            "re-freeze (ADR-0033); a v1 rubric no longer scores.")


def _validate_policy(config: dict) -> None:
    """A v2 policy must have a non-empty `dimensions` list (each with an `id`) and,
    if present, `ignore` entries carrying both `id` and `reason`. Malformed fails
    closed to `EnvError` — never a silent score against an empty/garbled policy."""
    dims = config.get("dimensions")
    if not isinstance(dims, list) or not dims:
        raise EnvError("structured policy has no `dimensions` — nothing to score (ADR-0033)")
    for d in dims:
        if not isinstance(d, dict) or not d.get("id"):
            raise EnvError(f"each dimension needs an `id`; got {d!r}")
    for i in config.get("ignore") or []:
        if not isinstance(i, dict) or not i.get("id") or not i.get("reason"):
            raise EnvError(
                f"each ignore entry needs an `id` and a `reason` (ADR-0033); got {i!r}")


def _scoring_prompt(config: dict) -> str:
    """Assemble the judge instruction from the structured policy — NOT a
    hand-written string (ADR-0033 §6). Names each scored dimension and each ignored
    id, so what the judge is told is a function of the approved structure."""
    dims = config.get("dimensions") or []
    ign = config.get("ignore") or []
    weighted = any(float(d.get("weight", 1.0)) != 1.0 for d in dims)
    lines = [
        "Score, in [0,1], how faithfully the FIRST image (the implemented app "
        "screen) reproduces the SECOND image (the design reference). Judge fidelity "
        "of design intent across these dimensions"
        + (" (weights indicate relative importance)" if weighted else "") + ":"]
    for d in dims:
        w = float(d.get("weight", 1.0))
        suffix = f" (weight {w:g})" if weighted else ""
        lines.append(f"- {d['id']}: {d.get('description', '').strip()}{suffix}")
    if ign:
        lines.append(
            "IGNORE — do NOT penalise any of these; they are explicitly excluded "
            "from the score:")
        for i in ign:
            lines.append(f"- {i['id']}: {i.get('reason', '').strip()}")
    lines.append(
        "1.0 = visually indistinguishable in design intent; 0.5 = right structure, "
        "wrong styling; 0.0 = unrelated.")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 028-03 (ADR-0033 §3 / OQ5-6): the enumerate-first catalogue + the disposition
# completeness rule. The `catalogue` is the itemised divergence list; EVERY item
# must be dispositioned — scored (a `dimension`) or excluded (an `ignore` entry) —
# so an omission cannot hide as an unaccounted state. This closes the omission path
# ONLY when a distinct re-enumerator has confirmed the catalogue is not thin
# (the enforced `reviewed` verdict, judge.py); the completeness check alone
# is necessary, not sufficient (ADR-0033's 2×2).
# --------------------------------------------------------------------------- #

def _catalogue_disposition(config: dict) -> tuple:
    """Partition the catalogue ids into (scored, ignored, undispositioned) against
    the dimension ids and ignore ids. An undispositioned catalogued divergence is
    the omission path made visible."""
    dim_ids = {d.get("id") for d in config.get("dimensions") or []}
    ign_ids = {i.get("id") for i in config.get("ignore") or []}
    scored, ignored, undispositioned = [], [], []
    for c in config.get("catalogue") or []:
        cid = c.get("id")
        if cid in dim_ids:
            scored.append(cid)
        elif cid in ign_ids:
            ignored.append(cid)
        else:
            undispositioned.append(cid)
    return scored, ignored, undispositioned


def _validate_catalogue(config: dict) -> None:
    """If a `catalogue` is present, EVERY item must be scored or excluded — no third,
    unaccounted state (ADR-0033 §3). Fails closed to `EnvError` naming the
    undispositioned ids (the omission the author left off the score)."""
    if not config.get("catalogue"):
        return
    _, _, undispositioned = _catalogue_disposition(config)
    if undispositioned:
        raise EnvError(
            "catalogue has undispositioned divergences (neither scored as a "
            f"`dimension` nor excluded via `ignore`): {', '.join(map(str, undispositioned))} "
            "— dispose of each before freezing (ADR-0033 §3).")


def catalogue_report(config: dict) -> str:
    """The enumerate-first, itemised divergence list with per-item disposition —
    and NO scalar (028-03 AC1). For a human/reviewer to triage before scoring."""
    dim_ids = {d.get("id") for d in config.get("dimensions") or []}
    ign_ids = {i.get("id") for i in config.get("ignore") or []}
    items = config.get("catalogue") or []
    lines = [f"judge catalogue: {len(items)} divergence(s) for this eval "
             "(itemised, no score):"]
    for c in items:
        cid = c.get("id")
        disp = ("SCORED" if cid in dim_ids else "IGNORED" if cid in ign_ids
                else "UNDISPOSITIONED")
        lines.append(f"  - [{disp}] {cid}: {c.get('description', '').strip()}")
    if not items:
        lines.append("  (no catalogue authored — this eval has not enumerated-first)")
    return "\n".join(lines)


def _exclusion_summary(config: dict) -> str:
    """The human-facing surfacing at freeze (028-02 / ADR-0033 §4): what the eval
    SCORES vs what it EXCLUDES, so an approver sees the ignore-list explicitly and
    can veto it — exactly the record the field-report author buried in prose."""
    dims = [d.get("id", "?") for d in config.get("dimensions") or []]
    ign = [(i.get("id", "?"), i.get("reason", "")) for i in config.get("ignore") or []]
    lines = [f"judge freeze: SCORES {len(dims)} dimension(s): "
             + (", ".join(dims) or "(none)")]
    if ign:
        lines.append(f"judge freeze: EXCLUDES {len(ign)} dimension(s) — confirm "
                     "each is genuinely out of scope for these screens:")
        lines += [f"  - {iid}: {reason}" for iid, reason in ign]
    else:
        lines.append("judge freeze: EXCLUDES 0 dimensions.")
    return "\n".join(lines)


def judge(app_png: Path, ref_png: Path, config: dict) -> float:
    """One vision-judge sample → [0,1]. Dispatches on the frozen ``judge.transport``:
    ``"api"`` (Messages API + ANTHROPIC_API_KEY) or ``"cli"`` (headless ``claude -p``,
    which runs on a Claude subscription with no API key)."""
    transport = (config.get("judge") or {}).get("transport", "api")
    if transport == "cli":
        return _judge_cli(app_png, ref_png, config)
    if transport == "copilot":
        prompt = (
            _scoring_prompt(config)
            + "\n\nThe FIRST attachment is the implemented app screen; "
            "the SECOND is the design reference. Judge the actual images. "
            'Reply ONLY JSON: {"score": <number 0..1>, "reasoning": "<one sentence>"}.'
        )
        return _fe.copilot_judge(
            prompt, config, attachments=(app_png, ref_png), cwd=app_png.parent.parent,
            bin_env="SERVO_JUDGE_COPILOT_BIN",
        )["score"]
    if transport != "api":
        raise EnvError(f"unknown judge.transport: {transport!r} (expected api, cli or copilot)")
    return _judge_api(app_png, ref_png, config)


def _resolve_claude() -> str | None:
    """The ``claude`` CLI path: explicit ``SERVO_JUDGE_CLAUDE_BIN`` override, else PATH."""
    return os.environ.get("SERVO_JUDGE_CLAUDE_BIN") or shutil.which("claude")


def _judge_cli(app_png: Path, ref_png: Path, config: dict) -> float:
    """One vision-judge sample via headless ``claude -p`` (subscription auth, no API
    key): Claude reads the two PNGs by path and returns the score as JSON."""
    claude = _resolve_claude()
    if not claude:
        raise EnvError(
            "`claude` CLI not found — set SERVO_JUDGE_CLAUDE_BIN or add it to PATH")
    prompt = (
        _scoring_prompt(config)
        + "\n\nRead these two images with the Read tool:\n"
        f"- FIRST (the implemented app screen): {app_png.resolve()}\n"
        f"- SECOND (the design reference): {ref_png.resolve()}\n\n"
        "Then reply with ONLY a JSON object, no other text: "
        '{"score": <number 0..1>, "reasoning": "<one sentence>"}.'
    )
    cmd = [claude, "-p", prompt, "--model", config["judge"]["model"],
           "--allowedTools", "Read", "--output-format", "json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                              cwd=str(app_png.parent.parent))
    except FileNotFoundError as e:
        raise EnvError(f"claude CLI not executable: {e}") from e
    except subprocess.TimeoutExpired:
        raise EnvError("claude judge timed out") from None
    if proc.returncode != 0:
        raise EnvError(f"claude judge failed (rc={proc.returncode}): {proc.stderr.strip()[:200]}")
    try:
        envelope = json.loads(proc.stdout)
        if envelope.get("is_error"):
            raise EnvError(f"claude judge error: {str(envelope.get('result'))[:200]}")
        obj = json.loads(_extract_json(envelope.get("result", "")))
        return max(0.0, min(1.0, float(obj["score"])))
    except (KeyError, ValueError, TypeError) as e:  # JSONDecodeError ⊂ ValueError
        raise EnvError(f"unparseable claude judge response: {e}") from e


def _post_with_retry(req, timeout: int, attempts: int = 3) -> dict:
    """POST ``req`` via the shared HTTP-retry wrapper (module-level ``urllib``/
    ``time`` stay imported here, not just in ``_fe``, so tests can monkeypatch
    ``score.urllib.request.urlopen``/``score.time.sleep`` — both point at the
    same singleton stdlib modules ``_fe`` calls through, so the patch applies
    either way)."""
    return _fe._post_with_retry(req, timeout, attempts)


def _judge_api(app_png: Path, ref_png: Path, config: dict) -> float:
    """One vision-judge sample via the Anthropic Messages API (x-api-key)."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvError("ANTHROPIC_API_KEY unset — cannot run the vision judge")
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    j = config["judge"]
    prompt = (
        _scoring_prompt(config)
        + "\n\nThe FIRST image is the implemented app screen; the SECOND is the "
        "design reference. Reply with ONLY a JSON object: "
        '{"score": <number 0..1>, "reasoning": "<one sentence>"}.'
    )

    def img(p: Path) -> dict:
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        return {"type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": data}}

    body = {
        "model": j["model"],
        "max_tokens": int(j.get("max_tokens", 1024)),
        "temperature": float(j.get("temperature", 0.0)),
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                img(app_png),
                img(ref_png),
            ],
        }],
    }
    req = urllib.request.Request(
        base + "/v1/messages",
        data=json.dumps(body).encode(),
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    payload = _post_with_retry(req, timeout=180)
    try:
        text = "".join(
            b.get("text", "") for b in payload.get("content", []) if b.get("type") == "text")
        obj = json.loads(_extract_json(text))
        return max(0.0, min(1.0, float(obj["score"])))
    except (KeyError, ValueError, TypeError) as e:  # JSONDecodeError ⊂ ValueError
        raise EnvError(f"unparseable judge response: {e}") from e


def _extract_json(text: str) -> str:
    return _fe._extract_json(text)


# --------------------------------------------------------------------------- #
# Text / rubric modalities
# --------------------------------------------------------------------------- #

def looks_like_path(value: str) -> bool:
    """A reference that reads as a relative file path (no whitespace, has a
    separator or extension) rather than inline prose."""
    return bool(value) and " " not in value and "\n" not in value and (
        "/" in value or "." in value)


def contained(base_dir: Path, rel: str) -> Path:
    """``base_dir/rel`` resolved, refusing absolute paths, ``..`` and symlinks that
    leave ``base_dir`` (an eval artifact must live inside the eval directory)."""
    root = base_dir.resolve()
    path = (root / rel).resolve()
    if path != root and root not in path.parents:
        raise EnvError(f"path escapes the eval directory: {rel!r}")
    return path


def _parse_score(text) -> float:
    """A judge reply's score: a finite number in [0,1], else an EnvError. Never
    clamped or defaulted — a malformed reply must not read as a real score."""
    try:
        value = float(json.loads(_extract_json(text))["score"])
    except (KeyError, ValueError, TypeError) as e:
        raise EnvError(f"unparseable judge response: {e}") from e
    if not 0.0 <= value <= 1.0:
        raise EnvError(f"judge score out of range [0,1]: {value}")
    return value


def _weight(case: dict) -> float:
    try:
        weight = float(case.get("weight", 1.0))
    except (TypeError, ValueError):
        raise EnvError(f"case {case.get('id')!r}: non-numeric weight "
                       f"{case.get('weight')!r}") from None
    if weight != weight or weight < 0:
        raise EnvError(f"case {case.get('id')!r}: invalid weight {weight}")
    return weight


def gather_text(base_dir: Path, case: dict) -> str:
    """The generated text under test: ``source`` is ``{"type": "file", "path"}``
    or ``{"type": "command", "run": [...]}``. Called once per case per run and the
    one gathered text is judged ``n`` times — re-gathering per sample would conflate
    generator noise with judge noise. A failure is an EnvError, never a silent 0.0."""
    cid = case.get("id")
    source = case.get("source") or {}
    kind = source.get("type")
    if kind == "file":
        if not source.get("path"):
            raise EnvError(f"case {cid!r}: source.type=file missing 'path'")
        f = contained(base_dir, source["path"])
        if not f.is_file():
            raise EnvError(f"case {cid!r}: artifact file missing: {source['path']}")
        return f.read_text()
    if kind == "command":
        if not source.get("run"):
            raise EnvError(f"case {cid!r}: source.type=command missing 'run'")
        try:
            proc = subprocess.run(source["run"], cwd=str(base_dir), capture_output=True,
                                  text=True, timeout=180)
        except OSError as e:
            raise EnvError(f"case {cid!r}: generator command could not start: {e}") from e
        except subprocess.TimeoutExpired:
            raise EnvError(f"case {cid!r}: generator command timed out") from None
        if proc.returncode != 0:
            raise EnvError(f"case {cid!r}: generator command failed "
                           f"(rc={proc.returncode}): {proc.stderr.strip()[:200]}")
        return proc.stdout
    raise EnvError(f"case {cid!r}: unknown source.type: {kind!r} (expected 'file' or 'command')")


def _reference_text(base_dir: Path, case: dict) -> str:
    ref = case.get("reference", "")
    if not looks_like_path(ref):
        return ref
    f = contained(base_dir, ref)
    return f.read_text() if f.is_file() else ref


def _text_prompt(generated: str, reference: str, config: dict) -> str:
    parts = [config["rubric"].rstrip()]
    if reference:
        parts.append("REFERENCE (the text this should match):\n" + reference.rstrip())
    parts.append("GENERATED TEXT UNDER TEST:\n" + generated.rstrip())
    parts.append('Reply with ONLY a JSON object, no other text: '
                 '{"score": <number 0..1>, "reasoning": "<one sentence>"}.')
    return "\n\n".join(parts)


def judge_text(generated: str, reference: str, config: dict) -> float:
    """One text-judge sample → [0,1] on the frozen ``judge.transport``."""
    transport = (config.get("judge") or {}).get("transport", "api")
    prompt = _text_prompt(generated, reference, config)
    if transport == "copilot":
        return _fe.copilot_judge(prompt, config, bin_env="SERVO_JUDGE_COPILOT_BIN")["score"]
    if transport == "cli":
        claude = _resolve_claude()
        if not claude:
            raise EnvError("`claude` CLI not found — set SERVO_JUDGE_CLAUDE_BIN or add it to PATH")
        cmd = [claude, "-p", prompt, "--model", config["judge"]["model"],
               "--output-format", "json"]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except FileNotFoundError as e:
            raise EnvError(f"claude CLI not executable: {e}") from e
        except subprocess.TimeoutExpired:
            raise EnvError("claude judge timed out") from None
        if proc.returncode != 0:
            raise EnvError(
                f"claude judge failed (rc={proc.returncode}): {proc.stderr.strip()[:200]}"
            )
        try:
            envelope = json.loads(proc.stdout)
        except ValueError as e:
            raise EnvError(f"unparseable claude judge response: {e}") from e
        if envelope.get("is_error"):
            raise EnvError(f"claude judge error: {str(envelope.get('result'))[:200]}")
        return _parse_score(envelope.get("result", ""))
    if transport != "api":
        raise EnvError(f"unknown judge.transport: {transport!r} (expected api, cli or copilot)")
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvError("ANTHROPIC_API_KEY unset — cannot run the text judge")
    j = config["judge"]
    body = {"model": j["model"], "max_tokens": int(j.get("max_tokens", 1024)),
            "temperature": float(j.get("temperature", 0.0)),
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(
        os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
        + "/v1/messages",
        data=json.dumps(body).encode(),
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    payload = _post_with_retry(req, timeout=180)
    return _parse_score("".join(
        b.get("text", "") for b in payload.get("content", []) if b.get("type") == "text"))


def _score_cases(base_dir: Path, config: dict, modality: str) -> float:
    n = int(config["samples"]["n"])
    k = float(config["samples"].get("k", 1.0))
    if not str(config.get("rubric", "")).strip():
        raise EnvError(f"{modality} modality needs a non-empty `rubric`")
    fake = _fake_scores()
    if fake is None:
        transport = (config.get("judge") or {}).get("transport", "api")
        if transport == "api" and not os.environ.get("ANTHROPIC_API_KEY"):
            raise EnvError("ANTHROPIC_API_KEY unset — cannot run the text judge")
        if transport == "cli" and not _resolve_claude():
            raise EnvError("`claude` CLI not found — set SERVO_JUDGE_CLAUDE_BIN or add it to PATH")
    per_case = []
    for case in config["cases"]:
        if modality == "rubric" and case.get("category") == "skip_case":
            continue  # deliberately unscored: out of the denominator
        if fake is not None:
            if case["id"] not in fake:
                raise EnvError(f"fake scores missing case {case['id']!r}")
            samples = [float(x) for x in fake[case["id"]]]
        else:
            generated = gather_text(base_dir, case)
            reference = _reference_text(base_dir, case) if modality == "text" else ""
            samples = [judge_text(generated, reference, config) for _ in range(n)]
        per_case.append((case, samples, aggregate_lower_bound(samples, k)))
    total_w = sum(_weight(c) for c, _, _ in per_case)
    if not per_case or total_w <= 0:
        raise EnvError("no scored cases or total case weight is zero")
    composite = sum(lb * _weight(c) for c, _, lb in per_case) / total_w
    _fe.write_ledger(base_dir, {
        "at": _fe.iso_now(), "modality": modality,
        "model": config["judge"]["model"],
        "transport": (config.get("judge") or {}).get("transport", "api"),
        **({"cost_usd": None, "native_invocations": config.get("_native_invocations", []),
            "runtime_version": config["judge"]["runtime_version"],
            "decoding_mode": config["judge"]["decoding_mode"]}
           if config.get("judge", {}).get("transport") == "copilot" else {}),
        "composite": round(composite, 4),
        "definition_hash": config.get("approved_content_hash"),
        "cases": [{"id": c["id"], "samples": [round(x, 4) for x in samp],
                   "lower_bound": round(lb, 4)} for c, samp, lb in per_case]})
    composite = max(0.0, min(1.0, composite))
    _emit_honesty_advisories(config, composite, fake_run=fake is not None)
    return composite


# --------------------------------------------------------------------------- #
# Score (the composite)
# --------------------------------------------------------------------------- #

def _fake_scores():
    raw = os.environ.get(_FAKE_SCORES_ENV)
    return json.loads(raw) if raw else None


def score(base_dir: Path) -> float:
    """Composite fidelity score for the frozen eval in ``base_dir``."""
    config = json.loads((base_dir / "config.json").read_text())
    if config.get("judge", {}).get("transport") == "copilot":
        if os.environ.get(_FAKE_SCORES_ENV):
            raise EnvError("Injected fake scores are not permitted for native Copilot transport")
        config["_native_invocations"] = []
    modality = modality_of(config)
    if modality == "visual":
        _require_schema_v2(config)     # 028-01: clear force-re-author before staleness
    validate_freeze(config, base_dir)  # StaleError → exit 2
    _fe.validate_copilot_definition(config, check_runtime=False)
    if modality != "visual":
        return _score_cases(base_dir, config, modality)
    _validate_policy(config)           # 028-01: non-empty dimensions / well-formed ignore

    n = int(config["samples"]["n"])
    k = float(config["samples"].get("k", 1.0))
    fake = _fake_scores()
    # 027-02: capture provider selected once per run (env > config > "web").
    # None on the fake arm — no capture ran, so no provider is exercised.
    provider = None
    capture_command = None
    if fake is None:
        transport = (config.get("judge") or {}).get("transport", "api")
        if transport == "api" and not os.environ.get("ANTHROPIC_API_KEY"):
            raise EnvError("ANTHROPIC_API_KEY unset — cannot run the vision judge")
        if transport == "cli" and not _resolve_claude():
            raise EnvError(
                "`claude` CLI not found — set SERVO_JUDGE_CLAUDE_BIN or add it to PATH")
        # 027-02 AC4: resolve + validate the provider up front, so an unknown one
        # fails closed (env_error) BEFORE any preflight or capture — never a
        # silent 0.0, never a fall-through to web.
        provider = _resolve_capture_transport(config)
        if provider not in _CAPTURE_PROVIDERS:
            known = ", ".join(sorted(_CAPTURE_PROVIDERS))
            raise EnvError(f"unknown capture provider {provider!r} (known: {known})")
        # 027-03 AC3: for the command provider, validate `capture.command` up front
        # (missing/empty → env_error before any capture), and capture its identity
        # for the ledger (AC4).
        if provider == "command":
            capture_command = _capture_command_argv(config)
        # 027-02: the node/Playwright preflight is the WEB provider's precheck;
        # a non-web provider brings its own environment, so gate it to web.
        # AC5 (027-01): live-capture arm only, so the fake-scores path is
        # unaffected. AC2 (026-01): once per run, not per screen — no latch here.
        if provider == "web":
            preflight_capture(base_dir)

    # 027-01 AC1: one stamp per run, shared across screens, so a run's shots
    # group together and never clobber a prior run's.
    run_id = _run_stamp()
    per_screen = []
    for screen in config["screens"]:
        if fake is not None:
            if screen["id"] not in fake:
                raise EnvError(f"fake scores missing screen {screen['id']!r}")
            samples = [float(x) for x in fake[screen["id"]]]
            attestation = None   # no browser ran at all -> not_captured
            shot = None          # 027-01 AC3: no browser ran -> no shot, honestly
        else:
            app_png, attestation = capture_app(base_dir, screen, run_id, provider, config)
            # 027-01 AC2: record the exact PNG this screen was judged on, as a
            # path relative to base_dir (the ledger's own root).
            shot = app_png.relative_to(base_dir).as_posix()
            ref_png = base_dir / screen["reference"]
            if not ref_png.is_file():
                raise EnvError(f"reference missing: {screen['reference']}")
            samples = [judge(app_png, ref_png, config) for _ in range(n)]
        per_screen.append(
            (screen, samples, aggregate_lower_bound(samples, k), attestation, shot))

    total_w = sum(float(s.get("weight", 1.0)) for s, _, _, _, _ in per_screen)
    if total_w <= 0:
        raise EnvError("total screen weight is zero")
    composite = sum(lb * float(s.get("weight", 1.0)) for s, _, lb, _a, _sh in per_screen) / total_w
    _ledger(base_dir, config, per_screen, composite,
            fake_run=fake is not None, provider=provider, capture_command=capture_command)
    composite = max(0.0, min(1.0, composite))
    _emit_honesty_advisories(config, composite, fake_run=fake is not None,
                             provider=provider, per_screen=per_screen)
    return composite



def _emit_honesty_advisories(config: dict, composite: float, *, fake_run: bool,
                             provider: str | None = None, per_screen=None) -> None:
    """Operator-facing warnings on **stderr** (never stdout — oracle.sh parses
    stdout as the single composite float, ``score="$(score_<name>)"``).
    These facts are in ``ledger.jsonl`` too, but the ledger is not surfaced in a
    loop / CI / Routine log; stderr is — so a synthetic or coin-flip run stops
    reading as a clean measurement at the point a human actually looks.

    Two advisories:
    - **fake-scores** (field-report point 4): a ``SERVO_JUDGE_FAKE_SCORES``
      run is byte-identical on stdout to a real one; the only prior tell was
      ``provenance: not_captured`` buried in the ledger.
    - **within-noise-of-threshold** (point 5): ``0.7998`` vs ``0.80`` presents as
      a decisive fail but is a coin flip; ``δ`` (already frozen) is exactly the
      band width that makes it a tie.
    """
    if fake_run:
        print(
            "judge: FAKE SCORES — SERVO_JUDGE_FAKE_SCORES is set; no "
            "capture and no judge ran. The composite is INJECTED, not a "
            "measurement (ledger provenance: not_captured).",
            file=sys.stderr)
    # 028-02 AC3: a SELF-APPROVED freeze (no distinct reviewer) carries auditability
    # only, not prevention — say so on the loud channel every run, so a consumer
    # never reads a self-acked exclusion list as an independently-vetoed one.
    if config.get("approval_provenance") == "self_approved":
        print(
            "judge: SELF-APPROVED freeze (no distinct reviewer acknowledged the "
            "exclusion list) — the ignore-list carries AUDITABILITY only, not "
            "prevention; a backwards-authored policy would not have been vetoed here "
            "(ADR-0033).", file=sys.stderr)
    threshold = config.get("threshold")
    delta = (config.get("samples") or {}).get("delta")
    if threshold is not None and delta:
        try:
            near = abs(float(composite) - float(threshold)) < float(delta)
        except (TypeError, ValueError):
            near = False   # a non-numeric threshold/δ is a config problem, not ours to raise here
        if near:
            print(
                f"judge: composite {composite:.4f} is within noise "
                f"(δ={delta}) of threshold {threshold} — a statistical tie, not "
                "a decisive pass/fail. Do not read the verdict as settled.",
                file=sys.stderr)


def _provenance(att, *, fake_run: bool) -> dict:
    """Reason tokens, not a bare "unknown" (026-03 AC5): `not_captured` (no
    browser ran — the fake-scores path still writes a row) must stay
    distinguishable from `not_attested` (capture happened, identity
    unavailable), because the remedies differ."""
    base = {"engine": None, "engine_version": None, "capture_transport": None,
            "provenance": None, "provenance_error": None}
    if att is None:
        # `fake_run` is passed in from score() — NOT derived from `att`, which
        # would make this branch and the next indistinguishable and silently
        # report a real capture's missing line as "no browser ran".
        return {**base, "provenance": "not_captured" if fake_run else "not_attested"}
    if not att.get("engine"):
        return {**base, "capture_transport": att.get("transport"),
                "provenance": "not_attested", "provenance_error": att.get("error")}
    return {**base, "engine": att.get("engine"), "engine_version": att.get("version"),
            "capture_transport": att.get("transport"), "provenance": "attested"}


def _ledger(base_dir: Path, config: dict, per_screen, composite: float,
            *, fake_run: bool, provider: str | None, capture_command: list | None) -> None:
    # `fake_run` is keyword-only and REQUIRED on purpose: a default would let a
    # future caller silently get `not_attested` on a synthetic run.
    record = {
        "at": _fe.iso_now(),
        "model": config["judge"]["model"],
        "transport": (config.get("judge") or {}).get("transport", "api"),
        **(
            {"cost_usd": None, "native_invocations": config.get("_native_invocations", []),
             "runtime_version": config["judge"]["runtime_version"],
             "decoding_mode": config["judge"]["decoding_mode"]}
            if config.get("judge", {}).get("transport") == "copilot" else {}
        ),
        # 028-02 AC3: whether the freeze's exclusion list was independently reviewed
        # (`reviewed`) or self-approved by the author (`self_approved` →
        # auditability-only, not prevention). Advisory, never hashed.
        "approval_provenance": config.get("approval_provenance"),
        # 027-02 AC5: which capture provider produced this run's shots — advisory,
        # never hashed (ADR-0032 §6). `null` on the fake arm (no capture ran).
        "capture_provider": provider,
        # 027-03 AC4: the resolved custom-command argv (identity), for the command
        # provider only; `null` otherwise. Advisory, never hashed.
        "capture_command": capture_command,
        "composite": round(composite, 4),
        "definition_hash": config.get("approved_content_hash"),
        # 026-03 AC2/AC2a: provenance is PER SCREEN (capture_app runs once per
        # screen, so a row has N attestations), under `capture_transport` —
        # distinct from the top-level `transport`, which means the JUDGE
        # transport in every historical row.
        "screens": [
            {
                "id": s["id"],
                "samples": [round(x, 4) for x in samp],
                "lower_bound": round(lb, 4),
                # 027-01 AC2/AC3: the exact shot this screen was judged on
                # (relative to base_dir), or null when no browser ran.
                "shot": shot,
                **_provenance(att, fake_run=fake_run),
            }
            for s, samp, lb, att, shot in per_screen
        ],
    }
    _fe.write_ledger(base_dir, record)


def main(argv=None) -> int:
    # The component invokes `score.py <target>`, but the frozen eval lives beside
    # this file, so the base dir is always this script's directory (the arg is
    # accepted for the oracle.sh contract and intentionally ignored). `argv` stays
    # in the signature so tests can call `main([])` without touching `sys.argv`.
    base_dir = Path(__file__).resolve().parent
    try:
        composite = score(base_dir)
    except StaleError as e:
        print(f"judge: stale — {e}", file=sys.stderr)
        return EXIT_ENV_ERROR
    except EnvError as e:
        print(f"judge: env_error — {e}", file=sys.stderr)
        return EXIT_ENV_ERROR
    except (OSError, ValueError, KeyError, TypeError) as e:
        # A malformed/missing config.json, or one lacking `judge`/`screens`,
        # would otherwise escape as a raw traceback. oracle.sh maps any non-zero
        # rc to env_error anyway, so honesty was never at risk — but the operator
        # deserves the same `judge: env_error — …` line as every other
        # failure, not a stack trace.
        print(f"judge: env_error — malformed eval definition: {e}", file=sys.stderr)
        return EXIT_ENV_ERROR
    print(f"{composite:.4f}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
