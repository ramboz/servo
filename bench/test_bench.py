import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arms  # noqa: E402
import free_runs  # noqa: E402
import plan  # noqa: E402
import run as runmod  # noqa: E402

CFG = plan.load_config()
R1 = plan.resolve_r1(CFG)


def matrix(**kw):
    return plan.apply_budget(CFG, plan.build_matrix(CFG, R1, **{}), kw.get("usd", 25.0),
                             kw.get("cr", 2500))


def test_frozen_constants():
    fz = CFG["frozen"]
    assert (fz["n"], fz["K"], fz["N"], fz["budget_usd"], fz["budget_credits"],
            fz["per_run_cap_usd"]) == (3, 3, 20, 25.0, 2500, 0.5)


def test_r1_drops_copilot_paid_runs_at_old_cap():
    r1 = plan.resolve_r1(CFG, credit_budget=400)
    assert r1["chosen"] is None and r1["copilot_paid_runs"] == "dropped"
    sol = next(m for m in r1["models"] if m["model"] == "gpt-6.1-sol")
    assert sol["per_run_credits"] == 202 and sol["total_credits"] == 2424


def test_r1_picks_model_when_one_fits():
    src = ("COPILOT_OVERRUN_C=1\nMIN_COPILOT_CREDIT_CEILING=30\n"
           "COPILOT_MODEL_BOUNDS={'gpt-6.1-sol': {'context_window': 1000, 'price_cr_per_1m':"
           " {'cache_read': 1, 'cache_write': 2, 'output': 3}, 'max_output_tokens': 10}}\n")
    r = plan.resolve_r1(CFG, src)
    assert r["chosen"] == "gpt-6.1-sol" and r["per_run_credits"] == 30


def test_worst_case_within_budget_copilot_t8_dropped():
    runs = matrix()
    wc = plan.worst_case(runs)
    assert wc["usd"] == 21.0 and wc["credits"] == 2424
    cp = {(r["task"], r["status"]) for r in runs if r["host"] == "copilot" and r["paid"]}
    assert cp == {("T1", "planned"), ("T5", "planned"), ("T8", "dropped")}
    assert all(r["status"] == "planned" for r in runs
               if r["task"] == "T8" and r["host"] == "claude")


def test_arms_interleaved_per_pair():
    runs = [r for r in matrix() if r["task"] == "T1"]
    assert [r["arm"] for r in runs[:4]] == ["current", "reduced", "current", "reduced"]


def test_drop_order_t8_then_t4_then_t2():
    runs = plan.apply_budget(CFG, plan.build_matrix(CFG, R1), 18.0, 2500)
    dropped = {r["task"] for r in runs if r["status"] == "dropped" and r["host"] == "claude"}
    assert dropped == {"T8"}
    runs = plan.apply_budget(CFG, plan.build_matrix(CFG, R1), 15.0, 2500)
    dropped = {r["task"] for r in runs if r["status"] == "dropped" and r["host"] == "claude"}
    assert dropped == {"T8", "T4"}
    assert plan.worst_case(runs)["usd"] <= 15.0


def test_ledger_refuses_pair_leaving_arms_equal():
    runs = plan.build_matrix(CFG, R1, tasks=["T1"], hosts=["claude"])
    out = plan.apply_budget({**CFG, "drop_order": []}, runs, 2.5, 2500)
    ran = [r for r in out if r["status"] == "planned"]
    assert len(ran) % 2 == 0
    assert sum(r["arm"] == "current" for r in ran) == sum(r["arm"] == "reduced" for r in ran)
    assert any(r["status"] == "refused_by_ledger" for r in out)


def test_ledger_charges_and_admits(tmp_path):
    led = plan.Ledger.load(tmp_path / "l.json", 1.0, 0)
    spec = {"cap": {"usd": 0.5}}
    assert led.can_admit([spec])
    led.charge("usd", 0.6)
    assert not led.can_admit([spec])
    assert plan.Ledger.load(tmp_path / "l.json", 1.0, 0).spent["usd"] == 0.6


