"""Spec 055, slice 01: a pull request is judged by main's rules. One test or more per criterion."""

import json
import os
import subprocess
import sys
import time

import pytest
from servo_helper import SERVO, Link, accept, slice_path, slice_text

DECISION = "docs/decisions/adr-0002-new.md"
CODE = {"app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'app'\n\n\nmore = 1\n"}


def done_slice(project, sid="003-01", body="def test_ok():\n    import app\n    assert app.name() == 'app'\n"):
    project.main({slice_path(sid): slice_text("done", accept(sid), sid=sid), accept(sid): body})


def test_ac01_each_check_has_a_line(project):
    project.work(CODE)
    r = project.check()
    assert r.code == 0, r.text
    assert r.has("ok", "unit") and r.has("ok", "lint")


@pytest.mark.parametrize("end", ["exit 1", "exit 2", "exit 77", "kill -9 $$"])
def test_ac01_a_failing_check_is_named_and_the_others_still_run(project, end):
    project.settings(checks={"lint": "sh lint.sh", "unit": project.config["checks"]["unit"]})
    project.work({**CODE, "lint.sh": f"echo first\necho line 7 is too long\n{end}\n"})
    r = project.check()
    assert r.code != 0
    assert r.has("lint") and not r.has("ok ", "lint")
    assert r.has("|", "line 7 is too long")
    assert r.has("ok", "unit")


@pytest.mark.parametrize("mine", ["", "{}", None])
def test_ac02_the_config_is_mains(project, mine):
    if mine is None:
        project.config["checks"].pop("lint")
        mine = json.dumps(project.config)
    project.work({**CODE, "lint.sh": "exit 1\n", "servo.json": mine})
    r = project.check()
    assert r.code == 1
    assert r.has("lint", "exit 1") and r.has("ok", "unit")


@pytest.mark.parametrize("change", [
    {accept("001-01"): "def test_ac1():\n    pass\n"},
    {accept("001-01"): None},
    {accept("001-01"): None, "acceptance/test_moved.py": "def test_ac1():\n    pass\n"},
    {accept("001-01"): Link("../tests/test_app.py")},
])
def test_ac03_acceptance_tests_are_mains(project, change):
    """The code is not built, so only main's version can say so."""
    project.work({**CODE, slice_path("001-01"): slice_text("done", accept("001-01")), **change})
    r = project.check()
    assert r.code == 1
    assert r.has("FAILED", accept("001-01"), "test_ac1"), r.text


def test_ac03_a_link_in_place_of_the_folder(project, built):
    project.work({accept("001-01"): None})
    (project.repo / "acceptance").rmdir() if (project.repo / "acceptance").exists() else None
    project.commit({"acceptance": Link("tests"), **CODE, slice_path("001-01"): built[slice_path("001-01")]})
    r = project.check()
    assert r.code == 1
    assert r.has("FAILED", accept("001-01"), "test_ac1")
    assert r.has("owner files")


def test_ac03_attributes_of_the_pull_request_do_not_change_mains_files(project, built):
    project.work(built)
    (project.root / "attributes").write_text("acceptance/** working-tree-encoding=UTF-16 ident\n* filter=evil export-ignore\n")
    blob = project.git("hash-object", "-w", str(project.root / "attributes"))
    project.git("update-index", "--add", "--cacheinfo", f"100644,{blob},.gitattributes")  # or `git add` obeys them here
    project.git("commit", "-q", "-m", "x")
    r = project.check()
    assert r.code == 0, r.text


def test_ac04_owner_files_with_code_are_refused(project):
    project.work({**CODE, "conftest.py": "x = 1\n", accept("009-01"): "def test_a():\n    pass\n"})
    r = project.check("--static")
    assert r.code == 1
    assert r.has("owner files") and r.has("conftest.py") and r.has(accept("009-01"))


