"""Spec 055, slice 02: a slice or a bug fix is proven. One test or more per criterion."""

import pytest
from servo_helper import BUILT, PYTEST, Link, accept, slice_path, slice_text

ONE = slice_path("001-01")
DECISION = "docs/decisions/adr-0063-new.md"
PROPOSED = {DECISION: "---\nstatus: proposed\n---\n\n# New\n"}
CODE = {"app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'app'\n\n\nmore = 1\n"}
RED = {"tests/test_limit.py": "import app\n\n\ndef test_limit():\n    assert app.limit() == 10\n"}
FIXED = {"app.py": BUILT}


def done(text=None):
    return {ONE: text or slice_text("done", accept("001-01"))}


def test_ac01_a_claimed_slice_has_to_pass_its_tests(project, built):
    project.work(built)
    r = project.check()
    assert r.code == 0 and r.has("claims", "001-01") and r.has("ok", accept("001-01")), r.text
    project.work({**CODE, **done()})
    assert project.check().has("FAILED", accept("001-01"), "test_ac1")


def test_ac01_also_when_only_the_status_changed(project):
    project.work(done())
    r = project.check()
    assert r.code == 1 and r.has("FAILED", accept("001-01")) and "unit" not in r.text


def test_ac01_a_second_status_line_does_not_hide_the_claim(project):
    text = slice_text("done", accept("001-01")).replace("status: done", "status: done\nstatus: ready")
    project.work({ONE: text})
    r = project.check()
    assert r.code == 1 and r.has("claims", "001-01") and r.has("FAILED", accept("001-01"))


def test_ac01_a_link_in_place_of_a_slice_is_refused(project):
    project.work({ONE: Link("../elsewhere.md"), "docs/specs/elsewhere.md": slice_text("done")})
    r = project.check()
    assert r.code == 1 and r.has("FAILED", ONE)


@pytest.mark.parametrize("on_main, why", [
    ({ONE: None}, "missing"), ({ONE: slice_text("draft", accept("001-01"))}, "draft"),
    ({ONE: slice_text("ready")}, "no `tests:`"), ({ONE: slice_text("ready", "[]")}, "no `tests:`"),
    ({ONE: slice_text("ready", "acceptance/other.py")}, "acceptance/other.py"),
    ({ONE: slice_text("ready", f"[{accept('001-01')}, ../x.py]")}, "../x.py"),
    ({ONE: slice_text("ready", "acceptance")}, "acceptance"),
])
def test_ac02_the_plan_has_to_be_on_main_first(project, built, on_main, why):
    project.main(on_main)
    project.work(built)
    r = project.check()
    assert r.code == 1 and r.has("FAILED", "001-01", why, "merge the plan first"), r.text


def test_ac02_the_test_may_not_come_with_the_claim(project, built):
    project.main({accept("001-01"): None})
    project.work({**built, accept("001-01"): "def test_a():\n    pass\n"})
    r = project.check()
    assert r.code == 1 and r.has(accept("001-01"), "merge the plan first")


def test_ac03_nothing_was_left_to_build(project, built):
    project.main(FIXED)
    project.work(done())
    r = project.check()
    assert r.code == 0 and r.has("001-01", "nothing was left to build")
    project.work({**done(), "app.py": BUILT + "\n\nmore = 1\n"})
    r = project.check()
    assert r.code == 0 and r.has("001-01", "nothing was left to build")
    project.main({"app.py": CODE["app.py"]})
    project.work(built)
    assert "nothing was left" not in project.check().text


@pytest.mark.parametrize("text, good", [
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\n- Found it.\n### More\n1. x\n"), True),
    (slice_text("done", accept("001-01"), limit=20), False),
    (slice_text("done", accept("001-01")).replace("2. It", "## Notes\n\n2. It"), False),
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\nx\n\n## Scope\n\nAll.\n"), False),
    (slice_text("done", accept("009-01")), False),
    (slice_text("done", accept("001-01")).replace("---\n", "---\nneeds: 1\n", 1), False),
])
def test_ac04_only_status_and_notes_may_change(project, built, text, good):
    project.work({**built, ONE: text})
    r = project.check()
    assert r.code == (0 if good else 1), r.text
    assert good or r.has("FAILED", "001-01", "status", "Notes")


