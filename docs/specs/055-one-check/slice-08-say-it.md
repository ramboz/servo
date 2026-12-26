---
status: done
---

# 055-08: What nobody has checked is said where you merge

Two things pass by design, as only the owner can decide about them: a plan that changes acceptance tests, and a change that claims nothing, such as a bug fix titled `chore: …`. Today a person has to
open the job's log to notice. GitHub shows the text of the status `servo-review` right above the merge button, so that is where it has to stand.

A changed workflow isn't part of this. The workflow of a pull request comes from that pull request, and [ADR-0055](../../decisions/adr-0055-one-check-on-the-pull-request.md) rejected `pull_request_target`, so nothing that servo
says there could be relied on.

## Acceptance Criteria

1. A pull request that changes code and claims nothing gets `servo-review` as a success that starts with "nothing claimed" and goes on to say that code changed without proof or review, with the number of code files.
2. A plan that changes or removes an acceptance test that main has and that a slice on main names says so there, with the number of such tests and the name of the first. New tests alone don't count.
3. Both are also a warning on GitHub's page of the pull request, with the names of up to 10 files. It is a warning, not an error, and doesn't fail the check.
4. A pull request with only docs, or only new acceptance tests, has neither: a notice that is always there is not read.
5. What passed before still passes, and what failed still fails. `servo review` on such a pull request says the same as the job `unclaimed`.
6. The names come from the pull request, so they can't forge a message, a status or a line of the log. Texts are cut to what GitHub takes, and the number is never cut off.
7. The job that sets a status still runs nothing of the project, and a verdict of the review is still never replaced.

## Notes

- An "acceptance test that main has and that a slice on main names" counts whatever the slice's status is, `draft` too.
- A plan that also sets a slice to `done` claims something, so it is reviewed. The text then stands behind "waits for `servo review`", behind the
  verdict, and in "accepted by …", cut with the rest at 140 characters. The job sets no status for a claim unless one is there to take back, so
  until the review only the warning shows it.
- `test` files of the project aren't looked at here, so weakening one without a claim says only what the code files say.
- Without `--title`, `servo check` can't tell whether code is a bug fix, and gives no warning about code.
- The names in the status come from main. Names in the warning can be the pull request's: they are escaped as error messages are, `%` too, each cut
  at 200 characters.
- Four tests of 055-04 had the bare "nothing claimed" for a change of code. They now have the new text.
- **After a fresh review**, which found two blockers and one more fault: a name in the warning is hidden before it is cut, as half a secret isn't recognised. For what an owner accepted, the status has the reason first and then the number without a name, and
  a long reason is cut so that the number fits. And if the number changes after a repeated review said "nothing claimed", the job no longer puts an older verdict back.
- **The second review** found a fault that is older than this slice: a verdict that came within the second in which the job put an older one back was hidden by that. The job now
  tells its own copy from a new verdict.
