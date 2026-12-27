"""Slice 056-05: the reviewer may add remarks. servo shows them on the pull request, and they count for nothing."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WRONG = "app.py:1, takes 11, which the slice forbids: `limit(11)`"
NOTE = "README.md:3, still says that the limit is 5"
LATER = "tests/test_app.py:9, will fail when the first release changes the version"
LONGEST = 500

CHECK = """\
3. Existing behaviour that broke, and tests that were weakened, removed or check nothing. For each test that the change \
adds or alters, think
   of the wrong code that it is there to catch, and follow the test through that code by hand: does it fail?
"""
BLOCKER = """\
A blocker is a criterion not met, a bug not fixed, a decision broken, existing behaviour broken, or such harm, shown by an input that can
happen under the decisions in force. A weakened test is a blocker too: show what it now lets through. So is a test that the change adds and
that can't fail for what it says it checks, if no other test would fail for it either: name the wrong code that they all let through. Style
is not a blocker.
"""
REMARK = """\
A remark is anything else that a person would want to know before they merge the change, or later: a page of the project that the change
has made wrong or incomplete, say, or something beside the change that will fail at a step the project has planned. Remarks are for people.
They don't change the verdict, and nobody has to act on them. So settle the blockers first, as if there were no remarks. What the paragraph
above calls a blocker is one, however small it is or easy to fix, and never a remark. If you aren't sure whether something is a blocker,
follow the code until you are, and don't make a remark of it instead.

