---
status: ready
---

# 055-04: A fresh review, at most twice

`servo review <pull request>` runs on the owner's computer with their Claude login. hopper calls it for its own work; a person can call it too.

## Acceptance Criteria

1. A pull request that claims a slice or a bug fix is reviewed after the `servo` check has passed. The result is the commit status `servo-review`.
   Others aren't reviewed and cost nothing: for them the `servo` job sets that status itself, with "nothing claimed".
2. The reviewer gets the change, the slice or the bug, and the decisions in force. It answers pass or fail. Each blocker names a file
   and line, what is wrong, and an input that shows it. Style is not a blocker.
3. It never runs code from the pull request, and has tools to read only that copy of the project: no shell, no network, nothing else in the home folder.
   A pull request that adds a hook to `.claude/settings.json`, a server to `.mcp.json` or orders to `CLAUDE.md` starts nothing.
4. The verdict counts for the commit it was given for. A new push needs a new one.
5. After a second failed review there is no third. The check stays failed, the pull request gets the label `stuck`, and the status says that the
   owner decides. The second reviewer sees the first one's blockers and the builder's answer to them, so that a wrong blocker can be dropped.
6. No Claude login, a fork, an answer in another form, or reaching `max_usd` is not known, and fails. It is tried once more, and doesn't use up a round.
7. A comment `servo: accept <reason>` by a login in `owners`, written after the last push, stands in for the review when it is
   run again. The status shows who and why. The same comment by anyone else, or from before the last push, does nothing. It never stands in for a test.
8. Without a `review` in main's `servo.json` nothing is reviewed, and the job says so. A `review` without a full model name is refused.
9. Tried on two changes from hopper's bench, five times each. In the first, a report leaves out the total where a decision wants `unknown`:
   at least 4 of 5 fail it for that reason. The second is right: at least 4 of 5 pass it. If a reviewer that only reads misses this, the owner decides
   whether it may run code. Expected cost: about $2.
