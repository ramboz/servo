"""Spec 055, slice 02: a slice or a bug fix is proven. One test or more per criterion."""

import sys

import pytest
from servo_helper import BUILT, PYTEST, Link, accept, slice_path, slice_text

ONE = slice_path("001-01")
DECISION = "docs/decisions/adr-0063-new.md"
PROPOSED = {DECISION: "---\nstatus: proposed\n---\n\n# New\n"}
CODE = {"app.py": "def limit():\n    return 5\n\n\ndef name():\n    return 'app'\n\n\nmore = 1\n"}
RED = {"tests/test_limit.py": "import app\n\n\ndef test_limit():\n    assert app.limit() == 10\n"}
FIXED = {"app.py": BUILT}


RUNNER = """import os, sys
name, report, file = sys.argv[1:]
inside = "" if os.path.exists("extra.py") else "<failure/>"
if not inside and "named" in open(file).read():
    name = "works"
name = name.replace("[folder]", os.getcwd()).replace("[file]", file)
open(report, "w").write(f'<testsuite><testcase name="{name}" classname="test">{inside}</testcase></testsuite>')
"""


TWINS = """import os, sys
cases = ["", ""] if os.path.exists("extra.py") else sys.argv[1].split(",")
open(sys.argv[2], "w").write("<testsuite>" + "".join(
    f'<testcase name="works" classname="test">{x and f"<{x}/>"}</testcase>' for x in cases) + "</testsuite>")
"""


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
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", "001-01", why, "merge the plan first"), r.text


BOM = "\ufeff"


def test_ac01_a_claim_is_seen_through_a_byte_order_mark(project):
    project.work({ONE: BOM + slice_text("done", accept("001-01"))})
    assert project.data("--static")["claims"]["slices"] == ["001-01"]
    project.main({ONE: BOM + slice_text("ready", accept("001-01"))})
    project.work({**FIXED, ONE: slice_text("done", accept("001-01"))})
    assert project.check().code == 0
    project.work({ONE: slice_text("ready", accept("001-01")).replace("ready\n", "ready\nx: 1\rstatus: done\n", 1)})
    assert project.data("--static")["claims"]["slices"] == ["001-01"], "jig reads a lone CR as the end of a line"


@pytest.mark.parametrize("path, text", [
    ("docs/specs/002-more/slice-01.md", slice_text("done")), ("docs/specs/002-more/Slice-01-x.md", slice_text("done")),
    ("docs/specs/002-more/slice-01-x.md", slice_text("finished")), ("docs/specs/002-more/slice-01-x.md", "# No status\n"),
    ("docs/specs/002-more/slice-01-x.md", slice_text("done").replace("---\n\n#", "\n#")),
    ("docs/specs/002-more", Link("../elsewhere")), ("docs/two/specs", Link("../../elsewhere")),
])
def test_ac01_what_looks_like_a_slice_and_is_not_readable_is_said(project, path, text):
    project.work({path: text})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", path, "read as a slice"), r.text
    project.main({path: text})
    project.work(CODE)
    r = project.check("--static")
    assert r.code == 3 and r.has(path, "read as a slice"), r.text


@pytest.mark.parametrize("path", ["docs/reference/slice.md", "docs/specs/002-more/slice-template.md", "docs/a/slices-2.md"])
def test_ac01_a_page_about_slices_is_none(project, path):
    project.work({path: "# Slices\n"})
    r = project.check("--static")
    assert r.code == 3 and "as a slice" not in r.text


def test_ac01_many_unreadable_slices_make_one_short_line(project):
    project.main({f"docs/specs/002-more/slice-{i:02}-x.md": "# Old\n" for i in range(40)})
    project.work(CODE)
    r = project.check("--static")
    line = next(x for x in r.text.splitlines() if "as a slice" in x)
    assert r.code == 3 and "40" in line and "slice-00-x.md" in line and "missing" in line and len(line) < 400


def test_ac01_a_slice_that_cannot_be_read_can_not_be_set_to_done(project):
    odd = "docs/specs/002-more/Slice-01-a.md"
    project.main({odd: slice_text("ready", accept("001-01"))})
    for more in FIXED, {}:
        project.work({**more, odd: slice_text("done", accept("001-01"))})
        r = project.check("--static")
        assert r.code == 1 and r.has("FAILED", odd, "read as a slice"), r.text
    project.work({**CODE, odd: slice_text("ready", accept("001-01"), limit=20)})
    assert project.check("--static").has("FAILED", odd)
    project.work({odd: slice_text("ready", accept("001-01"), limit=20)})
    assert project.check("--static").code == 3


