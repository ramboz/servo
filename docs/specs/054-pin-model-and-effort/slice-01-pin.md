---
status: draft
---

# 054-01: The launch policy pins model and effort

`.servo/launch.json` may name a model and an effort for each host:

```json
{"allowed_commands": ["python3 -m pytest", "pytest"], "timeout_minutes": 40,
 "claude": {"model": "claude-opus-5-6", "effort": "medium"},
 "copilot": {"model": "claude-opus-5.6"}}
```

## Acceptance Criteria

1. With `claude.model` and `claude.effort` set, `launch --host claude` prints `--model <model>` and `--effort <effort>`.
   With `copilot.model` and `copilot.effort` set, `launch --host copilot` prints Copilot's own flags for them.
2. Each key is optional on its own. With only `model`, no effort flag is printed, and the reverse. With neither, the
   command is the same as today.
3. One host's entry never reaches the other's command.
4. For Claude, a pinned effort holds when `CLAUDE_CODE_EFFORT_LEVEL` has another value in the caller's environment or in the
   project's settings. With `high` there and `medium` in the policy, the run uses `medium`.
5. The printed command keeps its `env NAME=value ...` prefix, with no option such as `-u` before the names: hopper reads
   `PEGBOARD_RUN_ID` from it.
6. `effort` is `low`, `medium`, `high`, `xhigh` or `max`. Anything else, such as `ultracode`, `Medium` or `""`, is refused
   with `bad_launch_policy`, and the message lists the five.
7. `model` is one word of plain characters. An empty one, one with a space or shell syntax, or one that starts with `-` is
   refused with `bad_launch_policy`, and so is an unknown key inside `claude` or `copilot`.
8. A name that can move to another model (`opus`, `sonnet`, `haiku`, `fable`, `default`, `auto`) is refused with
   `bad_launch_policy`, and the message asks for a full model name. `claude-opus-5-6` is accepted.
9. `check` notes a policy that names no model or no effort for the chosen host. The note does not change the verdict.
10. The ledger's `launch` line records the model and effort that were asked for, and `spend status` shows them for each run.
    Without a pin, both are `null`. Ledger lines written before this slice still read, and show `null`.
11. Changing the policy after `check` still refuses the launch until `check` and `approve` run again, and is still no new
    evidence for the repeat-failure stop.
12. A refusal prints nothing on stdout and reserves no budget.
