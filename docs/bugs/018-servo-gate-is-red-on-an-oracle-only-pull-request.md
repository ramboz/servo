---
status: DONE
severity: medium
reported: 2026-12-21
regression_test: skills/spec-oracle/test_ci_pending.py::OnlyDoneSlicesTests::test_the_ci_job_is_green_on_a_pull_request_that_adds_a_ready_slices_oracle
---

# Bug 018: `servo-gate` is red on a pull request that only prepares an oracle

> Reported as [issue 120](https://github.com/ramboz/servo/issues/120). The owner chose to fix it before the next
> beta ("Fix servo 121 and 120", 2026-12-22).

## Symptom

A pull request that only adds the spec-oracle of a slice that is `ready` fails the `servo-gate` CI check. The new
checks score a feature that does not exist yet, so the composite is below `THRESHOLD` (0.7333 in a run on
2026-12-21). Once it is merged, every other pull request is red too, until the slice is built. A check that is red by
design teaches people to merge over red, and a required one would keep the oracle out.

## Root cause

The CI job runs the same gate as the Stop hook, which scores every component in `oracle.sh`. Nothing told a slice
that is not built yet apart from a real failure.

## Fix

The gate takes `--only-done-slices`, and `templates/servo-gate.yml` passes it. With it:

- A spec-oracle (`spec_oracle_*` in `COMPONENTS`) is left out of the composite when its spec has exactly one
  frontmatter `status:`, that status is `draft` or `ready`, in any case and with quotes or a `#` comment around it (any other value, a
  typo included, is scored), and the
  spec is the one the spec-oracle was planned from (its
  `source_hash`, with the status left out as in bug 014). For a required-policy component the spec's path and hash
  come from the installed policy, which the manifest pins, not from the plan in the tree. Another spec-oracle's
  plan is the one its fragment passes to the engine, and its `spec_id` must be the component's. Its required
  checks are left out with it: they are that slice's criteria.
- Nothing is left out unless the one literal `COMPONENTS=(...)` block is all that sets the components outside the
  SEED blocks (no `+=`, `declare` or entry with a variable) and each spec-oracle's block appears once. Otherwise
  every component is scored, and the log says why.
- Nothing is left out unless `oracle.sh` ends with exactly the template's driver, from `weighted_sum="0"` on (its
  no-components message aside). An oracle made from an older template, or one with code added after the driver
  starts, has everything scored, and the log says why.
- The oracle always runs, whole, with only the pending entries left out of that block, so a component added any
  other way before the driver starts (in a SEED block, by a sourced file) is scored.
- A required-policy spec-oracle left out is not run, but it is still verified: its pins, its approval binding and
  the content of its approved plan. A change there still refuses (exit 2). A plain spec-oracle left out is not
  checked at all: its freeze runs only when its engine does (no new reach: CI knows no approval of a plain plan).
- Each one left out is named on stderr (`gate: not scored: <component> (<spec> is `ready`, not `done`)`, then a line
  saying a slice built but marked so, or moved back from `done`, is NOT held to its checks in this run, to check
  the status lines the pull request changes, and that the Stop hook scores every component) and in the JSON as
  `not_scored`.
- A spec with no status or more than one, one changed since planning, or one that cannot be read inside the target,
  is scored.
- If nothing is left to score, the gate passes with `composite: null` and `reason: nothing_scored`. On a plain
  oracle that is only when the oracle itself ran and found its components empty, which it says with a marker carrying
  this run's random id. A required-policy target still goes through its driver and every integrity check first.

The Stop hook passes no flag and scores everything, as before. The worker's own pull request marks its slice `done`,
so it is held to the full score. Without the flag nothing changes.

How: on a plain oracle the gate runs `oracle.sh` with those `COMPONENTS` entries left out, from a temporary copy
sourced so that `$0` is still `oracle.sh`. The copy also checks, where the driver starts, whether any component is
left, and if none is, prints the marker and exits 0. Since the rest is the template's driver, nothing after that
check can add one. If it cannot find each entry (a hand-edited line), or the driver is not the template's, it scores
everything and says so. On a required-policy oracle the gate sets `SERVO_GATE_ONLY_DONE=1` for its driver, and both compute the same
set from the same pinned files. The gate drops that variable from what it inherits, so only its own flag sets it, and
the driver drops it from what each component sees.

## Limits

- **CI reads the status the pull request gives.** A slice built but left `ready` passes CI unscored, and so does a
  pull request that moves a `done` slice back to `draft` or `ready`, required veto included: the status is the one
  line of the spec the planned hash leaves out (bug 014). The issue's design accepts the first; the second is the
  same trust, raised by the second review. The log names each one left out and says to check the status lines the
  pull request changes, and `ready`'s skill adds those lines to what a person reviews. Comparing with the status on
  the base branch would close it, but needs CI to fetch the base, and is the owner's call.
