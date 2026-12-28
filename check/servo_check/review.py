"""`servo review`: a fresh agent reads a slice or a bug fix, on the owner's computer and with their logins (ADR-0055).

What the pull request says goes into files, never into the prompt: Claude Code opens a file that a prompt names with an @."""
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

from .git import Git, Unknown, installed, over
from .project import CONFIG, DECISION, RULES, frontmatter, matcher
from .report import Report, plain
from .settle import Change, settle

IDLE, WAITS = ("nothing claimed", "not reviewed"), "waits for `servo review`"  # how a status starts that is no verdict
BEFORE = ", take in main if it still has the job servo"  # for a pull request from before the names changed
ACCEPT = re.compile(r"servo: accept[ \t]+(\S.*)")
ROUNDS = range(1, 7)  # how many failed reviews main may allow (ADR-0056). Without `rounds`, 2
RULES["review"] = (
    lambda v: isinstance(v, dict) and v.keys() - {"rounds"} == {"model", "max_usd"} and type(v["max_usd"]) in (int, float)
    and 0 < v["max_usd"] < 1000 and re.fullmatch(r"[\w.-]*claude-[\w.:-]*\d[\w.:-]*", str(v["model"]))
    and type(v.get("rounds", 2)) is int and v.get("rounds", 2) in ROUNDS,
    "an object with the full name of a `model`, such as claude-sonnet-5-6, and `max_usd`, a number above 0. It may have "
    "`rounds`, a whole number from 1 to 6")


def call(argv: list[str], seconds: int, **more) -> str:
    try:
        with installed(argv[0], more.get("env", os.environ)):
            return subprocess.run(argv, check=True, capture_output=True, encoding="utf-8", errors="replace", timeout=seconds, **more).stdout
    except subprocess.SubprocessError as e:  # it says what failed, or that the time was over
        raise Unknown(f"{str(e)[:300]} {str(e.stderr or '').strip()[-300:]}") from e


def gh(path: str, send: dict | None = None, *flags: str):
    return json.loads(call([os.environ.get("SERVO_GH", "gh"), "api", path, *flags, *(["--input", "-"] if send else [])], 120,
                           input=json.dumps(send) if send else None))


def set_status(repo: str, sha: str, name: str, state: str, text: str, url: str = "") -> None:
    gh(f"repos/{repo}/statuses/{sha}", {"state": state, "context": name, "target_url": url, "description": plain(text)[:140]})


def claims(change: Change, title: str, branch: str) -> tuple[str, Report]:
    """Why there is nothing to review, or "". And what the check says without running anything."""
    report = Report(False, True)
    with contextlib.redirect_stdout(io.StringIO()):
        settle(change, title, branch, report)
    if not report.claims["slices"] and not report.claims["fix"]:
        why = f"the worker stopped, {report.stopped} is proposed" if report.stopped else report.notice
        return f"{IDLE[1]}, {IDLE[0]}" + f": {why}" * bool(why), report
    return "" if "review" in change.settings else _also(f"{IDLE[1]}: {CONFIG} on main has no `review`", report), report


def _also(text: str, report: Report) -> str:
    """A plan can claim a slice and change a test: that is said behind the status of the review too."""
    return text + f"; {report.notice}" * bool(report.notice)


def unclaimed(args) -> int:
    """For a job of its own, as its token may write statuses: it runs nothing of the project. It never replaces a verdict of the review."""
    path, idle, wrote = f"repos/{{owner}}/{{repo}}/commits/{args.commit}/statuses?per_page=100", "", None
    try:
        change = Change(Git(os.getcwd()), args.base, "HEAD")
        if change.wrong:  # the check says so
            return 0
        idle, report = claims(change, args.title, args.branch)
        mine = ["success" if idle else "pending", plain(idle or _also(WAITS, report))[:140], ""]
        for _ in range(2):  # the second time for a verdict that came just before what this wrote: it is put back
            found = [[s["state"], s["description"] or "", s["target_url"] or ""] for s in gh(path) if s["context"] == change.names[1]]
            verdicts = [s for s in found if not s[1].startswith((*IDLE, WAITS))]  # the newest is first
            if not wrote:  # verdicts from before `servo review` said that nothing is claimed don't count any more
                old = len(verdicts) if found[:1] == [mine] or idle and found and found[0][1].startswith(IDLE) else 0
            elif wrote in verdicts:  # not a new one: it was put back here, and can hide one that came just before
                verdicts.remove(wrote)
            want = verdicts[0] if len(verdicts) > old else mine
            if (found or idle) and want not in found[:1]:
                set_status("{owner}/{repo}", args.commit, change.names[1], *want)
                wrote = want
        print(plain(f"servo-review: {want[1]}"))
    except Exception as e:  # without the status, nothing passes. But one that isn't true any more may still stand
        print(plain(f"servo-review: not known. Give the job `statuses: write`, or let an owner run `servo review`. {e}"))
        return 0 if idle and not wrote else 2
    return 0


