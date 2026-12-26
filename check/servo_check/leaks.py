"""No secret goes in: every line that a commit of the pull request adds is looked at. The rules are jig's, and tokens count anywhere."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .git import Git, Unknown
from .project import ALLOWED
from .report import Report

KEY = re.compile(r"-----BEGIN (?:[A-Z0-9]{1,20} ){0,3}PRIVATE KEY(?: BLOCK)?-----")
# What makes that a key, and not code that looks for one: nothing else on its line, or the content, there or below.
FOLLOWS = re.compile(r"(?:\\+[nr]|[^\w\\])*(?:(?=[A-Za-z]{0,63}[0-9+/])[A-Za-z0-9+/=]{16,}|(?:Proc-Type|DEK-Info|Version|Comment):)")
# How the content of a private key starts, for one whose first line was there before.
CONTENT = re.compile(r"MII[\w+/]{3}IBA[AD][\w+/]{20}|MHcCAQEE[\w+/]{20}|MIG[HT]AgEA[\w+/]{20}|MC4CAQAwBQ[\w+/]{20}|b3BlbnNzaC1r" "ZXktdjE"
                     r"|MI[\w+/]{6}BgkqhkiG9w0BBQ|MI[\w+/]{5}GCSqGSIb3DQEF")
KEY_LINE = re.compile(r"""['"`]?[A-Za-z0-9+/=]{16,}(?:\\n)?['"`]?[ +,;]*""")
FORMATS = re.compile(  # lengths have an upper end, so that no line can make this slow
    r"(?:gh[opusr]_|github_pat_)\w{30,}|glpat-[\w-]{20,}|xox[a-z]-[\w-]{20,}|xapp-[0-9]-[\w-]{40,}|AIza[\w-]{35}|ya29\.[\w-]{20,}"
    r"|shpat_[0-9a-fA-F]{32}|dop_v1_[0-9a-f]{64}|pypi-[\w-]{50,}|GOCSPX-[\w-]{28}|hooks\.slack\.com/services/T\w+/B\w+/\w{20,}"
    r"|(?<![A-Za-z])(?:hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36}|[rs]k_(?:live|test)_[A-Za-z0-9]{20,}|sk-(?:or-v1-)?[0-9a-f]{32,}"
    r"|sk-(?=[\w-]{0,99}[0-9])(?=[\w-]{0,99}[a-z])(?=[\w-]{0,99}[A-Z])[\w-]{20,}|whsec_(?=[\w+/]{0,99}[0-9])[\w+/=]{24,}"
    r"|SG\.[\w-]{22}\.[\w-]{43}|dckr_pat_[\w-]{27}|hvs\.(?=[\w-]{0,99}[0-9])[\w-]{24,}|lin_api_[A-Za-z0-9]{40}|sbp_[0-9a-f]{40}"
    r"|AGE-SECRET-KEY-1[0-9A-Z]{58})|eyJ[\w-]{10,2000}\.eyJ[\w-]{10,2000}\.[\w-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}")
ASSIGNED = re.compile(r"(?:export\s+)?([\w.-]+)\s*(?:=|:\s)\s*(\S.*)")
SECRET = re.compile(r"secret|token|password|passwd|(?:api|access|private)[_-]?key", re.I)
PREFIXED = re.compile(r"(?:sk[-_]|pk_|rk_|gh[opusr]_|github_pat_|xox[a-z]-|xapp-|glpat-|AIza|ya29\.|eyJ|hf_|shpat_|npm_|dop_v1_)"
                      r"(?=\S*[0-9])[\w-]{16,}(?:\.[\w-]+)*")
# 40 characters with / or + are what a secret key of AWS looks like
MIXED = re.compile(r"(?!0[xX])(?=.*[A-Za-z])(?=.*[0-9])(?:[A-Za-z0-9]{20,}|(?=.*[a-z])(?=.*[A-Z])[A-Za-z0-9+/]{40})")
WORD = r"(?:[a-z]*|[A-Z]{1,5}(?=[0-9]))(?:[A-Z]{1,5}[a-z]{2,}|V?[0-9]{1,4}(?![0-9]))*"
NAMES = re.compile(f"{WORD}(?:[/+]{WORD})*")  # OAuth2TokenProvider, src/auth/v2
PLACEHOLDER = re.compile(r"[<$]|.*>$|[x*]{3,}$|.*(?:example|placeholder|change-?me|your|dummy|replace|todo|fixme|redacted|xxxx|sample"
                         r"|test-|fake)", re.I | re.S)


def _assigned(line: str) -> bool:
    found = ASSIGNED.fullmatch(line) if len(line) < 2000 else None
    if not found or not SECRET.search(found[1]):
        return False
    value = re.sub(r"""^(['"])(.*)\1$""", r"\2", re.split(r"\s#", found[2], maxsplit=1)[0].strip()).strip()
    return not PLACEHOLDER.match(value) and bool(PREFIXED.fullmatch(value) or MIXED.fullmatch(value) and not NAMES.fullmatch(value))


def _is_key(texts: list[str], i: int) -> bool:
    heads = [m.end() for m in KEY.finditer(texts[i])]
    below = "\n".join(texts[i:i + 6]) if heads else ""
    return bool(CONTENT.search(texts[i])) or any(end == len(texts[i]) or FOLLOWS.match(below, end) for end in heads)


def _hits(path: str, lines: dict[int, str]):
    """(line number, rule, what an exception has the digest of): a key with all its lines, an assignment, or a token."""
    end, texts = -1, [text.strip() for text in lines.values()]
    for i, (number, text) in enumerate(zip(lines, texts)):
        if i <= end:
            continue
        if _is_key(texts, i):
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
              "--no-color", "--src-prefix=", "--dst-prefix=", "--format=commit %H",
              given="".join(f"{sha} {p}\n" for sha, some in parents.items() for p in some).encode())
    diffs: dict[str, list[dict]] = {sha: [] for sha in parents}
    path, number, inside, sha = "", 0, False, ""
    for line in out.replace(b"\0", b"").decode("utf-8", "replace").split("\n"):  # without NUL, UTF-16 can be read too
        if line.startswith("commit "):
            sha = line[7:]
            diffs[sha].append({})
        elif line.startswith("diff --git "):
            inside, name = False, line[(len(line) - 12) // -2:]  # "diff --git name name"
        elif line.startswith("new file mode ") and not inside:
            diffs[sha][-1]["file name"] = {**diffs[sha][-1].get("file name", {}), name: name}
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
        found = [(sha, number, (path, rule, hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()), text)
                 for sha, path, lines in _added(git, base, head) for number, rule, text in _hits(path, lines)]
        found = [x for x in found if x[2] not in allowed]
        report.hidden = sorted({line for *_, text in found for line in text.split("\n") if len(line) > 15}, key=len, reverse=True)
        for sha, number, entry, _ in found:
            report.fail(f"commit {sha[:12]} adds a secret: {entry[0]}:{number}, {entry[1]}. Revoke it: once it has been pushed, removing "
                        f"it is not enough", f"If it is none, the owner adds this to {ALLOWED} on main:\n" + " | ".join((*entry, "why")))
    except Unknown as e:
        report.dunno(f"whether a commit adds a secret: {e}")
