---
status: NOT-A-BUG
resolved: 2026-12-20
severity: medium
reported: 2026-12-19
---

# Bug 009: claude-run-spend-left-unsettled

> Found in the same end-to-end hopper pass as bug 008 (2026-12-19).

## Symptom

Run `37de5b8a492c` (Claude, cap $1, ended `plateau` after 2 turns) shows `settled: null` in the
ledger. So it counts against the ceiling at its full $1 reservation, although 2 turns probably
cost far less.

## How a Claude run settles (the design)

The design, from `skills/ready/ledger.py`, `skills/ready/SKILL.md` ("Across runs") and W12/W18 in
`docs/research/servo-v1-poc-plan.md`:

1. `launch` appends `launch` with the reservation (the printed cap).
2. Each turn, the Stop hook appends `observe`, with the decision and the transcript path
   (`transcript_path` from the hook event). Its `spent` is null for Claude. The transcript's only
   `cost-state` line (`totalCostUSD`) is written when the process exits, after the last Stop
   hook. W18 saw this on Claude Code 2.1.352.
3. Nothing settles at stop. `ledger.reconcile` settles a Claude run only when all of these hold:
   - an `observe` recorded a non-`block` decision (here `plateau`);
   - a logged transcript has a `cost-state` line;
   - that transcript has been quiet for 60 s (`SETTLE_QUIET_SECONDS`).
4. `reconcile` runs only inside `ready launch` and `ready spend status`. Until one of them runs
   after the quiet period, the raw ledger shows `settled: null`, and the run counts at its
   reservation. That is by design: "unknown spend is never zero".

W18 settled one run this way, at exactly `claude -p`'s own `total_cost_usd`.

## Hypotheses (none confirmed: the hopper run's files are not here)

- **H1: by design.** The ledger was read raw, or `spend status` ran within 60 s of the run's
  exit, so nothing had settled it yet. *Confirm:* run `ready.py spend status --target <repo>`
  now; the run should settle from `claude_transcript`.
- **H2: the transcript has no `cost-state` line.** Two ways this could happen:
  - The `claude` process was killed, or hit a timeout, before it exited normally.
  - Plain `-p` text output doesn't write it. W18 ran with `--output-format json` added; hopper
    ran the command as printed.

  Either way it would never settle, and it would count at $1 until `spend record`. *Confirm:*
  `grep -c '"cost-state"' <transcript>`, plus how hopper ended the process and its exit code.
- **H3: the `observe` entries have no transcript path** (`log: null`), so `reconcile` has no
  file to read. *Confirm:* the run's `observe` lines in `<git common dir>/servo/ledger.jsonl`.

## Tests

`skills/ready/test_ledger.py` already covers the designed path, and it passes. A red test needs
whichever hypothesis holds:

- **H1:** none; it isn't a bug.
- **H2:** a transcript fixture in the shape the real run left.
- **H3:** an `observe` without a log.

## Evidence needed from the hopper pass

- the ledger lines for `37de5b8a492c`;
- the output of `ready.py spend status --target <repo>`, run now;
- the transcript path from those `observe` lines, and `grep -c '"cost-state"'` on it;
- the Claude Code version (`claude --version`);
- how hopper ran and ended the worker: exit code, and whether it was killed or timed out.

## Possible follow-up whichever way it goes

Even when H1 holds, a launcher that reads the ledger raw sees `null`. Two possible fixes:

- `launch` could print the `--output-format json` form, and hopper could pass the reported
  `total_cost_usd` to `spend record`.
- The Stop hook, on an allowed stop, could leave a note that settlement follows after 60 s.

Neither is built here.

## Resolution: not a bug (H1, by design)

Evidence from the hopper session's test repo (relayed by the coordinating session on
2026-12-20; read-only apart from one `spend status`):

- **The ledger** for `37de5b8a492c`: one `launch` (reserved 1.0, 23:14:43Z), then three
  `observe` entries (block, block, plateau at 23:15:10Z). That's three Stop-hook turns; the
  report's "plateau after 2 turns" counted the two blocks. Each has a non-null `log`
  pointing at the worker's transcript and `spent: null`. That rules out H3.
- **The transcript** has exactly one `cost-state` line ($0.2378786), written at exit. The
  relay named its field `costUSD`. `ledger.py` reads `totalCostUSD`, and the run settled
  at that amount, so the line carries `totalCostUSD`. That rules out H2.
- **Claude Code** 2.1.353. **The worker** exited 0 on its own after about 27 s, with no
  kill or timeout.
- **hopper's first `spend status`** ran within seconds of the worker's exit, before the
  60 s quiet period, so it showed `settled: None`.
- **Run at 23:23:40Z** (about 8.5 min later), `spend status` appended
  `{"kind": "settle", "source": "claude_transcript", "spent": 0.2378786}`, and
  `unknown_runs` became 0.

This session's Claude probe for bug 008 (2026-12-19) saw the same: after the quiet period,
`spend status` settled the run at exactly its `total_cost_usd`.

**What a reader sees before settlement:** anyone reading the raw ledger, or running
`spend status` within 60 s of a run's exit, sees the full reservation. That is the stated
rule ("unknown spend is never zero"), and `skills/ready/SKILL.md` already says when a run
settles. No code change.