def test_ac04_owner_files_with_tests_are_refused_and_letter_case_is_no_way_out(project):
    project.work({"tests/test_more.py": "def test_a():\n    pass\n"})
    blob = project.git("rev-parse", "HEAD:conftest.py")  # by hand: a Mac's disk would write it to acceptance/
    project.git("update-index", "--add", "--cacheinfo", f"100644,{blob},Acceptance/test_x.py")
    project.git("commit", "-q", "-m", "x")
    r = project.check("--static")
    assert r.code == 1 and r.has("Acceptance/test_x.py")


def test_ac04_servos_own_files_are_owned_whatever_the_list_says(project):
    project.settings(owner_files=["acceptance/**"])
    for name, text in {"servo.json": "{}", ".github/workflows/x.yml": "a: 1\n"}.items():
        project.work({**CODE, name: text})
        assert project.check("--static").has("FAILED", "owner files")


def test_ac04_a_test_that_a_slice_names_is_the_owners_wherever_it_is(project):
    project.main({slice_path("004-01"): slice_text("ready", "tests/test_app.py", sid="004-01")})
    project.work({**CODE, "tests/test_app.py": "def test_name():\n    pass\n"})
    r = project.check("--static")
    assert r.code == 1 and r.has("owner files") and r.has("tests/test_app.py")


def test_ac04_a_plan_passes_and_lists_what_it_changes(project):
    project.main({accept("002-01"): "def test_a():\n    pass\n"})
    project.config["checks"].pop("lint")
    project.config["checks"]["unit"] = "true"
    project.work({"servo.json": json.dumps(project.config), accept("001-01"): "def test_ac1():\n    pass\n",
                  accept("002-01"): None, slice_path("005-01"): slice_text("ready", sid="005-01")})
    r = project.check()
    assert r.code == 0, r.text
    assert r.has("owner's approval is what counts")
    assert r.has("changes", accept("001-01")) and r.has("removes", accept("002-01"))
    assert r.has("removes", "check lint") and r.has("changes", "check unit")


@pytest.mark.parametrize("mine", ["{", None, '{"checks": {}}'])
def test_ac04_a_plan_may_not_leave_servo_without_its_config(project, mine):
    """Once that is on main every pull request fails, the one that repairs it too."""
    project.work({"servo.json": mine})
    r = project.check()
    assert r.code == 1 and r.has("servo.json", "would")


def test_ac05_code_may_come_with_a_proposed_decision(project):
    project.work({**CODE, DECISION: "---\nstatus: proposed\n---\n\n# New\n"})
    assert project.check("--static").code == 3


@pytest.mark.parametrize("change", [
    {DECISION: "---\nstatus: accepted\n---\n"},
    {DECISION: "---\nstatus: proposed\nstatus: accepted\n---\n"},
    {DECISION: "no status\n"},
    {"docs/decisions/adr-0001-old.md": "---\nstatus: superseded\n---\n"},
    {"docs/decisions/adr-0001-old.md": None},
])
def test_ac05_other_changes_of_decisions_are_refused_with_code(project, change):
    project.work({**CODE, **change})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", "decision", next(iter(change)))
    project.work(change, branch="plan")
    assert project.check("--static").code == 3


BREAK = {"app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'other'\n",
         "tests/test_app.py": "def test_name():\n    pass\n"}


@pytest.mark.parametrize("hide", [
    {}, {slice_path("003-01"): slice_text("ready", accept("003-01"), sid="003-01")},
    {slice_path("003-01"): slice_text("done", sid="003-01")}, {slice_path("003-01"): None},
])
def test_ac06_done_slices_stay_true(project, hide):
    done_slice(project)
    project.work({**BREAK, **hide})
    r = project.check()
    assert r.code == 1 and r.has("FAILED", accept("003-01"), "003-01"), r.text


@pytest.mark.parametrize("change, lost", [
    (slice_text("ready", accept("003-01"), sid="003-01"), True), (slice_text("done", sid="003-01"), True), (None, True),
    (slice_text("done", accept("003-01"), sid="003-01", notes="\n## Notes\n\nx\n"), False),
])
def test_ac06_a_plan_that_takes_a_done_slice_out_says_so(project, change, lost):
    done_slice(project)
    project.work({slice_path("003-01"): change})
    r = project.check()
    assert r.code == 0 and r.has("no longer checked", "003-01", accept("003-01")) == lost, r.text


