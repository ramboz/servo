"""What servo can tell without running any code: what a pull request changes, what it claims, and what main's rules say to that."""
from __future__ import annotations

import re

from .git import REGULAR, Git
from .project import ALWAYS_OWNED, CONFIG, DECISION, SLICE, Slice, config, frontmatter, matcher, number
from .report import Report


class Change:
    """A pull request, and what main says. The other parts of the check read this."""

    def __init__(self, git: Git, base: str, head: str):
        self.git, self.base, self.head = git, git.commit(base), git.commit(head)
        self.main, self.after = git.files(self.base), git.files(git.merged(self.base, self.head))
        self.changed = sorted(p for p in {*self.main, *self.after} if self.main.get(p) != self.after.get(p))
        self.settings, self.wrong = config(git.texts(self.main, [CONFIG]).get(CONFIG))
        if self.wrong:
            return
        docs, self.is_test = matcher(self.settings["docs"]), matcher(self.settings["tests"])
        self.slices, self.slices_after = (
            {p: Slice(p, text) for p, text in git.texts(files, [p for p in files if docs(p) and SLICE.fullmatch(p)]).items()}
            for files in (self.main, self.after))
        named = {t.lower() for s in self.slices.values() for t in s.tests}
        owned = matcher([*self.settings["owner_files"], *ALWAYS_OWNED], owner=True)
        self.is_owned = lambda p: owned(p) or p.lower() in named
        self.kinds: dict[str, list[str]] = {"owner": [], "test": [], "docs": [], "code": []}
        for p in self.changed:
            self.kinds["owner" if self.is_owned(p) else "test" if self.is_test(p) else "docs" if docs(p) else "code"].append(p)
        self.claimed: list[tuple[str, list[str]]] = []  # slice id, its tests on main. Two projects may both have a 001-01
        self.runs: dict[str, list[str]] = {}  # acceptance test -> the slices that name it
        self.fix_tests: list[str] = []  # the tests of a claimed bug fix

    def verb(self, path: str) -> str:
        return "adds" if path not in self.main else "removes" if path not in self.after else "changes"


def settle(change: Change, title: str | None, branch: str | None, report: Report) -> None:
    worker = bool(branch) and matcher(change.settings.get("workers", []))(branch)
    code, tests = change.kinds["code"], change.kinds["test"]
    _owner_files(change, worker, report)
    proposed = _decisions(change, bool(code or worker), report)
    _slices(change, bool(code or worker), report)
    done = [s for s in change.slices.values() if s.done] if code or tests else []
    for sid, names in [*change.claimed, *((s.id, s.tests) for s in done)]:
        for t in names:
            if change.main.get(t, ("",))[0] in REGULAR:
                change.runs.setdefault(t, []).append(sid)
            else:
                report.dunno(f"slice {sid} is done and names {t or 'an empty name'}, which is no file on main")
    if bare := sum(not s.tests for s in done):
        report.say(f"{bare} done slices without tests are not looked at")

    fix = bool(code) and (None if title is None else bool(re.match(r"\s*fix\b", title, re.I)))
    if fix:
        report.say("claims a bug fix")
        change.fix_tests = [p for p in tests if change.after.get(p, ("",))[0] in REGULAR]
        if not change.fix_tests:
            report.fail("the bug fix is not proven: no test is added or changed that could show it")
    report.claims = {"slices": [sid for sid, _ in change.claimed], "fix": fix}
    who = f"{branch} is a worker's branch"
    if fix is None:
        report.later("whether this is a bug fix, which needs a proof. The title says so: --title"
                     + (f". {who} and has to claim something" if worker and not change.claimed else ""))
    if branch is None and change.settings.get("workers"):
        report.later("the rule for workers, as the name of the branch is not known: --branch")
    if worker and proposed and not code and not change.claimed:
        report.stopped = number(proposed[0])
        report.say(f"stopped: {', '.join(map(number, proposed))} is proposed")
    elif worker and len(change.claimed) > 1:
        report.fail(f"{who} and may claim one slice, not {len(change.claimed)} slices")
    elif not change.claimed and not fix:
        report.say("nothing claimed")
        if worker and fix is False:
            report.fail(f"{who} and has to claim a slice or a bug fix")
    if change.claimed or fix:
        report.later("the review (servo-review)")


def _owner_files(change: Change, worker: bool, report: Report) -> None:
    owned = change.kinds["owner"]
    listed = [f"{change.verb(p)} {p}" for p in owned]
    if CONFIG in owned:
        old, (new, wrong) = change.settings, config(change.git.texts(change.after, [CONFIG]).get(CONFIG))
        for line in wrong:
            report.fail(f"with this {CONFIG} on main, every pull request would fail: {line}")
        for a, b, what in () if wrong else ((old["checks"], new["checks"], "check"), (old, new, f"{CONFIG}:")):
            listed += [f"{'adds' if k not in a else 'removes' if k not in b else 'changes'} {what} {k}"
                       for k in {**a, **b} if a.get(k) != b.get(k)]
    if owned and (worker or change.kinds["code"] or change.kinds["test"]):
        report.fail("changes owner files, which only a plan may: a pull request with nothing but those and docs, and not by "
                    "a worker", "\n".join(listed))
    elif owned:
        report.say("a plan: the owner's approval is what counts. It", detail="\n".join(listed))


def _decisions(change: Change, strict: bool, report: Report) -> list[str]:
    """The proposed decisions that this adds."""
    changed = [p for p in change.kinds["docs"] if DECISION.fullmatch(p)]
    texts = change.git.texts(change.after, changed)
    new = [p for p in changed if p not in change.main and frontmatter(texts.get(p, "")).get("status", "").lower() == "proposed"]
    for p in changed if strict else ():
        if p not in new:
            report.fail(f"{change.verb(p)} the decision {p}. With code, or by a worker, one may only be added, as `status: proposed`")
    return new


def _slices(change: Change, strict: bool, report: Report) -> None:
    """Find the claims, and refuse those that main doesn't back."""
    unclaimed = [p for p in change.kinds["docs"] if SLICE.fullmatch(p)]
    for path, new in sorted(change.slices_after.items()):
        # as main has it, also when its file has moved
        old = change.slices.get(path) or next((s for s in change.slices.values() if s.key == new.key), None)
        if path not in unclaimed or not new.done or (old and old.done):
            continue
        unclaimed.remove(path)
        gone = [t or "(empty)" for t in old.tests if change.main.get(t, ("",))[0] not in REGULAR] if old else []
        why = ("it is missing on main" if not old else f"on main it is {old.status or 'without a status'}, not ready"
               if old.status != "ready" else "it has no `tests:` on main" if not old.tests else
               f"main has no file {', '.join(gone)}" if gone else "")
        report.say(f"claims slice {new.id}")
        change.claimed.append((new.id, [] if why else old.tests))
        if why:
            report.fail(f"slice {new.id} can't be claimed: {why}. To build it, merge the plan first")
        if old and old.fixed_part() != new.fixed_part():
            report.fail(f"slice {new.id}: only its `status` and its `## Notes` may differ from main")
    for path in unclaimed:
        if strict or path in change.after and path not in change.slices_after:  # a link in its place, which jig would follow
            report.fail(f"{change.verb(path)} {path}, a slice that is not claimed")
