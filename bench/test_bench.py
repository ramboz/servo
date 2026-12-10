import json
import subprocess
import sys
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