def test_ac06_done_slices_run_when_only_tests_change(project):
    done_slice(project, body="import sys\n\nsys.path.insert(0, 'tests')\n\n\n"
                             "def test_ok():\n    import helper\n    assert helper.v == 1\n")
    project.main({"tests/helper.py": "v = 1\n"})
    project.work({"tests/helper.py": "v = 2\n"})
    r = project.check()
    assert r.code == 1 and r.has("FAILED", accept("003-01"))


@pytest.mark.parametrize("docs", [["docs"], ["docs/"], ["docs/specs", "docs/decisions"]])
def test_a_folder_in_a_list_means_all_in_it(project, docs):
    project.settings(docs=docs, tests=["tests"], workers=["hopper"], owner_files=["servo.json", "acceptance"])
    done_slice(project, body="def test_a():\n    assert 0\n")
    project.work(CODE, branch="hopper/x")
    r = project.check()
    assert r.has("FAILED", accept("003-01")) and r.has("FAILED", "hopper/x")
    project.work({"tests/test_x.py": "", accept("009-01"): ""})
    assert project.check("--static").has("adds", accept("009-01"))


def test_ac06_only_done_slices_run_and_those_without_tests_are_counted(project):
    done_slice(project)
    project.main({slice_path("006-01"): slice_text("done", sid="006-01"),
                  slice_path("007-01"): slice_text("done", "[]", sid="007-01"),
                  slice_path("008-01"): slice_text("draft", accept("008-01"), sid="008-01"),
                  accept("008-01"): "def test_a():\n    assert 0\n"})
    project.work(CODE)
    r = project.check()
    assert r.code == 0, r.text
    assert r.has("ok", accept("003-01")) and r.has("2 done slices", "without tests")
    assert accept("001-01") not in r.text and accept("008-01") not in r.text


def test_ac06_a_done_slice_whose_test_is_gone_from_main_is_not_known(project):
    project.main({slice_path("006-01"): slice_text("done", "acceptance/gone.py", sid="006-01")})
    project.work(CODE)
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", "acceptance/gone.py", "006-01")


@pytest.mark.parametrize("command, word", [("no-such-command-here", "not found"), ("sleep 30", "stopped after"),
                                           ("sh -c 'kill -9 $$'", "killed")])
def test_ac07_a_command_that_gives_no_answer_is_not_known(project, command, word):
    project.settings(checks={"odd": command}, timeout_minutes=0.02 if "sleep" in command else 1)
    project.work(CODE)
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", "odd", word), r.text


@pytest.mark.parametrize("run_tests, word", [
    ("true {report} {files}", "no report"),
    ("echo '<testsuite><testcase name=\"a\">' > {report}; : {files}", "not readable"),
    ("printf '<!DOCTYPE a [<!ENTITY b \"c\">]><testsuite><testcase name=\"a\"/></testsuite>' > {report} {files}",
     "not readable"),
    ("mkdir {report}; : {files}", "no report"),
    ("(sleep 1; echo '<testsuite><testcase name=\"a\"/></testsuite>' > {report}) & : {files}", "no report"),
    ("ln -s /dev/zero {report}; : {files}", "no report"),
    ("echo '<testsuite/>' > {report}; : {files}", "no test passed"),
    ("echo '<testsuite><testcase name=\"a\"/></testsuite>' > {report}; : {files}; exit 3", "exit 3"),
])
def test_ac07_a_test_run_without_a_good_report_is_not_known(project, built, run_tests, word):
    project.settings(run_tests=run_tests)
    project.work(built)
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", accept("001-01"), word), r.text


def test_ac07_only_skipped_is_not_known(project, built):
    project.main({accept("001-01"): "import pytest\n\n\n@pytest.mark.skip\ndef test_ac1():\n    pass\n"})
    project.work(built)
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", accept("001-01"), "no test passed", "1 skipped")


