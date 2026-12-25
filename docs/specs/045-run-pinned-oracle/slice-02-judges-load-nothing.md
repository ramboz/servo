---
status: draft
---

# 045-02: The oracle's judges load nothing from the target

The readiness judge runs with `JUDGE_ISOLATION` (`--tools "" --permission-mode plan --setting-sources ""`,
`skills/ready/ready.py:63`) from a scratch folder (`:973-978`). The oracle's own `cli` judges do not
(`skills/judge/score.py:508-512`, `:697-700`), and they inherit the Stop hook's environment
(`templates/stop-hook.sh:72-74`).

**Probe first, before any code.** On a real machine, with a stub model and no paid call (as in 052-02), answer:

- Does a `cli` judge that the gate starts during a launched run load the target's `.claude/settings.json`, its Stop
  hook and its `CLAUDE.md`?
- If it fires the target's Stop hook, does servo's gate run again inside the judge's session?
- With `--setting-sources ""` and its cwd outside the target, can the visual judge still read its two images by
  path, and what else must it be given?

If the probe shows something the criteria below do not expect, change them with the owner before building.

## Acceptance Criteria

1. The probe's answers are recorded in this file, with the Claude Code version and the date.
2. The text and rubric judge on the `cli` transport runs `claude -p` with `JUDGE_ISOLATION`'s flags, from a scratch
   folder outside the target.
3. The visual judge on the `cli` transport runs with the same flags, except that its tools are `Read` only, and from
   a folder outside the target. It still reads both images.
4. Neither judge's process gets `PEGBOARD_UNATTENDED`, `PEGBOARD_RUN_ID` or `SERVO_APPROVED_PINS`, so no hook that it
   loads treats it as the run. The judge's own variables, such as `SERVO_JUDGE_CLAUDE_BIN`, still reach it.
5. A test with no paid call pins each command line, its folder and its environment, and fails if a flag is dropped.
6. A frozen eval scores as before: no definition hash changes, nothing is re-frozen, and a judge reply in the same
   format gives the same score.
7. The `api` and `copilot` transports are unchanged.
8. `skills/ready/SKILL.md`'s item on what a judge loads by itself (`:377-379`) says what is left, and
   `docs/v1-field-trial.md` says that a target takes the change as any judge update, followed by `ready check` and
   `approve` for each goal.
