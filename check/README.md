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
     statuses: write  # only for the review, see below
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
   project itself. Never use `pull_request_target`, and give this job no secret and no other right.
3. Make the job `servo` a required check on main, let nobody bypass it, and require a pull request. Without that rule it is only advice.

4. In the repository's settings, under Advanced Security, turn on secret scanning and its **push protection**. GitHub then refuses a push
   with a token it knows, before anybody can see it. servo can't: when it finds a secret, it is already on GitHub and has to be revoked.

## What the settings mean

| Key | Meaning |
|---|---|
| `setup` | Runs first, in each copy of the project. Optional |
| `checks` | Run when code or tests change. Exit 0 is a pass |
| `run_tests` | Runs one test file, `{files}`, and writes a JUnit report to `{report}`. servo calls it once per file. A result named after the file itself counts for no test |
| `owner_files` | Only a plan may change these: a pull request with nothing but them and docs |
| `docs` | Holds specs and decisions as well. servo looks for slices and decisions nowhere else |
| `tests` | The project's own tests. A bug fix has to change one of them |
| `workers` | Branches that have to claim a slice or a bug fix |
| `timeout_minutes` | For each command. 10 if you leave it out |

`owners` and `review` are for [the review](#the-review). In paths, `*` stays in one folder and `**` doesn't. The name of
a folder means all in it.

**Put in `owner_files` all that can change how your test runner works.** For pytest that is also `setup.cfg`, `tox.ini`, `pytest.toml`, `.pytest.toml`, `.pytest.ini`,
`sitecustomize.py`, `pytest.py` and `pytest/**`, even if you have none of them. `servo.json`,
`.jig/secret-allow` and `.github/workflows/**` always count.

Acceptance tests that a slice names in `tests:` are the owner's too, wherever they are.

## The review

A fresh agent reads each slice and each bug fix once the job `servo` has passed. It runs on your computer, with your Claude Code and
GitHub logins, never in GitHub Actions. hopper starts it for its own work. For any other pull request, run this in a checkout whose
`origin` is the project:

```
/path/to/servo/check/servo review 12
```

To turn it on, add this to `servo.json`, with your GitHub login in `owners`. Then make the status `servo-review` required too, beside `servo`.

```json
"review": {"model": "claude-sonnet-5-6", "max_usd": 0.5}
```

- **`model`** is a full model name. `sonnet` alone is refused, as what it means changes.
- **`max_usd`** is for one reviewer. Without a verdict servo tries once more, so a review costs at most twice that.
- **A verdict holds for one commit.** After a new push, run it again. For the same commit, it repeats the verdict and costs nothing.
- **A failed review** writes its blockers in a comment. The second reviewer gets them, with your answer: the commits since, the `## Notes`
  of the slice, or a comment by someone in `owners`. So a wrong blocker can be dropped. A comment alone is enough to ask again.
- **After two failed reviews there is no third.** The pull request gets the label `stuck`, and you decide.
- **To accept it anyway**, comment `servo: accept` and your reason, after the last push, and run the review again. It has to be someone in
  `owners`. The job `servo` still has to pass.
- **What claims nothing** isn't reviewed. The job `servo` sets `servo-review` itself then, and says "nothing claimed". Without `review` in
  `servo.json` it says "not reviewed".

servo counts the reviews from its comments on the pull request, so don't delete them. It needs macOS, Claude Code and the `gh` command. It exits with
0 for a pass, 1 for a failure and 2 when there is no verdict. `--json` prints `verdict` (`pass`, `fail`, `unknown`), `why`, `blockers`, `cost_usd`,
`round` (0 if none was needed), `stuck` and `commit`.

**What the reviewer can reach.** It can read a copy of the project with the change in it, and nothing else in your home folder. It has no shell, no
network and no login. Settings, hooks, MCP servers and `CLAUDE.md` files are not loaded, neither yours nor those of the pull request.

**What `statuses: write` means.** The job may set a status on any commit of the repository, `servo-review` too, and nothing more: it can't
change code or merge. Only one step gets that right. It runs before the first command of your project and starts none of its code. On a
pull request from a fork GitHub doesn't give it. Run `servo review` yourself there: it sets the status if nothing is claimed. A slice or a fix
from a fork is not reviewed, but you can accept it. Leave the line out if you don't use the review.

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

servo looks at every line that a commit of the pull request adds, at the names of new files and at the commit messages, also when a later
commit takes the line out. After a hit it doesn't run your checks and tests, as they could print the secret.
When it stops at something that is no secret, it prints a line for `.jig/secret-allow`. Add your reason to it and merge it to main in a
pull request of its own. An entry holds for that file and that text only.

## What it can't do

- Anyone who may push to the repository can also set the status `servo-review`. It counts only as long as your workers have no GitHub login.
- The workflow file comes from the pull request. servo refuses a change to it only while it still runs. The rest needs branch rules.
- Code that is written to deceive runs in the same job as the tests. The check is against mistakes and shortcuts.
- Someone who runs an old job again on GitHub gets the title of that time. Look at the title before you merge.
- Submodules and files in Git LFS are not fetched for the tests.
