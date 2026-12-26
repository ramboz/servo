"""`servo review`: a fresh agent reads a slice or a bug fix, on the owner's computer and with their logins (ADR-0055).

What the pull request says goes into files, never into the prompt: Claude Code opens a file that a prompt names with an @.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import pwd
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote

from .git import Git, Unknown, over
from .project import CONFIG, DECISION, RULES, frontmatter, matcher
from .report import Report, plain
from .settle import Change, settle

IDLE = ("nothing claimed", "not reviewed")  # how a status starts that says there is nothing to review
RECORD = re.compile(r"<!-- servo-review (.*?) -->")
ACCEPT = re.compile(r"servo: accept[ \t]+(\S.*)")
MODEL = re.compile(r"[\w.-]*claude-[\w.:-]*\d[\w.:-]*")
RULES["review"] = (
    lambda v: isinstance(v, dict) and v.keys() == {"model", "max_usd"} and MODEL.fullmatch(str(v["model"]))
    and type(v["max_usd"]) in (int, float) and 0 < v["max_usd"] < 1000,
    "an object with the full name of a `model`, such as claude-sonnet-5-6, and `max_usd`, a number above 0")


def gh(path: str, send: dict | None = None, *flags: str):
    done = subprocess.run([os.environ.get("SERVO_GH", "gh"), "api", *flags, path, *(["--input", "-"] if send else [])],
                          input=json.dumps(send) if send else None, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise Unknown(f"GitHub: {path.split('?')[0]}: {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout)


def set_status(repo: str, sha: str, state: str, text: str, url: str = "") -> None:
    gh(f"repos/{repo}/statuses/{sha}", {"state": state, "context": "servo-review", "target_url": url, "description": plain(text)[:140]})


def claims(change: Change, title: str, branch: str) -> tuple[str, Report]:
    """Why there is nothing to review, or "". And what the check says without running anything."""
    report = Report(False, True)
    with contextlib.redirect_stdout(io.StringIO()):
        settle(change, title, branch, report)
    if not report.claims["slices"] and not report.claims["fix"]:
        return IDLE[0] + (f": the worker stopped, {report.stopped} is proposed" if report.stopped else ""), report
    return "" if "review" in change.settings else f"{IDLE[1]}: {CONFIG} on main has no `review`", report


def unclaimed(args) -> int:
    """For the `servo` job, before any code of the project runs, as this has a token that may write statuses."""
    repo, idle, code = "{owner}/{repo}", "", 0
    try:
        change = Change(Git(os.getcwd()), args.base, "HEAD")
        if change.wrong:  # the check says so
            return 0
        idle, _ = claims(change, args.title, args.branch)
        if idle:
            set_status(repo, args.commit, "success", idle)
        else:  # the title or main's servo.json may have changed since
            found = gh(f"repos/{repo}/commits/{args.commit}/status?per_page=100")["statuses"]
            if any(s["context"] == "servo-review" and (s["description"] or "").startswith(IDLE) for s in found):
                set_status(repo, args.commit, "pending", "waits for `servo review`")
    except Exception as e:  # without the status, nothing passes. But one that isn't true any more may still stand
        code = 0 if idle else 2
        print(plain(f"servo-review: not known. Give the job `statuses: write`, or let an owner run `servo review`. {e}"))
    print(plain(f"servo-review: {idle or 'waits for `servo review`, which an owner runs'}"))
    return code


def main(number: int, as_json: bool) -> int:
    out = {"verdict": "unknown", "why": "", "blockers": [], "cost_usd": 0, "round": 0, "stuck": False, "commit": None}
    folder = Path(tempfile.mkdtemp(prefix="servo-")).resolve()
    try:
        _review(number, folder, out)
    except Exception as e:  # whatever it is, it is not a pass, and what was spent is told
        out.update(verdict="unknown", why=str(e) if isinstance(e, Unknown) else f"servo itself failed: {type(e).__name__}: {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    lines = [f"servo-review: {out['verdict']}. {out['why']}", *(f"  - {b}" for b in out["blockers"]), f"cost: ${out['cost_usd']:.2f}"]
    print(json.dumps(out) if as_json else "\n".join(map(plain, lines)))
    return {"pass": 0, "fail": 1}.get(out["verdict"], 2)


def _review(number: int, folder: Path, out: dict) -> None:
    pull = gh(f"repos/{{owner}}/{{repo}}/pulls/{number}")
    repo, head, base = pull["base"]["repo"]["full_name"], pull["head"], pull["base"]["ref"]
    sha, source = head["sha"], (head["repo"] or {}).get("full_name")
    out["commit"] = sha
    git = Git(os.getcwd(), GIT_TERMINAL_PROMPT="0")
    git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "origin", f"refs/heads/{base}", f"refs/pull/{number}/head")
    change = Change(git, gh(f"repos/{repo}/git/ref/heads/{quote(base)}")["object"]["sha"], sha)
    if change.wrong or pull["state"] != "open":
        raise Unknown("; ".join(change.wrong) or "the pull request is not open")
    idle, report = claims(change, pull["title"], head["ref"])
    if idle:
        set_status(repo, sha, "success", idle)
        return out.update(verdict="pass", why=idle)
    runs = [(r["id"], r["conclusion"]) for r in gh(f"repos/{repo}/commits/{sha}/check-runs?check_name=servo&per_page=100")["check_runs"]
            if r["app"]["slug"] == "github-actions"]
    if not runs or max(runs)[1] != "success":
        raise Unknown(f"the `servo` check has not passed for {sha[:12]}")
    if found := sum(report.found.values(), []):
        raise Unknown(f"the `servo` check would not pass with main as it is now: {found[0]}")
    owners, me = [x.lower() for x in change.settings.get("owners", [])], gh("user")["login"]
    if me.lower() not in owners:  # rounds are counted from the comments of owners, which nobody else can write
        raise Unknown(f"{me} is not one of the `owners` in {CONFIG} on main")
    pages = gh(f"repos/{repo}/issues/{number}/comments?per_page=100", None, "--paginate", "--slurp")
    comments = [c for c in sum(pages, []) if c["user"] and c["user"]["login"].lower() in owners]

    if accepts := [c for c in comments if ACCEPT.match(c["body"])]:
        pushed = gh(f"repos/{source}/activity?ref={quote('refs/heads/' + head['ref'], safe='')}&per_page=1")
        if pushed and pushed[0]["after"] == sha and accepts[-1]["created_at"] > pushed[0]["timestamp"]:
            why = f"accepted by {accepts[-1]['user']['login']}: {ACCEPT.match(accepts[-1]['body'])[1].strip()}"
            set_status(repo, sha, "success", why, accepts[-1]["html_url"])
            return out.update(verdict="pass", why=why)

    records = [(c, json.loads(m[1])) for c in comments if (m := RECORD.match(c["body"]))]
    fails, here = [r for r in records if r[1]["verdict"] == "fail"], [r for r in records if r[1]["commit"] == sha]
    answers = [c["body"] for c in comments if records and c["id"] > records[-1][0]["id"] and c not in accepts]
    if here and (here[-1][1]["verdict"] == "pass" or not answers):
        comment, record = here[-1]
    elif len(fails) > 1:
        comment, record = fails[-1]
    else:
        out["round"], verdict, why = len(fails) + 1, None, "a pull request from a fork is not reviewed. An owner can accept it"
        if source == repo:
            lay_out(change, folder / "work", pull, _before(git, fails[-1][1], sha, answers) if fails else "")
            for _ in range(2):
                if not verdict:
                    verdict, blockers, cost, why = ask(folder, _prompt(change), change.settings["review"])
                    out["cost_usd"] += cost
        if not verdict:
            set_status(repo, sha, "error", "not known: there is no verdict. The reason is shown where the review ran")
            raise Unknown(f"no verdict: {why}")
        record = {"commit": sha, "round": out["round"], "verdict": verdict, "blockers": blockers}
        hidden, shown = json.dumps(record).replace(">", "\\u003e"), "\n".join(f"- {plain(b)}" for b in blockers)
        comment = gh(f"repos/{repo}/issues/{number}/comments", {"body": f"<!-- servo-review {hidden} -->\nservo-review: **{verdict}** for "
                     f"{sha[:12]}, round {out['round']} of 2" + f"\n\n```\n{shown}\n```" * bool(blockers)})
        fails += [(comment, record)] * (verdict == "fail")

    passed = record["verdict"] == "pass"
    out.update(record, commit=sha, stuck=not passed and len(fails) > 1)
    out["why"] = "failed twice, the owner decides" if out["stuck"] else f"{record['verdict']} in round {record['round']} of 2"
    set_status(repo, sha, "success" if passed else "failure", out["why"], comment["html_url"])
    if out["stuck"]:
        gh(f"repos/{repo}/issues/{number}/labels", {"labels": ["stuck"]})


def _before(git: Git, record: dict, sha: str, answers: list[str]) -> str:
    """What the first reviewer said, and the builder's answer: the commits since, and what an owner wrote."""
    since = "not known"
    with contextlib.suppress(Unknown):  # a commit that a forced push has replaced may not be on this computer
        since = git("log", "-p", "--format=%n## Commit%n%n%B", f"{record['commit']}..{sha}").decode("utf-8", "replace")
    return "\n\n".join(["# Blockers", *record["blockers"], "# Comments since", *answers, "# Commits since", since])


