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

## Checked on a real machine (2026-12-19)

Claude Code 2.1.339 on macOS ran the command exactly as `launch` printed it, with the user's real
configuration and a local stub in place of the model, so nothing was billed. The target was a git
repo that `init` had set up, with its own `CLAUDE.md` and the jig-v3 plugin enabled in its
`.claude/settings.json`. It sat under the home folder, in `.claude/worktrees/` of another clone.

| What | Result |
|---|---|
| First request | 58 kB. The project's `CLAUDE.md`, jig's skills and the note are in it. The user's `CLAUDE.md`, memory, plugins and skills are not, and there is no MCP tool. |
| `python3`, `git status`, `git add`, `git commit` | Ran. |
| Creating a file with the edit tool | Worked. Claude refuses it when the target is elsewhere under a `.claude/` folder. |
| `git push`, and `git status && curl …` | Refused. |
| `ls` | Ran, although it is not in the list: Claude allows some commands that only read. |
| Stop hook | Blocked a stop while the oracle failed (plateau after 3), and allowed it once it passed. |
| Time limit, cut to 12 seconds, during a running command | Ended after 13 seconds with exit code 124 and the JSON result. No process was left. |
