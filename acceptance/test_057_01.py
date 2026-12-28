"""Slice 057-01: servo works under the old and the new names of its two results."""

import json
from pathlib import Path

import pytest

OLD, NEW = ("servo", "servo-review"), ("servo-tests-and-rules", "servo-code-review")
STEERS = "steers the tests or the linter"
FLOW = "name: x\non:\n  pull_request:\njobs:\n  JOB:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: ramboz/servo/check@v1\n"
PATH = ".github/workflows/servo.yml"

# Knows the pull request and all statuses, the newest first. Keeps what it was asked.
GH = '''
import json, pathlib, sys
state = pathlib.Path(__file__).with_name("github.json")
hub = json.loads(state.read_text())
path = next(a for a in sys.argv[1:] if a == "user" or a.startswith("repos/"))
sent = json.loads(sys.stdin.read()) if "--input" in sys.argv else None
hub["asked"].append(path)
bare = path.split("?")[0]
if path == "user":
    answer = {"login": "owner"}
elif "/pulls/" in path:
    answer = hub["pull"]
elif "/git/ref/" in path:
    answer = {"object": {"sha": hub["main"]}}
elif bare.endswith("/check-runs"):
    name = path.split("check_name=")[1].split("&")[0]
    answer = {"check_runs": [{"id": 1, "name": name, "conclusion": "success", "app": {"slug": "github-actions"}}] * (name in hub["passed"])}
elif bare.endswith("/statuses"):
    answer = hub["statuses"]
elif "/statuses/" in bare:
    answer = sent
    hub["statuses"].insert(0, {"target_url": None, **sent})
elif bare.endswith("/comments") and sent:
    answer = {"id": len(hub["comments"]) + 1, "html_url": "https://github.example/c", "user": {"login": "owner"},
              "created_at": "2026-01-01T00:00:00Z", **sent}
    hub["comments"].append(answer)
elif bare.endswith("/comments"):
    answer = [hub["comments"]]
elif bare.endswith("/labels"):
    answer = []
else:
    sys.exit(f"the stand-in doesn't know {path}")
state.write_text(json.dumps(hub))
print(json.dumps(answer))
'''
CLAUDE = '''
import json, pathlib, sys
sys.stdin.read()
word = pathlib.Path("change.diff").read_text().split()[-1]
answer = {"read": word, **json.loads(pathlib.Path(__file__).with_name("answer.json").read_text())}
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.25, "result": json.dumps(answer)}))
'''


def flow(name="servo-tests-and-rules"):
    return {PATH: FLOW.replace("JOB", name)}


class Hub:
    """Pull request 7. Its files are given to `pull`, and it builds slice 001-01 if they set it to done."""

    def __init__(self, project):
        self.project = project
        project.settings(review={"model": "claude-sonnet-5-6", "max_usd": 0.5, "rounds": 3})
        self.gh, self.claude = Path(project.program("gh", GH)), Path(project.program("claude", CLAUDE))
        project.git("init", "-q", "--bare", "--template=", str(project.root / "hub.git"))
        project.git("remote", "add", "origin", str(project.root / "hub.git"))
        self.write(statuses=[], comments=[], asked=[], passed=[OLD[0], NEW[0]])

    def write(self, **more):
        self.data = {**getattr(self, "data", {}), **more}
        (self.gh / "github.json").write_text(json.dumps(self.data))

    def pull(self, files, title="feat: ten (001-01)", built=True):
        p = self.project
        (p.built if built else p.work)(files)
        self.push(title)

    def push(self, title="feat: ten (001-01)"):
        p = self.project
        p.git("push", "-q", "-f", "origin", "main", "HEAD:refs/pull/7/head")
        self.title, sha = title, p.git("rev-parse", "HEAD")
        head = {"ref": "work", "sha": sha, "repo": {"full_name": "me/app"}}
        self.write(main=p.git("rev-parse", "main"), pull={
            "state": "open", "title": title, "body": "", "head": head, "base": {"ref": "main", "repo": {"full_name": "me/app"}}})

    def unclaimed(self):
        """What the job of that name does. Returns the statuses, the newest first."""
        result = self.project.servo("unclaimed", "--base=origin/main", "--branch=work", f"--title={self.title}",
                                    f"--commit={'a' * 40}", SERVO_GH=f"{self.gh}/gh")
        assert result.code == 0, result.text
        return self.statuses()

    def review(self, verdict="pass", *blockers):
        (self.claude / "answer.json").write_text(json.dumps({"verdict": verdict, "blockers": blockers, "remarks": []}))
        result = self.project.servo("review", "7", "--json", PATH=f"{self.claude}:{self.project.env['PATH']}", SERVO_GH=f"{self.gh}/gh")
        self.statuses()
        return json.loads(result.out)

    def statuses(self):
        self.data = json.loads((self.gh / "github.json").read_text())
        return [(s["context"], s["state"], s["description"]) for s in self.data["statuses"]]


