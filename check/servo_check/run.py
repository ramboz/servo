"""Running what main asks for, reading what its tests report, and saying what came of it."""
from __future__ import annotations

import os
import shlex
import signal
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

from .git import REGULAR, lay_out, over
from .report import Report
from .settle import Change

PASSED_ON = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "USER", "LOGNAME", "SHELL", "CI", "VIRTUAL_ENV",
             "LD_LIBRARY_PATH", "JAVA_HOME", "GOROOT", "PYENV_ROOT", "RUSTUP_HOME", "DEVELOPER_DIR")


class Ran(NamedTuple):
    """A test file that was run. `state` is as in a Report. `cases` has the results by test."""
    state: str
    why: str
    output: str
    cases: dict[str, set] = {}


class Copy:
    """One copy of the project, in which its commands run. `keep` has main's owner files."""

    def __init__(self, folder: str, keep: dict[Path, bytes], minutes: float):
        self.folder, self.keep, self.minutes = folder, keep, minutes
        self.env = {k: os.environ[k] for k in PASSED_ON if k in os.environ}
        self.env.update(HOME=tempfile.mkdtemp(prefix="home-", dir=os.path.dirname(folder)), GIT_CONFIG_NOSYSTEM="1",
                        GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="false", GIT_SSH_COMMAND="false")

    def run(self, command: str) -> tuple[int, str, str]:
        """The exit code, why that is no answer or "", and the end of the output."""
        for path, content in self.keep.items():  # whatever an earlier command did to them
            if not path.is_file() or path.read_bytes() != content:
                path.write_bytes(content)
        with tempfile.TemporaryFile() as out:  # not a pipe: a process left behind would keep it open
            child = subprocess.Popen(["/bin/sh", "-c", command], cwd=self.folder, env=self.env, stdin=subprocess.DEVNULL,
                                     stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            problem = ""
            try:
                code = child.wait(self.minutes * 60)
            except subprocess.TimeoutExpired:
                code, problem = 0, f"stopped after {self.minutes:g} minutes"
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):  # nothing is left of the group
                    pass
                child.wait()
            out.seek(max(0, out.seek(0, os.SEEK_END) - 6000))
            tail = "\n".join(out.read().decode("utf-8", "replace").splitlines()[-40:])
        if code in (126, 127):
            problem = "command not found, or not one that can run"
        elif code < 0 or 128 < code <= 192:  # a shell reports a signal as 128 and its number
            problem = f"killed by signal {-code if code < 0 else code - 128}"
        return code, problem, tail

    def test(self, run_tests: str, name: str) -> Ran:
        """Run one test file. On its own, so that every test in the report is one of this file, whatever the runner calls it."""
        path = os.path.join(tempfile.mkdtemp(prefix="report-", dir=os.path.dirname(self.folder)), "report.xml")
        file = shlex.quote(f"./{name}" if name.startswith("-") else name)
        code, problem, output = self.run(run_tests.replace("{report}", shlex.quote(path)).replace("{files}", file))
        if problem:
            return Ran("NOT KNOWN", problem, output)
        try:
            cases = {k.replace(self.folder, ""): v for k, v in results(_read(path), self.folder, name).items()}
        except OSError:
            return Ran("NOT KNOWN", f"no report was written (exit {code})", output)
        except (ElementTree.ParseError, ValueError, LookupError) as e:
            return Ran("NOT KNOWN", f"the report is not readable: {e}", output)
        bad, good, skipped = ([k for k, v in cases.items() if v & x] for x in ({"failure", "error"}, {"passed"}, {"skipped"}))
        if bad:
            return Ran("FAILED", f"{len(bad)} of {len(cases)} tests failed: {', '.join(bad[:5])}", output, cases)
        if not good:
            return Ran("NOT KNOWN", f"no test passed, {len(skipped)} skipped", output, cases)
        if code:
            return Ran("NOT KNOWN", f"its tests passed, but the command ended with exit {code}", output, cases)
        return Ran("ok", f"{len(good)} passed" + (f", {len(skipped)} skipped" if skipped else ""), "", cases)


def _read(path: str) -> bytes:
    with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        about = os.fstat(f.fileno())
        if not stat.S_ISREG(about.st_mode) or about.st_size > 50_000_000:
            raise OSError("not a file of a sane size")
        return f.read()


class _Tree(ElementTree.TreeBuilder):
    def doctype(self, *_) -> None:
        raise ValueError("it has a DOCTYPE, which can hide things")


