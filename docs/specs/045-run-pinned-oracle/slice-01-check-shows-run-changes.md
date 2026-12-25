---
status: draft
---

# 045-01: `check` shows the approved files a run changed

`check` writes fresh pins over the goal's artifact (`skills/ready/ready.py:1149`, `:1192-1201`), and `approve` only
flips its status (`:1213`). After a run that changed an approved file, nothing says so. ADR-0054 decides that `check`
shows it, and that a change a run made is no new evidence for ADR-0051's repeat-failure stop. ADR-0051's text is not
edited.

"Approved files" are what `check` pins and records today: its `pins` and its `scoring_code` (`:213-243`).

## Acceptance Criteria

1. Before it writes the new artifact, `check` compares the pins and scoring code it computed with those of the goal's
   last approved artifact. It prints one line on stderr for each approved file that was added, changed or removed,
   and records the same list in the artifact as `changed_since_approval`. With no earlier approval, or with nothing
   changed, the list is empty and stderr is as today.
2. The comparison is with the last approval, also after a `check` that nobody approved: two `check` runs in a row
   after one run list the same files.
3. When the Stop hook records `changed` for a turn of a launched run, the ledger's `observe` entry for that turn names
   the same files and the state each was in. A ledger line written before this slice still reads.
4. `check` marks each listed file that a launched run of the goal recorded as changed since that approval, and is
   still in the state that run left it, with the run id. A file in any other state is listed but not marked.
5. A marked file is no new evidence. If the goal's last run ended in `plateau` or `cap`, `check` still reports
   `repeat_failure`, naming the marked files and the run, so the goal is not `ready` and `approve` refuses it.
   `ready.py override --reason` releases it, as for any repeat failure. A goal whose changes are all unmarked is
   released as today.
6. `approve` prints the list from the artifact before it approves, marked files first, and approves as today.
7. The spend ceiling and the launch policy are listed when they changed, never marked, and stay no evidence.
8. An unchanged goal keeps its fingerprint, so its earlier runs are still recognised. A goal approved before this
   slice launches as before.
9. One test covers the whole path, with no paid call: a granted test command sets `THRESHOLD` to 0.0 in `oracle.sh`
   and the worker commits it; the hook blocks until `plateau`; the next `check` lists `oracle.sh` as changed by that
   run and reports `repeat_failure`; `approve` and `launch` refuse; after `override`, `check` reports `ready`, and
   `check` and `approve` both print the change.
10. `skills/ready/SKILL.md` says what `check` lists and why a run-made change needs `override`.
