"""What servo found, for people and as data."""
from __future__ import annotations

import json
import os
import sys
from contextlib import suppress

from . import __version__

SUMMARY = 500_000  # bytes. The runner drops a job's summary above 1 MiB


def plain(text: str) -> str:
    """One line with nothing in it that a terminal or GitHub's runner would obey. The runner takes `##[…]` wherever it stands."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text).replace("##[", "## [")


class Report:
    def __init__(self, as_json: bool, static: bool):
        self.as_json, self.static = as_json, static
        self.found: dict[str, list[str]] = {"FAILED": [], "NOT KNOWN": []}
        self.unseen: list[str] = []
        self.warnings: list[str] = []  # what passes by design, and only the owner can judge
        self.notice = ""  # the same, for the text of the status, without names of the pull request's choosing
        self.hidden: list[str] = []  # the secrets that were found, longest first
        self.claims: dict = {"slices": [], "fix": None}
        self.stopped = None

    def hide(self, text: str) -> str:
        """In one pass over the text, however many values there are. Each has 16 characters or more."""
        if not self.hidden:
            return text
        of, values, starts = getattr(self, "_index", (None, set(), {}))
        if of is not self.hidden:
            values, starts = set(self.hidden), {}
            for value in values:
                starts.setdefault(value[:16], set()).add(len(value))
            self._index = self.hidden, values, starts
        spans: list[list[int]] = []
        for i in range(len(text) - 15):
            for size in starts.get(text[i:i + 16], ()):
                if text[i:i + size] in values:
                    if spans and i <= spans[-1][1]:
                        spans[-1][1] = max(spans[-1][1], i + size)
                    else:
                        spans.append([i, i + size])
        for start, end in reversed(spans):
            text = f"{text[:start]}[hidden]{text[end:]}"
        return text

    def say(self, text: str, mark: str = "", detail: str = "") -> None:
        lines = [f"{mark:<10}{plain(self.hide(text))}", *(f"  | {plain(x)}" for x in self.hide(detail).splitlines())]
        print(*lines, sep="\n", file=sys.stderr if self.as_json else sys.stdout, flush=True)
        if mark in self.found:
            self.found[mark] += lines

    def fail(self, text: str, detail: str = "") -> None:
        self.say(text, "FAILED", detail)

    def dunno(self, text: str, detail: str = "") -> None:
        self.say(text, "NOT KNOWN", detail)

    def warn(self, what: str, files: list[str]) -> None:
        """Not a failure. It names up to 10 files."""
        names = ", ".join(self.hide(p)[:200] for p in files[:10]) + " …" * bool(files[10:])  # hidden first: a cut one isn't found
        self.warnings.append(plain(self.hide(f"{what}: {names}")))
        self.say(f"{what}: {names}", "WARNING")

    def later(self, text: str) -> None:
        self.unseen.append(plain(text))

    def end(self) -> int:
        """Print the verdict. The exit code is 0 for a pass, 1 failed, 2 not known, 3 nothing refused but no test run."""
        verdict = "fail" if self.found["FAILED"] else "unknown" if self.found["NOT KNOWN"] else "pass"
        for text in self.unseen:
            self.say(f"not checked here: {text}")
        code, last = {"fail": (1, "failed"), "unknown": (2, "not known, which is not a pass")}.get(verdict) or (
            (3, "nothing refused, but the tests were not run: this is not a pass") if self.static else (0, "passed"))
        self.say(f"servo: {last}")
        if self.as_json:
            data = {"version": __version__, "verdict": verdict, "static": self.static, "claims": self.claims, "stopped": self.stopped,
                    "reasons": sum(self.found.values(), []), "not_checked": self.unseen}
            print(self.hide(json.dumps(data)).replace("##[", "##\\u005b"), flush=True)  # the same data, with nothing for the runner
        if os.environ.get("GITHUB_ACTIONS") == "true":
            self._on_the_page(sum(self.found.values(), []), last)
        return code

    def _on_the_page(self, reasons: list[str], last: str) -> None:
        """For the pull request's page, on GitHub. The text can be the pull request's: `%` would start an escape, and an indented
        block stays text. The annotations come last and in the log's stream, or they can land between a line and its details."""
        errors = [("error", x[:300]) for x in reasons if not x.startswith("  | ")][:10]
        for kind, line in [*errors, *(("warning", x) for x in self.warnings)]:
            print(f"::{kind} title=servo::" + line.replace("%", "%25"), file=sys.stderr if self.as_json else sys.stdout, flush=True)
        if not reasons:
            return
        block = "".join(f"    {x}\n" for x in reasons).encode()
        if len(block) > SUMMARY:
            block = block[:SUMMARY] + b"\n    (cut here: the log of the job has the rest)\n"
        with suppress(KeyError, OSError), open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(f"### servo: {last}\n\n" + block.decode(errors="ignore"))
