---
status: DONE
severity: medium
reported: 2026-12-22
regression_test: skills/ready/test_launch_copilot_home.py::test_a_copilot_worker_does_not_get_the_users_setup
---

# Bug 023: a Copilot worker loads the user's personal setup

> Reported as [issue 133](https://github.com/ramboz/servo/issues/133) after the first live Copilot run. The owner
> asked for the fix.

## Symptom

A review subagent of the worker loaded a personal skill, and personal MCP servers started beside the worker. One wrote a
log file into the worktree. The worker's tool list had the servers' tools, some of which write to systems where the user
is signed in. None was called. A Claude worker gets neither (`--setting-sources project --strict-mcp-config`).

## Root cause

Copilot loads skills, instructions, agents, hooks, plugins and MCP servers from its home folder in every project.
`launch` left the run in the user's own home.

## Fix

The printed command sets `COPILOT_HOME` to a folder for workers, empties the two variables that add personal folders,
and passes `--disable-builtin-mcps`. The owner makes that folder once and signs in there. `launch` refuses a folder that
is not safe to use (`copilot_home`); the `ready` skill lists the cases.

- **Why not `--disable-mcp-server` for each server.** It covers MCP servers only, needs their names on the command line,
  and misses one that is added after `launch`. No flag leaves out personal skills. `--no-custom-instructions` also
  drops the project's `AGENTS.md`.
- **Why the owner signs in.** servo must not copy a sign-in. Without one in the folder, Copilot silently took the sign-in
  of `gh`, whose active account may be another one than the user's Copilot account. So that is refused.
- **Hooks.** servo's Stop hook is in the repository, so it does not depend on the home. jig's comes from its plugin, so
  each plugin that the project enables must be on in the home. servo reads that from `copilot plugin list --json`.

## What was measured

Not a real run: no `copilot -p` and no model. With Copilot CLI 1.0.129 on macOS, its SDK opened a session in a test
project with its own skill and `AGENTS.md`:

| Home | Loaded, besides the built-in skills |
|---|---|
| with a personal skill, instructions and an MCP server | all three, and the project's own |
| new, with one plugin installed | the project's skill and `AGENTS.md`, and the plugin's skill |

In a second session a local stand-in for the model wrote down the tools it was offered. With an MCP server in the home,
its tool was among them; with the new home, none was. A call to that tool asked for permission, and did not run when
that was refused. The repository's own test uses a stand-in for the CLI, so it checks only the command.

The review then found that an approval saved in a home ("don't ask again") lets its command run in a session without
a question, and that a language server listed there is loaded. `launch` refuses a home with either.

`COPILOT_SKILLS_DIRS` and `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` each added a folder to the new home's session, and nothing
when empty. `launch`'s check accepted and refused the same two homes with the real `copilot plugin list`.

## Limits

- MCP servers of the project (`.mcp.json`) and of its plugins still start, as part of the repository's setup. On Claude
  they do not. The printed rules grant no MCP tool.
- `COPILOT_PROVIDER_*` and `COPILOT_PROVIDERS_CONFIG`, set where the command runs, still choose a model provider.
- Skills and agents that an organisation shares through the account are not covered.
- `launch` sees that an account is recorded in the home, not that its sign-in still works.
- The worker's sessions and logs are in the new home, not in `~/.copilot`.

## Not checked

- A real `copilot -p` run with the new home, which costs credits, and a sign-in made in it.
- That jig's Stop hook fires there. Its plugin's skills load, as the table shows for a test plugin.
- Linux.
