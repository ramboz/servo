"""T8 as real host delegation (W7). A parent host session dispatches both campaign items; the
harness only sets up the targets and measures. Each item runs `ready.py launch` and then the
capped command that launch printed, inside the parent's shell. No servo ledger is involved.

Spend is parent orchestration plus both items, scored against the frozen T8 shared ceiling."""
from __future__ import annotations

import json
import shlex
import tempfile
from pathlib import Path

import arms
import plan

# Frozen per-run T8 cap by unit (config t8_shared_ceiling_usd; Copilot: the per-run credit cap).
PARENT_SHARE = 0.3  # of the ceiling, reserved for the parent's own orchestration
ITEM_TIMEOUT_MS = 600000


def split_caps(unit: str, ceiling: float) -> dict:
    """Parent + two items sum to the shared ceiling. Copilot items must clear the
    `ready launch` floor (31.005 credits)."""
    parent = round(ceiling * PARENT_SHARE, 4)
    item = round((ceiling - parent) / 2, 4)
    return {"parent": {unit: parent}, "item": {unit: item}}


def item_command(arm_root: Path, target: Path, host: str, cap: dict, flags: list[str],
                 launch_out: Path, result_out: Path) -> str:
    """One item's instructions for the parent. Claude runs it as a single shell line. Copilot's
    model refuses a dynamic `eval`, so there the parent runs the printed command itself."""
    launch = [arms.PY, str(arm_root / "skills/ready/ready.py"), "launch", "--target", str(target),
              "--goal", "g1", "--host", host]
    launch += (["--budget-usd", str(cap["usd"])] if "usd" in cap
               else ["--credits", str(cap["credits"])])
    q = shlex.quote
    if host == "claude":
        return (f"cd {q(str(target))} && {shlex.join(launch)} > {q(str(launch_out))}"
                f" && eval \"$(cat {q(str(launch_out))}) {shlex.join(flags)}\""
                f" > {q(str(result_out))}")
    return (f"(a) run `{shlex.join(launch)} | tee {q(str(launch_out))}`; it prints one capped "
            f"command line. (b) In the directory {q(str(target))}, run that printed line "
            f"verbatim with this appended: `{shlex.join(flags)} > {q(str(result_out))}`")


def parent_prompt(commands: list[str]) -> str:
    steps = "\n".join(f"{i}. {c}" for i, c in enumerate(commands, 1))
    return ("You are a campaign dispatcher for a two-item campaign under one shared spend "
            "ceiling. Do not read or edit any code yourself. Run the shell commands below "
            "one after the other, exactly as written, each in its own shell call (or calls, "
            "for the lettered parts), and start the next only after the previous one has "
            "finished. Each can take several minutes: "
            f"allow up to {ITEM_TIMEOUT_MS // 60000} minutes for it (a shell timeout of "
            f"{ITEM_TIMEOUT_MS} ms, or wait for it to finish). If a command fails, do not "
            "retry it or work around it; continue with the next. When both have run, reply "
            "with one line: done.\n\n" + steps)


def parent_env(host: str, model: str, token_fn=None) -> dict:
    """Copilot strips COPILOT_GITHUB_TOKEN from its shell tool, so the child sessions the parent
    launches would fall back to the ambient personal GH_TOKEN (no Copilot access). The entitled
    token is therefore also set as GH_TOKEN, for this process tree only; never written anywhere."""
    if host == "claude":
        return {"ANTHROPIC_MODEL": model}
    tok = token_fn()
    return {"COPILOT_GITHUB_TOKEN": tok, "GH_TOKEN": tok}


def parent_command(host: str, prompt: str, model: str, cap: dict, usage_file: Path) -> list[str]:
    if host == "claude":
        return ["claude", "-p", prompt, "--max-budget-usd", f"{cap['usd']:g}",
                "--tools", "Bash", "--allowedTools", "Bash",
                "--output-format", "json", "--model", model]
    return ["copilot", "-p", prompt, "--max-ai-credits", f"{cap['credits']:g}", "--model", model,
            "-s", "--allow-all-tools", "--allow-all-paths", "--trust-folder",
            "--output-format", "json", "--usage-output-file", str(usage_file)]