def _decisions(change: Change) -> dict:
    docs = matcher(change.settings["docs"])
    return {p: v for p, v in change.main.items() if docs(p) and DECISION.fullmatch(p)}


def _prompt(change: Change) -> str:
    listed = []
    for path, text in sorted(change.git.texts(change.main, _decisions(change)).items()):
        if (frontmatter(text).get("status") or "accepted").lower().startswith("accepted"):  # older files have it only in their text
            listed.append(f"- project/{path}: " + next((x[2:].strip() for x in text.splitlines() if x.startswith("# ")), ""))
    return Path(__file__).with_suffix(".md").read_text(encoding="utf-8").replace("{decisions}", "\n".join(listed) or "None.")


def lay_out(change: Change, work: Path, pull: dict, before: str) -> None:
    """Write what the reviewer may read. Of the project only regular files: a link could lead out of the folder."""
    git, files = change.git, over(_decisions(change), change.after)
    empty = git.line("hash-object", "-t", "tree", "--stdin")  # its attributes, so that the pull request's can't hide a file
    diff = git(f"--attr-source={empty}", "diff-tree", "-r", "-p", "--no-ext-diff", "--no-textconv", "--no-renames", change.base,
               git.merged(change.base, change.head)).decode("utf-8", "replace")
    texts = {f"project/{p}": text for p, text in git.texts(files, files).items()}
    texts.update({f"plan/{p}": s.text for p, s in change.slices.items() if s.status == "ready" and s.id in dict(change.claimed)})
    texts["pull-request.md"] = "\n\n".join([f"# {pull['title']}", pull["body"] or "", "# Tests of a bug fix", *change.fix_tests])
    texts["change.diff"] = f"{diff}\nThe word is\n{secrets.token_hex(4)}\n"
    for path, text in {**texts, **({"before.md": before} if before else {})}.items():
        if ".." in path.split("/"):
            raise Unknown(f"a file is named {path}")
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_text(text, encoding="utf-8")