- The marker's random id is in the copy's path and text, which code in a plain `oracle.sh` could read to fake
  `nothing_scored`. That needs a deliberately edited plain oracle, which a pull request can weaken anyway.
- The plain path sources a copy of `oracle.sh`: `$0` is kept, `${BASH_SOURCE[0]}` is the copy. servo's templates
  do not read it.
- **A plain spec-oracle's plan is not pinned in CI.** A pull request can point its `source_spec_path` at a copy of
  the spec marked `ready`. That is no new reach: CI knows no approval, and the same pull request could weaken the
  checks themselves (see `ready`'s skill: have a person review changes to the approved checks).
- The status is read from the tree CI checks out. For a pull request that is GitHub's merge commit, whose slice
  files match the head unless the base changed them too.
- A `nothing_scored` result, or any with `not_scored`, is a CI result: `ready`'s reader of the gate's records
  refuses it.
- A target gets this when its `.github/workflows/servo-gate.yml` and `.servo/gate.py` are refreshed (`init
  --force`, see the field trial's upgrade steps). A required policy pins `.servo/gate.py`, so it needs a new
  approval as with any gate update. A new `servo-gate.yml` with an older `.servo/gate.py` fails on the unknown flag.

## Review

The first fresh review failed it. Fixed:
- The pending set came from the plan in the tree, so an edited `source_spec_path` could take a `done` slice's
  required checks out, and a left-out component skipped its pins. Now the policy's pinned spec decides, the spec must
  match its planned hash, and a left-out component is still verified.
- With every component pending, the gate passed before any required-policy check. Now it goes through the driver.
- The teeth test failed on the base with a usage error, not the symptom. It now runs the template's own step.
- Nits: the oracle copy is sourced from a file, not passed as one `bash -c` argument (a large oracle hit the
  argument size limit); the JSON lists `not_scored`; the fallback for a line it cannot remove has a test.

The second fresh review failed it on a `done` slice moved back to `draft`, which took a required veto out of CI.
That is the design's trust in the pull request's status (Limits, first item): it is now said plainly in the log,
the bug record and `ready`'s review list, with a test, and left to the owner. Fixed from its nits: only `draft`
and `ready` are left out, so `done-ish` is scored.

The third fresh review failed it: on the plain path, a component registered some other way (`COMPONENTS+=`, a
weight from a variable) was missed, and with every spec-oracle pending the gate passed without running it. Fixed as
above, with tests. Also fixed from its nits: the plan is the fragment's engine argument for the component's own id,
not any path in the block; the gate re-checks a pending required component's fragment too; and `ready`'s reader
refuses a result that carries `not_scored`, so a CI run's partial result is never a decision there.

The fourth fresh review failed it: with every literal entry pending, the plain path passed without running the
oracle, so a component registered inside a SEED block or by a sourced file was dropped. Now the oracle always runs
and reports an empty set itself, with tests for the three cases it found. Also from its nits: the log says why when
it scores everything because the components are not one literal block, and a code comment no longer overstates
that the gate and its driver read the same text (they read the oracle and its prefix; a mismatch refuses).

The fifth fresh review failed it: the empty-set check sat where the driver starts, so a component registered after
that (`. ./extra.sh` after `weighted_sum="0"`) still ran too late and was dropped. Now nothing is left out unless
the rest of the oracle is the template's own driver, which a test compares with the template. From its nits: a
test was renamed to what it shows, and the marker's id is listed under Limits.

The sixth fresh review passed it. From its nits: the docs say that only a required-policy spec-oracle left out is
still verified, and that the status is matched in any case; `--help` names `draft` and `ready`. Left as is: the
required path's text summary does not list `not_scored` (its stderr lines and JSON do).

## Evidence

`Jig-Teeth` names the reported case run through the job's own step, parsed from `templates/servo-gate.yml`: a
`done` slice whose check passes and a `ready` slice whose check fails. On `v1-poc` the step scores both and the gate
exits 1 with composite 0.5, below the test's `THRESHOLD` of 0.9; here it exits 0 with composite 1.0 and names the
left-out spec-oracle. The tests beside it cover the Stop hook still scoring both, a `done` slice still failing, a
spec with no status, an unknown status or one changed since planning being scored, a slice moved back from `done`
being left out with the log saying so, a component registered another way, while the oracle runs or after its driver starts, the gate's copy of the
driver matching the template, a plan path in a comment, `ready`
refusing a partial result, a redirected spec, a line it cannot remove, only
pending components, and for a required policy: the veto left out when `ready` and kept when `done`, the pinned spec
deciding, an edited approved plan still refusing, a changed runtime refusing when nothing is scored, and the
inherited variable being ignored.
