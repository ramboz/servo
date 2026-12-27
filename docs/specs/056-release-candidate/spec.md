---
status: ready
---

# Spec 056: towards a release candidate, first wave

## Why

The check works, but some things keep a stranger from trusting it. The first is a safety gap: with the set-up that servo's own guide shows, a worker can break the code, add a file
`tests/tox.ini` that leaves the failing test out, and the check passes. The guide's text names most of these files, its example doesn't, and projects that were set up earlier have the same gap.
The other three are small: servo doesn't say which version it is, nobody notices when the servo on the computer and the one on GitHub differ, and a missing `gh` looks like a bug in servo.

Slice 05 came later on the same day: what a reviewer notices beside its blockers was thrown away, and nobody heard of it.

A later wave has the rest: how to install a named version, pages without "None of this works yet", the release itself, and taking out the old servo ([055-06](../055-one-check/slice-06-remove-the-old.md)).

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [Fix: a worker can steer the tests and the linter by a settings file](slice-01-steering-files.md) | — |
| 02 | [servo says which version it is](slice-02-version.md) | — |
| 03 | [Fix: a missing `gh` looks like a bug in servo](slice-03-missing-command.md) | — |
| 04 | [A word when GitHub uses another servo](slice-04-other-servo.md) | 02 |
| 05 | [Remarks of the reviewer reach the pull request](slice-05-remarks.md) | 03 |

## Room, and how the slices stay apart

Slices 01 to 03 may be built from the same main, and merged in any order. So each keeps to its own places:

- **The limit on lines.** The check has 819 lines of 820. The owner decided on 26 December 2026 that the check may have 900 lines, and the review 250 instead of 240. The first slice that needs it changes
  exactly two lines of `test_size` in `check/tests/test_setup.py`, and nothing else in that file. Each slice that finds the old number there makes the same change, letter for letter, so git
  sees no conflict:

  ```python
      """Spec 056: at most 900 lines, without the empty ones. The review has 250 of its own."""
      assert sum(bool(x.strip()) for x in lines) <= 900
  ```

  The review has 238 lines of 240, and slice 03 can do with two more. If it needs more than that, it changes 240 to 250 in `check/tests/test_review.py`, in the test that counts the lines. Only then: servo runs
  each test file that a bug fix changes once more, and that one is slow. Don't join lines to save room. No other
  test of today has to change.
- **New tests** of a slice go into a new file of their own in `check/tests/`, such as `test_steering.py`. The two bug fixes need at least one test there that fails, and not with an error, on the code of today.
- **`check/README.md`** is changed by 01, 02 and 04, each only in the sections that the slice names.
- `README.md` is also part of the packages in `hosts/`. After a change to it, run `python3 scripts/build_host_packages.py`, or the check `packages` fails.

## Where it ends

These don't count. A reviewer doesn't have to ask for them.

**Slice 01**
- Settings inside a file that has other uses: `"jest": {…}` in `package.json`.
- A tool that the commands don't name: `npm test`, `make check` or `sh lint.sh` that calls pytest. servo then says nothing, as today.
- `.gitignore` in a project that calls ruff without `--no-respect-gitignore`. The guide's examples have that option, and servo doesn't say when it is missing.
- `conda-meta/history`: pytest leaves out a folder that has this file too. It is the only one that is known by its folder and not by its name alone. Whoever wants to close it puts `**/conda-meta/**` into `owner_files`.
- pytest under another name: `py.test`, `pytest-3`. That isn't the word `pytest`, and servo says nothing if no other command has it.
- A settings file with another name that a command, or a setting, points to: `pytest -c ci/other.ini`, `extend = "../base.toml"`.
- Other tools and other files: `mypy.ini`, `.coveragerc`, `tsconfig.json`, `.eslintignore`, `.prettierrc`.
- Files that stand in for a part of Python or the runner: `sitecustomize.py`, `pluggy.py`. [The guide](../../../check/README.md) says what to do about those.
- What the word stands for: `tools/pytest/run.sh` and `echo ruff` count as a use of the tool. In doubt servo says too much. `PYTEST` in capitals doesn't count.
- A file that is moved is one that goes and one that comes, so it is counted twice.
- The status on GitHub holds 140 characters. If more has to be said, the end is cut, as today.
- A project that has the gap, while nobody touches such a file: servo doesn't mention it.

**Slice 02**
- An installation with parts missing, such as a copy of `check/` without the file `VERSION`.
- Commits between two releases: they show the number that stands in the file.
- `servo review`, which doesn't say its version, and the old plugin's number in `hosts/` and the plugin manifests.
- An answer before the first line: outside git there is no "judged by the rules of …", as today.

