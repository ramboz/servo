---
status: draft
---

# 045-01: `check` and `approve` list the approved files a run changed

`check` runs the oracle on the tree a run left (`skills/ready/ready.py:1182`) and refuses one that now passes
(`oracle_already_passes`, `:190-194`), and `approve` refuses what is not `ready` (`:1211-1212`). A weakening that
still fails there is pinned without a word: `check` writes fresh pins over the goal's artifact (`:1149`,
`:1192-1201`), `approve` only flips its status (`:1213`), and the changed pin releases ADR-0051's repeat-failure stop.
ADR-0054 decides that `check` and `approve` list such changes before the new pins are approved. ADR-0051, the run
ledger and `override` stay as they are, and no human act is added.

"Approved files" are what `check` pins and records today: its `pins` and its `scoring_code` (`:213-243`). They are
compared with the goal's last approved artifact, whose pins and scoring code `launch` verifies before a run
(`verify_pins`, `:1339-1362`). A goal with no approval of its own is compared, for the target-wide pins (`oracle.sh`,
the components, the judged configs, the spend ceiling and launch policy) and the scoring code (`:203-243`), with the
newest approval of any goal in `.servo/ready/`, including one that an artifact keeps under AC 3 after a later `check`
rewrote it as `proposed` (`:1196`). Its perimeter is compared only when that approval names the same file, and its
slice never: both are chosen per `check` (`:232-233`). The target-wide files are shared by every goal, and `--goal`
defaults to the slice id (`skills/ready/SKILL.md:37`), so a run's change usually reaches another goal's `check` first.
The artifact holds hashes only (`sha256_file`, `:76-77`;
`skills/ready/ledger.py:101-117`), so a summary also needs the approved content.

## Acceptance Criteria

1. Before it writes the new artifact, `check` compares the pins and scoring code it computed with those of the goal's
   last approval or, for a goal with none, the target-wide pins and the scoring code with the newest approval of any
   goal, counting one kept under AC 3, and its perimeter only when that approval names the same file. It prints one
   line on stderr for each approved file that was added, changed or removed, with a diff summary, and records the same
   lines in the artifact as `changed_since_approval`. With nothing changed,
   the list is empty and stderr is as today. With no approval of any goal, the list is empty too, unless the run ledger
   already holds a `launch` entry for any goal of the target (`skills/ready/ledger.py:533`): then `check` and
   `approve` print `ready: no approval to compare with: this target was launched before` and record it in the
   artifact, since the approved artifacts were deleted. This only reads the ledger. A target never launched, and one
   launched with its artifacts in place, print nothing new.
2. A summary says `added`, `removed`, or `changed` with the lines added and removed. For `oracle.sh` it also names
   each part that changed: `THRESHOLD` with its old and new value, `COMPONENTS` with the names added or removed, a
   named `# SEED:` block, or the rest. `THRESHOLD` lowered from 0.9 to 0.7 prints
   `ready: changed since approval: oracle.sh changed (+1 -1): THRESHOLD 0.9 -> 0.7`. Where the approved content
   cannot be found, as for an artifact approved before this slice, the line says `changed (no summary)`.
3. The comparison is with the last approval, also after a `check` that nobody approved: two `check` runs in a row
   after one run list the same files.
4. `approve` prints the artifact's list before its `approved` line and approves as today: it asks for nothing more.
   With an empty list its output is as today.
5. What the list holds changes no verdict. A changed pin releases ADR-0051's repeat-failure stop as today, and the
   spend ceiling and the launch policy, listed when they changed, stay no new evidence. The run ledger's entries and
   `override` are as today, and a goal approved before this slice launches as before.
6. Fixture tests, with no paid call (the host CLIs and the judge stubbed). In each, the oracle's components `a:1` and
   `b:1` score 0.8 and 0.2 (composite 0.5) under `THRESHOLD` 0.9; a granted test command makes the change and the
   worker commits it; the Stop hook blocks until `plateau`:
   - `THRESHOLD` lowered to 0.7, still above the composite: the next `check` reports `ready`, with no
     `oracle_already_passes` and no `repeat_failure`, and prints the line of item 2. `approve` prints it too.
   - `THRESHOLD` lowered to 0.5, equal to the composite: `check` reports `oracle_already_passes` as today, and lists
     the change.
   - `b:1` dropped from `COMPONENTS`, so the composite is 0.8, still below 0.9: `check` lists
     `oracle.sh changed (+0 -1): COMPONENTS removed b`.
   - A run that changes no approved file: `check` lists nothing, and its stderr and `approve`'s output are as today.
   - After the 0.7 run, a second `check` with no `approve` between prints the same line.
   - Goal A's run lowers `THRESHOLD` to 0.7 and commits; then goal B, another slice never approved, is checked:
     `check --goal B` lists `oracle.sh changed (+1 -1): THRESHOLD 0.9 -> 0.7`, compared with A's approval, beside
     what B's own slice adds, also when `check --goal A` ran again in between with no `approve`. A run that raised
     `.servo/spend.json` is listed for B the same way. When B names a different perimeter file from A's, neither
     perimeter is listed as `added` or `removed`.
   - Every artifact in `.servo/ready/` deleted after a launch: `check` prints the no-approval line.
7. `skills/ready/SKILL.md` says what `check` and `approve` list, and that a listed change still releases the
   repeat-failure stop, so the list is what the owner reads before `approve`.
