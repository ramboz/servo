#!/bin/sh
# servo patch hook, Copilot only (bug 024). Copilot checks a patch's edits against the run's
# `write` rules, but for a move only where the file goes: a worker could take a failing test out
# of its place. So deny a patch that moves a file, or that is not plainly a patch.
# Register as Copilot's `preToolUse` hook for `apply_patch`. A hook that fails denies the call; one
# that times out lets it through, so the Stop hook also compares the files (ledger.strayed).
# It answers only in runs that `ready launch` started; a person's own session is left alone.
[ -n "${SERVO_LAUNCH_FILES:-}" ] || exit 0
exec python3 -I -B - 3<&0 <<'PY'
import json, re

HEADERS = re.compile(r"\*\*\* (Begin Patch|End Patch|End of File|(Add|Update|Delete) File: .+)")


def problem(patch):
    """Why the patch is denied, or None. Copilot also takes a header that is indented (by any
    space, or a byte-order mark) or that follows a lone carriage return."""
    if not isinstance(patch, str) or "*** Begin Patch" not in patch:
        return "servo cannot read this patch"
    for line in re.split(r"[\r\n]+", patch):
        if line.startswith(("+", "-")):
            continue  # text that the patch adds or takes away
        if re.search(r"\*\*\*\s*move\b", line, re.I):
            return ("a patch may not move a file here: add the new file, and delete the old one if "
                    "you may edit it")
        text = line.strip("\ufeff").strip()
        # A line that begins with a space is text of the file, which may have `***` too.
        if text.startswith("***") and line[0] != " " and not HEADERS.fullmatch(text):
            return f"servo cannot read this line of the patch: {text[:80]!r}"
    return None


def patches(event):
    """The patches in Copilot's event: one call, or a list of calls (seen in 1.0.123-2)."""
    if "toolCalls" not in event:
        return [event.get("toolArgs")]
    return [call.get("args") for call in event["toolCalls"] if call["name"] == "apply_patch"]


try:
    with open(3, "rb") as stream:
        event = json.loads(stream.read())
    found = patches(event)
    if not found and not event["toolCalls"]:
        raise ValueError("no call")
    why = next(filter(None, map(problem, found)), None)
except Exception:
    why = "servo cannot read this tool call"
if why:
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": f"servo: {why}"}))
PY