def results(content: bytes, folder: str, file: str) -> dict[str, set]:
    """Test name -> its results in a JUnit report: passed, failure, error, skipped. Raises for what is not one. Node's runner
    reports a file without tests, and one that can't be loaded, as a test with the file's name: that is none, or an error."""
    root, cases = ElementTree.fromstring(content, ElementTree.XMLParser(target=_Tree())), {}
    if root.tag not in ("testsuites", "testsuite"):
        raise ValueError(f"it starts with <{root.tag[:40]}>")
    for parent in root.iter():
        found = {x.tag for x in parent} & {"failure", "error", "skipped"}
        if parent.tag == "testcase":
            idle = parent.get("status", "").lower() in ("notrun", "disabled", "skipped", "ignored", "pending")
            if parent.get("name") and os.path.normpath(os.path.join(folder, parent.get("name"))) == os.path.join(folder, file):
                if not found:
                    continue
                found = {"error"}
            name = f"{parent.get('classname', '')} {parent.get('name', '')}".strip()
            cases.setdefault(name, set()).update(found or {"skipped" if idle else "passed"})
        elif found:
            cases["(outside a test)"] = found
    return cases


class Proof:
    """Lays out the copies when it is made, so that no git runs after the project's first command."""

    def __init__(self, change: Change, folder: str, report: Report):
        self.change, self.report, self.run_tests = change, report, change.settings["run_tests"]
        self.built = bool(change.kinds["code"] or change.kinds["test"])
        owned = {p: v for p, v in change.main.items() if change.is_owned(p)}
        theirs = {p: v for p, v in change.after.items() if not change.is_owned(p)}
        self.new = self._copy(f"{folder}/new", over(owned, theirs), owned)
        if self.built and (change.claimed or change.fix_tests):  # main's code, with the pull request's tests
            tests = {p: v for p, v in theirs.items() if change.is_test(p)}
            code = {p: v for p, v in change.main.items() if not change.is_test(p)}
            self.old = self._copy(f"{folder}/old", over(owned, over(tests, code)), owned)
        else:
            self.old = None

    def _copy(self, folder: str, files: dict, owned: dict) -> Copy:
        lay_out(self.change.git, files, self.change.head, folder)
        keep = {Path(folder, p): Path(folder, p).read_bytes() for p, (mode, _) in owned.items() if mode in REGULAR}
        return Copy(folder, keep, self.change.settings.get("timeout_minutes", 10))

    def run(self) -> None:
        if self.report.hidden:
            self.report.later("the checks and the acceptance tests: they could print the secret, so they were not run")
            return
        why, output = self._set_up(self.new)
        if why:
            self.report.dunno(f"setup: {why}. What needs it was not run", output)
            return
        # The tests before the checks, and main's code last: what runs first can't be spoiled by what runs later.
        ran = {t: self.new.test(self.run_tests, t) for t in sorted(self.change.runs)}
        for t, r in ran.items():
            self.report.say(f"{t} (slice {', '.join(self.change.runs[t])}): {r.why}", r.state, r.output)
        fixed = {t: self.new.test(self.run_tests, t) for t in self.change.fix_tests}
        for name, command in self.change.settings["checks"].items() if self.built else ():
            code, problem, output = self.new.run(command)
            self.report.say(f"check {name}{': ' * bool(problem or code)}{problem or (f'exit {code}' if code else '')}",
                            "NOT KNOWN" if problem else "FAILED" if code else "ok", output if problem or code else "")
        why, output = self._set_up(self.old) if self.old else ("", "")
        if why:  # only a bug fix needs main's code to run
            self.report.say(f"setup on main's code: {why}. " + ("So nothing shows the bug" if fixed else "Whether there was "
                            "something left to build is not known"), "NOT KNOWN" if fixed else "", output if fixed else "")
            return
        for sid, tests in self.change.claimed:
            if tests and all(ran[t].state == "ok" for t in tests) and (
                    not self.old or all(self.old.test(self.run_tests, t).state == "ok" for t in tests)):
                self.report.say(f"slice {sid}: its tests pass on main's code too, nothing was left to build")
        if fixed:
            self._bug_fix(fixed)

    def _set_up(self, copy: Copy) -> tuple[str, str]:
        """What went wrong, or "", and the output."""
        code, problem, output = copy.run(self.change.settings.get("setup", ":"))
        return problem or (f"exit {code}" if code else ""), output

    def _bug_fix(self, fixed: dict[str, Ran]) -> None:
        reasons = []
        for name, new in fixed.items():
            passed = [case for case, found in new.cases.items() if found == {"passed"}]
            if not passed:
                reasons.append(f"{name}: no test passes with the fix ({new.why})")
                continue
            was = self.old.test(self.run_tests, name)
            # Some runners give two tests one name. If one of them failed there and all pass here, that is the proof
            if proof := [case for case in passed if {"failure"} <= was.cases.get(case, set()) <= {"failure", "passed", "skipped"}]:
                self.report.say(f"{name}: {proof[0]} fails on main's code and passes with the fix", "ok")
                return
            found = set().union(*was.cases.values())
            reasons.append(f"{name}: " + (
                "an error on main's code, such as an import that fails, is not a failed test" if "error" in found else
                "what fails on main's code doesn't pass with the fix" if "failure" in found else
                "passes on main's code already" if was.state == "ok" else f"nothing failed on main's code: {was.why}"))
        self.report.fail("the bug fix is not proven: no test fails on main's code and passes with the fix", "\n".join(reasons))