def ask(folder: Path, prompt: str, review: dict) -> tuple[str | None, list[str], float, str]:
    """One reviewer: the verdict or None, the blockers, what it cost, and why there is no verdict.

    It has no tool that runs or writes anything. hopper's bench/walls has the proof for the options that keep it in."""
    claude, owner, work, home = shutil.which("claude"), pwd.getpwuid(os.getuid()), folder / "work", folder / "home"
    if not claude:
        return None, [], 0, "claude is not installed"
    with contextlib.suppress(FileExistsError):  # its own, so that nothing of the owner's is loaded. To log in it needs the Keychain
        (home / "Library").mkdir(parents=True)
        (home / "Library/Keychains").symlink_to(Path(owner.pw_dir, "Library/Keychains"))
    rules = {"defaultMode": "dontAsk", "disableBypassPermissionsMode": "disable", "allow": [f"Read(/{work}/**)"],
             "deny": [f"Read(/{Path(owner.pw_dir).resolve()}/**)"]}
    settings = {"permissions": rules, "disableAllHooks": True, "autoMemoryEnabled": False, "disableBundledSkills": True,
                "disableClaudeAiConnectors": True, "syncClaudeAiPlugins": False}
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "USER": owner.pw_name, "LANG": "en_US.UTF-8", "TMPDIR": str(home),
           "CLAUDE_CODE_TMPDIR": str(home), "DISABLE_AUTOUPDATER": "1"}
    argv = [claude, "-p", "--restricted", "--setting-sources", "", "--strict-mcp-config", "--no-chrome", "--no-session-persistence",
            "--permission-mode", "dontAsk", "--tools", "Read,Glob,Grep", "--settings", json.dumps(settings), "--model", review["model"],
            "--max-budget-usd", f"{review['max_usd']:g}", "--output-format", "json"]
    end, code, said = {}, "none, it was stopped after 30 minutes", ""
    with contextlib.suppress(subprocess.TimeoutExpired, ValueError, TypeError):
        done = subprocess.run(argv, input=prompt, cwd=work, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=1800)
        code, said = done.returncode, done.stderr
        end = dict(json.loads(done.stdout))
    said, cost = str(end.get("result") or said).strip(), end.get("total_cost_usd")
    cost = cost if type(cost) in (int, float) and 0 <= cost < 1e6 else review["max_usd"]
    if code or end.get("is_error") or end.get("subtype") != "success":
        return None, [], cost, f"Claude Code ended with {end.get('subtype')}, exit code {code}: {said[-300:]}"
    with contextlib.suppress(ValueError, KeyError, IndexError, TypeError, AttributeError):
        answer = json.loads(said.splitlines()[-1])
        blockers = [re.sub("^project/", "", b.replace(f"{work}/", "")) for b in answer["blockers"]]
        if (answer.keys() == {"verdict", "read", "blockers"} and isinstance(answer["blockers"], list)
                and answer["read"] == (work / "change.diff").read_text(encoding="utf-8").split()[-1]
                and answer["verdict"] == ("fail" if blockers else "pass") and all(re.match(r"[^\n:]+:\d+", b) for b in blockers)):
            return answer["verdict"], blockers, cost, ""
    return None, [], cost, f"its last line is not the answer asked for: {said[-300:]}"