@pytest.fixture
def hub(project):
    return Hub(project)


# 1. and 2. Which names count.
def named(name):
    return {PATH: FLOW.replace("JOB", "check").replace("ubuntu-latest\n", f"ubuntu-latest\n    name: {name}\n")}


@pytest.mark.parametrize("files, names", [
    ({}, OLD), (flow("servo"), OLD), (flow(), NEW),
    ({".github/workflows/other.yaml": FLOW.replace("JOB", "servo-tests-and-rules")}, NEW),
    (named("servo-tests-and-rules"), NEW),
    ({PATH: "# servo-tests-and-rules:\n" + FLOW.replace("JOB", "servo")}, OLD),
    (named('"servo-tests-and-rules"  # both'), NEW),
    (named("'servo-tests-and-rules'"), NEW),
    ({PATH: FLOW.replace("JOB:", "servo-tests-and-rules:  # the rules")}, NEW),
    ({PATH: FLOW.replace("JOB", "servo-tests-and-rules").replace("ubuntu-latest\n", "ubuntu-latest\n    name: Rules\n")}, OLD),
    ({PATH: "on: pull_request\njobs:\n    servo-tests-and-rules:\n        runs-on: x\n        steps:\n            - run: x\n"}, NEW),
    ({PATH: FLOW.replace("JOB", "servo") + "        name: servo-tests-and-rules\n"}, OLD),
    ({PATH: FLOW.replace("JOB", "servo").replace("- uses", "- name: servo-tests-and-rules\n        uses")}, OLD),
    ({PATH: FLOW.replace("JOB", "servo").replace("name: x", "name: servo-tests-and-rules")}, OLD),
    ({**flow("servo"), ".github/workflows/new.yml": FLOW.replace("JOB", "servo-tests-and-rules")}, NEW),
    ({".github/servo.yml": FLOW.replace("JOB", "servo-tests-and-rules")}, OLD),
])
def test_1_the_workflow_says_it(hub, files, names):
    hub.project.main(files)
    hub.pull({"app.py": "LIMIT = 6\n"}, "chore: x", built=False)
    assert [s[0] for s in hub.unclaimed()] == [names[1]]
    assert hub.review()["verdict"] == "pass"
    assert {s[0] for s in hub.statuses()} == {names[1]}


@pytest.mark.parametrize("main, change, names", [("servo", "servo-tests-and-rules", NEW), ("servo-tests-and-rules", "servo", OLD)])
def test_1_the_one_of_the_change_and_not_of_main(hub, main, change, names):
    hub.project.main(flow(main))
    hub.pull(flow(change), "ci: x", built=False)
    assert [s[0] for s in hub.unclaimed()] == [names[1]]


def test_1_main_has_changed_since_then(hub):
    """GitHub runs the workflow of the pull request merged with main."""
    hub.project.main(flow("servo"))
    hub.pull({"app.py": "LIMIT = 6\n"}, "chore: x", built=False)
    hub.project.main(flow())
    hub.project.git("switch", "-q", "work")
    assert [s[0] for s in hub.unclaimed()] == [NEW[1]]


