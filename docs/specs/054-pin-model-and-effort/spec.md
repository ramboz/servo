---
status: draft
---

# Spec 054: a launched run names its model and effort

## Why

The Claude command that `ready launch` prints has neither `--model` nor `--effort`, and it leaves out the user's settings
on purpose (spec 052). The worker gets whatever the project's settings, the environment or the host's defaults say that
day. The Copilot command names neither one either. The run ledger does not record them, so when a goal starts to
plateau, nobody can tell whether the model changed underneath it.

This matters now because Anthropic says to retest effort when moving from Opus 5.5 to 5.6: the levels do not match
between models. Its advice is to start at medium
([guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6), read
2026-12-23).

servo 0.x had this for its own loop ([spec 038](../038-per-node-model-tiering/spec.md),
[ADR-0047](../../decisions/adr-0047-per-node-model-tiering-and-escalation-ladder.md)). v1 removed that loop, and the
model placement went with it. This spec brings back only the placement and the record.

Checked in the hosts' documentation on 2026-12-23, not in a run:

- Claude Code: `--model` overrides `ANTHROPIC_MODEL`, but `CLAUDE_CODE_EFFORT_LEVEL` overrides `--effort`.
- Copilot CLI: `--model` overrides `COPILOT_MODEL`, and `--effort` takes `low`, `medium`, `high`, `xhigh` or `max`.

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [The launch policy pins model and effort](slice-01-pin.md) | — |
| 02 | [The ledger shows which models ran](slice-02-observed-model.md) | 01 |

## Not in scope

- Raising the model or effort after a plateau (038-03's ladder). servo v1 has no loop to do it in.
- The readiness judge and the frozen eval judges. The eval judges already name their model in their config; the readiness
  judge is one short call. Trigger to revisit: two machines give one goal different readiness verdicts.
- Codex, which `launch` refuses by default.
- Choosing the model for the owner. `init` writes no model.
- Reporting by effort in gauge. That is gauge's own spec, once the ledger has the field.

## Open questions for the owner

1. Should `launch` refuse a policy without a model? Proposed: no. `check` notes it, so existing targets keep working.
2. Does a new model or effort count as new evidence, so that a goal which plateaued may be launched again? Proposed: no,
   like the rest of the launch policy today. The owner can still use `ready.py override --reason`.
