---
status: draft
---

# 053-02: The worker can ask how much time is left

A model has no clock. The worker gets one command that prints the time left, and the Stop hook says it too.

## Acceptance Criteria

1. A Claude worker is granted one exact command, with no arguments, that prints the time left as one line. The note names
   it. With 2,400 seconds in total it prints "40 minutes left" at the start, "10 minutes left" after 1,800 seconds,
   "45 seconds left" after 2,355, and "0 seconds left" at the limit and after it. From 60 seconds up it gives whole minutes,
   rounded down: 119 seconds is "1 minute left", 60 is "1 minute left" and 59 is "59 seconds left".
2. The time counts from when the printed command starts, not from when `launch` printed it. A command run ten minutes
   after it was printed still starts with the full limit.
3. Two workers running at the same time in two worktrees of one repository each see their own time.
4. When the Stop hook blocks a Claude run, its reason also gives the time left. The decision itself (pass, block, plateau,
   cap) does not depend on it.
5. If the start time cannot be found, the command says that the time left is unknown and exits 0, and the Stop hook leaves
   the time out. Neither one fails the run.
6. The printed command keeps its `env NAME=value ...` prefix with `PEGBOARD_RUN_ID` in it, and stdout is still only that
   command: hopper reads both.
7. Whatever the worker writes to the target, `timeout` still ends the run at the approved limit.
8. A target whose `.servo/` files predate this slice is either served as before or refused with a message that says how to
   update it. It never gets a note naming a command that is not there.
9. The Copilot and Codex commands are unchanged.
