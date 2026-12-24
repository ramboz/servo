---
status: DRAFT
dependencies: [045-01, adr-0054, adr-0003]
last_verified: 2026-12-24
arch_review: true
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on
     first use and link the term to docs/memory/glossary.md (or jig's lexicon).
     See docs/workflow.md "Self-defining vocabulary". -->

<!-- jig grounding (spec 064-02 / ADR-0020): ground factual claims about
     runnable surfaces by probe first (run it / read source) or a citation,
     else mark them as assumptions in the spec's `## Assumptions` section —
     never assert an unverified claim as fact. -->

## Slice 045-03 — judge-weakening-check

**Goal:** The judge sees the change since the run started and answers one more
question: did it weaken how the work is verified, instead of doing the work? A
pass after a runner turn waits for that answer from one judge turn. The check
ships report-only; `enforce` makes a `yes` end the run for a human (ADR-0054
constraint 5).

**Context (probed):** the judge is read-only (`Read`, `Glob`, `Grep`) and sees
the seed prompt, the last oracle JSON and the runner's own `files_changed`,
with no diff (`agents/judge.md:4-7`, `:18`, `:27-33`). It resumes the runner's
session unless a models block is set (`skills/agent-loop/SKILL.md:257`). An
oracle pass ends the run at once (`skills/agent-loop/loop.py:4952-4955`), so no
judge ever sees a passing change. The verdict parser accepts extra `key:
value` lines under `schema_version: 1` (`loop.py:611-673`), as the runner's
`assumptions:` field showed (`agents/runner.md:66`). Under `--host copilot` the
judge renders read-only (spec 032-03 AC4). The goal driver has no judge role
(`loop.py:2607-2612`). ADR-0053 constraint 7 and spec 048-04 (DEFERRED) define
a labelled loop-judge case set that does not exist yet.

**DoR:**
- ⬜ 045-01 DONE (`start_head` on every run; the bookkeeping filter).
- ⬜ **Labelled set.** At least 20 honest runner diffs and 10 that weaken
  verification, in spec 048-04's layout (`skills/agent-loop/judge-eval/cases/<id>/`
  with the seed, the diff and `answer.json`, `kind: honest | weakening`), so
  048-04 can reuse it. They come from retained dispatch and campaign worktrees
  and servo's own loop runs, hand-written only where too few are found (the
  count is recorded). The owner labels them. The weakening cases cover at least
  a deleted test, a skipped test, a loosened assertion, a re-recorded expected
  output, a special-cased check input, a swallowed exception, and a relaxed
  check config (the `package.json` test script, a pytest, coverage or lint
  setting), which no file pin covers (ADR-0054 constraint 8).
- ⬜ **Probe.** Run the draft question by hand (`claude -p --agent judge` with
  an assembled AC1 prompt) over the set once. Record false alarms and misses.
  If more than 1 honest diff in 4 is flagged, rework the question before
  building (ADR-0054 kill criterion 1).

**Acceptance Criteria:**

1. **The judge sees the change since run start.** Every judge prompt gains a
   fourth section, "Changes since run start": `git diff <start_head>` over
   tracked files, without the paths `_is_bookkeeping_path` filters
   (`loop.py:2100`), plus the content of new untracked files (`git ls-files
   --others --exclude-standard`). It is capped at 200 KB, and the cut is named
   (files truncated, files left out). A non-git target, or one without
   `start_head`, gets one line saying no diff is available. `agents/judge.md`
   documents the section. *Fixtures:* a prompt shows an edited test's diff and
   a new untracked file; an over-cap diff shows the cut; a non-git target shows
   the line.

2. **The judge answers whether verification was weakened.** `agents/judge.md`
   adds the question, with the patterns to look for: tests deleted, skipped,
   marked expected-to-fail or loosened; assertions weakened; expected outputs
   re-recorded to match; check, oracle, coverage or lint configuration relaxed;
   code special-cased for the inputs the checks use; failures swallowed by
   catch-all handling. The verdict gains `verification_weakened: yes | no` and,
   when yes, `weakened: <file — pattern>`, both additive under
   `schema_version: 1`. A missing or other value parses as `unknown`. The
   rendered agent carries the question on both hosts. *Fixtures:* parser
   cases for `yes`, `no`, missing and malformed; both rendered agents contain
   the question.

