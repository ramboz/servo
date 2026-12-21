---
status: done
---

# 052-01: Permissions, output format and time limit, from a file the owner commits

> **Partly superseded by bug 008 (owner decisions, 2026-12-20).** `allowed_commands` now names the project's test
> commands only, each granted exactly as written. `launch` refuses the `python3` and `git` entries shown here, since
> servo grants git itself; an empty or missing list is fine; edits come from the approved perimeter, not `acceptEdits`;
> `init` writes only `timeout_minutes`; and Copilot reads the file too. That changes criteria 1, 5, 7 and 9.

`.servo/launch.json` holds what a Claude worker may run and for how long:

```json
{"allowed_commands": ["python3", "git add", "git commit", "git status", "git diff", "git log"],
 "timeout_minutes": 40}
```

## Acceptance Criteria

1. For `--host claude`, `launch` prints `--output-format json`, `--permission-mode acceptEdits`, an
   `--allowedTools` value with one `Bash(<command> *)` rule for each `allowed_commands` entry, and
   `--disallowedTools "Bash(git push *)"`.
2. The printed command is bounded by `timeout_minutes`: after that long it interrupts Claude, and kills it if it
   is still running 60 seconds later. The bound is part of the one printed command, after the `env` prefix,
   which stays as it is today.
3. If the machine has neither `timeout` nor `gtimeout`, `launch` refuses with `no_timeout_command`.
4. Without `.servo/launch.json`, `launch --host claude` refuses with `no_launch_policy`, and the message shows a
   file that would work.
5. `launch` refuses with `bad_launch_policy` when the file is not a JSON object, has an unknown key, has an
   empty or missing `allowed_commands`, has an entry that is not plain words (a wildcard, a parenthesis, a
   comma or shell syntax), or has a `timeout_minutes` that is not a number above 0.
6. `check` pins the file. If it is added, changed or removed afterwards, `launch` refuses with
   `launch_policy_changed` until `check` and `approve` run again. Like the spend ceiling, a change to it does
   not count as new evidence for the repeat-failure stop.
7. `init` writes the file above when the target has none, and leaves an existing one alone, also with `--force`.
8. A refusal prints nothing on stdout and reserves no budget.
9. The Copilot and Codex commands are unchanged and need no `.servo/launch.json`.
