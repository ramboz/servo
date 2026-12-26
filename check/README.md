# servo: one check on a pull request

servo judges a pull request by the rules on main, never by those in the pull request. It runs your checks, the acceptance tests of every
finished slice, and the proof that a slice or a bug fix is done. What it can't find out fails.

## Set it up

1. Put `servo.json` in the root of the project, on main. Without it on main, every pull request fails with "not set up".

   ```json
   {
     "setup": "python3 -m pip install -q pytest ruff",
     "checks": {"unit": "python3 -m pytest -q tests", "lint": "ruff check ."},
     "run_tests": "python3 -m pytest -q --junitxml={report} {files}",
     "owner_files": ["servo.json", "acceptance/**", ".github/**", "conftest.py", "pytest.ini", "pyproject.toml"],
     "docs": ["docs/**"],
     "tests": ["tests/**"],
     "owners": ["your-login"],
     "workers": ["hopper/**"],
     "timeout_minutes": 10
   }
   ```

2. Add `.github/workflows/servo.yml`, on main too:

   ```yaml
   name: servo
   on:
     pull_request:
       types: [opened, synchronize, reopened, edited]
   permissions:
     contents: read
   concurrency:
     group: servo-${{ github.event.pull_request.number }}
     cancel-in-progress: true
   jobs:
     servo:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/setup-python@v6
           with:
             python-version: "3.12"
         - uses: ramboz/servo/check@v1-lean
   ```

   Keep `edited`: a title that becomes `fix: …` has to be judged again. The steps before servo's install languages. servo checks out the
   project itself. Never use `pull_request_target`, and give this job no secret.
3. Make the job `servo` a required check on main, let nobody bypass it, and require a pull request. Without that rule it is only advice.

4. In the repository's settings, under Advanced Security, turn on secret scanning and its **push protection**. GitHub then refuses a push
   with a token it knows, before anybody can see it. servo can't: when it finds a secret, it is already on GitHub and has to be revoked.

## What the settings mean

| Key | Meaning |
|---|---|
| `setup` | Runs first, in each copy of the project. Optional |
| `checks` | Run when code or tests change. Exit 0 is a pass |
| `run_tests` | Runs one test file, `{files}`, and writes a JUnit report to `{report}`. servo calls it once per file |
| `owner_files` | Only a plan may change these: a pull request with nothing but them and docs |
| `docs` | Holds specs and decisions as well. servo looks for slices and decisions nowhere else |
| `tests` | The project's own tests. A bug fix has to change one of them |
| `workers` | Branches that have to claim a slice or a bug fix |
| `timeout_minutes` | For each command. 10 if you leave it out |

`owners` and `review` are for the review. In paths, `*` stays in one folder and `**` doesn't.

**Put in `owner_files` all that can change how your test runner works.** For pytest that is also `setup.cfg`, `tox.ini`, `pytest.toml`,
`sitecustomize.py`, `pytest.py` and `pytest/**`, even if you have none of them. `servo.json`,
`.jig/secret-allow` and `.github/workflows/**` always count.

Acceptance tests that a slice names in `tests:` are the owner's too, wherever they are.

## Before you push

```
/path/to/servo/check/servo check --base origin/main --title "fix: the total"
```

This judges your last commit, merged into `origin/main` as you last fetched it, and lists what it could not look at. It needs git 2.41 and
Python 3.9. It runs your project's commands as you, just as when you run the tests by hand: they get an empty home folder and no
tokens from the environment, but nothing walls them in.

| Option | |
|---|---|
| `--head hopper/001-02` | Judge another branch or commit. It doesn't have to be checked out |
| `--branch hopper/001-02` | The branch's name, when `--head` is a commit |
| `--static` | Only what can be told without running anything of the project. Not a pass |
| `--json` | The result as data on stdout: `verdict` (`pass`, `fail`, `unknown`), `static`, `claims`, `stopped`, `reasons`, `not_checked` |

It exits with 0 for a pass, 1 for a failure, 2 when something is not known, and 3 when `--static` found nothing to refuse.

## Secrets

servo looks at every line that a commit of the pull request adds, and at the commit messages, also when a later commit takes the line out.
When it stops at something that is no secret, it prints a line for `.jig/secret-allow`. Add your reason to it and merge it to main in a
pull request of its own. An entry holds for that file and that text only.

## What it can't do

- The workflow file comes from the pull request. servo refuses a change to it only while it still runs. The rest needs branch rules.
- Code that is written to deceive runs in the same job as the tests. The check is against mistakes and shortcuts.
- Someone who runs an old job again on GitHub gets the title of that time. Look at the title before you merge.
- Submodules and files in Git LFS are not fetched for the tests.
