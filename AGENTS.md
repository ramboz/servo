# servo: guide for agents

## What servo does

It judges pull requests on GitHub. `servo-tests-and-rules` is a required check without AI: it runs the project's checks and acceptance tests by the rules on main, and wants proof for
what a pull request claims. `servo-code-review` is a review by a fresh agent. A judge for looks and text is optional. servo is one of four tools: jig guides,
servo judges pull requests, hopper runs workers, gauge reports.

## What servo never does

- It never starts work, pays for a worker, or merges.
- It never takes a rule, an acceptance test or a decision from the pull request that it judges.
- It never reports as passed what it couldn't find out.
- It never gives a token or a key to a command of the project, and the reviewer never runs code from the pull request.

## Read first

| File | For |
|---|---|
| [The plan](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/plan.md), in jig | What must stay in all four tools, and what may come next. If a page here says something else, the plan counts |
| [The status](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/status.md), in jig | What is released, what was shown, and what is missing |
| [docs/architecture.md](docs/architecture.md) | How a verdict comes about, who is trusted, the folders |
| [ADR-0055](docs/decisions/adr-0055-one-check-on-the-pull-request.md) | Why it works this way |
| [docs/lean/decisions.md](docs/lean/decisions.md) | Which decisions hold |
| [Spec 055](docs/specs/055-one-check/spec.md) | The exact rules, slice by slice |
| [Spec 056](docs/specs/056-release-candidate/spec.md) | What was added since, and where it ends |

These, the [README](README.md) and the [vision](docs/product-vision.md) say what is true now. **All other pages in `docs/`, the specs up to 054 and `CHANGELOG.md` describe the old servo,** whose code is
still here. Don't follow them, and don't correct them. The decisions that decisions.md calls kept are the exception.

## Where you may work

| Folder | What | May you change it? |
|---|---|---|
| `check/` | the lean servo | yes, this is the work |
| `docs/specs/055-one-check/`, `docs/specs/056-release-candidate/`, `docs/specs/057-names-of-the-checks/`, `docs/specs/058-a-small-plugin/` | the specs of the lean servo. The next one is 059 | yes: `status:`, and `## Notes` for what you had to choose |
| `acceptance/` | the acceptance tests of the slices from spec 056 on | no, they are the owner's. They come with a plan |
| `docs/decisions/` | decisions | add new ones from 0060 on; don't edit old ones |
| `skills/`, `hooks/`, `templates/`, `scripts/`, `bench/` | the old servo and the judge | no. They go with slice 055-06, in pull requests of the owner |
| `hosts/` | packages of the old servo | only through the script below, never by hand |

## How to work here

The two slices of [spec 058](docs/specs/058-a-small-plugin/spec.md) are ready to build. [055-05](docs/specs/055-one-check/slice-05-pilot.md) still says `ready`, but it is a pilot on other repos and not code. [055-06](docs/specs/055-one-check/slice-06-remove-the-old.md)
takes the old servo out, after spec 058, in three pull requests of the owner. A worker can't build it.

A small request is built directly. Large work, or what the owner wants planned, gets a plan first.

1. Take a slice that is `ready`. Read it, its `spec.md` and the decisions it touches.
2. Write a failing test for each criterion, see it fail for the right reason, then write the least code that passes it.
3. Run the tests and ruff. A result that you haven't seen is not a pass, and what can't be determined is reported as unknown.
4. A fresh agent that hasn't seen your reasoning reviews the change against the slice, at most twice.
5. Set the slice to `done`. If the slice was wrong or silent somewhere, say what you chose under `## Notes`. Never weaken a criterion quietly.
6. Commit in small steps, in conventional form with a scope, such as `feat(check): …`. Branch from `v1-lean` and open the pull request to it: `main` has the old servo.

If the work goes against a decision that is kept, stop, and write the replacement you propose with `status: proposed`. Only the owner accepts it.

Don't use `oracle.sh` or `ready` for work on servo itself. `.claude/settings.json` still turns on an older jig, the
`jig-v3` plugin. Where its messages ask for trailers, `jig check` or `jig teeth`, this file counts. If a hook refuses something, don't work around it: tell the owner.

**Not allowed:** changing another branch, tagging, releasing, force-pushing, getting past a failed check or a branch rule, and putting a real secret or a path
from your computer in a file. Tests that need something like a token put it together when they run.

## hopper and servo work here too

`servo.json` and `hopper.json` on `v1-lean` hold the rules, and `.github/workflows/servo.yml` runs servo, pinned to one commit, on each pull request to this branch.
`HOPPER_BRANCH=v1-lean hopper run` builds the first slice that is `ready` and names its tests in `acceptance/`. The owner merges.
A worker of hopper has no network, so it uses the programs in `.venv/bin/` that `servo.json` names, not `uvx`. It doesn't push: hopper does.
The files under `owner_files` are the owner's: a worker's pull request may not change them. The old servo is among them, as servo's check doesn't run its tests.
After a change to `check/` that projects should get, the pin moves here and in the other projects: the workflow in one pull request, and `check/README.md` in another, as the workflow is an owner file.

The betas are released from the branch `v1-lean`.

## Tests

```bash
python3 -I -m venv .venv && .venv/bin/python -I -m pip install -q pytest==8.4.2 pytest-xdist==3.8.0 ruff==0.15.17    # once; a worker of hopper has it
.venv/bin/pytest -q -n 4 check/tests/test_setup.py    # one file of the lean servo's tests: what you need while you build
.venv/bin/pytest -q -n 4 check/tests --ignore=check/tests/test_review.py    # all of them, in two parts
.venv/bin/pytest -q -n 4 check/tests/test_review.py
.venv/bin/pytest -q -n 3 acceptance/test_056_01.py    # the acceptance tests of one slice
.venv/bin/ruff check --no-respect-gitignore . --extend-exclude acceptance    # style. It names files that git ignores too
python3 scripts/run_tests.py           # the old servo; takes many minutes, and doesn't include check/
```

While you build, run single files. Run the two parts and the rest once, at the end. Each part takes several minutes, so give every command of pytest a timeout of 10 minutes: the usual 2 stop it halfway, and a run that was stopped is not a pass.

Python 3.9 has to work, with only the standard library. Pushing to this branch runs nothing on GitHub, so run the tests yourself. The README is
part of the packages in `hosts/`: after a change to it, run `python3 scripts/build_host_packages.py`. Its links have to be full addresses for the same reason.
