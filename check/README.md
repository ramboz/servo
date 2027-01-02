# servo: one check on a pull request

servo judges a pull request by the rules on main, never by those in the pull request. It runs your checks, the acceptance tests of every
finished slice, and the proof that a slice or a bug fix is done. What it can't find out fails.

## Set it up

1. Put `servo.json` in the root of the project, on main. Without it on main, every pull request fails with "not set up".

   ```json
   {
     "setup": "python3 -I -m venv .venv && .venv/bin/python -I -m pip install -q -e . pytest ruff",
     "checks": {"unit": ".venv/bin/pytest -q tests", "lint": ".venv/bin/ruff check --no-respect-gitignore ."},
     "run_tests": ".venv/bin/pytest -q --junitxml={report} {files}",
     "owner_files": ["servo.json", "acceptance/**", ".github/**", "**/conftest.py", "**/pytest.ini", "**/pyproject.toml",
                     "**/.pytest.ini", "**/pytest.toml", "**/.pytest.toml", "**/tox.ini", "**/setup.cfg", "**/pyvenv.cfg",
                     "**/ruff.toml", "**/.ruff.toml", "**/.ignore", "setup.py", ".venv",
                     "**/sitecustomize.py", "**/*.dist-info/**", "**/*.egg-info/**"],
     "docs": ["docs/**", "*.md"],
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
   permissions: {}
   concurrency:
     group: servo-${{ github.event.pull_request.number }}-${{ github.event.pull_request.head.sha }}
     cancel-in-progress: true
   jobs:
     servo-tests-and-rules:
       runs-on: ubuntu-latest
       permissions:
         contents: read
       steps:
         - uses: actions/setup-python@v6
           with:
             python-version: "3.12"
         - uses: ramboz/servo/check@c766b298079595f7c96e1e7098aa9634696e1e4d  # v1.0.0-beta.10
     unclaimed:  # only for the review, see below
       runs-on: ubuntu-latest
       permissions:
         contents: read
         statuses: write
       steps:
         - uses: ramboz/servo/check/unclaimed@c766b298079595f7c96e1e7098aa9634696e1e4d
   ```

   Keep `edited`: a title that becomes `fix: …` has to be judged again. The steps before servo's install languages. servo checks out the
   project itself. Never use `pull_request_target`. Give the job `servo-tests-and-rules` no secret and no other right, and add no step to the job `unclaimed`.
3. Protect main: require a pull request, make the job `servo-tests-and-rules` a required check, turn on **"Require branches to be up to date before
   merging"**, and let nobody bypass this. Without the rule it is only advice. Without "up to date" a pass still counts after main has moved
   on, with other rules or code that it was never judged with. servo doesn't take a pass back.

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

**Run pytest as the program `pytest`, not as `python3 -m pytest`.** The module form looks in the project's folder first, so a new file `pluggy.py` there
is loaded instead of a part of pytest and can report every test as passed. Keep the `-I` in `setup` too, or a `pip.py` of the project is taken for pip.

The program doesn't look in the project's folder, so say how the tests find your code. Install it, as `setup` does above with `-e .`, with this in
`pyproject.toml` beside `[project]` with its `name` and `version`:

```toml
[build-system]  # without it, pip's older way puts the project's folder on the path during `setup`
requires = ["setuptools"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]  # leave this out if your code is under src/
include = ["app*"]  # the package app and all below it
```

For a single file `app.py`, write `[tool.setuptools]` and `py-modules = ["app"]` there instead. Without either, setuptools stops at a project with
`app/` beside `acceptance/`, and doesn't install a lone `app.py`. If you ship the project, the built package must keep the same files. Or don't
install the project: take `-e .` out of `setup` and set `pythonpath = ["."]` under `[tool.pytest.ini_options]`. That is weaker: a new file such as
`readline.py` in the folder is then loaded instead of Python's own, and can do the same as `pluggy.py` above.