def main(number: int, as_json: bool) -> int:
    out = {"verdict": "unknown", "why": "", "blockers": [], "remarks": [], "cost_usd": 0, "round": 0, "stuck": False, "commit": None}
    folder = Path(tempfile.mkdtemp(prefix="servo-")).resolve()
    try:
        _review(number, folder, out)
    except Exception as e:  # whatever it is, it is not a pass, and what was spent is told
        out.update(verdict="unknown", why=str(e) if isinstance(e, Unknown) else f"servo itself failed: {type(e).__name__}: {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    lines = [f"servo-review: {out['verdict']}. {out['why']}", *(f"  - {b}" for b in out["blockers"]),
             *(f"  remark, doesn't count: {r}" for r in out["remarks"]), f"cost: ${out['cost_usd']:.2f}"]
    print(json.dumps(out) if as_json else "\n".join(map(plain, lines)))
    return {"pass": 0, "fail": 1}.get(out["verdict"], 2)


def _review(number: int, folder: Path, out: dict) -> None:
    pull = gh(f"repos/{{owner}}/{{repo}}/pulls/{number}")
    repo, base, head = pull["base"]["repo"]["full_name"], pull["base"]["ref"], pull["head"]
    out["commit"], sha, source = head["sha"], head["sha"], (head["repo"] or {}).get("full_name")
    git = Git(os.getcwd(), GIT_TERMINAL_PROMPT="0")
    call(["git", "-c", "core.hooksPath=/dev/null", "fetch", "-q", "--no-tags", "--no-write-fetch-head", "origin", f"refs/heads/{base}",
          f"refs/pull/{number}/head"], 600, env=git.env)
    change = Change(git, gh(f"repos/{repo}/git/ref/heads/{quote(base)}")["object"]["sha"], sha)
    if change.wrong or pull["state"] != "open":
        raise Unknown("; ".join(change.wrong) or "the pull request is not open")
    idle, report = claims(change, pull["title"], head["ref"])
    if idle:
        set_status(repo, sha, change.names[1], "success", idle)
        return out.update(verdict="pass", why=idle)
    runs = [(r["id"], r["conclusion"]) for r in gh(f"repos/{repo}/commits/{sha}/check-runs?check_name={change.names[0]}&per_page=100")[
            "check_runs"] if r["app"]["slug"] == "github-actions"]
    if not runs or max(runs)[1] != "success":
        raise Unknown(f"the `{change.names[0]}` check has not passed for {sha[:12]}{BEFORE * (change.names[0] != 'servo')}")
    if found := sum(report.found.values(), []):
        raise Unknown(f"the `{change.names[0]}` check would not pass with main as it is now: {found[0]}")
    owners, me = [x.lower() for x in change.settings.get("owners", [])], gh("user")["login"]
    if me.lower() not in owners:  # rounds are counted from the comments of owners, which nobody else can write
        raise Unknown(f"{me} is not one of the `owners` in {CONFIG} on main")
    pages = gh(f"repos/{repo}/issues/{number}/comments?per_page=100", None, "--paginate", "--slurp")
    comments = [c for c in sum(pages, []) if c["user"] and c["user"]["login"].lower() in owners]

    if accepts := [c for c in comments if ACCEPT.match(c["body"])]:
        pushed = gh(f"repos/{source}/activity?ref={quote('refs/heads/' + head['ref'], safe='')}&per_page=1")
        if pushed and pushed[0]["after"] == sha and accepts[-1]["created_at"] > pushed[0]["timestamp"]:
            why = f"accepted by {accepts[-1]['user']['login']}: {ACCEPT.match(accepts[-1]['body'])[1].strip()}"
            number = f"; {report.notice.partition(', ')[0]}" * bool(report.notice)  # without the name, so that both fit
            set_status(repo, sha, change.names[1], "success", plain(why)[:140 - len(number)] + number, accepts[-1]["html_url"])
            return out.update(verdict="pass", why=why)

    records = [(c, r) for c in comments if (r := _record(c["body"]))]
    here, failed = [r for r in records if r[1]["commit"] == sha], [r for r in records if r[1]["verdict"] == "fail"]
    rounds = change.settings["review"].get("rounds", 2)  # main's
    fails = list({r[1]["round"]: r for r in failed}.values())  # two at the same time are one round
    answers = [c["body"] for c in comments if records and c["id"] > records[-1][0]["id"] and c not in accepts]
    known = here and (here[-1][1]["verdict"] == "pass" or not answers)
    if known or len(fails) >= rounds:
        comment, record = (here if known else fails)[-1]
    else:
        out["round"], verdict, why = len(fails) + 1, None, "a pull request from a fork is not reviewed. An owner can accept it"
        if source == repo:
            prompt = lay_out(change, folder / "work", pull, _before(change, failed, answers) if fails else "")
            for _ in range(2):
                if not verdict:
                    verdict, found, cost, why = ask(folder, prompt, change.settings["review"])
                    out["cost_usd"] += cost
        if not verdict:
            set_status(repo, sha, change.names[1], "error", "not known: there is no verdict. The reason is shown where the review ran")
            raise Unknown(f"no verdict: {why}")
        record = {"commit": sha, "round": out["round"], "verdict": verdict, **found}
        comment = gh(f"repos/{repo}/issues/{number}/comments", {"body": _comment(record, rounds)})
        fails += [(comment, record)] * (verdict == "fail")

    out.update(record, commit=sha, stuck=record["verdict"] == "fail" and len(fails) >= rounds)
    times = {1: "once", 2: "twice"}.get(len(fails), f"{len(fails)} times")
    why = f"failed {times}, the owner decides" if out["stuck"] else f"{record['verdict']} in round {record['round']} of {rounds}"
    out["why"] = _also(why, report)
    set_status(repo, sha, change.names[1], {"pass": "success", "fail": "failure"}[record["verdict"]], out["why"], comment["html_url"])
    if out["stuck"]:
        gh(f"repos/{repo}/issues/{number}/labels", {"labels": ["stuck"]})