def test_ac02_the_same_number_in_another_spec_is_no_plan(project, built):
    project.main(built)
    new = "docs/specs/001-other/slice-01-x.md"
    project.work({**CODE, new: slice_text("done", accept("001-01"))})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", "001-01", "missing on main", "merge the plan first"), r.text


def test_ac02_a_done_spec_may_be_renamed(project, built):
    project.main(built)
    project.work({ONE: None, "docs/specs/001-other/slice-01-part.md": built[ONE]})
    r = project.check()
    assert r.code == 0 and r.has("nothing claimed") and "no longer checked" not in r.text, r.text
    project.main({ONE: slice_text("ready", accept("001-01"))})
    project.work({ONE: None, "docs/specs/001-other/slice-01-part.md": built[ONE]})
    assert project.data("--static")["claims"]["slices"] == ["001-01"], "ready when it moved: this is a claim"


def test_ac01_a_link_in_place_of_the_slices_folder_is_refused(project):
    project.work({ONE: None})
    project.commit({"docs/specs/001-thing": Link("../x"), "docs/x/slice-01-part.md": slice_text("done", accept("001-01"))})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", "docs/specs/001-thing", "read as a slice")


def test_ac01_a_claim_counts_also_when_the_slices_are_owner_files(project, built):
    project.settings(owner_files=[*project.config["owner_files"], "docs/specs/**"])
    project.work(done())
    r = project.check()
    assert r.code == 1 and r.has("claims", "001-01") and r.has("FAILED", accept("001-01")), r.text
    project.work(built)
    r = project.check()
    assert r.code == 0 and "a plan" not in r.text, r.text
    project.work({"tests/test_x.py": "", ONE: slice_text("ready", accept("001-01"), limit=20)})
    assert project.check("--static").has("changes", ONE)


def test_ac01_a_done_slice_that_gets_a_note_claims_nothing(project, built):
    project.main(built)
    project.work({ONE: slice_text("done", accept("001-01"), notes="\n## Notes\n\nx\n")})
    r = project.check()
    assert r.code == 0 and r.has("nothing claimed")


def test_ac02_the_test_may_not_come_with_the_claim(project, built):
    project.main({accept("001-01"): None})
    project.work({**built, accept("001-01"): "def test_a():\n    pass\n"})
    r = project.check("--static")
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


def test_ac03_main_without_what_setup_needs_does_not_hold_up_a_slice(project, built):
    """The slice brings a file that `setup` reads, so nothing can run on main's code. For a slice nothing has to."""
    project.settings(setup="test -f requirements.txt")
    project.work({**built, "requirements.txt": "x\n"})
    r = project.check()
    assert r.code == 0 and r.has("main's code", "setup") and "nothing was left" not in r.text, r.text
    project.work({**FIXED, **RED, "requirements.txt": "x\n"})
    r = project.check(title="fix: the limit")
    assert r.code == 2 and r.has("NOT KNOWN", "setup", "main's code"), r.text


@pytest.mark.parametrize("text, good", [
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\n```sh\n# prints 10\npython3 app.py\n```\n~~~\n## x\n~~~\n"), True),
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\n```\nx\n````\n\n## Scope\n\nAll.\n"), False),
    (slice_text("done", accept("001-01"), notes="```\n## Notes\n```\n3. More.\n"), False),
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\n- Found it.\n### More\n1. x\n"), True),
    (slice_text("done", accept("001-01"), limit=20), False),
    (slice_text("done", accept("001-01")).replace("2. It", "## Notes\n\n2. It"), False),
    (slice_text("done", accept("001-01"), notes="\n## Notes\n\nx\n\n## Scope\n\nAll.\n"), False),
    (slice_text("done", accept("009-01")), False),
    (slice_text("done", accept("001-01")).replace("---\n", "---\nneeds: 1\n", 1), False),
])
def test_ac04_only_status_and_notes_may_change(project, built, text, good):
    project.work({**built, ONE: text})
    r = project.check("--static")
    assert r.code == (3 if good else 1), r.text
    assert good or r.has("FAILED", "001-01", "status", "Notes")


