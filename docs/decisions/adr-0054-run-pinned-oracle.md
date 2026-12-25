---
status: Proposed
---

# ADR-0054: Keep the worker out of its oracle, and score against what was approved at run start

## Status

Proposed (2026-12-25). Re-anchored on v1 from main's ADR-0054 (Accepted 2026-12-24,
[`71e2da9`](https://github.com/ramboz/servo/blob/71e2da9/docs/decisions/adr-0054-run-pinned-oracle.md)), for the
owner to re-accept after a fresh frame critique of this text. The aim is unchanged: the worker cannot change the
check that judges it, and every score uses what was approved when the run started. Most of that already exists on
v1, built another way; this record says where, and decides the three things v1 still lacks. Main's critique record
reviewed the 0.x design and is not carried; it stays at `71e2da9`. On v1, five frame critiques found needs-changes,
each fixed in its own commit on the port branch, and the sixth passed.

History: on main the owner chose (2026-12-24) to "rewrite around three layers (runner write policy at launch, pin to
the run's start commit, judge weakening check) plus CI's configured base" (main's ADR-0054, Open questions).

Built by [spec 045](../specs/045-run-pinned-oracle/spec.md). Investigation record: jig
[R-002](https://github.com/ramboz/jig/blob/v3-poc/docs/research/R-002-claude-code-verification-assessment.md).
jig's counterpart: jig v3's `jig-check` runs the checker from the pull request's base, never its head
([`jig-check.yml`](https://github.com/ramboz/jig/blob/v3-poc/.github/workflows/jig-check.yml),
[spec 132-04](https://github.com/ramboz/jig/blob/v3-poc/docs/specs/132-v3-poc/slice-04-safeguard-hardening.md)).
servo's own `jig-check` fetches it at a pinned commit instead (`.github/workflows/jig-check.yml:1-9`).

## Context

"If a change can modify the check that judges it, the check is broken" (R-002). Read on `v1-poc` at `69357da`.

### What v1 already does

**The launch's write policy (main's layer 1): met, as an allowlist, without a sandbox.**
- **Claude.** `ready launch` prints `claude -p … --setting-sources project --strict-mcp-config --permission-mode
  dontAsk --settings '<json>'` (`skills/ready/ready.py:1606-1630`). The settings allow the read tools, edits inside
  the perimeter's `allow` globs, the exact test commands, `./oracle.sh` and a few git commands. They deny edits to the
  perimeter's `deny`, to `PROTECTED` (`oracle.sh`, `.servo/**`, `.claude/**`, `.github/**`, `.git/**`; `:285-286`),
  to each approved component's folder and each judged config (`protected_paths`, `:356-364`), and `git push`
  (`claude_grant`, `:429-454`). Spec 052, bug 008.
- **Copilot.** The same edits as `write(<path>)` allow and deny rules, `shell(...)` for the granted commands and
  `--deny-tool shell(git push)` (`copilot_grant`, `:811-829`); a servo-owned `COPILOT_HOME` (`copilot_home`, `:523`;
  bug 023); a `preToolUse` hook that refuses a patch that moves a file (`templates/patch-hook.sh`, bug 024). Bug 020.
- **Codex** is refused without `--allow-codex` (`:1368-1370`).

**The run-start pin (main's layer 2): met, anchored on a human approval.**
- `ready check` pins `oracle.sh`, the perimeter, the owner's files, the slice, the approved components and the judged
  configs (`pin_hashes`, `:230-243`). It also records the scoring code: those files, the gate, ledger and hook copies,
  the hook registrations, and all code beside them (`GATE_FILES` and `scoring_code`, `:213-227`;
  `ledger.approved_state`, `skills/ready/ledger.py:126-143`).
- A human runs `ready approve` (`ready.py:1208-1216`).
- `launch` refuses a dirty tracked tree (`:1381-1382`), hashes every pin and the scoring code again and refuses on any
  difference (`verify_pins`, `:1339-1362`), runs the oracle again (`verify_oracle_now`, `:1329-1336`), and passes the
  approved scoring code in the worker's environment as `SERVO_APPROVED_PINS` (`:1697-1698`).
- So the scored files are the ones approved at run start: a launch whose tree differs is refused. It is the owner's
  2026-12-24 idea on main, "commit the reference and hash it, then run and check that the hash is the same", with an
  approval in front of it.

**The re-check around every gate call: met (bug 012).** The Stop hook checks `ledger.py`'s hash before it loads it
(`templates/stop-hook.sh:26-37`). It compares the approved state before the gate call and again after it (`:69`,
`:79-86`). On any difference it scores nothing, records `changed` and blocks (`:87-88`, `:102-104`, `:114-116`). A
run with a changed file can end as `plateau` or `cap`, never as `pass`. On Copilot, `ledger.strayed` also flags files
outside the perimeter that changed since launch, in the folder, the index or a commit (`ledger.py:247-284`).

### What v1 lacks

- **(a) `check` silently re-pins a weakening that still fails.** A granted test command can rewrite `oracle.sh`, and
  the worker may commit (`git commit` is granted, `ready.py:290`; "commit what you have", `:474`). The hook blocks
  and the run ends in `plateau`. The next `check` runs the oracle on the tree the run left (`measure_oracle`,
  `:1182`). An oracle that now passes gets `oracle_already_passes` (`:190-194`), so the verdict is not `ready`
  (`compose`, `:1036-1046`) and `approve` refuses it (`:1211-1212`). A weakening that still fails there but makes the
  next run easier is not caught: a `THRESHOLD` lowered but not yet reached, a dropped component, a loosened judged
  config. Most pins belong to the whole target, not to one goal: `oracle.sh`, the components, the judged configs, the
  spend ceiling and launch policy, and the scoring code (`ready.py:151-152`, `:203-243`). Only the slice and the
  perimeter, chosen at each `check` (`--mutation-perimeter`, `:232-233`), can differ between goals. `--goal` defaults
  to the slice id (`skills/ready/SKILL.md:37`), so the next `check` is often another goal's. `check` computes fresh
  pins and overwrites the goal's artifact (`:1149`, `:1192-1201`), ADR-0051 releases
  the repeat-failure stop on the pin change (`adr-0051-v1-repeat-failure-stop.md:47-50`), and `approve` only flips
  `approval_status` (`:1213`), showing nothing.
- **(b) The oracle's own judges load the target's host config.** The readiness judge runs with `JUDGE_ISOLATION`
  (`ready.py:63`) from a scratch folder (`:973-978`). The oracle's `cli` judges do not. The visual judge runs
  `claude -p … --allowedTools Read` with its cwd under the target (`skills/judge/score.py:508-512`); the text and
  rubric judge runs `claude -p … --output-format json` in the cwd it inherits, which is the target when the hook runs
  it (`:697-700`). Both can load the target's `CLAUDE.md` and `.claude/settings.local.json`, which no pin covers
  (`skills/ready/SKILL.md:377-379`); only `.claude/settings.json` is pinned and compared (`ready.py:213-216`), and the
  worker never loads the local file (`--setting-sources project`, `ready.py:1630`). They inherit the hook's environment
  (`stop-hook.sh:72-74`), the unattended signal included; whether a judge session then fires the target's Stop hook,
  and so servo's gate, is unverified. The Copilot judge is already read-only (`skills/_common/copilot_eval.py:15-19`).
- **(c) CI makes no base comparison.** `servo-gate` runs the head's own gate (`templates/servo-gate.yml:18`). v1's
  answer is a person's review, "for example with CODEOWNERS" (`skills/ready/SKILL.md:383-385`), and `init` writes
  no CODEOWNERS file.

**No v1 home:** main's halt, restore and adopt machinery, `state.json` with `--resume`, and the goal driver belong to
the loop v1 deleted; v1 blocks the stop instead of halting a run. They are not ported.

## Options considered

### Option A: v1 as it stands
Rejected: (a) to (c) stay open. `check` refuses an oracle that a run made pass, but one weakened short of that
reaches the next run after one `approve` that shows nothing.

### Option B: port main's design
Halt records and pre-images, a sandboxed launch, a judge weakening check. Rejected: its hosts (`loop.py`, the
between-turn judge) are deleted, and its sandbox conflicts with spec 052 and with v1's granted commits (Option G).

### Option C: for (a), list the changes, mark the run's, and narrow ADR-0051
`check` would mark each listed file that a launched run's Stop hook recorded as changed. A marked change would be no
new evidence, so after `plateau` or `cap` the goal would stay stopped until `ready.py override`. Rejected: the mark
rests on the hook's `changed` row (`templates/stop-hook.sh:102-105`). A run that `timeout` cuts off
(`skills/ready/SKILL.md:306-307`) reaches no last stop, so its last turn leaves no row, and a run that rewrites
`.servo/stop-hook.sh` writes none (a stated residual, `:361-365`). It also adds a second human act, an `override` on
top of `approve`, which kill criterion 2 already suspects becomes a reflex.

### Option D: for (a), keep `approve` as the human act, with nothing shown
Rejected: the owner approves without seeing that a run changed the oracle.

### Option E: for (b), pin `CLAUDE.md`, `.mcp.json` and `AGENTS.md` in the scoring code
Rejected: honest runs edit them, each such edit would block the run, and the nested-hook question remains.

### Option F: for (c), a blocking comparison, or running the base's oracle in CI
Rejected: a blocking check deadlocks an approved oracle change. On `pull_request` the head's workflow and gate run
anyway, so a pull request can edit the step itself. CODEOWNERS review is the control; the report informs it.

### Option G: Claude's sandbox at launch (main's `sandboxed` level)
Deferred, with a trigger, in `docs/refinement-todo.md` ("v1: a sandbox for launched workers"). It conflicts with
spec 052's "Not in scope: a sandbox" (`docs/specs/052-claude-launch-command/spec.md:33`). It would have to leave
`.git` writable for the worker's required commits (`ready.py:290`, `:420`, bug 017), and could hide the parent
processes that spec 053's time-left reads (`skills/ready/SKILL.md:321-322`).

### Option H: a judge that asks whether the change weakened verification (main's layer 3)
Dropped from v1 as a stated residual. Its host, the read-only between-turn judge, is deleted; `skills/judge` is a
frozen oracle component, and a fresh question per run would enter the verdict. For jig slices, jig v3's required
fresh review covers some of it: its reviewer looks for "Tests that pass without checking anything" (jig
[`review/SKILL.md`](https://github.com/ramboz/jig/blob/v3-poc/v3/plugin/skills/review/SKILL.md), item 3).

### Option I: fill (a) to (c) with v1's own parts, and for (a) only list (chosen)
One slice each, no new store: the ready artifact, `JUDGE_ISOLATION` and the CI job already exist. For (a), `check`
and `approve` list each approved file that differs from the last approval, with a diff summary, before the new pins
are approved. ADR-0051 stays as it is, the run ledger is unchanged, and no human act is added. It is the cheapest
option that ends the silent re-pin; kill criterion 2 says when to revisit Option C.

## Decision

We will keep v1's launch allowlist, approval pins and Stop hook as the way a worker is kept out of its oracle and
scored against what was approved at run start, and add three things, one slice each of spec 045 (Option I):

1. **`check` and `approve` list the approved files changed since the last approval (045-01).** Before it writes the
   new artifact, `check` compares what it would pin with the goal's last approved artifact, whose pins `launch`
   verifies. For a goal with no approval of its own, the target-wide pins and the scoring code are compared with the
   newest approval of any goal in `.servo/ready/`, counting the approval an artifact keeps after a later `check`; its
   perimeter only when that approval names the same file, and never its slice. It lists each approved file that was
   added, changed or removed, with a diff summary. `approve` prints
   the same list before it approves. `check` never re-pins silently. ADR-0051, the run ledger and `override` stay as
   they are: a listed change still releases the repeat-failure stop, and the owner who approves it has seen it.
2. **The oracle's own `claude -p` judges load nothing from the target (045-02),** modelled on `JUDGE_ISOLATION`,
   with the `Read` access the visual judge needs for its two images. A probe first settles whether a judge session in
   a launched run fires the target's Stop hook.
3. **CI reports the approved files a pull request changed (045-03).** A report-only step of `servo-gate` lists them
   against the pull request's base. It never fails on content, does not run the base's oracle and leaves the gate's
   exit as it is. CODEOWNERS review stays the control.

Residuals, stated: no stop on a listed change (Option C); no sandbox (Option G); no weakening check (Option H); a
script that rewrites the ready artifact `.servo/ready/<goal>.json` in place, since it is git-ignored plain data
(`skills/init/SKILL.md:118`), outside the Stop hook's comparison (`NOT_CODE`, `skills/ready/ledger.py:81`) and loaded
with no integrity check (`ready.py:1068-1076`): rewritten pins pass `verify_pins` (`:1339-1362`), so the next
`launch` needs no `check` (a script that deletes it is caught, 045-01); and everything `skills/ready/SKILL.md:361-381`
lists as not covered, such as weaker tests or test settings and a script
that changes a file and puts it back.

## Consequences

**Easier:** an oracle that a run weakened and committed cannot reach the next run through `check` and `approve`
unseen. A judge scores the same way
in a launched run as in a person's shell. A reviewer sees on the pull request which approved files changed.

**Harder:**
- 045-01 adds a list to `check`'s and `approve`'s output and to the ready artifact, which must also keep what a
  summary needs. The list holds every change since the approval, the owner's own too, and stops nothing: an
  `approve` given without reading it lets a weakening through, as today.
- 045-02 changes how the frozen judges call `claude`, so each target re-approves its goals once, as after any judge
  update. A judge that relied on the target's own config no longer gets it.
- The CI step comes from the pull request's head, so a pull request can remove it. It informs a review and protects
  nothing on its own.

## Assumptions

- Claude Code applies the printed `dontAsk` rules as probed on 2.1.339 (spec 052-02, bug 008).
- The Stop hook runs at every stop of a launched run on both hosts (W18 and W21 in
  `docs/research/servo-v1-poc-plan.md`).
- The owner reads what `check` and `approve` list before approving (kill criterion 2).
- `--setting-sources ""` and a cwd outside the target keep a `claude -p` judge from loading the target's settings,
  hooks and `CLAUDE.md`. The readiness judge relies on it (`ready.py:62-63`); it is unverified for any judge until
  045-02's probe.
- The owner arms code owner review and the required checks (`AGENTS.md`, "What CI enforces"). servo scaffolds
  neither for a target.

## Kill criteria

1. **A silent re-pin.** A run launches with pins that hold a file as an earlier run in the target left it, and no
   `check` or `approve` showed that change. Expected: zero. Above zero, 045-01 has a hole; fix it first.
2. **Approving the list is a reflex.** A launched run passes on a weakening that `check` and `approve` listed
   before it, and the owner, shown that list again, would not have approved it. Expected: zero. Above zero, revisit
   Option C with the owner.
3. **Isolation breaks scoring.** A frozen judge that scored honestly before 045-02 cannot after it. Revisit (b)
   before loosening it, and weigh Option E.
4. **The report goes unread.** A pull request that weakened an approved file merges with the report showing it.
   Revisit Option F, as a blocking step with a named owner bypass.

Read by hand from the run ledger, the ready artifacts and merged pull requests at 045's close, and again after the
first 20 launched runs.

## Open questions

- Should `init` write a CODEOWNERS file for the approved paths? Not proposed: it would name people servo cannot know.
