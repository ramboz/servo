---
status: ready
---

# Spec 052: the Claude command `ready launch` prints works on its own

## Why

A dispatcher runs the printed command exactly as printed and adds nothing. Today that command cannot work
unattended (issues 91, 92, 96): nothing may approve edits or commits, its cost is not readable, it has no time
limit, and the worker starts with the user's personal plugins, connectors, instructions and memory. The worker
also finds out which commands it may run by being refused.

Checked on Claude Code 2.1.339 against a local stub model, so without a paid call:

- `--setting-sources project` with `--strict-mcp-config` keeps the plugins the project enables and servo's Stop
  hook, also in a linked worktree. It drops plugins and MCP servers that only the user enables.
- It does not drop everything personal. In a clone under the home folder, Claude still reads
  `~/.claude/CLAUDE.md`, because it looks in every parent folder, and it still reads its auto-memory. The
  `claudeMdExcludes` and `autoMemoryEnabled` settings remove both. The first request went from 113 kB to 60 kB.

## Slices

| # | Slice |
|---|---|
| 01 | Permissions, output format and time limit, from a file the owner commits |
| 02 | Isolation from the user's personal setup |
| 03 | The worker is told which commands it may run |

## Not in scope

- Copilot's and Codex's commands, which stay as they are.
- A sandbox. An allowed `python3` can run anything, `git push` included. The lists stop drift, not an attack.
- Pushing the branch or opening a pull request (hopper's work).
- Importing or calling jig.