**Slice 03**
- A command that is there and can't run: a `gh` without the right to be executed, or git on a Mac without Apple's command line tools. What the system says is shown, as today.
- The project's own commands: `command not found, or not one that can run` stays.
- `claude`: `claude is not installed` stays as it is.
- What `gh` says when nobody is logged in is shown as today, though it isn't pretty.

**Slice 04**
- A comment that isn't true: servo doesn't ask GitHub whether the commit is that version.
- Which of the two is newer, and what to do about it.
- Something else right behind the number, such as the full stop in `# v9.9.9. The newest`: that counts as no version.
- A step written in another form, such as `- {uses: ramboz/servo/check@v1.0.0}` or `Ramboz/Servo/check@…`, one in a workflow of another repo, and a fork of servo. servo says nothing then.
- `servo review`, and the step for `check/unclaimed`.

**Slice 05**
- Whether a remark is true, useful, or really a blocker: servo can't tell, and passes it on. The same goes for a remark that says what a blocker says, or comes twice.
- What is done about a remark. servo opens no issue, and nobody is reminded.
- Remarks of an answer that is no verdict, or of the first of two answers.
- A secret of the project that a reviewer quotes. servo doesn't look for one in blockers either: the check has looked at what the change adds.
- A file with a colon or a line break in its name, as for a blocker.
- How many remarks were left out or cut. The comment doesn't say.
- A comment that somebody has changed by hand, but for what criterion 6 names.

## Not in scope

- A command that lists every gap of an existing `servo.json`.
- Installing, updating and removing servo, the release and its number, and the pages for people who come from an earlier servo. A later wave.
- A change to the branch rules or the workflow of this repo.

## Decisions it touches

- [ADR-0055](../../decisions/adr-0055-one-check-on-the-pull-request.md): main's rules count, and unknown is never a pass. Slice 01 reads the commands and `owner_files` from main. In slice 04 the
  *version* can be unknown. That is said, and changes no verdict: the verdict is about the pull request.
- [ADR-0020](../../decisions/adr-0020-python-39-floor.md): Python 3.9, standard library only.

## What the owner decides by merging

- **On a worker's branch, slice 01 refuses.** Elsewhere it warns. *Recommended:* a warning alone would be read by nobody when hopper merges by itself. The price: a project that left `conftest.py` or
  `pyproject.toml` out of `owner_files` on purpose gets its workers refused when they touch it, once it takes the new servo. These are refused too, though they are often harmless:
  - `vite.config.*` and `babel.config.*`, which also say how the app is built
  - a new package in a repo with several, as it comes with a `pyproject.toml` or a `jest.config.js` of its own
  - a sample project below `tests/fixtures/` that has such a file

  A plan of the owner can bring the file first. servo has no setting that switches this off.
- **The first number is `1.0.0-rc.1`.** *Recommended:* it comes after the released `1.0.0-beta.5`. It is only a number in a file: nothing is released by this.
- **Slice 04 speaks on your computer only,** not on GitHub, and changes no verdict. *Recommended:* a pull request that brings a newer servo would otherwise report itself.
- **Until there is a release, everybody who follows the guide sees slice 04's "names no version"** at each check on their computer, as the workflow in the guide names a commit without a comment. This repo does too. *Recommended:* it is true, and changes no
  verdict. The release puts the comment into the guide's workflow.
- **The reviewer may add up to five remarks,** and they never count (slice 05). The owner approved this on 26 December 2026. *Two risks:* that it calls a real problem a remark, so its instructions say to settle the blockers first, and that people get noise, so they say that none is a good
  answer. The exact text is in the slice. It is tried on two known changes, five reviews each, before a worker builds it.
- **A new test that checks nothing is a blocker** (slice 05), if no other test would catch the wrong code either. The owner approved the rule on 27 December 2026, after hopper's `bench/judge`: the reviewer found 18 of 20 planted faults, and missed two of this kind. *A risk:* more
  right changes come back because of their tests. So it asks for the wrong code that all tests let through. A first wording found none in 4 reviews. The one in the slice, which also tells the reviewer to try each new test on wrong code, found it in 4 of 4, on the same two changes. After it is built, `bench/judge` runs again.
- **The next round's reviewer doesn't see earlier remarks,** and no worker gets them. *Recommended:* what a reviewer or a worker is shown, it acts on, and then a remark would count after all.
- **`servo.json` of this repo changes with this plan.** `**/pyvenv.cfg` and `**/.ignore` become owner files, and `lint` leaves `.gitignore` out of account: the gap of slice 01, closed here at once. The check `unit` is split in two, `unit` and
  `unit-review`, so that no command comes near the 10 minutes after which a worker's command is stopped. Together they run the same tests as before.
- **`hopper.json` of this repo gives a try 60 minutes** instead of 40, as the tests alone take a good part of it. The caps on money stay as they are.