**Put in `owner_files` all that can change how your test runner works.** For pytest that is `pyproject.toml`, which holds `pythonpath`;
`sitecustomize.py`, `*.dist-info` and `*.egg-info` in any folder, as Python and pytest load them from a folder that is on the path, which an installed
project's is; and also `setup.cfg`, `tox.ini`, `pytest.toml`, `.pytest.toml`, `.pytest.ini`, `pytest.py` and `pytest/**`, even if you have none of
them. `pyvenv.cfg` and `.ignore` hold no settings, but work like one: pytest leaves out a folder that has a `pyvenv.cfg`, and ruff leaves out what
`.ignore` names. ruff also leaves out what a `.gitignore` names, in any folder. Workers change that file for good reasons, so call ruff with
`--no-respect-gitignore` instead of making it an owner file. The cost: ruff then also reads Python files that git ignores, such as those in `build/`
or generated ones, if they are there. `.venv`, `venv`, `dist` and `node_modules` it leaves out anyway, and other folders can go into `extend-exclude`
of ruff's settings, which are yours. **Put `**/` before the settings of the test runner and the linter:** those nearest to a test win over those at
the top, so a new `tests/pytest.ini` could leave out a test that fails. `servo.json`, `.jig/secret-allow` and `.github/workflows/**` always count.

If your commands name `pytest`, `ruff`, `jest`, `vitest` or `eslint`, servo knows the settings files of that tool. When a pull request changes one
that `owner_files` doesn't cover, it refuses a worker's and warns about any other. It reads names only: not `package.json`, nor a tool that a script
calls.

Acceptance tests that a slice names in `tests:` are the owner's too, wherever they are.

None of this stops code that is written to deceive, such as in the module that a test imports: the review and you are there for that.

## The review