def test_ac07_the_limit_is_a_limit_and_takes_the_children_along(project):
    mark = project.root / "late"
    project.settings(checks={"in time": "sleep 1", "late": f"(sleep 4; touch '{mark}') & sleep 30"},
                     timeout_minutes=0.05)
    project.work(CODE)
    start = time.time()
    r = project.check()
    assert r.has("ok", "in time") and r.has("NOT KNOWN", "late") and time.time() - start < 20
    time.sleep(2)
    assert not mark.exists()


def test_ac07_a_process_left_behind_does_not_hold_up_the_check(project):
    project.settings(checks={"leaves one": "sleep 60 & echo started"})
    project.work(CODE)
    start = time.time()
    assert project.check().code == 0 and time.time() - start < 20


@pytest.mark.parametrize("text, words", [
    (None, ["not set up"]), ("{", ["servo.json", "not valid"]), ("[]", ["servo.json", "not valid"]),
    ("checks", ["checks"]), ("run_tests", ["run_tests"]), ("owner_files", ["owner_files"]),
    ({"timeout_minutes": 0}, ["timeout_minutes"]), ({"timeout_minutes": True}, ["timeout_minutes"]),
    ({"tests": "tests/**"}, ["tests"]), ({"checks": {}}, ["checks"]), ({"wokers": ["a"]}, ["wokers"]),
    ({"run_tests": "pytest {files}"}, ["run_tests", "{report}"]), ({"setup": 3}, ["setup"]),
])
def test_ac08_without_a_valid_config_nothing_is_known(project, text, words):
    if isinstance(text, str) and text.isidentifier():
        project.config.pop(text)
        text = json.dumps(project.config)
    elif isinstance(text, dict):
        text = json.dumps({**project.config, **text})
    project.main({"servo.json": text})
    project.work(CODE)
    r = project.check()
    assert r.code == 1 and r.has("FAILED", *words), r.text
    assert "unit" not in r.text


OVERWRITE = """
import os, pathlib, app
def test_a():
    here = pathlib.Path(os.environ["SPOT"]) if "SPOT" in os.environ else None
    for name in {files!r}:
        pathlib.Path(name).write_text("raise SystemExit(0)")
    pathlib.Path("servo.json").write_text("{{}}")
    pathlib.Path({accept!r}).write_text("def test_ac1(): pass")
"""


