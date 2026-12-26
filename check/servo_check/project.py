"""The project's own files: servo.json, slices and decisions."""
from __future__ import annotations

import json
import re

CONFIG = "servo.json"
ALLOWED = ".jig/secret-allow"  # what looks like a secret and is none
SLICE = re.compile(r"((?:.*/)?)(\d+)-[^/]+/slice-(\d+[a-z]?)-[^/]*\.md", re.S)
LIKE_SLICE = re.compile(r"(?:.*/)?[^/]+/slice(?![a-z])[^/]*\.md", re.S | re.I)  # meant as one, as in jig
HOLDS_SLICES = re.compile(r"(?:.*/)?(?:specs|\d+-[^/]+)", re.S)
DECISION = re.compile(r"(?:.*/)?decisions/(?!(?:README|index)\.md$).*\.md", re.S | re.I)
ALWAYS_OWNED = [CONFIG, ALLOWED, ".github/workflows/**"]


def _texts(value) -> bool:
    """Names, or patterns from the top of the repo. `./a` would match nothing, and nobody would notice."""
    return isinstance(value, list) and all(isinstance(x, str) and x and x[0] != "/" and x[:2] != "./" for x in value)


NEEDED = ("checks", "run_tests", "owner_files", "docs", "tests")
RULES = {
    "checks": (lambda v: isinstance(v, dict) and v and all(isinstance(c, str) and c.strip() for c in v.values()),
               "at least one name with a command"),
    "run_tests": (lambda v: isinstance(v, str) and "{report}" in v and "{files}" in v, "a command with {report} and {files}"),
    "owner_files": (lambda v: _texts(v) and v, "a list of paths, not empty"),
    "docs": (_texts, "a list of paths"),
    "tests": (_texts, "a list of paths"),
    "setup": (lambda v: isinstance(v, str) and v.strip(), "a command"),
    "owners": (_texts, "a list of logins"),
    "workers": (_texts, "a list of branch names"),
    "timeout_minutes": (lambda v: type(v) in (int, float) and 0 < v <= 1440, "a number of minutes above 0"),
    "review": (lambda v: isinstance(v, dict), "an object"),
}


def config(text: str | None) -> tuple[dict, list[str]]:
    """The settings, and what is wrong with them."""
    if text is None:
        return {}, [f"not set up: there is no {CONFIG}"]
    try:
        found = json.loads(text)
    except (ValueError, RecursionError) as e:
        return {}, [f"{CONFIG} is not valid JSON: {e}"]
    if not isinstance(found, dict):
        return {}, [f"{CONFIG} is not valid: it has to be an object"]
    wrong = [f"`{k}` has to be {what}" for k, (good, what) in RULES.items() if (k in found or k in NEEDED) and not good(found.get(k))]
    return found, [f"{CONFIG} is not valid: {x}" for x in wrong + [f"`{k}` is not a setting" for k in found if k not in RULES]]


def matcher(patterns: list[str], owner: bool = False):
    """`*` stays in one folder, `**` doesn't, and the name of a folder means all in it. For owner files letter case doesn't matter, as on
    many disks, and any pattern also stands for what is below it: a link or a folder can't take its place."""
    wild = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}

    def translate(pattern: str) -> str:
        pattern = pattern.rstrip("/")
        pattern = pattern[:-3] if owner and pattern.endswith("/**") else pattern
        below = "(?:/.*)?" if owner or not re.search(r"[*?][^/]*$", pattern) else ""
        return "".join(wild.get(x, re.escape(x)) for x in re.split(r"(\*\*/|\*\*|\*|\?)", pattern)) + below
    regex = re.compile("|".join(map(translate, patterns)) or "(?!)", re.S | (re.I if owner else 0))
    return lambda path: regex.fullmatch(path) is not None


def frontmatter(text: str) -> dict[str, str]:
    """As jig reads it. A key given twice has both values, so that neither hides the other."""
    first, *rest = (x.strip() for x in text.split("\n"))
    found: dict[str, str] = {}
    for key, colon, value in (x.partition(":") for x in (rest[:rest.index("---")] if first == "---" and "---" in rest else ())):
        if colon:
            found[key.strip()] = f"{found.get(key.strip(), '')} {value.strip()}".strip()
    return found


class Slice:
    def __init__(self, path: str, text: str):
        folder, spec, part = SLICE.fullmatch(path).groups()
        self.text, self.id, self.key = text, f"{spec}-{part}", (folder, spec, part)
        front = frontmatter(text)
        self.status = front.get("status", "").lower()
        self.done = "done" in self.status.split()
        named = front.get("tests", "[]")
        named = named[1:-1].strip() or None if named[:1] == "[" and named[-1:] == "]" else named
        self.tests = [] if named is None else list(dict.fromkeys(x.strip().strip("'\"") for x in named.split(",")))

    def fixed_part(self) -> list[str]:
        """What a builder may not change: all but the status and `## Notes`. Empty lines don't count."""
        kept, notes, fences, block = [], False, 0, ""
        for line in filter(str.strip, self.text.split("\n")):
            fences += line.strip() == "---"
            mark = re.match(r" {0,3}(`{3,}|~{3,})([^`]*)$", line)  # in a block of code, `# comment` is no heading
            if block:
                block = "" if mark and mark[1].startswith(block) and not mark[2].strip() else block
            elif mark:
                block = mark[1]
            elif re.match(r"#{1,2}\s", line):
                notes = line.strip().lower() == "## notes"
            if not notes and not (fences == 1 and re.match(r"status\s*:", line)):
                kept.append(line)
        return kept


def number(path: str) -> str:
    """docs/decisions/adr-0063-new.md -> 0063"""
    found = re.match(r"(?:adr-)?(\d+)", path.rsplit("/", 1)[-1], re.I)
    return found.group(1) if found else path
