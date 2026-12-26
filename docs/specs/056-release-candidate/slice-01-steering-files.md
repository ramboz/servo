---
status: ready
tests: acceptance/test_056_01.py
---

# 056-01: Fix: a worker can steer the tests and the linter by a settings file

A worker that breaks a test can add `tests/tox.ini` with `addopts = --ignore-glob=*test_add.py`, and the check passes: the settings nearest to a test win. `owner_files` can prevent that, but only if the
owner thought of every name. servo knows the names, so it says so.

## Acceptance Criteria

1. **What counts as a steering file.** servo looks at the commands in `checks` and `run_tests` of main's `servo.json`. If one of them has the word on the left, the files on the right count, in any folder and in any letter case.
   `*` is any text in the name.

   | Word | Files |
   |---|---|
   | `pytest` | `pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`, `setup.cfg`, `pyproject.toml`, `conftest.py` |
   | `ruff` | `ruff.toml`, `.ruff.toml`, `pyproject.toml` |
   | `jest` | `jest.config.*`, `babel.config.*`, `.babelrc*` |
   | `vitest` | `vitest.config.*`, `vitest.workspace.*`, `vite.config.*` |
   | `eslint` | `eslint.config.*`, `.eslintrc*` |

   - A word has no letter, digit, `_` or `-` right before or after it. `.venv/bin/pytest -q`, `python3 -m pytest` and `uvx ruff@0.15 check .` have one. `my-pytest`, `pytest2` and `run_pytest.sh` have none.
   - `src/my-pytest.ini`, `pytest.ini.md` and `tox.ini/a.txt` are no steering files.
   - A file that `owner_files` covers, or that is always the owner's, doesn't count here.
2. **On a worker's branch** (`workers` in `servo.json`), a pull request that adds, changes or removes a steering file fails, also with `--static`:

   ```
   FAILED    a worker may not change settings that steer the tests or the linter
     | adds tests/pytest.ini
     | changes tests/tox.ini
     | removes src/ruff.toml
   ```
3. **On any other branch** it passes as before, with a warning in the log and on GitHub's page, which names up to 10 files as the other warnings do. Below it, in the log, are the patterns that are missing, each once:

   ```
   WARNING   2 files that steer the tests or the linter changed: tests/pytest.ini, tests/setup.cfg
             to keep workers from them, put these into `owner_files` of servo.json: "**/pytest.ini", "**/setup.cfg"
   WARNING   1 file that steers the tests or the linter changed: web/jest.config.mjs
             to keep workers from it, put this into `owner_files` of servo.json: "**/jest.config.*"
   ```

   The patterns are the names of the table with `**/` in front.
4. **The status `servo-review`** has the number too, before what it says today, with `; ` between them:
   - `nothing claimed: 1 file that steers the tests or the linter changed`
   - `nothing claimed: 2 files that steer the tests or the linter changed; 2 code files changed without proof or review`
   - For a slice or a bug fix it stands behind the text of today, as the other notices do: ``waits for `servo review`; 1 file that steers the tests or the linter changed``

   On a worker's branch the check has failed already, so what the status says there doesn't matter.
5. **What stays.** A steering file that `owner_files` covers is refused with code as `changes owner files …`, without the new text. Nothing is said if no command has one of the words, or if the pull request touches no such file.
6. **The examples.** `owner_files` in `README.md` and `check/README.md` covers all files of the rows `pytest` and `ruff` in any folder, and what it covers today. The example in
   [spec 055](../055-one-check/spec.md) is the same, as a test of today wants. In `check/README.md`, the table under "What to read before you merge" explains `1 file that steers the tests or the linter changed`.
7. The check has at most 900 lines without empty ones, and the review at most 250.

What doesn't count is in the [spec](spec.md#where-it-ends), and so is how to raise the limit on lines. `README.md` is part of the packages: run `python3 scripts/build_host_packages.py`.

## Notes
