# Contributing to servo

**Something is wrong or missing?** Open an [issue](https://github.com/ramboz/servo/issues). Say what the pull request claimed, what servo said, and which version you have (`servo --version`). Issues are public, so leave out
code, paths and names that aren't.

## Changing it

1. Ask in an issue first if it is more than a small fix. servo stays small on purpose.
2. Branch from `v1-lean`, and open your pull request to it.
3. Follow [AGENTS.md](AGENTS.md), which is for people too, and run the tests that it names. New behaviour comes with tests, and a bug fix with a test that fails on the old code.
4. Give the pull request a title such as `fix(check): name the file that is missing`: a type (`feat`, `fix`, `perf`, `docs`, `chore`, `refactor`, `test`, `build`, `ci`), a scope, a lower-case start and no full stop. A check looks at it.

servo judges the pull request. The owner merges.