def _record(body: str) -> dict | None:
    """What servo wrote in a comment. An owner can have written something that only looks like it."""
    with contextlib.suppress(ValueError, TypeError, KeyError):
        r = json.loads(re.match(r"<!-- servo-review (.*?) -->", body)[1])
        known = re.fullmatch("[0-9a-f]{40,64}", r["commit"]) and r["round"] in ROUNDS and r["verdict"] in ("pass", "fail")
        r["remarks"] = [x for x in v if isinstance(x, str)] if isinstance(v := r.get("remarks"), list) else []  # an older servo: none
        return r if known and all(isinstance(b, str) for b in r["blockers"]) else None


def _comment(record: dict, rounds: int) -> str:
    """The record, for servo and for people. It cuts what is long in both, as GitHub takes 65,536 characters: remarks go first."""
    every = record["remarks"]
    for size in (1000, 300, 90):
        record["blockers"] = [b[:size] for b in record["blockers"][:30]]
        for left in range(len(every), -1, -1):
            record["remarks"] = every[:left]
            hidden = json.dumps(record).replace(">", "\\u003e")
            said = f"servo: **{record['verdict']}** for {record['commit'][:12]}, round {record['round']} of {rounds}"
            aside = "\n\nRemarks, which don't count for the verdict:" * bool(left) + _block(record["remarks"])
            text = f"<!-- servo-review {hidden} -->\n{said}{_block(record['blockers'])}{aside}"
            if len(text) < 65000 or size == 90 and not left:
                return text


def _block(items: list[str]) -> str:
    return ("\n\n```\n" + "\n".join(f"- {plain(x)}" for x in items) + "\n```") * bool(items)


def _before(change: Change, failed: list, answers: list[str]) -> str:
    """The blockers of every failed round, and the builder's answer: the commits since the last one, and what an owner wrote."""
    git, old, since = change.git, failed[-1][1]["commit"], ["not known"]
    said = [f"## Round {r['round']}\n\n" + "\n\n".join(r["blockers"]) for _, r in failed]
    with contextlib.suppress(Unknown):  # a commit that a forced push has replaced may not be on this computer
        since = [git.line("log", "--format=%n## Commit%n%n%B", change.head, f"^{old}", f"^{change.base}"), "Their diff is not known."]
        since[1:] = _diff(git, git.merged(change.base, old), git.merged(change.base, change.head))[:1]
    return "\n\n".join(["# Blockers", *said, "# Comments since", *answers, "# Commits since", *since])


