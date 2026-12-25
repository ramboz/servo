---
status: DRAFT
dependencies: [adr-0005, adr-0024]
last_verified: 2026-11-21
arch_review: true
---

<!-- jig self-defining vocabulary (soft, forward-only): expand each acronym on
     first use and link the term to docs/memory/glossary.md (or jig's lexicon).
     See docs/workflow.md "Self-defining vocabulary". -->

<!-- jig grounding (spec 064-02 / ADR-0020): ground factual claims about
     runnable surfaces by probe first (run it / read source) or a citation,
     else mark them as assumptions in the spec's `## Assumptions` section —
     never assert an unverified claim as fact. -->

## Slice 049-01 — verify-candidate-gather

**Goal:** An eval-authoring case can declare `source: {"type": "verify"}`, and a
live `score()` gets that case's candidate by running the project's declared
`verify-command:` (jig ADR-0073 point 3) — through a shared resolver the presets
reuse in 049-02 — while every case and eval without it behaves exactly as today.

**DoR:**
- ⬜ **A real consumer exists.** A real eval-authoring consumer that needs a
  live (non-fake) candidate, the trigger of `docs/refinement-todo.md:866`, has
  appeared and wants a whole-app verify candidate. This spec was drafted to
  fit jig's contract (`use_cases: []`), and jig's scaffolded stub carries no
  `verify-command:` until that trigger fires (jig ADR-0073 point 4).
- ⬜ **Protection decided** (jig ADR-0073 Open questions). Before this slice
  moves past DRAFT, decide whether a verify-sourced case needs the project's
  `verify` skill protected (pinned for the run and denied to the runner, as spec 045 /
  ADR-0054 do for the oracle closure): in the unattended loop a runner iteration can edit the
  script whose stdout this slice judges, a check that judges itself (jig
  R-002 item 9, `docs/research/R-002-claude-code-verification-assessment.md:84-87`).
  Record the answer here and, on a yes, where it is built (spec 045's
  oracle closure, 045-01 AC1, or jig ADR-0082).
- ⬜ jig [ADR-0073](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0073-repo-verify-skill-contract.md)
  Accepted and the jig slice that adds `verify-command:` to the stub DONE, so
  the declaration format (top-level `verify-command:` or
  `metadata.verify-command`, decided by that slice's host probe, ADR-0073 kill
  criterion 2) is fixed. This slice is written to ADR-0073 point 3 as
  revised: one command, no arguments, and a result line on stdout, not the
  exit status (`verify: pass` with exit `0` passes, `verify: fail` is a
  failed check, anything else, exit `1` included, could not run). Cross-repo
  dependencies cannot be expressed in `dependencies:` (the validator accepts
  only local `NNN-MM` / `adr-NNNN` tokens), so these items are checked by
  hand.
- ⬜ The spec's contract assumptions re-checked against the accepted jig
  contract, including the unattended run, the stdout-observation rule and
  the wrapped-runner report rule with its narrowed residual (ADR-0073 point
  3). If the
  accepted point 3 differs from the text this slice cites, re-narrow here
  before READY.
- ✅ Re-probed: `_gather_candidate` and its call site
  (`skills/eval-authoring/score.py:415-429`, `:609-611`) and
  `_definition_fields` (`:158-161`).

**Acceptance Criteria:**

1. **Shared resolver.** `skills/_common/verify_contract.py` (stdlib only) finds the
   target's project `verify` skill — `.claude/skills/verify/SKILL.md`, then
   `.agents/skills/verify/SKILL.md` (jig ADR-0073 point 1; never a user-scope
   skill) — and returns its `verify-command:` argv (split with `shlex.split`, as
   `.jig/test-command` is) and its identity (SKILL.md path and sha256) — or
   `absent` / `malformed` with a reason. Resolution reads files only; it never
   runs the command.
2. **Verify-sourced live gather.** For a case with `source: {"type": "verify"}`,
   a live `score()` runs the command from the target root with no arguments
   (ADR-0073 point 3: a consumer passes none) once per case per run (twice
   when the first run prints `verify: fail`, AC3), takes as the candidate its
   stdout with the result line (AC3) removed (the observation ADR-0073 point
   3 defines: what the command's Inspect step saw), and judges it `n` times —
   content-fidelity's gather-once rule — with a 180-second timeout. stderr is
   never judged, only kept in the tail (AC3). Fixture: a `verify: pass` run
   that logs to stderr gives the judge its stdout only, without the result
   line, and its row keeps both tails. A verify-sourced case carries
   no `input` (`validate_case` requires one only for other cases,
   `eval-authoring/eval_authoring.py:897`); one that does is refused at freeze —
   the input would be pinned but never passed, and must not be silently ignored.
3. **Results, honestly.** The result is the last stdout line starting
   `verify:` (ADR-0073 point 3). `verify: pass` with exit `0` is a gathered
   candidate. `verify: fail` means the app's own check ran and failed: a
   scored fail outcome for that case (0.0, no judge call), not an `EnvError`,
   only if a second run of the command (same timeout) also prints
   `verify: fail`; a `verify: fail` that does not repeat is an `EnvError`
   naming both runs (ADR-0073 point 3). Every scored row, pass or fail,
   keeps the result line, the exit code and a bounded tail of the run's
   stdout and stderr (last 4 KiB each) on the ledger row, so ADR-0073 kill
   criterion 4 can read both paths by hand. A script that wraps a test runner prints `verify: fail` only when the runner's own
   report records a failed test; a failed pre-check, no report, zero tests
   run or only runner errors print no line, an `EnvError` here (ADR-0073
   point 3). Accepted residual: a fault the runner itself files as a failed
   test on both runs scores 0.0, never a pass, with its tail kept. Fixture:
   a command that prints `verify: fail` then `verify: pass` gives an
   `EnvError`; a script wrapping a stand-in runner
   gives an `EnvError` when its pre-check fails, 0.0 with the tail kept for
   a failing test with its report, and an `EnvError` for an import crash
   with no or an empty report. No `verify`
   skill, no or an empty `verify-command:` (ADR-0073's `not-run`), a command
   that cannot start, a timeout, or any other run (exit `1` with no result
   line, as from a crash or an app that never booted, included) is an
   `EnvError` (rc 2) naming the case and cause — never a placeholder
   candidate and never a 0.0 score. No design change for the gate's
   whole-oracle limit (300 s default, `skills/quality-gate/gate.py:79`): a
   slow failing run (run twice) or several verify-sourced cases in one eval
   time out as `env_error`, which fails safe (jig ADR-0073 kill criterion 4).
4. **Today's behaviour otherwise.** A case without `source` raises today's
   "candidate-gather is not yet implemented" `EnvError` unchanged; the fake-score
   hooks and the native `candidate_file` path are unchanged; a verify source on a
   Copilot-transport eval is refused at freeze, since native scoring keeps its
   file-snapshot policy.
5. **No re-freeze for existing evals.** `source` joins the pinned case fields only
   for evals that declare it (the `_definition_fields` pattern), so every
   existing frozen eval's `definition_hash` is byte-identical and its
   `validate_freeze` still passes. Changing a case's source refuses as stale
   until re-frozen.
6. **Environmental identity, recorded.** The contract's content is not hashed into
   the freeze; every ledger row of a verify-sourced run records the resolved argv
   and the declaration sha256 (advisory, like design-eval's `capture_command`).
7. **Constraint cases stay honest.** A verify-sourced case with
   `expected_output.constraints` still raises the existing missing-actual-values
   `EnvError` (`eval-authoring/score.py:516-524`).
8. **Docs.** The "named limitation" in `skills/eval-authoring/SKILL.md` is
   narrowed: live gather works for verify-sourced cases; other cases keep the
   limitation. Surface-tested.

**DoD:**
- [ ] All ACs pass; full test suite green (no regressions).
- [ ] Implementer test coverage exercises each AC with at least one
      fixture (a stub verify entry point under a temp target; no network).
- [ ] Each new test has been shown to fail when its feature is removed —
      the test is capable of failing, not vacuously green (mutate the
      feature, watch the test go red, restore).
- [ ] Host packages rebuilt and drift-clean
      (`scripts/build_host_packages.py --check`), including the copied
      `verify_contract.py` beside each installed `score.py`; Python 3.9 floor
      respected.
- [ ] Reviewed by `reviewer` subagent. Reviewer prompt built by
      `review.py`.
- [ ] Implementation review passed (compliance + craft + arch).
- [ ] Deviation log produced under this slice heading.
- [ ] Reconciliation sweep produced under this slice heading.
- [ ] Reconciliation review passed.
- [ ] `docs/refinement-todo.md`: the "candidate-gather … is unbuilt" entry is
      updated to say verify-sourced cases are resolved here and `file|command`
      sources plus actual-value extraction remain.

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
      the spec's Active-specs entry — drop facts derivable from the
      spec dir + status board, migrate load-bearing per-slice
      invariants to the status board Notes column, keep at most a
      one-liner only for cross-cutting facts. If the spec is still
      in flight (other slices DRAFT / READY / IN_PROGRESS), leave
      the entry. If this slice introduces a new skill, add or
      update its row in the Skills table.

**Anti-horizontal-phasing check:** After this slice, a project whose verify
skill declares a `verify-command:` can author an eval-authoring eval whose
cases take their candidate from it, and the installed component scores live
candidates under the gate and the agent loop — where today it can only
env-error.

### Deviation log (after reconciliation)

The original spec is preserved above. Implementation notes:

_TODO: numbered sections covering deviations from the planned shape,
reviewer findings folded back in, doc updates, plan adherence._

### Reconciliation sweep

Record the drift-prone surfaces checked during reconciliation. The transition
gate only requires this subsection to exist; the reconciliation reviewer judges
whether coverage and rationales are honest.

| Artifact | Disposition | Rationale |
|----------|-------------|-----------|
| `README.md` | `no-op` | _TODO: why this slice did not affect the project front door, or summarize the update._ |
| `docs/specs/README.md` | `updated` | _TODO: regenerated by `workflow.py status-board`, or explain why deferred._ |
| `docs/product-vision.md` | `no-op` | _TODO: checked for behavior / scope drift._ |
| `docs/architecture.md` | `no-op` | _TODO: checked for module-boundary / public-contract drift._ |
| Primer surfaces: `CLAUDE.md` / `AGENTS.md` / scaffold templates | `no-op` | _TODO: primer hygiene checked; note compression or template updates if any._ |
| `docs/inbox.md` | `no-op` | _TODO: checked for items resolved by this slice._ |
| `docs/refinement-todo.md` | `no-op` | _TODO: checked for resolved items or new deferred decisions._ |
| `docs/memory/**` | `no-op` | _TODO: note memory-sync result or why nothing was worth capturing._ |
| `docs/decisions/README.md` / ADR index | `no-op` | _TODO: use `updated` when the slice touched ADRs; otherwise mark checked._ |
| Additional live prose / generated templates touched by this slice | `deferred` | _TODO: name owner or trigger when real cleanup remains; otherwise replace with `no-op`._ |