Give at most five remarks, the most useful first, each in one or two sentences. None is a good answer, and the usual one. Don't remark on
style, on what you checked and found right, or on what the slice or its spec leaves out on purpose.
"""
END = """\
End your reply with one line of JSON and nothing after it, without a code fence:
{"verdict": "pass", "fail" or "unknown", "read": "the word on the last line of change.diff", "blockers": ["file:line, what is wrong, \
and an input that shows it"], "remarks": ["file:line, what a person should know"]}
A pass has no blockers, but it may have remarks. If you found no blocker but couldn't read all of the change, or can't tell what a part of
it does, the verdict is "unknown", never "pass", and you say above that line what you couldn't read. For something that is missing, name
the file and the line where it belongs.
"""

# Keeps what GitHub knows in github.json beside it.
GH = '''
import json, pathlib, sys
state = pathlib.Path(__file__).with_name("github.json")
hub = json.loads(state.read_text())
path = next(a for a in sys.argv[1:] if a == "user" or a.startswith("repos/")).split("?")[0]
sent = json.loads(sys.stdin.read()) if "--input" in sys.argv else None
if path == "user":
    answer = {"login": "owner"}
elif "/pulls/" in path:
    answer = hub["pull"]
elif "/git/ref/" in path:
    answer = {"object": {"sha": hub["main"]}}
elif path.endswith("/check-runs"):
    answer = {"check_runs": [{"id": 1, "conclusion": "success", "app": {"slug": "github-actions"}}]}
elif path.endswith("/labels"):
    answer = hub["labels"] = hub["labels"] + sent["labels"]
elif "/statuses/" in path:
    answer = sent
    hub["statuses"].append([sent["state"], sent["description"]])
elif path.endswith("/comments") and sent:
    assert len(sent["body"]) <= 65536, "GitHub takes no more"
    answer = {"id": len(hub["comments"]) + 1, "html_url": "https://github.example/c", "user": {"login": "owner"},
              "created_at": "2026-01-01T00:00:00Z", **sent}
    hub["comments"].append(answer)
elif path.endswith("/comments"):
    answer = [hub["comments"]]
else:
    sys.exit(f"the stand-in doesn't know {path}")
state.write_text(json.dumps(hub))
print(json.dumps(answer))
'''
# Notes what it was given, and gives the next answer. WORD and HERE are what a real reviewer would know.
CLAUDE = '''
import json, os, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
before = pathlib.Path("before.md")
with open(here / "calls.jsonl", "a") as calls:
    calls.write(json.dumps({"prompt": sys.stdin.read(), "before": before.read_text() if before.exists() else ""}) + "\\n")
todo = json.loads((here / "answers.json").read_text())
answer = json.dumps({"read": "WORD", **todo.pop(0)})
(here / "answers.json").write_text(json.dumps(todo))
word = pathlib.Path("change.diff").read_text().split()[-1]
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25,
                  "result": "I looked at it.\\n" + answer.replace("WORD", word).replace("HERE", os.getcwd())}))
'''


class Hub:
    """Pull request 7 on GitHub, which builds slice 001-01, and the reviewer."""

    def __init__(self, project):
        self.project = project
        self.gh, self.claude = Path(project.program("gh", GH)), Path(project.program("claude", CLAUDE))
        project.settings(review={"model": "claude-sonnet-5-6", "max_usd": 0.5, "rounds": 3})
        project.git("init", "-q", "--bare", "--template=", str(project.root / "hub.git"))
        project.git("remote", "add", "origin", str(project.root / "hub.git"))
        self.data = {"comments": [], "statuses": [], "labels": []}
        project.built({})
        self.push()

    def push(self, files=None):
        p = self.project
        if files:
            p.commit(files)
        p.git("push", "-q", "-f", "origin", "main", "HEAD:refs/pull/7/head")
        self.sha = p.git("rev-parse", "HEAD")
        head = {"ref": "hopper/001-01", "sha": self.sha, "repo": {"full_name": "me/app"}}
        self.data["pull"] = {"state": "open", "title": "feat: ten (001-01)", "body": "", "head": head,
                             "base": {"ref": "main", "repo": {"full_name": "me/app"}}}
        self.data["main"] = p.git("rev-parse", "main")
        self.save()

    def save(self):
        (self.gh / "github.json").write_text(json.dumps(self.data))

    def plant(self, record, text="servo: **fail**"):
        """A comment that is there already."""
        self.data["comments"].append({"id": 1, "html_url": "", "user": {"login": "owner"}, "created_at": "2026-01-01T00:00:00Z",
                                      "body": f"<!-- servo-review {json.dumps(record)} -->\n{text}"})
        self.save()

    def run(self, *args, answers=()):
        """`servo review 7`. Every answer has to be asked for, and no more."""
        (self.claude / "answers.json").write_text(json.dumps(answers))
        path = f"{self.claude}:{self.project.env['PATH']}"
        result = self.project.servo("review", "7", *args, PATH=path, SERVO_GH=str(self.gh / "gh"))
        assert json.loads((self.claude / "answers.json").read_text()) == [], result.text
        self.data = json.loads((self.gh / "github.json").read_text())
        return result

    def review(self, *answers):
        """The data of `--json`, with the exit code."""
        result = self.run("--json", answers=answers)
        return {**json.loads(result.out), "code": result.code}

    def calls(self):
        return [json.loads(x) for x in (self.claude / "calls.jsonl").read_text().splitlines()]

    def shown(self):
        """The last comment as people see it."""
        return self.data["comments"][-1]["body"].split(" -->\n", 1)[1]


@pytest.fixture
def hub(project):
    return Hub(project)


def passed(remarks):
    return {"verdict": "pass", "blockers": [], "remarks": remarks}


def failed(remarks, *blockers):
    return {"verdict": "fail", "blockers": [*blockers] or [WRONG], "remarks": remarks}


# 1. What the reviewer is told, also about new tests that check nothing.
def test_the_reviewer_reads_this(hub):
    hub.review(passed([]))
    prompt = hub.calls()[0]["prompt"]
    assert f"\n{CHECK}4. " in prompt
    assert f"\n\n{BLOCKER}\n{REMARK}\n" in prompt
    assert prompt.endswith(f"\n\n{END}")
    assert prompt.count("emark") == (REMARK + END).count("emark"), "it says more about remarks somewhere else"


# 2. Where they stand.
def test_a_pass_with_remarks(hub):
    data = hub.review(passed([NOTE, LATER]))
    assert (data["code"], data["verdict"], data["blockers"], data["remarks"]) == (0, "pass", [], [NOTE, LATER])
    assert hub.shown() == (f"servo: **pass** for {hub.sha[:12]}, round 1 of 3\n\nRemarks, which don't count for the verdict:\n\n"
                           f"```\n- {NOTE}\n- {LATER}\n```")


def test_a_failure_with_remarks(hub):
    data = hub.review(failed([NOTE]))
    assert (data["code"], data["verdict"], data["blockers"], data["remarks"]) == (1, "fail", [WRONG], [NOTE])
    assert hub.shown() == (f"servo: **fail** for {hub.sha[:12]}, round 1 of 3\n\n```\n- {WRONG}\n```\n\n"
                           f"Remarks, which don't count for the verdict:\n\n```\n- {NOTE}\n```")


def test_for_people_who_run_it(hub):
    lines = hub.run(answers=[failed([NOTE])]).lines
    assert lines[1:] == [f"  - {WRONG}", f"  remark, doesn't count: {NOTE}", "cost: $0.25"]


@pytest.mark.parametrize("answer", [passed([]), {"verdict": "pass", "blockers": []}])
def test_none_is_a_good_answer(hub, answer):
    data = hub.review(answer)
    assert (data["code"], data["remarks"]) == (0, []) and hub.shown() == f"servo: **pass** for {hub.sha[:12]}, round 1 of 3"


def test_there_is_always_a_list(hub):
    nothing = {"verdict": "unknown", "blockers": [], "remarks": [NOTE]}
    data = hub.review(nothing, nothing)
    assert (data["code"], data["verdict"], data["remarks"], hub.data["comments"]) == (2, "unknown", [], [])
    hub.data["pull"]["state"] = "closed"
    hub.save()
    assert hub.review()["remarks"] == []


# 3. They count for nothing.
@pytest.mark.parametrize("answer, other", [(passed([]), passed([NOTE])), (failed([]), failed([NOTE]))])
def test_all_else_is_the_same(hub, answer, other):
    without, with_one = hub.review(answer), None
    status, hub.data["comments"] = hub.data["statuses"][-1], []
    hub.save()
    with_one = hub.review(other)
    assert {**without, "remarks": 0} == {**with_one, "remarks": 0} and with_one["remarks"] == [NOTE]
    assert hub.data["statuses"][-1] == status and "emark" not in " ".join(status) and hub.data["labels"] == []


def test_they_use_up_no_round(hub):
    assert hub.review(passed([NOTE]))["round"] == 1
    hub.push({"more.py": "a = 1\n"})
    assert hub.review(failed([NOTE]))["round"] == 1
    hub.push({"more.py": "a = 2\n"})
    data = hub.review(passed([NOTE]))
    assert (data["round"], data["stuck"], data["why"]) == (2, False, "pass in round 2 of 3")


def test_the_same_commit_gets_them_again_for_free(hub):
    hub.review(passed([NOTE]))
    data = hub.review()
    assert (data["code"], data["remarks"], data["cost_usd"]) == (0, [NOTE], 0) and len(hub.data["comments"]) == 1


def test_the_next_reviewer_does_not_see_them(hub):
    hub.review(failed([NOTE]))
    hub.push({"more.py": "a = 1\n"})
    hub.review(passed([]))
    before = hub.calls()[1]["before"]
    assert WRONG in before and NOTE not in before and "emark" not in before


# 4. Bad ones never cost a verdict. The stand-in fails if it isn't asked exactly once.
@pytest.mark.parametrize("remarks, left", [
    (None, []), ("app.py:1, no list", []), ({"app.py:1": "no list"}, []), (7, []), ([[NOTE], {"at": NOTE}, None, 7, ""], []),
    (["it is good", "app.py, no line", NOTE], [NOTE]), ([f"a.py:{i}, x" for i in range(9)], [f"a.py:{i}, x" for i in range(5)]),
    (["one", "two", "three", NOTE, "four", LATER], [NOTE, LATER]), (["a.py:1, " + "x" * 2000], ["a.py:1, " + "x" * (LONGEST - 8)]),
])
def test_bad_ones_are_dropped_or_cut(hub, remarks, left):
    data = hub.review(passed(remarks))
    assert (data["code"], data["remarks"], data["cost_usd"], data["round"]) == (0, left, 0.25, 1)


def test_bad_ones_cost_no_failure_either(hub):
    data = hub.review(failed([7, "it is good", LATER]))
    assert (data["code"], data["blockers"], data["remarks"], data["cost_usd"], data["round"]) == (1, [WRONG], [LATER], 0.25, 1)


@pytest.mark.parametrize("answer", [failed([NOTE], "it is bad"), {**passed([NOTE]), "more": 1}, {**failed([NOTE]), "blockers": []},
                                    {**passed([NOTE]), "read": "guess"}])
def test_what_was_no_verdict_before_is_none_now(hub, answer):
    assert hub.review(answer, answer)["code"] == 2


# 5. Cleaned as blockers are, and with less room.
def test_paths_and_signs(hub):
    data = hub.review(passed(["HERE/project/app.py:1, see HERE/project/lib.py",
                              "project/a b.py:2, @someone ``` --> <b>\n```\x1b[31m ##[error]"]))
    assert data["remarks"] == ["app.py:1, see project/lib.py", "a b.py:2, @someone ``` --> <b>\n```\x1b[31m ##[error]"]
    body, shown = hub.data["comments"][0]["body"], hub.shown()
    assert body.count(" -->") == 2, "only the end of the record, and what is shown"
    assert shown.count("\n```") == 2 and shown.splitlines()[-2] == "- a b.py:2, @someone ``` --> <b>\\n```\\x1b[31m ## [error]"
    assert hub.review()["remarks"] == data["remarks"]


@pytest.mark.parametrize("sign", ["x", "\">", "\U0001f600"])
def test_blockers_go_first_if_there_is_no_room(hub, sign):
    blockers, remarks = [f"a.py:{i}, " + sign * 2000 for i in range(30)], [f"b.py:{i}, " + sign * 2000 for i in range(5)]
    without = hub.review(failed([], *blockers))
    hub.data["comments"] = []
    hub.save()
    data = hub.review(failed(remarks, *blockers))
    assert data["code"] == 1 and data["blockers"] == without["blockers"] and len(data["blockers"]) == 30
    assert hub.review()["remarks"] == data["remarks"], "what is told is what the comment has"


def test_long_blockers_that_leave_no_room_are_not_cut_for_remarks(hub):
    data = hub.review(failed([NOTE], *(f"a.py:{i}, " + "x" * 5000 for i in range(30))))
    assert {len(b) for b in data["blockers"]} == {1000} and data["remarks"] == [NOTE]
    hub.data["comments"] = []
    hub.save()
    many = [f"b.py:{i}, " + "x" * 600 for i in range(5)]
    data = hub.review(failed(many, *(f"a.py:{i}, " + "x" * 5000 for i in range(30))))
    assert {len(b) for b in data["blockers"]} == {1000} and len(data["remarks"]) < 5, "60,000 characters are the blockers'"


# 6. Older comments, and an older servo.
@pytest.mark.parametrize("more", [{}, {"remarks": "what I think"}, {"remarks": [3]}, {"remarks": None}])
def test_an_older_or_odd_comment_still_counts(hub, more):
    hub.plant({"commit": hub.sha, "round": 1, "verdict": "fail", "blockers": [WRONG], **more})
    data = hub.review()
    assert (data["code"], data["round"], data["blockers"], data["remarks"]) == (1, 1, [WRONG], [])
    hub.push({"more.py": "a = 1\n"})
    assert hub.review(passed([]))["round"] == 2


def older(body):
    """How servo read a comment before this slice."""
    r = json.loads(re.match(r"<!-- servo-review (.*?) -->", body)[1])
    known = re.fullmatch("[0-9a-f]{40,64}", r["commit"]) and r["round"] in range(1, 7) and r["verdict"] in ("pass", "fail")
    return r if known and all(isinstance(b, str) for b in r["blockers"]) else None


def test_an_older_servo_can_read_the_new_comment(hub):
    hub.review(failed([NOTE + " --> x"]))
    record = older(hub.data["comments"][0]["body"])
    assert (record["commit"], record["round"], record["verdict"], record["blockers"]) == (hub.sha, 1, "fail", [WRONG])


# 7. The trial of the reviewer, and the guide.
def test_the_bench_gets_both(hub, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "path", [str(ROOT / "check"), *sys.path])
    spec = importlib.util.spec_from_file_location("bench_review", ROOT / "bench/review/run.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    (tmp_path / "run/work").mkdir(parents=True)
    (tmp_path / "run/work/change.diff").write_text("x\nword\n")
    (hub.claude / "answers.json").write_text(json.dumps([failed([NOTE])]))
    monkeypatch.setenv("PATH", f"{hub.claude}:{hub.project.env['PATH']}")
    row = bench.one(tmp_path / "run", "wrong", "look", "claude-sonnet-5-6", 0.5)
    assert (row["verdict"], row["blockers"], row["remarks"], row["cost_usd"]) == ("fail", [WRONG], [NOTE], 0.25), row


def test_the_guide_says_what_a_remark_is():
    part = (ROOT / "check/README.md").read_text(encoding="utf-8").split("\n## The review\n")[1].split("\n## ")[0]
    keys, = [x for x in part.split("\n\n") if "`--json` prints" in x]
    assert "`remarks`" in keys
    assert any(x.startswith("- **Remarks**") for x in part.splitlines())
