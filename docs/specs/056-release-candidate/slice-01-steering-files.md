---
status: done
tests: acceptance/test_056_01.py
---

# 056-01: Fix: a worker can steer the tests and the linter by a settings file

A worker that breaks a test can add `tests/tox.ini` with `addopts = --ignore-glob=*test_add.py`, and the check passes: the settings nearest to a test win. `owner_files` can prevent that, but only if the
owner thought of every name. servo knows the names, so it says so.

## Acceptance Criteria

1. **What counts as a steering file.** servo looks at the commands in `checks` and `run_tests` of main's `servo.json`. If one of them has the word on the left, the files on the right count, in any folder and in any letter case.
   `*` is any text in the name of the file.

   | Word | Files |
   |---|---|
   | `pytest` | `pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`, `setup.cfg`, `pyproject.toml`, `conftest.py`, `pyvenv.cfg` |
   | `ruff` | `ruff.toml`, `.ruff.toml`, `pyproject.toml`, `.ignore` |
   | `jest` | `jest.config.*`, `babel.config.*`, `.babelrc*` |
   | `vitest` | `vitest.config.*`, `vitest.workspace.*`, `vitest.projects.*`, `vite.config.*` |
   | `eslint` | `eslint.config.*`, `.eslintrc*` |

   - A word has no letter, digit, `_` or `-` right before or after it. `.venv/bin/pytest -q`, `python3 -m pytest` and `uvx ruff@0.15 check .` have one. `my-pytest`, `pytest2` and `run_pytest.sh` have none.
   - `src/my-pytest.ini`, `pytest.ini.md`, `tox.ini/a.txt` and `jest.config.d/x.js` are no steering files.
   - `pyvenv.cfg` and `.ignore` hold no settings, but work like one: pytest leaves out a folder that has a `pyvenv.cfg`, and ruff leaves out what `.ignore` names.
   - A file that `owner_files` covers, or that is always the owner's, doesn't count here.
2. **On a worker's branch** (`workers` in `servo.json`), a pull request that adds, changes or removes a steering file fails, also with `--static`:

   ```
   FAILED    a worker may not change settings that steer the tests or the linter
     | adds tests/pytest.ini
     | changes tests/tox.ini
     | removes src/ruff.toml
   ```
3. **On any other branch** it passes as before, with a warning in the log and on GitHub's page, which names up to 10 files as the other warnings do. Below it, in the log, are the patterns that are missing, each once, in the order of the table:

   ```
   WARNING   2 files that steer the tests or the linter changed: tests/pytest.ini, tests/setup.cfg
             to keep workers from them, put these into `owner_files` of servo.json: "**/pytest.ini", "**/setup.cfg"
   WARNING   1 file that steers the tests or the linter changed: web/jest.config.mjs
             to keep workers from it, put this into `owner_files` of servo.json: "**/jest.config.*"
   ```

   The patterns are the names of the table with `**/` in front. "them" or "it" goes by the number of files, and "these" or "this" by the number of patterns. So two files with one pattern get:

   ```
             to keep workers from them, put this into `owner_files` of servo.json: "**/conftest.py"
   ```
4. **The status `servo-review`** has the number too, before what it says today, with `; ` between them:
   - `nothing claimed: 1 file that steers the tests or the linter changed`
   - `nothing claimed: 2 files that steer the tests or the linter changed; 2 code files changed without proof or review`
   - For a slice or a bug fix it stands behind the text of today, as the other notices do: ``waits for `servo review`; 1 file that steers the tests or the linter changed``

   On a worker's branch the check has failed already, so what the status says there doesn't matter.
5. **What stays.** A steering file that `owner_files` covers is refused with code as `changes owner files …`, without the new text. Nothing is said if no command has one of the words, or if the pull request touches no such file.
6. **The examples.** `owner_files` in `README.md` and `check/README.md` covers all files of the rows `pytest` and `ruff` in any folder, and what it covers today. The example in
   [spec 055](../055-one-check/spec.md) is the same, as a test of today wants. In `check/README.md`:
   - The table under "What to read before you merge" explains `1 file that steers the tests or the linter changed`.
   - The paragraph that starts with "Put in `owner_files` all that can change how your test runner works" names `pyvenv.cfg` and `.ignore`, and says what they do.
7. **`.gitignore`.** ruff also leaves out what a `.gitignore` names, in any folder. Workers change that file for good reasons, so it is no steering file. The three examples call ruff with
   `--no-respect-gitignore` instead: `.venv/bin/ruff check --no-respect-gitignore .`. `check/README.md` says in the same paragraph why, and what it costs: ruff then also reads Python files that git ignores, such as those in `build/` or
   generated ones, if they are there. `.venv`, `venv`, `dist` and `node_modules` it leaves out anyway, and other folders can go into `extend-exclude` of ruff's settings, which are the owner's.
8. The check has at most 900 lines without empty ones, and the review at most 250.

What doesn't count is in the [spec](spec.md#where-it-ends), and so is how to raise the limit on lines. `README.md` is part of the packages: run `python3 scripts/build_host_packages.py`.

## Notes

- The new text is the first part of the report's notice (`_steering` in `check/servo_check/settle.py`). So the status, also the one after `servo: accept`, has it with no change to `review.py`.
- Besides what criterion 6 names, `check/README.md` says in a short paragraph that servo refuses or warns, as nothing else there did, and "Two things pass" above the table is now "Three".
- The review is left to `servo review`.
