---
status: ready
---

# 052-02: Isolation from the user's personal setup

## Acceptance Criteria

1. For `--host claude`, `launch` prints `--setting-sources project` and `--strict-mcp-config`.
2. It prints a `--settings` value that turns auto-memory off, turns claude.ai connectors off, and excludes the
   user's `CLAUDE.md` and `rules/` in the home folder's `.claude` and in `CLAUDE_CONFIG_DIR` when that is set.
3. The exclusions never match a `CLAUDE.md`, `AGENTS.md` or rule inside the target, also when the target is a
   worktree under the clone's own `.claude/worktrees/`.
4. It is checked on a real machine, with a stub model and no paid call, that a worker started with the printed
   flags loads the project's plugins and runs the Stop hook, and that its first request holds none of the user's
   plugins, MCP servers, instructions or memory. The result is recorded here.
5. The docs say that a plugin the worker needs must be enabled in the project's `.claude/settings.json`, and
   that settings kept only in the user's own file, such as a cloud provider's credentials, do not reach it.