@pytest.mark.parametrize("change", [
    {ONE: slice_text("ready", accept("001-01"), notes="\n## Notes\n\nhm\n")}, {ONE: None},
    {slice_path("002-01"): slice_text("draft", sid="002-01")},
])
def test_ac04_a_slice_that_is_not_claimed_may_not_change_with_code(project, change):
    project.work({**CODE, **change})
    r = project.check()
    assert r.code == 1 and r.has("FAILED", next(iter(change)), "not claimed")
    project.work(change)
    assert project.check().code == 0


@pytest.mark.parametrize("title", ["fix: the limit", "fix(money): the limit", "Fix the limit", "fix!: limit"])
def test_ac05_a_fix_is_proven_by_a_test_that_failed(project, title):
    project.work({**FIXED, **RED})
    r = project.check(title=title)
    assert r.code == 0 and r.has("claims", "bug fix"), r.text
    assert r.has("ok", "tests/test_limit.py", "test_limit", "fails on main")


@pytest.mark.parametrize("title", ["fixture: a limit", "fixes", "chore: fix the limit"])
def test_ac05_other_titles_claim_nothing(project, title):
    project.work(FIXED)
    r = project.check(title=title)
    assert r.code == 0 and r.has("nothing claimed")


@pytest.mark.parametrize("tests, why", [
    ({}, "no test is added"),
    ({"tests/test_app.py": None}, "no test is added"),
    ({"tests/test_limit.py": "def test_limit():\n    assert 1\n"}, "passes on main"),
    ({"tests/test_limit.py": "def test_limit():\n    assert 0\n"}, "with the fix"),
    ({"tests/test_limit.py": "import app\n\n\ndef test_a():\n    assert app.limit() == 10\n\n\n"
                             "def test_b():\n    assert app.limit() == 5\n"}, None),
])
def test_ac05_what_is_no_proof(project, tests, why):
    project.settings(checks={"lint": "true"})
    project.work({**FIXED, **tests})
    r = project.check(title="fix: the limit")
    if why:
        assert r.code == 1 and r.has("FAILED", "bug fix") and r.has(why), r.text
    else:
        assert r.code == 0, r.text


def test_ac05_a_helper_among_the_tests_comes_along(project):
    project.work({**FIXED, "tests/conftest.py": "import pytest\n\n\n@pytest.fixture\ndef ten():\n    return 10\n",
                  "tests/data.json": "{}",
                  "tests/test_limit.py": "import app\n\n\ndef test_limit(ten):\n    assert app.limit() == ten\n"})
    r = project.check(title="fix: the limit")
    assert r.code == 0, r.text


@pytest.mark.parametrize("test, app, why", [
    ("from app import extra\n\n\ndef test_a():\n    assert extra\n", BUILT + "\n\nextra = 1\n", "error"),
    ("import time\nimport app\n\n\ndef test_a():\n    time.sleep(0 if app.limit() == 10 else 60)\n", BUILT, "stopped"),
    ("import pytest\nimport app\n\n\n@pytest.mark.skipif(app.limit() == 5, reason='x')\n"
     "def test_a():\n    pass\n", BUILT, "no test"),
    ("import os\nimport app\n\n\ndef test_a():\n    if app.limit() == 5:\n        os._exit(1)\n", BUILT, "no report"),
])
def test_ac06_it_has_to_fail_as_a_test(project, test, app, why):
    project.settings(timeout_minutes=0.07, checks={"lint": "true"})
    project.work({"app.py": app, "tests/test_limit.py": test})
    r = project.check(title="fix: the limit")
    assert r.code == 1 and r.has("FAILED", "bug fix is not proven"), r.text
    assert r.has("tests/test_limit.py", why, "main's code"), r.text


def test_ac07_two_slices_both_have_to_be_proven(project, built):
    project.main({slice_path("002-01"): slice_text("ready", accept("002-01"), sid="002-01"),
                  accept("002-01"): "import app\n\n\ndef test_ac1():\n    assert app.name() == 'new'\n"})
    both = {**built, slice_path("002-01"): slice_text("done", accept("002-01"), sid="002-01")}
    project.work(both)
    r = project.check()
    assert r.code == 1 and r.has("ok", accept("001-01")) and r.has("FAILED", accept("002-01"))
    project.settings(checks={"lint": "true"})
    project.work({**both, "app.py": BUILT.replace("'app'", "'new'")})
    r = project.check()
    assert r.code == 0 and project.data()["claims"]["slices"] == ["001-01", "002-01"], r.text


