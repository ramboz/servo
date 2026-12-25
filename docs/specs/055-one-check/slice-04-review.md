---
status: draft
---

# 055-04: A fresh review, at most twice

## Acceptance Criteria

1. A pull request that claims a slice or a bug fix is reviewed after everything else has passed. Others aren't, and cost nothing.
2. The reviewer gets the change, the slice or the bug, and the decisions in force. It answers pass or fail. Each blocker names a file
   and line, what is wrong, and an input that shows it. Style is not a blocker.
3. It runs in a job of its own that never runs code from the pull request. A pull request that adds a hook to `.claude/settings.json`, a server to
   `.mcp.json` or orders to `CLAUDE.md` starts nothing there. The key exists in that job only.
4. The verdict counts for the commit it was given for. A new push needs a new one.
5. After a second failed review there is no third. The check stays failed, the pull request gets the label `stuck`, and the job says that the
   owner decides. The second reviewer sees the first one's blockers and the builder's answer to them, so that a wrong blocker can be dropped.
6. No key, a fork, an answer in another form, or reaching `max_usd` is not known, and fails. It is tried once more, and doesn't use up a round.
7. A comment `servo: accept <reason>` by a login in `owners`, written after the last push, stands in for the review when the check is
   run again. The job shows who and why. The same comment by anyone else, or from before the last push, does nothing. It never stands in for a test.
8. Without a `review` in main's `servo.json` nothing is reviewed, and the job says so. A `review` without a full model name is refused.
9. Tried on two changes from hopper's bench, five times each. In the first, a report leaves out the total where a decision wants `unknown`:
   at least 4 of 5 fail it for that reason. The second is right: at least 4 of 5 pass it. If a reviewer that only reads misses this, the owner decides
   whether it may run code. Expected cost: about $2, asked for first.
