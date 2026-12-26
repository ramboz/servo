"""No secret goes in: every line that a commit of the pull request adds is looked at. The rules are jig's, and tokens count anywhere."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .git import Git, Unknown
from .project import ALLOWED
from .report import Report

# The second part is how the content of a private key starts, for one whose first line was there before.
KEY = re.compile(r"-----BEGIN (?:[A-Z0-9]{1,20} ){0,3}PRIVATE KEY(?: BLOCK)?-----"
                 r"|MII[\w+/]{3}IBA[AD][\w+/]{20}|MHcCAQEE[\w+/]{20}|MIG[HT]AgEA[\w+/]{20}|MC4CAQAwBQ[\w+/]{20}|b3BlbnNzaC1rZXktdjE")
KEY_LINE = re.compile(r"""['"`]?[A-Za-z0-9+/=]{16,}(?:\\n)?['"`]?[ +,;]*""")
FORMATS = re.compile(  # lengths have an upper end, so that no line can make this slow
    r"(?:gh[opusr]_|github_pat_)\w{30,}|glpat-[\w-]{20,}|xox[a-z]-[\w-]{20,}|AIza[\w-]{35}|ya29\.[\w-]{20,}|shpat_[0-9a-fA-F]{32}"
    r"|dop_v1_[0-9a-f]{64}|(?<![A-Za-z])(?:hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36}|[rs]k_(?:live|test)_[A-Za-z0-9]{20,}"
    r"|sk-(?=[\w-]{0,99}[0-9])(?=[\w-]{0,99}[a-z])(?=[\w-]{0,99}[A-Z])[\w-]{20,})|eyJ[\w-]{10,2000}\.eyJ[\w-]{10,2000}\.[\w-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}")
ASSIGNED = re.compile(r"\s*(?:export\s+)?[\w.-]*(?:secret|token|password|passwd|api[_-]?key|access[_-]?key|private[_-]?key)[\w.-]*"
                      r"\s*(?:=|:\s)\s*(.+?)\s*", re.I)
PREFIXED = re.compile(r"(?:sk[-_]|pk_|rk_|gh[opus]_|github_pat_|xox|glpat-|AIza|ya29\.|eyJ|hf_|shpat_|npm_|dop_v1_)\S*")
MIXED = re.compile(r"(?!0[xX])(?=.*[A-Za-z])(?=.*[A-Z0-9])(?=.*[a-z0-9])[A-Za-z0-9]{20,}")
PLACEHOLDER = re.compile(r"[<$]|.*>$|[x*]{3,}$|.*(?:example|placeholder|change-?me|your-|dummy|replace|todo|fixme|redacted|xxxx|sample"
                         r"|test-|fake)", re.I | re.S)


def _assigned(line: str) -> bool:
    found = ASSIGNED.fullmatch(line) if len(line) < 2000 else None
    value = re.sub(r"""^(['"])(.*)\1$""", r"\2", found[1]).strip() if found else ""
    return not PLACEHOLDER.match(value) and bool(PREFIXED.fullmatch(value) or MIXED.fullmatch(value))


def _hits(path: str, lines: dict[int, str]):
    """(line number, rule, what an exception has the digest of): a key with all its lines, an assignment, or a token."""
    end, texts = -1, [text.strip() for text in lines.values()]
    for i, (number, text) in enumerate(zip(lines, texts)):
        if i <= end:
            continue
        if KEY.search(text):
            end = next((j for j in range(i, min(i + 200, len(texts))) if "-----END " in texts[j]), i)
            while "-----END " not in texts[end] and end + 1 < len(texts) and KEY_LINE.fullmatch(texts[end + 1]):
                end += 1
            yield number, "PEM private key block", "\n".join(texts[i:end + 1])
        elif _assigned(text) and not path.lower().endswith((".example", ".sample", ".template", ".dist")):
            yield number, "secret-named assignment", text
        else:
            yield from ((number, "AWS access key id" if x[0][:4] in ("AKIA", "ASIA") else "token in a known format", x[0])
                        for x in FORMATS.finditer(text) if not PLACEHOLDER.match(x[0]))


def _added(git: Git, base: str, head: str):
    """(commit, file, its added lines by number). In a merge, a line is added when no parent has it."""
    parents = {sha: rest or [""] for sha, *rest in map(str.split, git.line("rev-list", "--parents", f"{base}..{head}").splitlines())}
    cut = Path(git.folder, git.line("rev-parse", "--git-path", "shallow"))
    if cut.exists() and parents.keys() & set(cut.read_text().split()):
        raise Unknown("the history here is cut off, so commits are missing. Fetch all of it")
    out = git("-c", "core.quotePath=false", "diff-tree", "--stdin", "--always", "--root", "-p", "-U0", "--text", "--no-renames",
              "--no-textconv", "--no-ext-diff", "--no-color", "--dst-prefix=", "--format=commit %H",
              given="".join(f"{sha} {p}\n" for sha, some in parents.items() for p in some).encode())
    diffs: dict[str, list[dict]] = {sha: [] for sha in parents}
    path, number, inside, sha = "", 0, False, ""
    for line in out.replace(b"\0", b"").decode("utf-8", "replace").split("\n"):  # without NUL, UTF-16 can be read too
        if line.startswith("commit "):
            sha = line[7:]
            diffs[sha].append({})
        elif line.startswith("diff --git "):
            inside = False
        elif line.startswith("@@ "):
            inside, number = True, int(line.split("+")[1].split()[0].split(",")[0])
        elif line.startswith("+") and inside:
            diffs[sha][-1].setdefault(path, {})[number] = line[1:]
            number += 1
        elif line.startswith("+++ "):
            path = line[4:].rstrip("\t")
        elif line.startswith("Binary files "):
            raise Unknown(f"git shows no content: {line}")
    for sha, (first, *others) in diffs.items():
        if len(others) + 1 != len(parents[sha]):
            raise Unknown(f"git did not show all of commit {sha[:12]}")
        for path, lines in first.items():
            yield sha, path, {n: text for n, text in lines.items() if all(n in other.get(path, ()) for other in others)}
    for message in git("log", "-z", "--no-show-signature", "--format=%H%n%B", f"{base}..{head}").decode("utf-8", "replace").split("\0"):
        sha, *text = message.split("\n")
        yield sha, "commit message", dict(enumerate(text, 1))


def scan(git: Git, base: str, head: str, main: dict, report: Report) -> None:
    listed = [[x.strip() for x in line.split(" | ", 3)] for line in git.texts(main, [ALLOWED]).get(ALLOWED, "").splitlines()]
    allowed = {tuple(x[:3]) for x in listed if len(x) == 4 and x[3] and not x[0].startswith("#")}
    try:
        for sha, path, lines in _added(git, base, head):
            for number, rule, text in _hits(path, lines):
                entry = (path, rule, hashlib.sha256(text.encode("utf-8", "replace")).hexdigest())
                if entry not in allowed:
                    report.fail(f"commit {sha[:12]} adds a secret: {path}:{number}, {rule}. Revoke it: once it has been pushed, "
                                "removing it is not enough", f"If it is none, the owner adds this to {ALLOWED} on main:\n"
                                + " | ".join((*entry, "why")))
    except Unknown as e:
        report.dunno(f"whether a commit adds a secret: {e}")