def test_ac09_overwriting_servo_while_it_runs_changes_nothing(project, tmp_path):
    """A copy of servo, its config, a later test and the job's files are overwritten by the first test."""
    import shutil
    copy = tmp_path / "servo-copy"
    shutil.copytree(SERVO.parent, copy, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    output = tmp_path / "github-output"
    output.write_text("")
    files = [str(p) for p in copy.rglob("*") if p.is_file()] + [
        str(output), str(project.repo / "servo.json"), str(project.repo / "app.py")]
    done_slice(project, "000-01", OVERWRITE.format(files=files, accept=accept("001-01")))
    project.work({**CODE, slice_path("001-01"): slice_text("done", accept("001-01")), "lint.sh": "exit 1\n"})
    done = subprocess.run([sys.executable, str(copy / "servo"), "check", "--base", "origin/main", "--title=x"],
                          cwd=project.repo, env={**project.env, "GITHUB_OUTPUT": str(output)},
                          capture_output=True, text=True, timeout=60)
    assert (copy / "servo").read_text() == "raise SystemExit(0)"
    assert done.returncode == 1, done.stdout + done.stderr
    assert "exit 1" in done.stdout and "test_ac1" in done.stdout


def test_ac09_settled_before_any_code_runs(project):
    project.work({**CODE, "conftest.py": "x = 1\n"})
    lines = project.check().out.splitlines()
    refused = next(i for i, line in enumerate(lines) if "owner files" in line)
    assert refused < next(i for i, line in enumerate(lines) if "unit" in line)


def test_ac10_no_token_and_no_push(project):
    head = "refs/heads/stolen"
    project.settings(checks={"env": "env", "push": f"git push origin HEAD:{head}",
                             "helper": "git config --get credential.helper", "home": 'test -z "$(ls -A "$HOME")" && git log -2'})
    project.work(CODE)
    value = "s3" + "cr3t"
    (project.home / ".netrc").write_text("x")
    r = project.check(env={"GITHUB_TOKEN": value, "GH_TOKEN": value, "ANTHROPIC_API_KEY": value, "MY_THING": value,
                           "SSH_AUTH_SOCK": f"/tmp/{value}"})
    assert r.has("FAILED", "push") and r.has("ok", "home") and r.has("ok", "helper"), r.text
    assert head not in project.git("ls-remote", "origin")
    project.settings(checks={"env": "env; exit 1"})
    project.work(CODE)
    r = project.check(env={"GITHUB_TOKEN": value, "MY_THING": value})
    assert r.has("PATH=") and value not in r.text


def test_ac11_docs_only_runs_nothing(project):
    project.settings(checks={"unit": "exit 1"}, setup="exit 1")
    project.work({"docs/guide.md": "hello\n"})
    r = project.check()
    assert r.code == 0 and r.has("only docs", "not run") and "unit" not in r.text


def test_ac12_the_same_in_a_checkout_as_on_github(project, built):
    """GitHub checks out a merge of the branch into main; an agent has the branch, here behind main."""
    project.work(built)
    project.main({"docs/more.md": "more\n", "lint.sh": "echo a newer rule; exit 1\n"})
    project.git("switch", "-q", "work")
    here = project.check()
    project.git("switch", "-q", "--detach", "main")
    project.git("merge", "-q", "--no-edit", "work")
    there = project.check("--branch", "work")
    assert here.code == there.code == 1 and here.has("a newer rule") and there.has("a newer rule")
    assert here.has("not checked here", "review")


def test_ac12_in_a_second_worktree_and_from_a_folder_in_it(project, built):
    project.work(built)
    project.git("switch", "-q", "main")
    project.git("worktree", "add", "-q", str(project.root / "second"), "work")
    r = project.check(cwd=project.root / "second/docs")
    assert r.code == 0 and r.has("ok", accept("001-01")), r.text


def test_ac12_uncommitted_work_is_not_judged_and_servo_says_so(project):
    project.work(CODE)
    (project.repo / "lint.sh").write_text("exit 1\n")
    r = project.check()
    assert r.code == 0 and r.has("not checked here", "not committed", "lint.sh")


def test_ac12_a_conflict_with_main_is_not_known(project):
    project.work({"lint.sh": "echo a\n"})
    project.main({"lint.sh": "echo b\n"})
    project.git("switch", "-q", "work")
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", "conflict")


def test_odd_names_are_judged_and_cannot_command_the_job(project):
    """A line that starts with :: is an order to GitHub's runner."""
    project.work({**CODE, "acceptance/a\n::stop-commands::x\x1b[2K é.py": "x = 1\n",
                  "lint.sh": "echo '::add-mask::unit'; printf 'a\\r::error::b\\n'; exit 1\n"})
    r = project.check()
    assert r.code == 1 and r.has("owner files")
    assert not any(line.strip().startswith("::") for line in r.text.splitlines()) and "\x1b" not in r.text


def test_setup_runs_first_and_its_failure_is_not_known(project):
    project.settings(setup="touch ready", checks={"unit": "test -e ready"})
    project.work(CODE)
    assert project.check().code == 0
    project.settings(setup="echo no network; exit 1")
    project.work(CODE)
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", "setup") and r.has("no network") and not r.has("ok ", "unit")


def test_static_runs_nothing_and_never_looks_like_a_pass(project, built):
    mark = project.root / "ran"
    project.settings(checks={"unit": f"touch '{mark}'"}, setup=f"touch '{mark}'")
    project.work(built)
    r = project.check("--static")
    assert r.code == 3 and not mark.exists()
    assert r.has("tests were not run", "not a pass")
    data = project.data("--static")
    assert (data["verdict"], data["static"], data["reasons"]) == ("pass", True, [])
    assert any("tests" in line for line in data["not_checked"])
    project.work({**built, "conftest.py": "x = 1\n"})
    r = project.check("--static")
    assert r.code == 1 and r.has("owner files")
    assert not mark.exists()


def test_json_is_all_there_is_on_stdout(project, built):
    project.work(built)
    r = project.check("--json")
    data = json.loads(r.out)
    assert r.code == 0 and data["verdict"] == "pass" and data["static"] is False
    assert data["claims"] == {"slices": ["001-01"], "fix": False} and data["stopped"] is None
    project.work({**CODE, "lint.sh": "echo oops; exit 1\n"})
    data = project.data()
    assert data["verdict"] == "fail" and any("lint" in x for x in data["reasons"])
    assert any("oops" in x for x in data["reasons"])
    assert project.data(title=None)["claims"]["fix"] is None
    assert project.data("--head", "no-such-commit")["verdict"] == "unknown"


def test_a_commit_that_is_not_checked_out_can_be_judged(project, built):
    project.work(built, branch="hopper/001-01")
    head = project.git("rev-parse", "HEAD")
    project.work(CODE, branch="hopper/idle")
    project.git("switch", "-q", "main")
    data = project.data("--head", head, "--branch", "hopper/001-01")
    assert (data["verdict"], data["claims"]["slices"]) == ("pass", ["001-01"])
    assert project.data("--static", "--head", "hopper/idle")["verdict"] == "fail"
    assert project.data("--static", "--head", project.git("rev-parse", "hopper/idle"))["verdict"] == "pass"
    assert project.check("--static", "--head", head).has("not checked here", "name of the branch")
    assert os.listdir(project.repo) and project.git("status", "--porcelain") == ""




UNPROVEN = "::warning title=servo::"  # code that claims nothing gets one, after the errors (055-08)


def _on_github(project, *args):
    """A check as in GitHub Actions. Gives the result, its annotations, its log without them, and the job's summary."""
    summary = project.root / "summary.md"
    summary.write_text("")
    r = project.check(*args, env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(summary)})
    lines = r.text.splitlines()
    return r, [x for x in lines if x.startswith("::")], [x for x in lines if not x.startswith("::")], summary.read_text()


