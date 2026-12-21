---
status: DONE
severity: medium
reported: 2026-12-21
regression_test: skills/ready/test_launch_jig.py::test_launch_grants_jigs_checker_when_the_policy_names_it
---

# Bug 016: a jig slice's worker cannot run jig, so it always hands off

> Reported by the coordinating session from the owner's answer "Add jig grant". The owner confirmed the build in
> this session.

## Symptom

A target that enables jig runs jig's unattended Stop hook in the launched worker. That hook wants a passing
`jig check --turn`: a `Jig-Review` trailer naming the tree, and a `Jig-Teeth` proof for a test. The worker is
granted no jig command (bug 008 left `--jig` out when the grant moved to `.servo/launch.json`), so it can never
pass, and every jig slice ends in a hand-off.

## Root cause

`launch` grants only the launch policy's test commands, `./oracle.sh`, some git and three built-ins. jig's checker
is not among them, and nothing in the policy could name it.

## Fix

`.servo/launch.json` takes an optional `jig`: the absolute path to jig's checker, `.../bin/jig`. With it, `launch`
grants, as the path and as `python3 <path>`:

- `check --turn` and `status`, exactly;
- `tag`, with arguments;
- `teeth -- <command>` for each `allowed_commands` entry, exactly.

On Copilot these are `shell(...)` rules. `base` and `adopt` are never granted: they move what jig compares against.
The note after the objective names the commands and says how to read the tree (`git rev-parse HEAD^{tree}`) and
amend trailers (`git commit --amend --no-edit --trailer`), as `git -c` is not granted.

The path is checked as #111's `--jig` was: absolute, plain characters, named `jig` in a `bin/` folder once links
are followed, an existing file, and outside the target, where the worker could rewrite it. Otherwise `launch`
refuses `bad_launch_policy`, and `check` notes it early. `check` pins `launch.json`, so a changed path refuses
`launch_policy_changed`. Without the key nothing changes.

## Limits

- The rules are exact, not what jig runs. `jig check --turn` runs the command that a commit's `Jig-Teeth`
  trailer names, outside the host's permissions; the review showed a trailer running `sh -c 'touch ...'`. jig's
  Stop hook already does the same on every stop, and a granted test runner already runs code the worker wrote,
  so this is no new reach, but naming `jig` means trusting jig's trailer-driven commands.
- `jig teeth` passes only when its command names the changed test file; `teeth -- python3 -m pytest` is
  `TEETH_VACUOUS`. On Claude, whose rule is exact, a worker fixing a bug (jig's `fix`) can prove teeth only if
  `allowed_commands` lists that exact variant; Copilot's rule matches by prefix. A spec slice needs a review, not
  teeth.
- `check` pins the text of `launch.json`, not the file it names: a link retargeted, or jig replaced, after
  approval is not caught.
- The worker marks its slice `done` only if the slice's file is in the perimeter's `allow`.

## Review

A fresh review of 7c4dc2c found nothing blocking. Fixed: a NUL in the path crashed instead of refusing; tests
added for `check` noting a bad path, a linked checker granted by its resolved path, and the NUL. Documented above:
the trailer-driven commands, the teeth difference between the hosts, and the unpinned file. Checked fine: `tag`
cannot reach `base` (jig reads `tag base` as a bad pair), jig beta.12 has no `adopt` command, and Copilot's prefix
on `check --turn` and `status` reaches only read-only flags.

## Verified

- `skills/ready/test_launch_jig.py`, 15 cases, fails on `v1-poc` at d67a68b and passes here. The full suite
  passes as root (1521 passed, 15 root skips).
- **Live probe, $0.0236** (Claude Code 2.1.353, haiku, a never-trusted folder, stub readiness judge, cap $0.20).
  jig's plugin was loaded with `--plugin-dir`, with `jig.enforce` and a jig base pinned by the owner. The brief was
  a jig spec slice (`--slice`, status `ready`), and `launch.json` named the checker.
  - The worker wrote `src/hello.py` and its test, ran `python3 -m pytest`, and had a fresh subagent review it.
  - It committed with `Jig-Spec: 001-01` and `Jig-Review: pass tree:<sha> ... covers:001-01`.
  - `jig check --turn` printed `ok`, servo's gate decided `pass` on each of its 3 turns, and the tree was clean.
  - One denial: its Edit setting the slice to `status: done`, as `docs/` was outside the fixture's perimeter
    (see Limits). The reviewer subagent's own `pytest` call was denied too; the worker ran the tests itself.