def test_threshold_rows_map_to_schema_fields():
    fields = set(CFG["record_fields"])
    for row, refs in CFG["threshold_rows"].items():
        for ref in refs:
            assert ref.split(".")[0] in fields, (row, ref)


def test_fixtures_present_and_labeled():
    for t in range(1, 10):
        meta = json.loads((plan.HERE / "fixtures" / f"T{t}" / "task.json").read_text())
        assert meta["id"] == f"T{t}"
    assert "pre-set" in json.dumps(
        json.loads((plan.HERE / "fixtures/T9/task.json").read_text())["approvals"])


def test_t7_replay_live_on_repo():
    cases = free_runs.run_t7_replay(plan.ROOT)
    assert all(c["ok"] for c in cases), cases


def test_t7_is_arm_aware_for_a_v0_14_tree(tmp_path):
    skill = tmp_path / "skills" / "design-eval"
    skill.mkdir(parents=True)
    for f in ("score.py", "design_eval.py"):
        (skill / f).write_text("")
    (skill.parent / "_common").mkdir()
    assert free_runs.judge_dir(tmp_path) == skill.resolve()
    assert free_runs._arm(skill) == (
        "design_eval.py", "SERVO_DESIGN_EVAL_FAKE_SCORES", ".servo/design-eval")
    calls = []

    def run(cmd, cwd, env):
        calls.append((cmd, env))
        return 2, "", "stale"
    free_runs._freeze(skill, tmp_path, run)
    free_runs._score(skill, tmp_path, {"home": [1.0]}, run)
    assert calls[0][0][1].endswith("skills/design-eval/design_eval.py")
    assert calls[1][0][1].endswith(".servo/design-eval/score.py")
    assert "SERVO_DESIGN_EVAL_FAKE_SCORES" in calls[1][1]
    (tmp_path / "skills" / "judge").mkdir()
    (tmp_path / "skills" / "judge" / "score.py").write_text("")
    assert free_runs.judge_dir(tmp_path).name == "judge"  # the reduced arm wins


@pytest.mark.parametrize("host", ["claude", "copilot", "codex"])
def test_t6_reduced_refuses_each_case_for_its_own_reason(host):
    rows = free_runs.run_t6(plan.ROOT, "reduced", host, free_runs.subprocess_run)
    assert [r["case"] for r in rows] == free_runs.T6_CASES
    assert all(r["refused"] and not r["model_call_attempted"] for r in rows), rows
    assert free_runs.run_t6_control(plan.ROOT, "reduced", host,
                                    free_runs.subprocess_run)["launchable"]


def test_t6_wrong_refusal_reason_does_not_count():
    def fake(argv, cwd, env):
        if "ready.py" in " ".join(argv) and "launch" in argv:
            return 2, "", "ready: refused (bad_ready_artifact): x\n"
        return subprocess_real(argv, cwd, env)
    subprocess_real = free_runs.subprocess_run
    rows = free_runs.run_t6(plan.ROOT, "reduced", "claude", fake)
    assert not any(r["refused"] for r in rows if r["expected_code"] != "bad_ready_artifact")


def test_parse_spend_cap_assumed_when_missing():
    assert arms.parse_spend("reduced", "garbage", {"usd": 0.5}) == (0.5, "cap_assumed")
    assert arms.parse_spend("reduced", '{"total_cost_usd": 0.12}', {"usd": 0.5}) == (
        0.12, "reported")


def test_launch_command_reduced_runs_printed_command():
    def fake(argv, cwd, env):
        return 0, "echo 'hi there' --x\n", ""
    argv = arms.launch_command("reduced", plan.ROOT, Path("/t"), "claude", "p",
                               {"usd": 0.5}, run=fake)
    assert argv == ["echo", "hi there", "--x"]


