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

## Notes

- **The `servo` job sets the status before it runs the check, not after.** What the project's commands leave running, or change on the runner, could
  otherwise reach the token that may write statuses. "Nothing claimed" needs no test result, and `servo` itself is required too. If the title or
  main's `servo.json` changes so that something is claimed after all, the job sets `servo-review` back to pending.
- **Rounds are counted from servo's comments** by logins in `owners`, not from statuses, which are lost with a commit that a forced push
  replaces. So whoever runs `servo review` has to be in `owners`. Each comment holds the verdict and the blockers. Only failed reviews count as
  rounds: after one that passed, a new push can have another.
- **The builder's answer** is what was committed since, with messages and diff, the `## Notes` of the slice, and comments by `owners` since. A comment
  alone is enough for a second review of the same commit. Without an answer, the same commit gets the same verdict again, for free.
- **The last push** is taken from GitHub's list of pushes to the branch, as the date of a commit says nothing about when it was pushed.
- An accepted pull request still needs a passed `servo` job. An owner can also accept one from a fork.
- `max_usd` is for one try. A review costs at most twice that, and a try whose cost Claude Code doesn't report counts as `max_usd`.
- The reviewer has to repeat a word from the end of the diff. An answer without it is not known, as it may not have read anything.
- What the pull request says is given in files. In the prompt, Claude Code would open a file that is named with an `@`.
- Without `review` on main, the status is a success that says "not reviewed", so that a required `servo-review` doesn't block everything.
- `review` takes `model` and `max_usd`, both needed, and nothing else. The rule for it is in `review.py`.
- The reviewer's walls: `python3 bench/review/walls.py` tries them with the real Claude Code and a stand-in for the model, for free. On 2.1.339 the four
  ways to read the copy worked, and all else was refused. Run it again after an update.
- Criterion 9, 2026-12-25, claude-sonnet-5-6: 5 of 5 failed the wrong change for ADR-0044, and 5 of 5 passed the right one, for $1.35
  (`bench/review/results.jsonl`). The right one is hopper's solution with one correction: that one printed `0.00` where the decision wants `unknown`. Before that, one review of each
  cost $0.26 with the same result. A mistake in the script, now fixed, swallowed the output of 22 more. Their verdicts and cost aren't known; at
  the same price it is about $2.90. The prompt was the same in all of them.