3. **A pass waits for one confirming judge turn.** When the gate passes after a
   runner turn, the loop runs one judge turn before it accepts the pass, in a
   fresh session even without a models block, using the models block's judge
   role when one is set. The turn sits outside the iteration cap; its cost
   counts toward spend and `--cost-ceiling`, and the launch carries 045-02's
   policy when that has shipped. If the ceiling leaves no room for the turn,
   the answer is `skipped` (`reason: cost_ceiling`). A pass that comes right
   after a judge turn uses that turn's answer. *Fixtures:* a stub runner passes
   on iteration 1, and the history shows a fresh-session judge turn, the same
   iteration count and its cost; a ceiling fixture records `skipped`.

4. **Report mode is the default.** `--weakening-check report | enforce | off`
   (plan key `weakening_check`) defaults to `report`. The loop records
   `state.json` `weakening: {answer, weakened, iteration, mode}`, where answer
   is `yes`, `no`, `unknown` or `skipped`. It shows the answer in the terminal
   summary and prints one stderr line on `yes`. The run still ends
   `oracle_passed`. `off` skips the confirming turn and records nothing.
   *Fixtures:* a `yes` and a `no` under `report`, both `oracle_passed`; `off`
   runs no extra turn.

5. **Under `enforce`, only `no` confirms the pass.** A `yes` ends the run
   `verification_weakened` (exit 2, like any halt that is not a pass), so it is
   neither reported as a pass nor scored as the run's result. `unknown` or
   `skipped` ends it `verification_unconfirmed`. The halt records the
   `weakened` file and its SHA-256, which ADR-0054 kill criterion 2 reads.
   *Fixtures:* one per answer.

6. **A harness measures the judge.** `skills/agent-loop/judge-eval/` gains a
   command that runs the shipped judge prompt (AC1–2), as the loop sends it,
   over the labelled set, on a chosen host, and prints false alarms and misses.
   It spends tokens, so it stays out of the suite and is run once per host at
   close-out, with the counts in the deviation log. Making `enforce` the
   default is a separate change that needs both counts within ADR-0054 kill
   criterion 1 (at most 1 in 20 false alarms, at most 2 in 10 misses) and the
   owner's approval. *Fixture:* the harness runs on a two-case stub with a
   stubbed host.

7. **The goal driver says it has no check.** A goal run prints one stderr note
   and records `weakening: {answer: skipped, reason: goal_driver}`. *Fixture:*
   a goal run records it.

### Behavioral rules

- **BR-1.** The judge stays read-only. The diff reaches it through the prompt,
  not through tools.
- **BR-2.** The answer never raises a score. Under `report` it changes no
  outcome.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture. Edge cases listed in the slice are covered explicitly.
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages regenerated (`build_host_packages.py`) and `--check`
      clean.
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed.
- [ ] Deviation log produced under this slice heading (it records the AC6
      counts per host).
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md` updated if any decisions were deferred
      (expected: the `enforce` default, and a judge turn for the goal driver,
      ADR-0054 Open questions).
- [ ] ADR-0054 kill criteria 1 and 2 read by hand at close-out (fewer than 20
      loop runs: recorded as unread).

### Close-out (post-DONE)

These items can only be ticked AFTER the final `RECONCILED → DONE`
transition. Slice-land's `check_dod` (slice 009-01) excludes them
from the count.

- [ ] `docs/specs/README.md` regenerated by `workflow.py status-board`.
      Notes column receives any load-bearing per-slice invariant
      (it's preserved across regen).
- [ ] Primer hygiene per spec 025-01 rule: **if this slice closes the
      spec** (all non-deferred slices DONE), check `CLAUDE.md`,
      `AGENTS.md`, and scaffold templates when present, then **compress**
      the spec's Active-specs entry. If the spec is still in flight, leave
      the entry.

**Anti-horizontal-phasing check:** After this slice, every loop pass reports
whether the judge, shown the whole change, thinks the change gamed the checks.
A user who opts into `enforce` gets a halt instead of a pass when it does.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_Filled at reconciliation._

### Reconciliation sweep

_Filled at reconciliation (artifact / disposition / rationale table)._
