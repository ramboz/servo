---
status: draft
---

# 054-02: The ledger shows which models ran

What was asked for is not always what ran. Anthropic says that Claude Code usually moves to another model when a safety
filter blocks a step, and a subagent can have a model of its own. servo already reads the host's session log for the cost;
this slice reads the model names there too.

## Acceptance Criteria

1. After a turn of a launched run, the ledger holds the names of the models that the host's session log shows for that
   run, each once. A run that used one model lists one; a run that changed model lists both. A subagent's model is
   listed too, also when the host keeps the subagent's log in a file of its own.
2. `spend status` shows that list for each run, beside the model that was asked for.
3. When the list has a model other than the pinned one, `spend status` marks the run. It is information only: the gate's
   verdict, the run's end and its cost do not change.
4. A log that is missing, unreadable or names no model gives an empty list and no error, and the cost is still recorded as
   today.
5. A name that the host writes differently from the policy for the same model, such as with a date at the end
   (`claude-opus-5-6-20261201` for `claude-opus-5-6`), is not marked as different. `claude-opus-5-5` is.
6. It works for Claude and Copilot, each tested with a recorded log of that host.
7. Effort is not listed as observed: spec 038's probe found that Claude's reply never reports it (2.1.321). `spend status`
   shows only the effort that was asked for.
