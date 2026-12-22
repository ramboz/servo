---
status: DONE
severity: low
reported: 2026-12-21
regression_test: skills/ready/test_launch_jig.py::test_a_jig_worker_may_replace_its_review_trailer
---

# Bug 017: the launch rules deny the commit jig's review skill records its verdict with

> Reported as [issue 121](https://github.com/ramboz/servo/issues/121). The owner chose to fix it before the next
> beta ("Fix servo 121 and 120", 2026-12-22).

## Symptom

jig v3's `review` skill records its verdict with:

```
git -c trailer.ifexists=replace commit --amend --no-edit --trailer "Jig-Review: pass tree:<sha> <reviewer> covers:<ids>"
```

For a jig slice (`"jig"` in `.servo/launch.json`, bug 016), `ready launch` grants `git commit` with arguments, but
not this form, which starts with `git -c`. In a run on 2026-12-21 the worker was denied and retried without `-c`.
Without the option a second review adds a second `Jig-Review` line next to the stale one, and each review costs a
denied call.

## Root cause

The grant lists git subcommands (`GIT_WITH_ARGS`), each as `git <sub>`. Nothing grants an option before the
subcommand, and bug 016's note told the worker `git -c` is not granted.

## Fix

With `jig` in the launch policy, `launch` on Claude also grants exactly `git -c trailer.ifexists=replace commit`,
with arguments as `git commit` has them: `Bash(...)` and `Bash(... *)`. The note after the objective names it as the
way to amend jig's trailers and says any other `git -c` is not granted. Without `jig` nothing changes.

`git -c` in general stays ungranted: settings such as `core.fsmonitor` or `alias.*` run a command. After the
subcommand, `-c` is `git commit`'s own reuse-message option, not a setting.

## Limits

- **Not on Copilot.** Copilot's `shell(...)` rules match by prefix, and nobody has checked how it reads one that
  starts with `git -c`. If it matched on `git -c` alone, the rule would grant every setting, `core.fsmonitor`
  included. The second review raised this, so Copilot keeps its earlier grant, and its worker amends without `-c`.
  Granting it there waits for a live Copilot run and the owner's call.
- The Claude rule was not run against a live host (no paid probe). Claude's rule matches the words as written.

## Evidence

`Jig-Teeth` names the new test, which fails on `v1-poc` at 2ffcd57 (no rule) and passes here. bug 016's test now
expects the rule and the new note on Claude and no change on Copilot. A test checks that no `-c` rule is granted
without `jig`.