# 2. and 3. The review.
@pytest.mark.parametrize("names", [OLD, NEW])
def test_3_it_waits_for_the_job_of_that_name(hub, names):
    hub.project.main(flow(names[0]))
    hub.pull({})
    other, = {OLD[0], NEW[0]} - {names[0]}
    hub.write(passed=[other])
    out = hub.review()
    assert out["verdict"] == "unknown" and f"`{names[0]}`" in out["why"]
    assert ("take in main if it still has the job servo" in out["why"]) is (names == NEW) and hub.statuses() == []
    hub.write(passed=[names[0]], asked=[])
    assert hub.review()["verdict"] == "pass"
    assert hub.statuses() == [(names[1], "success", "pass in round 1 of 3")]
    assert [f"check_name={names[0]}&" in x for x in hub.data["asked"] if "check-runs" in x] == [True]


# 4. and 6. What is there already.
@pytest.mark.parametrize("names", [OLD, NEW])
def test_4_a_verdict_of_that_name_stays(hub, names):
    hub.project.main(flow(names[0]))
    hub.pull({})
    verdict = {"context": names[1], "state": "failure", "description": "fail in round 1 of 3", "target_url": ""}
    hub.write(statuses=[verdict])
    assert hub.unclaimed() == [(names[1], "failure", "fail in round 1 of 3")]


@pytest.mark.parametrize("text", [
    "nothing claimed", "nothing claimed: 1 code file changed without proof or review", "not reviewed, nothing claimed"])
@pytest.mark.parametrize("names", [OLD, NEW])
def test_6_an_idle_status_is_no_verdict(hub, names, text):
    hub.project.main(flow(names[0]))
    hub.pull({})
    hub.write(statuses=[{"context": names[1], "state": "success", "description": text, "target_url": ""}])
    assert hub.unclaimed()[0] == (names[1], "pending", "waits for `servo review`")


def test_4_a_verdict_under_the_other_name_is_not_this_one(hub):
    hub.project.main(flow())
    hub.pull({"app.py": "LIMIT = 6\n"}, "chore: x", built=False)
    hub.write(statuses=[{"context": OLD[1], "state": "failure", "description": "fail in round 1 of 3", "target_url": ""}])
    assert hub.unclaimed()[0] == (NEW[1], "success", "not reviewed, nothing claimed: 1 code file changed without proof or review")


# 5. What nobody read.
@pytest.mark.parametrize("names", [OLD, NEW])
@pytest.mark.parametrize("files, more", [
    ({"docs/a.md": "x\n"}, ""),
    ({"app.py": "LIMIT = 6\n"}, ": 1 code file changed without proof or review"),
    ({"tests/pytest.ini": "x\n"}, f": 1 file that {STEERS} changed"),
    ({"tests/pytest.ini": "x\n", "tox.ini": "x\n", "app.py": "LIMIT = 6\n"},
     ": 2 files that steer the tests or the linter changed; 2 code files changed without proof or review"),
])
def test_5_it_says_so_first(hub, names, files, more):
    hub.project.main(flow(names[0]))
    hub.pull(files, "chore: x", built=False)
    said = (names[1], "success", f"not reviewed, nothing claimed{more}")
    assert hub.unclaimed() == [said]
    hub.review()
    assert hub.statuses()[0] == said


def test_5_a_long_one_is_cut(hub):
    test = f"acceptance/{'x' * 150}.py"
    ready = hub.project.slice("ready").replace("acceptance/test_001_01.py", test)
    hub.project.main({test: "x\n", "docs/specs/001-thing/slice-02-long.md": ready.replace("001-01", "001-02")})
    hub.pull({test: "y\n"}, "docs: x", built=False)
    (_, state, text), = hub.unclaimed()
    assert state == "success" and text.startswith("not reviewed, nothing claimed: ") and len(text) <= 140


# 7. The rounds.
def test_7_the_rounds_count_on(hub):
    hub.project.main(flow("servo"))
    hub.pull({})
    assert hub.review("fail", "app.py:1, wrong: 11")["round"] == 1
    hub.project.main(flow())
    hub.project.built({"app.py": "LIMIT = 10  # ten\n"})
    hub.push()
    out = hub.review()
    assert (out["verdict"], out["round"]) == ("pass", 2)
    assert hub.statuses()[0] == (NEW[1], "success", "pass in round 2 of 3")


# 8. The check on the own computer.
@pytest.mark.parametrize("names", [OLD, NEW])
def test_8_not_checked_here(project, names):
    project.main(flow(names[0]))
    project.built({})
    result = project.check("--static")
    assert result.has("not checked here", f"({names[1]})"), result.text
