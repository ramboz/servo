# Contributing to servo

**Something is wrong or missing?** Open an [issue](https://github.com/ramboz/servo/issues). Say what the pull request claimed, what servo said, and which version you have (`servo --version`). Issues are public, so leave out
code, paths and names that aren't.

## The check, in `check/`

1. Ask in an issue first if it is more than a small fix. servo stays small on purpose.
2. Branch from `v1-lean`, and open your pull request to it.
3. Follow [AGENTS.md](AGENTS.md), which is for people too, and run the tests that it names. New behaviour comes with tests, and a bug fix with a test that fails on the old code.
4. Give the pull request a title such as `fix(check): name the file that is missing`: a type (`feat`, `fix`, `perf`, `docs`, `chore`, `refactor`, `test`, `build`, `ci`), a scope, a lower-case start and no full stop. A check looks at it.

servo judges the pull request. The owner merges.

## The old servo

`skills/`, `hooks/`, `templates/`, `scripts/` and `bench/` get no new features. Try a checkout in Claude Code with:

```bash
python3 scripts/build_host_packages.py
claude --plugin-dir "$(pwd)/hosts/claude"
```

`hosts/` is generated: change the source, run the first command again and commit both. This runs all of its tests, which takes many minutes:

```bash
python3 scripts/ci_check.py
```

On `main`, release-please makes the versions from the titles of merged pull requests, and attaches `servo-claude-v<version>.zip`, `servo-codex-v<version>.zip` and
`servo-copilot-v<version>.zip`. To build them here:

```bash
python3 scripts/build_release_zip.py --host claude --version <version>
python3 scripts/build_release_zip.py --host codex --version <version>
python3 scripts/build_release_zip.py --host copilot --version <version>
```