def _diff(git: Git, old: str, new: str) -> tuple[str, list[str]]:
    """The change, and its binary files. Git shows nothing of those, and takes any file with a NUL byte for one: hence --text."""
    a, b = git.files(old), git.files(new)
    paths = [p for p in {**a, **b} if a.get(p) != b.get(p)]
    texts = git.texts(a, paths), git.texts(b, paths)
    binary = [p for p in paths if any("\ufffd" in t.get(p, "") for t in texts)]
    empty = git.line("hash-object", "-t", "tree", "--stdin")  # its attributes, so that the pull request's can't hide a file
    argv = [f"--attr-source={empty}", "diff-tree", "-r", "-p", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none"]
    out = git(*argv, "--text", old, new, "--", ":(top)", *(f":(top,exclude,literal){p}" for p in binary))
    out += git(*argv, old, new, "--", *(f":(top,literal){p}" for p in binary)) if binary else b""
    return out.decode("utf-8", "replace"), binary


def lay_out(change: Change, work: Path, pull: dict, before: str) -> str:
    """Write what the reviewer may read, and return the prompt. Of the project only regular files: a link could lead out of the folder."""
    git, docs = change.git, matcher(change.settings["docs"])
    decisions = {p: v for p, v in change.main.items() if docs(p) and DECISION.fullmatch(p)}
    files = over(decisions, change.after)
    diff, binary = _diff(git, change.base, git.merged(change.base, change.head))
    ready = [p for p, s in change.slices.items() if s.status == "ready" and s.id in dict(change.claimed)]
    texts = {f"{folder}/{p}": text for folder, tree, paths in (("project", files, files), ("main", change.main, binary),
             ("plan", change.main, [*ready, *(f"{Path(p).parent}/spec.md" for p in ready)])) for p, text in git.texts(tree, paths).items()}
    texts["pull-request.md"] = "\n\n".join([f"# {pull['title']}", pull["body"] or "", "# Tests of a bug fix", *change.fix_tests])
    texts["change.diff"] = f"{diff}\nThe word is\n{secrets.token_hex(4)}\n"
    for path, text in {**texts, **({"before.md": before} if before else {})}.items():
        name = re.sub(r"(?i)(^|/)\.((rg)?ignore|svn|hg|bzr|jj|sl)(?=/|$)", r"\g<0> (renamed)", path)  # what Grep obeys or passes over
        to = work / name.encode("utf-8", "backslashreplace").decode()  # a Mac refuses a name that isn't UTF-8
        if ".." in path.split("/") or to.exists():  # on a Mac, A.py and a.py are one file
            raise Unknown(f"can't lay out a file with the name {path}")
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_text(text.replace("\0", "␀"), encoding="utf-8", errors="replace")  # Grep passes over a file with a NUL byte
    listed = [f"- project/{p}: " + next((x[2:].strip() for x in text.splitlines() if x.startswith("# ")), "")
              for p, text in sorted(git.texts(change.main, decisions).items())  # older files have the status only in their text
              if (frontmatter(text).get("status") or "accepted").lower().startswith("accepted")]
    return Path(__file__).with_suffix(".md").read_text(encoding="utf-8").replace("{decisions}", "\n".join(listed) or "None.")


def ask(folder: Path, prompt: str, review: dict) -> tuple[str | None, dict, float, str]:
    """One reviewer: the verdict or None, its `blockers` and `remarks`, what it cost, and why there is no verdict.

    It has no tool that runs or writes anything. hopper's bench/walls has the proof for the options that keep it in."""
    claude, owner, work, home = shutil.which("claude"), pwd.getpwuid(os.getuid()), folder / "work", folder / "home"
    if not claude:
        return None, {}, 0, "claude is not installed"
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
        return None, {}, cost, f"Claude Code ended with {end.get('subtype')}, exit code {code}: {said[-300:]}"
    with contextlib.suppress(ValueError, KeyError, IndexError, TypeError, AttributeError):
        last = json.loads(said.splitlines()[-1])
        given, at = last.pop("remarks", []), r"[^\n:]+:\d+"
        both = last["blockers"], [r for r in given if isinstance(r, str)] if isinstance(given, list) else []
        blockers, remarks = ([re.sub("^project/", "", x.replace(f"{work}/", "")) for x in items] for items in both)
        if (set(last) == {"verdict", "read", "blockers"} and last["read"] == (work / "change.diff").read_text(encoding="utf-8").split()[-1]
                and last["verdict"] == ("fail" if blockers else "pass") and all(re.match(at, b) for b in blockers)):
            return last["verdict"], {"blockers": blockers, "remarks": [r[:500] for r in remarks if re.match(at, r)][:5]}, cost, ""
    return None, {}, cost, f"there is no pass or fail in its last line, in the form asked for: {said[-300:]}"
