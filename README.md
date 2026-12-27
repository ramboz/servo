![servo](./servo.jpg)

# servo

> *servo (noun): a mechanism that compares what is with what should be, and corrects the difference.*

servo is a check on your GitHub pull requests for work that AI agents did. It judges a pull request by the rules and tests on your main branch, which the agent
can't change from its own branch, and has a fresh agent review it.

**This is the `v1-lean` branch. It is not released and still being built: you can't use it on a project yet.**
[status.md](https://github.com/ramboz/jig/blob/v3-lean/docs/lean/status.md) says what works today. The released versions are on
[`main`](https://github.com/ramboz/servo/tree/main) and [`v1-poc`](https://github.com/ramboz/servo/tree/v1-poc), and they work differently.

## What you will get

- **`servo`, a required check** that runs in GitHub Actions, without AI and without a key. It refuses a pull request that
  - breaks a check, or an acceptance test of a slice that is done;
  - says that a slice is done while its acceptance tests don't pass;
  - says that it fixes a bug without a test that failed before;
  - changes your acceptance tests, your rules or an earlier decision along with the code;
  - adds a secret.
- **`servo-review`, a second required status.** A fresh agent reads the change, the slice and the decisions in force, and names what is wrong. After two failed
  reviews, or as many as `review.rounds` on main says (1 to 6), you decide. It runs on your computer, with your Claude login.
- **`servo check` in your checkout**, which gives the same answer before you push.
- **A judge for looks and text**, if you want one, for what a test can't settle.

What servo can't find out, it reports as "not known", and that fails the check.

## Who it is for

For developers who let agents write code on a project with tests, on GitHub, and don't want the agent to decide whether the work is right. servo goes with
[jig](https://github.com/ramboz/jig/tree/v3-lean), which helps to write the slices and decisions, and [hopper](https://github.com/ramboz/hopper),
which has them built. It needs neither: without slices it still runs your checks.

## Setting up a project

None of this works yet. It is what [spec 055](https://github.com/ramboz/servo/blob/v1-lean/docs/specs/055-one-check/spec.md) asks for.

1. Merge a `servo.json` into your main branch:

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
     "owners": ["your-login"],
     "workers": ["hopper/**"],
     "timeout_minutes": 10,
     "review": {"model": "<full model name>", "max_usd": 0.5}
   }
   ```

   | Key | Meaning |
   |---|---|
   | `setup`, `checks` | what to install, and the commands that have to pass when code or tests change |
   | `run_tests` | how to run named test files, with a JUnit report |
   | `owner_files` | what only you change, in a pull request of its own. Include all that changes how your tests run |
   | `docs`, `tests` | which files are documents and which are ordinary tests |
   | `owners` | who may accept a pull request in place of the review |
   | `workers` | the branches of unattended workers. There, a change has to claim a slice or a fix |
   | `review` | the reviewer's model and what one review may cost. Without it nothing is reviewed, and the job `unclaimed` sets the status `servo-review` and says so |

   The tests have to find your code without `python3 -m pytest`, which would let a file of the project stand in for a part of pytest:
   [the guide](https://github.com/ramboz/servo/blob/v1-lean/check/README.md) says how.

2. Add the workflow with its two jobs, as in [the guide](https://github.com/ramboz/servo/blob/v1-lean/check/README.md).
3. On GitHub, protect the main branch: a pull request is needed, `servo` and `servo-review` are required, branches have to be up to date, no force-pushes, and nobody may bypass this.
4. Turn on GitHub's push protection. servo sees a secret only after it was pushed.

Your approval of a plan, a test or a rule is your merge.

## Honest limits

- **It isn't finished.** See above.
- **It stops shortcuts and mistakes, not an attacker.** Your tests run in the same job as the code they test, so code that is written to deceive can fake a result.
- **The workflow file comes from the pull request.** servo refuses a change to it when it still runs. The branch rules and your own look at `.github/` have to do the rest.
- **Whoever can write to the repo can set `servo-review`.** It means something only while the agent has no GitHub login. hopper sees to that.
- **A change can hide what it is.** A bug fix titled `chore: …` gets no proof and no review. Right above the merge button, `servo-review` then says
  "nothing claimed" and that code changed without proof or review. It says so too when a plan changes an acceptance test of a slice. Read it before you merge.
- **Good tests are up to you.** What neither your tests nor the review notices gets through.
- **Only GitHub.**

## The judge

The judge compares a screen with its design, or a text with a reference or a set of rules. You approve the case, it is frozen, and a named model scores it several
times. It works today only with the old servo around it ([how](skills/judge/SKILL.md)). Later it runs alone, as one of your `checks`. One part of it needs no model:
[comparing styles with an approved list](skills/judge/examples/static-source-contract.md).

## Read more

| Page | What it answers |
|---|---|
| [Vision](https://github.com/ramboz/servo/blob/v1-lean/docs/product-vision.md) | Why servo exists, and what it won't become |
| [Architecture](https://github.com/ramboz/servo/blob/v1-lean/docs/architecture.md) | How a verdict comes about, and who is trusted |
| [ADR-0055](https://github.com/ramboz/servo/blob/v1-lean/docs/decisions/adr-0055-one-check-on-the-pull-request.md) | Why one check instead of the older servo |
| [AGENTS.md](https://github.com/ramboz/servo/blob/v1-lean/AGENTS.md) | How to work on servo |

Other pages in `docs/` and `CONTRIBUTING.md` describe older versions. License: [MIT](https://github.com/ramboz/servo/blob/v1-lean/LICENSE).