A fresh agent reads each slice and each bug fix once the job `servo-tests-and-rules` has passed. It runs on your computer, with your Claude Code and
GitHub logins, never in GitHub Actions. hopper starts it for its own work. For any other pull request, ask Claude to "have servo review pull request 12", with
[the plugin](#from-a-session-of-claude-code), or run this [in a terminal](#in-a-terminal), in a checkout whose `origin` is the project:

```
servo review 12
```

To turn it on, add this to `servo.json`, with your GitHub login in `owners`. Then make the status `servo-code-review` required too, beside `servo-tests-and-rules`.

```json
"review": {"model": "claude-sonnet-5-6", "max_usd": 0.5, "rounds": 2}
```

- **`model`** is a full model name. `sonnet` alone is refused, as what it means changes.
- **`max_usd`** is for one reviewer. Without a verdict servo tries once more, so a review costs at most twice that.
- **`rounds`** is how many failed reviews a pull request may have before only you can decide: 1 to 6, and 2 if you leave it out. It is
  read from main. With `escalate` in `hopper.json`, set it to 4, as hopper's stronger model needs reviews of its own.
- **A verdict holds for one commit.** After a new push, run it again. For the same commit, it repeats the verdict and costs nothing.
- **A failed review** writes its blockers in a comment. The next reviewer gets those of all earlier rounds, with your answer to the last
  one: the commits since, the `## Notes` of the slice, or a comment by someone in `owners`. So a wrong blocker can be dropped. A comment
  alone is enough to ask again.
- **Remarks** are what a person should know beside the blockers, such as a page that the change has made wrong. The reviewer gives at
  most five, and they stand in the comment after a pass too. They don't count: not for the verdict, and not for the rounds.
- **After the last round there is no further review.** The pull request gets the label `stuck`, and you decide. If main lowers `rounds`,
  a pull request that has had as many failed reviews or more is stuck.
- **To accept it anyway**, comment `servo: accept` and your reason, after the last push, and run the review again. It has to be someone in
  `owners`. The job `servo-tests-and-rules` still has to pass.
- **What nobody read** gets a status that starts with "not reviewed". It is a pass, so that it doesn't block your direct work. The job
  `unclaimed` sets it when the pull request claims nothing, or when `servo.json` has no `review`. It never replaces a verdict of the review: if the title changes after one, run the review again.
- **A pass with "not reviewed" says nothing about the job `servo-tests-and-rules`.** It only says that nobody read the change. Look at both.

servo counts the reviews from its comments on the pull request, so don't delete them. It needs macOS, Claude Code and the `gh` command. It exits with
0 for a pass, 1 for a failure and 2 when there is no verdict. `--json` prints `verdict` (`pass`, `fail`, `unknown`), `why`, `blockers`, `remarks`, `cost_usd`,
`round` (0 if none was needed), `stuck` and `commit`.

**What the reviewer can reach.** It can read a copy of the project with the change in it, and nothing else in your home folder. It has no shell, no
network and no login. Settings, hooks, MCP servers and `CLAUDE.md` files are not loaded, neither yours nor those of the pull request.

**What `statuses: write` means.** A job with it may set a status on any commit of the repository, `servo-code-review` too, and nothing more: it
can't change code or merge. GitHub gives a right to a whole job, and code that runs in a job can take its token. So the job `servo-tests-and-rules`, which runs
your project's code, doesn't have it, and the job `unclaimed`, which has it, runs none of that code. Don't put the two together, and don't call
a job `servo-review` or `servo-code-review`: GitHub would take that job's green check for the status. On a pull request from a fork GitHub doesn't give the right.
Run `servo review` yourself there: it sets the status if nothing is claimed. A slice or a fix from a fork is not reviewed, but you can accept
it. Leave the job `unclaimed` out if you don't use the review.

## The names of the two results

| Old name | New name | What it says |
|---|---|---|
| `servo` | `servo-tests-and-rules` | the job: the tests pass, there is no secret, and the change keeps the rules on main |
| `servo-review` | `servo-code-review` | the status: what a fresh agent found, or "not reviewed" |

This page uses the new names, which servo has from `v1.0.0-beta.7` on. A project that was set up before has the old ones, and they go on working: read them here in place of the new.
The workflow says which pair counts: with a job that GitHub shows as `servo-tests-and-rules`, by its `name:` or else its id, it is the new one. The branch rules have to ask for the same pair.

With hopper or gauge, the new names need hopper `v0.2.0-beta.2` and gauge `v1.0.0-beta.6`, or later. How to change a project over is in
[the plan](../docs/specs/057-names-of-the-checks/spec.md#the-change-to-the-new-names).

## What to read before you merge

Three things pass, as only you can judge them. GitHub shows the text of `servo-code-review` right above the merge button:

| The status says | It means |
|---|---|
| `not reviewed, nothing claimed: 3 code files changed without proof or review` | Nobody proved or read this change, such as a bug fix titled `chore: …` |
| `not reviewed, nothing claimed: 1 acceptance test changed or removed, the first is …` | A plan changes what finished or ready slices are measured by |
| `not reviewed, nothing claimed: 1 file that steers the tests or the linter changed` | A settings file that `owner_files` doesn't cover can leave out a test or a file. The log of `servo-tests-and-rules` names the pattern to add |

The job `servo-tests-and-rules` also puts each as a warning on the pull request's page, with up to 10 file names. None of them fails anything, but on a worker's branch
the job refuses the third. A new acceptance test alone says nothing. A plan that also claims a slice is reviewed, and the text stands behind the verdict. A changed workflow is not said here, as
the pull request's own workflow would have to say it.

## Before you push

Ask Claude to "check my work with servo", with [the plugin](#from-a-session-of-claude-code), or run this [in a terminal](#in-a-terminal):

```
servo check --base origin/main --title "fix: the total"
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

`servo --version` prints which servo you have, in any folder:

```
servo 1.0.0-beta.10
```

It exits with 0 for a pass, 1 for a failure, 2 when something is not known, and 3 when `--static` found nothing to refuse.

The servo on your computer and the one that your workflow names can be of different versions, and then one can refuse what the other lets
pass. So put the version behind the commit in the workflow, with `uses: ramboz/servo/check@<commit>  # v1.0.0-beta.10`. `servo check` reads
the workflows of main, and says among the lines `not checked here` when GitHub uses another version, or when a line names none. It doesn't
ask GitHub whether the comment is true, and it changes no verdict.

### From a session of Claude Code

The folder `check/` is also a plugin for Claude Code, `servo`. Install it in your project's folder:

```sh
claude plugin marketplace add ramboz/ai-pegboard#beta
claude plugin install servo@ai-pegboard-beta --scope local
```

That is the [pegboard for the betas](https://github.com/ramboz/ai-pegboard/tree/beta). It follows this repo's branch `beta`, which moves only from release to release. Whoever has servo 0.x
[turns that one off](../README.md#installing-it) in the project.

Its skill `check` does the above when you ask, such as "check my work with servo". It
fetches the branch that your pull request goes to, runs the plugin's own `servo check` and says what came of it. It isn't run by itself on each push,
and it is for your own work only, as your project's commands run as you. In a session, the plugin also puts `servo` in the `PATH`.

Its skill `review` starts [the review](#the-review) when you ask for servo's, such as "have servo review pull request 12" or `/servo:review 12`.
A request to review a pull request that doesn't name servo is not for it. Without a number it takes the open pull request of your branch. Before
it starts, it says what that means: it uses your allowance, up to twice `max_usd`, and writes its result on the pull request. It doesn't ask
again, and runs once. The review sets the status `servo-code-review`, as always. Claude itself never sets one, and never writes `servo: accept` for you.

### In a terminal

The plugin's command is there only in a session of Claude Code. To type `servo` yourself, take a clone of the release. This one is in a hidden folder, but any place will do:

```sh
git clone -b v1.0.0-beta.10 https://github.com/ramboz/servo ~/.ai-pegboard/servo
export PATH="$HOME/.ai-pegboard/servo/check:$PATH"
```

The second line counts for this terminal only, unless you add it to the settings of your shell. hopper takes the servo that `HOPPER_SERVO` names, else a `servo` in the `PATH`, else the plugin's.

## Secrets

servo looks at every line that a commit of the pull request adds, at the names of new files and at the commit messages, also when a later
commit takes the line out. After a hit it doesn't run your checks and tests, as they could print the secret.

It finds private keys, tokens in the known formats of the large services, and a password in an address such as `scheme://user:password@host`,
wherever they stand in a line. A value without such a format is found when it stands behind a secret name such as `password` or `api_key` and
looks random: 20 or more letters and digits, for one. The line has to start with the name, also after `const`, `let`, `var`, `final` or
`static`. A name and a value that are both in quotes, as in JSON, count anywhere in the line.

**It doesn't find everything.** Among what gets through: a short password behind a name; a value in backticks or in C#'s `@"…"`; a value
without quotes with `as const` or a `/* comment */` behind it; a name with a space or a slash in quotes; `postgres:\/\/…` in escaped JSON; and
a password in an address whose host has no dot, such as `db`, or that is `pass`, `pwd` or `secret`.

When it stops at something that is no secret, it prints a line for `.jig/secret-allow`. Add your reason to it and merge it to main in a
pull request of its own. An entry holds for that file and that text only. It names at most 50 secrets one by one, and then says how many more
there are.

## What it can't do

- Anyone who may push to the repository can also set the status `servo-code-review`. It counts only as long as your workers have no GitHub login.
- The workflow file comes from the pull request. servo refuses a change to it only while it still runs. The rest needs branch rules.
- Code that is written to deceive runs in the same job as the tests. The check is against mistakes and shortcuts.
- Someone who runs an old job again on GitHub gets the title of that time. Look at the title before you merge.
- Submodules and files in Git LFS are not fetched for the tests.
