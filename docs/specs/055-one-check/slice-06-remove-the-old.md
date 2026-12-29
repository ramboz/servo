---
status: done
tests: acceptance/test_055_06.py
needs: [058-01, 058-02]
---

# 055-06: The old servo goes

Rewritten on 2026-12-29, after [ADR-0059](../../decisions/adr-0059-the-judge-goes-too.md): the judge goes too, so nothing has to be made to run alone first.

It is done in three pull requests of the owner, in this order. No worker can build it, as nearly all of it is owner files.
Its tests are in `acceptance/test_055_06.py`, but no `tests:` names them yet, so that hopper leaves the slice alone. The third pull request adds that line, and one right after it sets the slice to `done`: servo runs the tests there.

## Acceptance Criteria

1. **First the rules of this repo.** In `servo.json` the check `packages` goes, and `hosts/**`, `.claude-plugin/**`, `.codex-plugin/**` and `.agents/**` at the top become owner files. Without that, the second pull request is refused,
   as owner files changed together with code. In `.github/workflows/ci.yml` the tests on Python 3.9 and 3.12 are those of `check/` and ruff, and no longer the scripts of the old servo. `acceptance/` isn't run there, as it has tests for what isn't built yet.
2. **Then the old servo and the judge.** These go:
   - `skills/`, `hooks/`, `templates/`, `scripts/` and `hosts/`;
   - `bench/`, but for `bench/review/`, which measures the reviewer and which an acceptance test uses;
   - the manifests at the top: `.claude-plugin/`, `.codex-plugin/`, `.agents/` and `.github/plugin/`;
   - in `.github/`: `release.yml`, `bench-evidence.yml`, `jig-check.yml` and the two settings of release-please. None of them runs for this branch.

   `bench/**` stays an owner file. `servo.json`, `CODEOWNERS`, `pyproject.toml` and `ruff.toml` no longer name what is gone. The README, `AGENTS.md`, `CONTRIBUTING.md`, `docs/architecture.md` and `docs/product-vision.md` describe what is left, without the judge.
3. **Last the old records.** These go: the specs up to 054, `docs/bugs/`, `docs/research/`, the index pages `README.md` in `docs/specs/` and `docs/decisions/`, `ROADMAP.md`, `refinement-todo.md`, `v1-field-trial.md`, and the decisions that no longer hold, with their reviews and experiments.
   The decisions 0007, 0020, 0044 and 0055 to 0059 stay, unchanged. `docs/lean/decisions.md` lists these, and says that the others are on `v1-poc` and that their numbers aren't used again.
4. **No link on a page that is left leads nowhere,** but for those in ADR-0007, an old record that isn't rewritten.
5. **What must not change:** `check/`, `acceptance/`, and what `servo check` and `servo review` do. All of their tests pass after each of the three. GitHub runs no acceptance tests for a
   pull request with owner files and pages only, so they are run by hand before each, and the pull request says so.
6. **`main` and `v1-poc` don't change.** Whoever uses servo 0.x from `main` or `servo-v1` from `v1-poc` sees no difference.

## What was tried

On 2026-12-29, in a copy: after the first two, all tests of `check/` and the acceptance tests of 056 and 057 pass, and `servo check` refuses none of the three. About 1,140 files become about 110. All records that go are on `v1-poc`, a few of
them with small differences in wording.

## What doesn't count

- **How servo 1.0 is released.** The betas are tagged by hand, and ADR-0007 holds for the versions on `main`. That is a decision of its own, before 1.0.
- **`CHANGELOG.md`.** It stays, as the history of the versions.
- **The older jig in `.claude/settings.json`.** The owner changes that apart from this.

## Notes

- Built on 2026-12-29 in #168, #169 and #171. The repo went from 1,144 files to 101.
- Specs 056 and 058 still name the check `packages`, `scripts/build_host_packages.py` and the old plugin's files. These are gone. The specs weren't changed, as they are records.
