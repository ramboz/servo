---
status: ready
---

# 052-03: The worker is told which commands it may run

## Acceptance Criteria

1. For `--host claude`, the prompt is the approved objective, unchanged, followed by a short note. The note
   names every `allowed_commands` entry, says that other commands are refused and that `git push` is not
   allowed, and says to use the edit tools for files and plain commands without shell variables or heredocs.
2. The note is added at launch. The objective in the approved artifact and the goal's fingerprint do not change.
3. The Copilot and Codex prompts are unchanged.
