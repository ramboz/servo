"""The command line."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile

from .git import Git, Unknown
from .leaks import scan
from .report import Report
from .run import Proof
from .settle import Change, settle


def main() -> int:
    parser = argparse.ArgumentParser(prog="servo")
    check = parser.add_subparsers(dest="command", required=True).add_parser(
        "check", help="judge a pull request by main's rules",
        description="Exit 0: passed. 1: failed. 2: not known. 3: --static refused nothing.")
    check.add_argument("--base", required=True, help="where the pull request goes, such as origin/main")
    check.add_argument("--head", default="HEAD", help="the commit or branch to judge, checked out or not")
    check.add_argument("--branch", help="the name of the pull request's branch, if --head isn't it")
    check.add_argument("--title", help="the title of the pull request")
    check.add_argument("--static", action="store_true", help="run nothing of the project: no test, no check")
    check.add_argument("--json", action="store_true", help="the result as data on stdout, the lines on stderr")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    report = Report(args.json, args.static)
    folder = os.path.realpath(tempfile.mkdtemp(prefix="servo-"))
    try:
        _check(args, folder, report)
    except Unknown as e:
        report.dunno(str(e))
    except Exception as e:  # whatever it is, it is not a pass
        report.dunno(f"servo itself failed: {type(e).__name__}: {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return report.end()


def _check(args, folder: str, report: Report) -> None:
    here = Git(os.getcwd())
    git = Git(here.line("rev-parse", "--absolute-git-dir"))
    git.objects = os.path.abspath(here.line("rev-parse", "--git-path", "objects"))
    change = Change(git, args.base, args.head)
    report.say(f"judged by the rules of {args.base}, {change.base[:12]}")
    scan(git, change.base, change.head, change.main, report)
    for line in change.wrong:
        report.fail(line)
    if change.wrong:
        return
    # refs/heads/hopper/001-02, here or on a remote; HEAD or nothing for a commit
    ref = re.fullmatch(r"refs/(?:heads|remotes/[^/]+)/(.+)", git.line("rev-parse", "--symbolic-full-name", args.head))
    settle(change, args.title, args.branch or (ref and ref[1]), report)
    if args.head == "HEAD" and not args.branch and (files := here("status", "--porcelain").splitlines()):
        report.later(f"what is not committed: {', '.join(os.fsdecode(x[3:]) for x in files[:10])}{' …' * bool(files[10:])}")
    if args.static:
        report.later("the checks and the acceptance tests: the tests were not run")
    elif change.kinds["code"] or change.kinds["test"] or change.runs:
        proof = Proof(change, folder, report)
        sys.meta_path.clear()  # all is loaded: from here on, a file that the project's code wrote can't become part of servo
        proof.run()
    else:
        report.say(f"only docs{' and owner files' * bool(change.kinds['owner'])} changed: the checks were not run")