def test_ac07_two_projects_may_use_the_same_id(project, built):
    other = "docs/two/specs/001-more/slice-01-x.md"
    project.main({other: slice_text("ready", accept("002-01")),
                  accept("002-01"): "import app\n\n\ndef test_ac1():\n    assert app.name() == 'new'\n"})
    project.work({**built, other: slice_text("done", accept("002-01"))})
    r = project.check()
    assert r.code == 1 and r.has("ok", accept("001-01")) and r.has("FAILED", accept("002-01"))


def test_ac08_nothing_claimed_passes(project):
    project.work(CODE)
    r = project.check()
    assert r.code == 0 and r.has("nothing claimed")


def test_ac09_a_worker_has_to_claim_one_thing(project, built):
    project.work(CODE, branch="hopper/001-01")
    r = project.check()
    assert r.code == 1 and r.has("FAILED", "hopper/001-01", "claim")
    project.work(built, branch="hopper/001-01")
    assert project.check().code == 0
    project.work({**FIXED, **RED}, branch="hopper/bug")
    assert project.check(title="fix: the limit").code == 0
    project.main({slice_path("002-01"): slice_text("ready", accept("001-01"), sid="002-01")})
    project.work({**built, slice_path("002-01"): slice_text("done", accept("001-01"), sid="002-01")},
                 branch="hopper/001-01")
    r = project.check()
    assert r.code == 1 and r.has("FAILED", "hopper/001-01", "2 slices")


def test_ac09_a_worker_may_stop_at_a_decision(project):
    project.work(PROPOSED, branch="hopper/001-01")
    r = project.check()
    assert r.code == 0 and r.has("stopped: 0063 is proposed")
    assert project.data()["stopped"] == "0063"
    project.work(PROPOSED)
    assert project.data()["stopped"] is None


@pytest.mark.parametrize("more", [
    CODE, {"docs/decisions/adr-0001-old.md": "---\nstatus: superseded\n---\n"}, {accept("001-01"): "x = 1\n"},
    {ONE: slice_text("ready", accept("001-01"), limit=20)}, {DECISION: "---\nstatus: accepted\n---\n"},
])
def test_ac09_stopping_is_no_way_around_the_owner(project, more):
    project.work({**PROPOSED, **more}, branch="hopper/001-01")
    assert project.check().code == 1


def test_ac10_a_fix_without_code_needs_no_proof(project):
    project.work({"tests/test_app.py": "def test_name():\n    pass\n"})
    r = project.check(title="fix: a flaky test")
    assert r.code == 0 and r.has("nothing claimed")


def test_ac11_the_title_decides_and_the_workflow_runs_when_it_changes(project):
    project.work(FIXED)
    assert project.check(title="chore: limit").code == 0
    assert project.check(title="fix: limit").code == 1
    from servo_helper import SERVO
    guide = (SERVO.parent / "README.md").read_text()
    assert "types: [opened, synchronize, reopened, edited]" in guide


def test_ac12_without_a_title_servo_says_that_it_cannot_tell(project):
    project.work({**FIXED})
    r = project.check(title=None)
    assert r.code == 0 and r.has("not checked here", "title", "fix")
    project.work({**FIXED}, branch="hopper/001-01")
    r = project.check(title=None)
    assert r.code == 0 and r.has("not checked here", "hopper/001-01", "title")
    project.work({"docs/a.md": "x\n"}, branch="hopper/001-01")
    assert project.check(title=None).code == 1


@pytest.mark.parametrize("report, fails", [
    # unittest-xml-reporting, jest-junit, surefire, gotestsum, node --test: the same three words
    ('<testsuites><testsuite name="a.B"><testcase classname="a.B" name="t"><failure type="AssertionError"/>'
     '</testcase></testsuite></testsuites>', "t"),
    ('<testsuite><testcase name="t"/><error message="could not load"/></testsuite>', "outside"),
    ('<testsuite><testcase name="t"><properties/><error/></testcase></testsuite>', "t"),
])
def test_reports_of_other_runners(project, built, report, fails):
    project.settings(run_tests=f"echo '{report}' > {{report}}; : {{files}}")
    project.work(built)
    r = project.check()
    assert r.code == 1 and r.has("FAILED", accept("001-01"), fails), r.text


def test_a_name_with_spaces_and_quotes_is_one_file(project, built):
    odd = "acceptance/test it's $(touch x).py"
    project.main({ONE: slice_text("ready", odd), odd: "import app\n\n\ndef test_a():\n    assert app.limit() == 10\n"})
    project.settings(run_tests=f"{PYTEST} --import-mode=importlib --junitxml={{report}} {{files}}")
    project.work({**FIXED, ONE: slice_text("done", odd)})
    r = project.check()
    assert r.code == 0, r.text