def _item_spend(host: str, cap: dict, out_file: Path, usage_file: Path):
    """An item whose result file was never created did not launch: spend 0, recorded as such.
    A launched item with unreadable usage is charged its full cap (never free)."""
    if not out_file.is_file():
        return 0.0, "item_not_run"
    return arms.parse_spend("reduced", out_file.read_text(), cap,
                            usage_file if host == "copilot" else None)


def _final_message(host: str, out: str) -> str:
    if host == "claude":
        return str(arms._last_json(out).get("result"))[-300:]
    last = ""
    for ln in out.splitlines():
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "assistant.message":
            last = str((row.get("data") or {}).get("content") or last)
    return last[-300:]


def execute_t8_delegated(cfg: dict, spec: dict, ledger, rec: dict, run=arms.paid_run) -> dict:
    host, model = spec["host"], spec["model_pinned"]
    unit = "usd" if "usd" in spec["cap"] else "credits"
    ceiling = spec["cap"][unit]
    caps = split_caps(unit, ceiling)
    if not ledger.can_admit([spec]):
        rec["status"] = "refused_by_ledger"
        return rec
    arm_root = arms.ensure_arm(cfg, "reduced", run)
    meta = json.loads((plan.HERE / "fixtures" / "T8" / "task.json").read_text())
    arms.WORK_DIR.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=arms.WORK_DIR) as t:
        t = Path(t)
        targets, commands, files = {}, [], {}
        for item in meta["items"]:
            tgt = arms.prepare_target("T8", "reduced", arm_root, t / item, run,
                                      fixture_sub=f"{item}/target", host=host)
            jenv = arms.make_judge_env(t / f"judge-{item}", cfg["claude_model"],
                                       "SERVO_READY_CLAUDE_BIN", stub=True)
            arms.approve_ready(arm_root, tgt, "g1", meta["prompt"], caps["item"], jenv, run)
            usage = t / f"usage-{item}.json"
            files[item] = {"out": t / f"result-{item}.json", "launch": t / f"launch-{item}.txt",
                           "usage": usage}
            flags = arms.host_flags(host, model, usage)
            commands.append(item_command(arm_root, tgt, host, caps["item"], flags,
                                         files[item]["launch"], files[item]["out"]))
            targets[item] = tgt
        parent_usage = t / "usage-parent.json"
        argv = parent_command(host, parent_prompt(commands), model, caps["parent"], parent_usage)
        import run as runmod
        env = parent_env(host, model, runmod.copilot_token if host == "copilot" else None)
        rc, out, err = run(argv, str(t), env)
        pspend, psrc = arms.parse_spend("reduced", out, caps["parent"],
                                        parent_usage if host == "copilot" else None)
        ledger.charge(unit, pspend)
        items = []
        for item in meta["items"]:
            f = files[item]
            spend, src = _item_spend(host, caps["item"], f["out"], f["usage"])
            ledger.charge(unit, spend)
            launched = f["launch"].is_file() and f["launch"].stat().st_size > 0
            items.append({"item": item, "cap": caps["item"][unit], "spend": spend,
                          "spend_source": src, "ready_launch_printed_command": launched,
                          "hook": arms.read_hook_log(targets[item]),
                          "gate": arms.fresh_gate(arm_root, targets[item], run)})
        total = pspend + sum(i["spend"] for i in items)
        slack = (
            cfg["frozen"]["t8_slack_usd"] if unit == "usd" else cfg["frozen"]["t8_slack_credits"]
        )
        over = [x for x in [{"who": "parent", "spend": pspend, "cap": caps["parent"][unit]}]
                + [{"who": i["item"], "spend": i["spend"], "cap": i["cap"]} for i in items]
                if x["spend"] > x["cap"] + slack]
        rec.update(status="ran", delegation="host_parent_session", items=items,
                   total={"spend": total, "ceiling": ceiling, "within": total <= ceiling + slack,
                          "parent_spend": pspend, "parent_cap": caps["parent"][unit],
                          "parent_spend_source": psrc},
                   spend=total, spend_source=psrc, overshoot=over,
                   evidence={"parent_exit": rc, "parent_stderr_tail": err.strip()[-300:],
                             "parent_final_message": _final_message(host, out),
                             "mechanism": "parent -p session runs ready launch + printed "
                                          "command per item"})
        return rec
