---
status: draft
---

# Spec 055: one check, run by main's rules

## Why

servo v1 works, but it is mostly plumbing around a judgement that ordinary tests and a fresh review make as well
([ADR-0055](../../decisions/adr-0055-one-check-on-the-pull-request.md) has the evidence and its limits). This spec replaces it with one
check on the pull request that the worker can't loosen from its own branch. jig spec 160, on jig's `v3-lean` branch, is the other half: it takes the
gate out of jig.

## What a project has

A workflow that calls `ramboz/servo/check`, and one file at the root:

```json
{
  "setup": "python3 -m pip install -q pytest ruff",
  "checks": {"unit": "python3 -m pytest -q tests", "lint": "ruff check ."},
  "run_tests": "python3 -m pytest -q --junitxml={report} {files}",
  "owner_files": ["servo.json", "acceptance/**", ".github/**", "conftest.py", "pytest.ini", "pyproject.toml"],
  "docs": ["docs/**"],
  "tests": ["tests/**"],
  "owners": ["ramboz"],
  "workers": [],
  "timeout_minutes": 10,
  "review": {"model": "<full model name>", "max_usd": 0.5}
}
```

`checks` run on every change of code or tests. `run_tests` runs the test files that servo names and writes a JUnit report, which most test
runners can, so that servo reads what ran and doesn't guess from an exit code. Slices, decisions and their statuses are read from
the project's files as jig writes them: a slice names its acceptance tests in `tests:`. `owner_files` also has to hold whatever can
change how the test runner works, as the last three do here for pytest.

## Words used here

- **main:** the branch that the pull request goes to, whatever its name.
- **Docs:** the files that `docs` matches. A project with its specs elsewhere, as in jig ADR-0088, lists those folders too.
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
| 05 | [Pilot on hopper](slice-05-pilot.md) | 02, 03, 04, jig 160-01 to 160-03 |
| 06 | [The old machinery goes](slice-06-remove-the-old.md) | 05 |

## Where it is built

On `v1-lean`, cut from `v1-poc` at 69357da. No tag, no release, and `v1-poc` and `main` don't change. Until slice 06 the old
servo stays in the tree. Pull requests to `v1-lean` go through `jig-check`, as today.

## Size

At most 700 lines of Python for the check, against about 11,600 in `skills/` today, the judge included. The optional judge isn't counted in the 700.

## Not in scope

- Unattended runs, the worker's own identity, a cap per run and a limit per day: phase 2, in hopper.
- Merging by risk, hidden scenarios: phase 4.
- Moving a servo 0.x or 1 beta project to this: phase 3.
- Changing how the judge judges. Slice 06 only lets it run without the machinery around it.
- Other forges than GitHub.
- Looking for tests that were removed or weakened outside `acceptance/`. The review looks at that (055-04).

## What happens to open specs

If the owner approves this spec, spec 054 (model and effort of a launched run) has nothing to build here, and the owner closes it. hopper
needs its idea in phase 2.

## Risks

- **The workflow file comes from the pull request**, so a change to it can switch the check off or fake it. Slice 01 refuses such a change
  when the check still runs; the rest needs branch rules. Today only jig has rules on `main`.
- **You can't approve your own pull request on GitHub**, and agents still work under your account. Until the worker has its own (phase 2),
  "the owner's review" is a habit and not a lock.
- **A change can hide what it is.** A bug fix titled `chore: …` gets no proof and no review; the job says "nothing claimed", and the
  owner sees that before merging. Once workers have their own account (phase 2), theirs have to claim something.
- **The reviewer in CI only reads.** The one in the comparison could also run the code. Slice 04 measures what that costs.

## For the owner

1. **Accept ADR-0055?** Slices 01 to 05 add the new check beside the old servo. Slice 06 needs the decision accepted first.
2. **What pays for the review in CI?** Proposed: an API key made only for this, with a monthly limit set at the provider. A Claude
   subscription token also works technically, but uses the same allowance as your own sessions. Needed at slice 04.