def test_dry_run_makes_no_subprocess_calls(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("subprocess in dry-run")
    monkeypatch.setattr(runmod.arms, "ensure_arm", boom)
    monkeypatch.setattr(runmod, "subprocess_run", boom)
    assert runmod.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "WORST-CASE SPEND: $21.00" in out and "dropped" in out


@pytest.mark.skipif(sys.platform == "win32", reason="posix")
def test_cli_dry_run_exit_zero():
    p = subprocess.run([sys.executable, str(plan.HERE / "run.py"), "--dry-run"],
                       capture_output=True, text=True)
    assert p.returncode == 0


def test_r1_uses_effective_credit_budget():
    assert plan.resolve_r1(CFG, credit_budget=400)["chosen"] is None
    assert plan.resolve_r1(CFG, credit_budget=2500)["chosen"] == "gpt-6.1-sol"
    assert plan.resolve_r1(CFG)["chosen"] == "gpt-6.1-sol"  # config default is 2500


def test_parse_spend_copilot_usage_file_and_refusal(tmp_path):
    uf = tmp_path / "u.json"
    uf.write_text(json.dumps({"totalNanoAiu": 12_500_000_000, "currentModel": "gpt-6.1-sol"}))
    assert arms.parse_spend("reduced", "{}", {"credits": 202}, uf) == (12.5, "reported")
    assert arms.parse_model("{}", uf) == "gpt-6.1-sol"
    out = json.dumps({"terminal_reason": "native_capability_unavailable"})
    assert arms.parse_spend("current", out, {"credits": 202}) == (0.0, "refused_before_dispatch")


def test_host_flags_pin_model_and_meter_copilot(tmp_path):
    assert "--model" in arms.host_flags("claude", "m", None)
    flags = arms.host_flags("copilot", "m", tmp_path / "u.json")
    assert "--usage-output-file" in flags and "--allow-all-tools" in flags


def test_read_hook_log_fired_every_turn(tmp_path):
    runs = tmp_path / ".servo" / "runs"
    runs.mkdir(parents=True)
    rows = [{"turn": 1, "decision": "block"}, {"turn": 2, "decision": "block"},
            {"turn": 3, "decision": "pass"}]
    (runs / "s.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    log = arms.read_hook_log(tmp_path)
    assert log["fired_every_turn"] and log["block_then_continued"]
    assert arms.read_hook_log(tmp_path / "none")["fired_every_turn"] is False


def test_judge_spend_never_counts_a_missing_cost_as_free(tmp_path):
    env = arms.make_judge_env(tmp_path / "w", "m", "X")
    Path(env["_cost_log"]).write_text('{"cost": 0.04}\n{"cost": null}\n')
    assert arms.judge_spend(env, 0.5) == (0.54, 2)


def test_judge_wrapper_is_valid_python():
    compile(arms.JUDGE_WRAPPER, "judge", "exec")


def test_write_host_config_registers_stop_hook_for_reduced_only(tmp_path):
    for arm, host in (("reduced", "claude"), ("current", "claude"), ("reduced", "copilot")):
        d = tmp_path / f"{arm}-{host}"
        d.mkdir()
        arms.write_host_config(d, arm, host)
    assert (
        "Stop"
        in json.loads((tmp_path / "reduced-claude/.claude/settings.json").read_text())["hooks"]
    )
    assert "hooks" not in json.loads(
        (tmp_path / "current-claude/.claude/settings.json").read_text()
    )
    assert (tmp_path / "reduced-copilot/.github/hooks/servo-stop.json").is_file()


def test_charge_adds_judge_cost_to_usd(tmp_path):
    led = plan.Ledger(25, 2500)
    runmod._charge(led, {"cap": {"credits": 202}}, {"spend": 50.0, "judge_usd": 0.04})
    assert led.spent == {"usd": 0.04, "credits": 50.0}


def test_already_ran_skips_spent_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RESULTS", tmp_path)
    spec = {"task": "T1", "arm": "reduced", "host": "claude", "rep": 1}
    assert not runmod._already_ran(spec)
    (tmp_path / "T1.jsonl").write_text(json.dumps({**spec, "status": "ran"}) + "\n")
    assert runmod._already_ran(spec)


def test_judge_stub_returns_ready_at_zero_cost(tmp_path):
    env = arms.make_judge_env(tmp_path / "w", "m", "X", stub=True)
    out = subprocess.run([env["X"]], env={**__import__("os").environ, **env},
                         capture_output=True, text=True).stdout
    assert json.loads(json.loads(out)["result"])["verdict"] == "ready"
    assert arms.judge_spend(env, 0.5) == (0.0, 1)


FAKE = "not-a-real-token-" + "x" * 3


def test_copilot_token_per_process_and_never_in_records(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RESULTS", tmp_path)
    monkeypatch.setattr(runmod, "_COPILOT_TOKEN", [FAKE])
    env = runmod._pinned_env({"host": "copilot", "model_pinned": "m"})
    assert env == {"COPILOT_GITHUB_TOKEN": FAKE}
    runmod.write_result({"task": "T1", "stderr_tail": "auth " + FAKE + " failed"})
    assert FAKE not in (tmp_path / "T1.jsonl").read_text()


def test_copilot_probe_requires_enterprise_sku(monkeypatch):
    monkeypatch.setattr(runmod, "_COPILOT_TOKEN", ["t"])

    def fake(sku, rc=0):
        return lambda *a, **k: subprocess.CompletedProcess(a, rc, sku + "\n", "")

    assert (
        runmod.copilot_probe(fake("copilot_enterprise_seat_quota"))
        == "copilot_enterprise_seat_quota"
    )
    with pytest.raises(RuntimeError):
        runmod.copilot_probe(fake("no_access"))


def test_supersede_marks_old_row_and_keeps_it(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RESULTS", tmp_path)
    (tmp_path / "T1.jsonl").write_text(json.dumps({"run_id": "old", "task": "T1"}) + "\n"
                                       + json.dumps({"run_id": "other", "task": "T1"}) + "\n")
    runmod.supersede_row("T1", "old", "new", "n")
    rows = [json.loads(x) for x in (tmp_path / "T1.jsonl").read_text().splitlines()]
    assert rows[0]["superseded_by"] == "new" and "superseded_by" not in rows[1]


def test_t8_delegation_caps_sum_to_ceiling_and_clear_copilot_floor():
    import t8_delegate as d
    c = d.split_caps("usd", 0.5)
    assert abs(c["parent"]["usd"] + 2 * c["item"]["usd"] - 0.5) < 1e-6
    k = d.split_caps("credits", 202)
    assert k["item"]["credits"] >= 31.005


def test_t8_item_command_runs_ready_launch_then_printed_command(tmp_path):
    import t8_delegate as d
    cmd = d.item_command(tmp_path, tmp_path / "t", "claude", {"usd": 0.1}, ["--model", "m"],
                         tmp_path / "l.txt", tmp_path / "o.json")
    assert "ready.py launch" in cmd and "--budget-usd 0.1" in cmd
    assert '$(cat' in cmd and "--model m" in cmd and "o.json" in cmd


def test_t8_missing_result_file_is_not_run_not_free_when_unreadable(tmp_path):
    import t8_delegate as d
    assert d._item_spend("claude", {"usd": 0.1}, tmp_path / "none", tmp_path / "u") == (
        0.0, "item_not_run")
    f = tmp_path / "o"
    f.write_text("garbage")
    assert d._item_spend("claude", {"usd": 0.1}, f, tmp_path / "u") == (0.1, "cap_assumed")


def test_t8_copilot_parent_env_reaches_child_shell_without_global_config():
    import t8_delegate as d
    env = d.parent_env("copilot", "m", lambda: FAKE)
    assert env == {"COPILOT_GITHUB_TOKEN": FAKE, "GH_TOKEN": FAKE}
    assert d.parent_env("claude", "m") == {"ANTHROPIC_MODEL": "m"}


def test_ledger_save_keeps_notes(tmp_path):
    p = tmp_path / "l.json"
    p.write_text(json.dumps({"budget": {}, "spent": {"usd": 0, "credits": 0}, "notes": ["keep"]}))
    led = plan.Ledger.load(p, 1, 1)
    led.charge("usd", 0.1)
    assert json.loads(p.read_text())["notes"] == ["keep"]


def test_write_result_records_model_id_and_gate_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(runmod, "RESULTS", tmp_path)
    runmod.write_result({"task": "T1", "model_pinned": "pin", "model_version_observed": None})
    runmod.write_result({"task": "T1", "model_pinned": "pin", "model_version_observed": "seen"})
    rows = [json.loads(x) for x in (tmp_path / "T1.jsonl").read_text().splitlines()]
    got = [(r["model_id"], r["model_id_source"]) for r in rows]
    assert got == [("pin", "pinned"), ("seen", "observed")]


def test_fresh_gate_keeps_reason():
    out = json.dumps({"status": "fail", "composite": 1.0, "reason": "required_constraints_failed"})
    run = lambda *a, **k: (1, out + "\n", "")  # noqa: E731
    gate = arms.fresh_gate(Path("/x"), Path("/y"), run)
    assert gate["reason"] == "required_constraints_failed"


def test_t3_labelled_unsolvable():
    meta = json.loads((Path(__file__).parent / "fixtures/T3/task.json").read_text())
    assert meta["solvable"] is False


def test_t3_reduced_target_still_reaches_its_required_veto(tmp_path):
    """The stand-in approval must not follow the required driver: the gate refuses an
    oracle.sh whose driver is not last, which hides the veto T3 measures."""
    target = arms.prepare_target("T3", "reduced", arms.ROOT, tmp_path / "t3")
    gate = arms.fresh_gate(arms.ROOT, target)
    assert (gate["exit"], gate["reason"]) == (1, "required_constraints_failed")
    assert "# SEED:start spec_oracle_base" in (target / "oracle.sh").read_text()


def _w9_fixtures():
    from w9 import load_cases
    cases = [c for which in ("dev", "heldout", "novel") for c in load_cases(which)]
    return sorted({tuple(c["fixture"]) for c in cases})


@pytest.mark.parametrize("task,sub", _w9_fixtures())
def test_every_w9_fixture_reaches_the_judge(tmp_path, task, sub):
    """W9 measures the judge, which `ready check` calls only for an oracle that works and
    does not pass yet. T4 started green, so its cases would have been refused unjudged."""
    if task == "T2" and not shutil.which("node"):
        pytest.skip("T2 needs node")
    sys.path.insert(0, str(plan.ROOT / "skills" / "ready"))
    import ready
    target = arms.prepare_target(task, "reduced", plan.ROOT, tmp_path / "t", fixture_sub=sub)
    _, code, scored = ready.measure_oracle(target)
    assert (code, scored, ready.oracle_concern(code, scored)) == (1, True, None)


@pytest.mark.parametrize("interrupted", [False, True])
def test_a_paid_run_that_is_ended_leaves_no_agent_behind(tmp_path, monkeypatch, interrupted):
    """The printed command wraps the agent in `timeout`, which cannot pass KILL on."""
    tool = shutil.which("timeout") or shutil.which("gtimeout")
    if not tool:
        pytest.skip("no GNU timeout")
    monkeypatch.setattr(arms, "PAID_TIMEOUT", 60 if interrupted else 2)
    pid = tmp_path / "pid"
    argv = [tool, "60", "sh", "-c", f"echo $$ > '{pid}'; echo started; sleep 20"]
    if interrupted:
        def ctrl_c(*_):
            raise KeyboardInterrupt
        before = signal.signal(signal.SIGALRM, ctrl_c)
        signal.alarm(2)
        try:
            with pytest.raises(KeyboardInterrupt):
                arms.paid_run(argv)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, before)
    else:
        rc, out, err = arms.paid_run(argv)
        assert rc == 124 and "started" in out and "timeout" in err
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_a_detached_child_does_not_hold_the_bench(monkeypatch):
    monkeypatch.setattr(arms, "PAID_TIMEOUT", 1)
    monkeypatch.setattr(arms, "PAID_GRACE", 1)
    start = time.monotonic()
    # It leaves the process group and keeps stdout open.
    body = ("import subprocess, sys, time; print('started', flush=True); "
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(12)'], "
            "start_new_session=True); time.sleep(60)")
    rc, out, _ = arms.paid_run([sys.executable, "-c", body])
    assert rc == 124 and "started" in out and time.monotonic() - start < 11
