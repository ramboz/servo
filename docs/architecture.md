# Architecture: servo

servo is one of four small tools that share files, git and GitHub, never code. [jig's architecture page](https://github.com/ramboz/jig/blob/v3-lean/docs/architecture.md)
has the picture of all four. This page describes the design. What was shown to work is in
[status.md](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/status.md). The exact rules are in [spec 055](specs/055-one-check/spec.md).

## Two parts

| Part | Where it runs | AI | Result |
|---|---|---|---|
| The check, `servo check` | GitHub Actions, on each pull request. By hand in a checkout too | no | the required check `servo-tests-and-rules` |
| The review, `servo review <pull request>` | the owner's computer, started by hopper or by hand | yes, with the owner's Claude login | the required status `servo-code-review` |

## How the check comes to a verdict

1. **Read main.** `servo.json`, the slices with their tests, the decisions and the owner's files come from the branch that the pull request goes to.
2. **Compare.** The pull request is data at this point. servo sees which files change and what the change claims, and refuses what it can without running anything:
   an owner file changed together with code, a loosened criterion, an earlier decision that was edited, a secret in one of the commits.
3. **Run.** The project's checks and the acceptance tests run in a copy, with main's version of the owner's files and without a token or a key.
4. **Report.** The verdict is the exit code of servo itself. Nothing that the tests write can change it.

What it can't find out is "not known". That fails the check, and the reason is shown apart from what did fail.

### What a pull request can be

| It | servo wants |
|---|---|
| changes only documents and claims nothing | no secret in it; otherwise it passes |
| is a plan: owner files and documents, nothing else | the owner's merge. servo lists the tests and checks that it changes |
| sets a slice from `ready` to `done` | the slice's tests, from main, pass |
| has a title that starts with `fix`, and changes code | a test that fails on main's code and passes with the fix |
| changes code and claims nothing | the checks and the tests of finished slices pass. On a worker's branch this is refused |
| comes from a worker's branch, changes no code and adds a proposed decision | nothing; the worker stopped, and the owner decides |

## The review

It starts when the check has passed, and only for a slice or a fix. The reviewer gets the change, the slice or the bug, and the decisions in force. It can read that
copy of the project and nothing else, and runs no code. Its verdict counts for one commit. After two failed reviews, or as many as `review.rounds` on main says (1 to 6), the pull request is labelled `stuck` and the owner decides. An owner can
accept it with a comment, `servo: accept <reason>`. That stands in for the review, never for a test.

For pull requests that claim nothing, a second job sets `servo-code-review` with a text that starts with "not reviewed", so that the rule on GitHub is met. That job may write statuses, so it runs no code of the project.

Two things pass by design, and only the owner can judge them: code that claims nothing, and a plan that changes or removes an acceptance test that a slice on main
names. The status `servo-code-review` says so, and the `servo-tests-and-rules` job puts a warning with up to 10 file names on the pull request's page. A changed workflow isn't
among them: the workflow that would say it comes from the pull request.

## Who is trusted

| | |
|---|---|
| Main | trusted: rules, tests, slices and decisions are read from there |
| The pull request | not trusted: it is compared, and its code runs without tokens |
| The workflow file | comes from the pull request, so servo can't defend it. The branch rules and the owner's review of `.github/` have to |
| Who sets `servo-code-review` | anyone with write access can. So a worker must not have a login, which hopper sees to |

servo stops shortcuts and mistakes. Code that is written to deceive runs in the same job as the tests, so a person or a rule of the project still decides to merge.

## Code in this repo

| Folder | What |
|---|---|
| `check/` | the lean servo: the program, its action for GitHub and its tests. It is a plugin for Claude Code too, `servo`, whose skill starts the program ([ADR-0058](decisions/adr-0058-a-small-plugin-that-starts-the-program.md)) |
| `acceptance/` | the acceptance tests of the slices from spec 056 on, and of 055-06. They are the owner's |
| `bench/review/` | measures whether the reviewer finds a broken decision, and whether its walls hold |

The old servo, with its judge and its packages for three hosts, is on the branch `v1-poc`.

Python 3.9 or later with only the standard library, plus git. The review also needs `gh` and `claude`. Which decisions hold is in
[decisions.md](lean/decisions.md).
