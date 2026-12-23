---
status: draft
---

# 053-01: The worker is told its limit

The note that `launch --host claude` adds after the objective says how long the run may take and what happens then.

## Acceptance Criteria

1. The note states the limit from `timeout_minutes`, counted from the start of the run: `40` reads "40 minutes", `1` reads
   "1 minute", `90` reads "90 minutes", `0.5` reads "30 seconds" and `1.5` reads "90 seconds".
2. The note says that the run is interrupted at the limit, and that a run cut off there does not count as finished.
3. The note tells the worker to commit work that passes its tests as it goes, and to leave time for the final check. It
   gives that check's limit, the target's own gate time limit: "25 seconds" by default, "600 seconds" when
   `gate_timeout_seconds` is 600.
4. The note says not to stop early because of the limit while criteria are still unmet.
5. The limit in the note and the one given to `timeout` come from the same value: with `timeout_minutes` at 40, the
   command has `2400` and the note says "40 minutes".
6. The approved objective, its fingerprint and the pins do not change. A goal approved before this slice still launches,
   and the repeat-failure stop still recognises its earlier runs.
7. The Copilot and Codex commands are unchanged, also when `.servo/launch.json` has `timeout_minutes`.