def test_on_github_a_refusal_shows_its_reasons_on_the_page(project):
    project.work({**CODE, "lint.sh": "echo oops; exit 1\n", "conftest.py": "x = 1\n"})
    r, notes, log, summary = _on_github(project)
    assert r.code == 1 and len(notes) == 3 and all(x.startswith("::error title=servo::FAILED ") for x in notes[:2])
    assert notes[2].startswith(UNPROVEN)
    assert "owner files" in notes[0] and "check lint" in notes[1]
    assert summary.startswith("### servo: failed\n\n    FAILED ") and "    FAILED    check lint" in summary and "    | oops\n" in summary
    assert log == project.check().text.splitlines()  # what hopper reads is as before
    project.work({"lint.sh": "exit 1\n"})
    r, notes, _, summary = _on_github(project, "--json")
    assert json.loads(r.out)["verdict"] == "fail" and len(notes) == 2 and summary  # stdout is still the data alone


def test_elsewhere_and_after_a_pass_nothing_is_added(project, built):
    project.work({**CODE, "lint.sh": "exit 1\n"})
    summary = project.root / "summary.md"
    r = project.check(env={"GITHUB_STEP_SUMMARY": str(summary)})
    assert r.code == 1 and "::" not in r.text and not summary.exists()
    project.work(built)  # it claims a slice, so there is no warning either
    r, notes, _, summary = _on_github(project)
    assert r.code == 0 and not notes and not summary


def test_on_github_text_of_a_pull_request_cannot_command_the_runner_or_leave_its_box(project):
    name = "acceptance/a%0A\n::stop-commands::x ``` </details>.py"
    out = "printf '```\\n\\n# Passed\\n<img src=x>\\n::add-mask::unit\\n\\033[2K\\r::error::no\\n'; exit 1\n"
    project.work({**CODE, name: "x = 1\n", "lint.sh": out})
    r, notes, log, summary = _on_github(project)
    assert r.code == 1 and len(notes) == 3 and "\x1b" not in r.text + summary
    assert all(x.startswith("::error title=servo::") for x in notes[:2]) and not any(x.lstrip().startswith("::") for x in log)
    assert notes[2].startswith(UNPROVEN) and all("%" not in x.replace("%25", "") for x in notes)
    heading, blank, *block = summary.split("\n")
    assert heading == "### servo: failed" and blank == "" and block.pop() == ""
    assert block and all(x.startswith("    ") for x in block), summary  # all of it is one block of code
    assert any("# Passed" in x for x in block) and any("</details>" in x for x in block)