@pytest.mark.parametrize("change", [
    {ONE: slice_text("ready", accept("001-01"), notes="\n## Notes\n\nhm\n")}, {ONE: None},
    {slice_path("002-01"): slice_text("draft", sid="002-01")},
])
def test_ac04_a_slice_that_is_not_claimed_may_not_change_with_code(project, change):
    project.work({**CODE, **change})
    r = project.check("--static")
    assert r.code == 1 and r.has("FAILED", next(iter(change)), "not claimed")
    project.work(change)
    assert project.check("--static").code == 3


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


def test_ac06_an_error_is_no_proof_even_if_the_test_passes_with_the_fix(project):
    project.settings(checks={"lint": "true"})
    project.work({"app.py": BUILT + "\n\nten = 10\n", "tests/test_limit.py":
                  "import pytest\nimport app\n\n\n@pytest.fixture\ndef ten():\n    return app.ten\n\n\n"
                  "def test_limit(ten):\n    assert app.limit() == ten\n"})
    r = project.check(title="fix: the limit")
    assert r.code == 1 and r.has("tests/test_limit.py", "an error on main's code"), r.text


@pytest.mark.parametrize("name", ["[file]", "[folder]/[file]", "./[file]"])
def test_ac06_a_case_that_is_the_file_itself_is_no_test(project, built, name):
    """Node's runner reports a file without tests, and one that can't be loaded, as a test with the file's name."""
    write = f'"{sys.executable}" runner.py "{name}" {{report}} {{files}}'
    project.settings(checks={"lint": "true"}, run_tests=write)
    project.main({"runner.py": RUNNER})
    project.work({"extra.py": "", "tests/helper.py": "import extra\n"})
    r = project.check(title="fix: the limit")
    assert r.code == 1 and r.has("tests/helper.py", "no test passes with the fix"), r.text
    project.work({"extra.py": "", "tests/helper.py": "import extra  # named\n"})
    r = project.check(title="fix: the limit")
    assert r.code == 1 and r.has("tests/helper.py", "an error on main's code"), r.text
    project.work({**built, "extra.py": ""})
    r = project.check()
    assert r.code == 2 and r.has("NOT KNOWN", accept("001-01"), "no test passed"), r.text
    project.work(built)
    assert project.check().has("FAILED", accept("001-01"))


@pytest.mark.parametrize("on_main, good", [
    (",failure", True), ("failure,", True), (",error", False), ("error,failure", False), (",skipped", False), (",", False)])
def test_ac06_two_tests_of_one_name_are_judged_together(project, on_main, good):
    """Node's report doesn't say in which `describe` a test is."""
    project.settings(checks={"lint": "true"}, run_tests=f'"{sys.executable}" twins.py "{on_main}" {{report}} {{files}}')
    project.main({"twins.py": TWINS})
    project.work({"extra.py": "", "tests/x.js": ""})
    r = project.check(title="fix: the limit")
    assert r.code == (0 if good else 1) and r.has("ok" if good else "FAILED", "works" if good else "not proven"), r.text


def test_ac07_a_claimed_slice_titled_fix_has_to_prove_both(project, built):
    project.work(built, branch="hopper/001-01")
    r = project.check(title="fix: the limit")
    assert r.code == 1 and r.has("ok", accept("001-01")) and r.has("FAILED", "bug fix is not proven")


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
    r = project.check("--static")
    assert r.code == 3 and r.has("stopped: 0063 is proposed")
    assert project.data("--static")["stopped"] == "0063"
    project.work(PROPOSED)
    assert project.data("--static")["stopped"] is None


@pytest.mark.parametrize("more", [
    CODE, {"tests/test_app.py": "def test_x():\n    pass\n"}, {"docs/decisions/adr-0001-old.md": "---\nstatus: superseded\n---\n"},
    {accept("001-01"): "x = 1\n"},
    {ONE: slice_text("ready", accept("001-01"), limit=20)}, {DECISION: "---\nstatus: accepted\n---\n"},
])
def test_ac09_stopping_is_no_way_around_the_owner(project, more):
    project.work({**PROPOSED, **more}, branch="hopper/001-01")
    assert project.check("--static").code == 1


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


def test_ac01_a_claim_with_no_code_changed_is_said_to_be_one(project, built):
    project.work(done())
    r = project.check("--static")
    assert r.has("claims", "001-01", "no code was changed"), r.text
    project.work(built)
    assert "no code was changed" not in project.check("--static").text


def test_ac04_the_line_about_a_plan_reads_by_itself(project):
    project.work({"conftest.py": "x = 1\n"})
    r = project.check("--static")
    assert "          a plan: the owner's approval is what counts for the changes listed here\n  | changes conftest.py\n" in r.text, r.text
