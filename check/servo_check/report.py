"""What servo found, for people and as data."""
from __future__ import annotations

import json
import sys


def plain(text: str) -> str:
    """One line with nothing in it that a terminal or GitHub's runner would obey."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


class Report:
    def __init__(self, as_json: bool, static: bool):
        self.as_json, self.static = as_json, static
        self.found: dict[str, list[str]] = {"FAILED": [], "NOT KNOWN": []}
        self.unseen: list[str] = []
        self.hidden: list[str] = []  # the secrets that were found, longest first
        self.claims: dict = {"slices": [], "fix": None}
        self.stopped = None

    def hide(self, text: str) -> str:
        for secret in self.hidden:
            text = text.replace(secret, "[hidden]")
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
            print(self.hide(json.dumps({"verdict": verdict, "static": self.static, "claims": self.claims, "stopped": self.stopped,
                              "reasons": sum(self.found.values(), []), "not_checked": self.unseen})))
        return code