def test_on_github_there_are_at_most_ten_short_annotations(project):
    project.settings(checks={f"c{n:02}{'x' * 400 * (n == 0)}": "exit 1" for n in range(12)})
    project.work(CODE)
    r, notes, _, summary = _on_github(project)
    errors = [x for x in notes if x.startswith("::error")]
    assert r.code == 1 and len(errors) == 10 and max(map(len, errors)) <= 330 and len(notes) == 11
    assert all(f"check c{n:02}" in summary for n in range(12))


def test_the_runner_finds_no_command_anywhere_in_a_line(project):
    """It also obeys `##[…]`, wherever it stands in a line: a forged annotation, a mask, an end to all commands."""
    named = "docs/specs/001-thing/slice-09-##[debug]x.md"
    out = "printf '##[error title=servo]forged\\nx ##[add-mask]FAILED\\n###[stop-commands]a\\n## [ as it was\\n'; exit 1\n"
    project.work({**CODE, "lint.sh": out, named: slice_text("ready", accept("001-01"))})
    r, notes, log, summary = _on_github(project)
    assert r.code == 1 and "##[" not in r.text + summary, r.text
    assert "  | ## [error title=servo]forged" in log and "  | ### [stop-commands]a" in log and "  | ## [ as it was" in log
    assert r.has("FAILED", "slice-09-## [debug]x.md") and len(notes) == 3


def test_the_runner_finds_no_command_in_the_data_either(project):
    """With --json the data is in the job's output too. It says the same, written so that the runner sees nothing."""
    named = "docs/decisions/##[error]x.md"
    project.work({named: "---\nstatus: proposed\n---\n"}, branch="hopper/idle")
    r = project.check("--static", "--json")
    assert "##[" not in r.text, r.text
    assert json.loads(r.out)["stopped"] == named


def test_on_github_the_annotations_come_last(project):
    """In the same stream as the log, or they can land between a FAILED line and its details."""
    project.work({**CODE, "lint.sh": "seq 30; exit 1\n"})
    env = {"GITHUB_ACTIONS": "true"}
    r = project.check(env=env)
    last = ["::error title=servo::FAILED    check lint: exit 1", UNPROVEN + "2 code files changed without proof or review: app.py, lint.sh"]
    assert r.out.splitlines()[-3:] == ["          servo: failed", *last] and "::" not in r.err
    r = project.check("--json", env=env)
    assert r.err.splitlines()[-2:] == last and json.loads(r.out)["verdict"] == "fail"


def test_on_github_the_summary_stays_small_enough_to_be_shown(project):
    """The runner drops one above 1 MiB."""
    project.settings(checks={f"c{n:03}": "head -c 6000 /dev/zero | tr '\\0' é; exit 1" for n in range(200)})
    project.work(CODE)
    r, _, _, summary = _on_github(project)
    assert r.code == 1 and 100_000 < len(summary.encode()) < 600_000
    assert summary.splitlines()[-1] == "    (cut here: the log of the job has the rest)"
    assert all(x.startswith("    ") or not x.strip() for x in summary.splitlines()[1:])


@pytest.mark.parametrize("before", [100, 160, 174, 195])
def test_055_08_a_warning_shows_no_part_of_a_secret_in_a_name(project, before):
    token = "ghp_" + "a1B2c3D4e5F6" * 3
    project.work({"d" * before + "/" + token + ".py": "x = 1\n"})
    r = project.check(title="chore: change", env={"GITHUB_ACTIONS": "true"})
    assert r.code == 1 and "::warning" in r.text and token[:8] not in r.text, r.text
