---
status: ready
---

# Spec 055: one check, run by main's rules

## Why

servo v1 works, but it is mostly plumbing around a judgement that ordinary tests and a fresh review make as well
([ADR-0055](../../decisions/adr-0055-one-check-on-the-pull-request.md) has the evidence and its limits). This spec replaces it with one
check on the pull request that the worker can't loosen from its own branch. The lean jig, on its `v3-lean` branch, is the other half (its old spec 160, which is only in git's history now): it takes the
gate out of jig.

## What a project has

A workflow that calls `ramboz/servo/check`, and one file at the root:

```json
{
  "setup": "python3 -I -m venv .venv && .venv/bin/python -I -m pip install -q -e . pytest ruff",
  "checks": {"unit": ".venv/bin/pytest -q tests", "lint": ".venv/bin/ruff check --no-respect-gitignore ."},
  "run_tests": ".venv/bin/pytest -q --junitxml={report} {files}",
  "owner_files": ["servo.json", "acceptance/**", ".github/**", "**/conftest.py", "**/pytest.ini", "**/pyproject.toml",
                  "**/.pytest.ini", "**/pytest.toml", "**/.pytest.toml", "**/tox.ini", "**/setup.cfg", "**/pyvenv.cfg",
                  "**/ruff.toml", "**/.ruff.toml", "**/.ignore", "setup.py", ".venv",
                  "**/sitecustomize.py", "**/*.dist-info/**", "**/*.egg-info/**"],
  "docs": ["docs/**"],
  "tests": ["tests/**"],
  "owners": ["ramboz"],
  "workers": ["hopper/**"],
  "timeout_minutes": 10,
  "review": {"model": "<full model name>", "max_usd": 0.5}
}
```

`workers` names the branches on which an unattended worker's changes arrive. The worker itself has no login: hopper
pushes its work with the owner's, so on GitHub only the branch tells it apart from the owner's own changes.

`checks` run on every change of code or tests. `run_tests` runs the test files that servo names and writes a JUnit report, which most test
runners can, so that servo reads what ran and doesn't guess from an exit code. Slices, decisions and their statuses are read from
the project's files as jig writes them: a slice names its acceptance tests in `tests:`. `owner_files` also has to hold whatever can
change how the test runner works, as all after `.github/**` do here for pytest. pytest runs as a program, as `python -m pytest` would load a file of
the project in place of a part of it. [The set-up page](../../../check/README.md) says what that takes in `pyproject.toml`.

## Words used here

- **main:** the branch that the pull request goes to, whatever its name.
- **Docs:** the files that `docs` matches. A project with its specs elsewhere, as jig's `.jig/projects` allows, lists those folders too.
- **Plan:** a pull request that changes owner files and docs, and nothing else.
- **Code:** everything that is not an owner file, docs or one of the project's `tests`.
- **Not known:** servo could not find out. It fails the check and says why, apart from what did fail.

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [A pull request is judged by main's rules](slice-01-mains-rules.md) | — |
| 02 | [A slice or a bug fix is proven](slice-02-proof.md) | 01, jig 160-03 |
| 03 | [No secret goes in](slice-03-secrets.md) | 01 |
| 04 | [A fresh review, at most twice](slice-04-review.md) | 02 |
| 05 | [Pilot on a demo repo, then hopper](slice-05-pilot.md) | 02, 03, 04, jig 160-01 to 160-03 |
| 06 | [The old servo goes](slice-06-remove-the-old.md) | 058-01, 058-02 |
| 07 | [As many reviews as main says](slice-07-rounds.md) | 04 |
| 08 | [What nobody has checked is said where you merge](slice-08-say-it.md) | 04 |
| 09 | [Secrets in JSON, in code and in addresses](slice-09-more-secrets.md) | 03 |

## Where it is built

On `v1-lean`, cut from `v1-poc` at 69357da, with commits straight to the branch. No tag, no release, and `v1-poc` and `main` don't change.
Until slice 06 the old servo stays in the tree. The order of work across the four repos is in
[the plan](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/plan.md).

## Size

At most 750 lines of Python for the check, without empty lines, against about 11,600 in `skills/` today, the judge included. The optional judge isn't
counted in the 750. Nor is `servo review` (slice 04), which has 220 of its own: it is a command for the owner's computer and doesn't run in the check.
The coordinator chose this on 2026-12-25, as slices 01 to 03 need 619. The review had 200 until its own review found more to take care of. It was 700
until the reasons went onto the pull request's page: no room was left, and code was being squeezed to fit.

Slices 07 to 09 came after the owner had seen the demo. They may bring the check to 820 lines and the review to 240.
On 26 December 2026 the owner raised that to 900 and 250, for [spec 056](../056-release-candidate/spec.md).

## Not in scope

- Unattended runs, keeping the worker away from logins, a cap per run and a limit per day: hopper.
- Merging by risk, hidden scenarios: later, step 7 of the plan.
- Moving a servo 0.x or 1 beta project to this: step 7 of the plan.
- The judge for looks and text. [ADR-0059](../../decisions/adr-0059-the-judge-goes-too.md) takes it out, with slice 06.
- Other forges than GitHub.
- Looking for tests that were removed or weakened outside `acceptance/`. The review looks at that (055-04).

## What happens to open specs

With this spec approved, spec 054 (model and effort of a launched run) has nothing to build here, and the owner closes it. hopper
takes its idea over (hopper spec 004).

## Risks

- **The workflow file comes from the pull request**, so a change to it can switch the check off or fake it. Slice 01 refuses such a change
  when the check still runs; the rest needs branch rules. Today only jig has rules on `main`.
- **You can't approve your own pull request on GitHub**, and agents work under your account, so a rule that asks for your approval would lock
  you out. What counts as your approval is your merge. A worker can't merge, as it has no login.
- **A program that uses your login can do what you can.** That holds for the session that builds this, too.
- **A change can hide what it is.** A bug fix titled `chore: …` gets no proof and no review; the job says "nothing claimed", and the
  owner sees that before merging. On a branch in `workers`, a change has to claim something.
- **The reviewer only reads.** The one in the comparison could also run the code. Slice 04 measures what that costs.

## What the owner decided

2026-12-25: ADR-0055 and slices 01 to 05 are approved. The review runs on the owner's computer first. Slice 06 waits until the owner has tried
the demo.

2026-12-26: 07 follows from "I'd do 2 Sonnet runs and escalate to 2 Opus ones if it fails". 08 and 09 are from the coordinator, for "I'd also spend some time working on the gaps you identified so we improve the demo overall".

2026-12-29: "Remove the judge too". Slice 06 is rewritten for that ([ADR-0059](../../decisions/adr-0059-the-judge-goes-too.md)) and comes after spec 058.
