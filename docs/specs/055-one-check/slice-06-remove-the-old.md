---
status: draft
---

# 055-06: The old machinery goes

Starts when ADR-0055 is accepted and the owner has read the pilot's report.

## Acceptance Criteria

1. The skills `quality-gate`, `ready`, `spec-oracle` and `init`, the stop and patch hooks, the copied gate and its templates are gone from `v1-lean`.
2. The judge runs without `oracle.sh`, `init` or the gate, which it needs today. One command judges a frozen, approved case: it exits 0 for a pass,
   1 for a fail and 2 for no verdict, so a project can name it in `checks`. How it judges is unchanged, and its own tests pass.
3. The check is at most 700 lines of Python, held by a test.
4. The plugin for each host has one skill left for the check: how to set it up, run it locally and read a refusal. The judge keeps its own.
5. servo's own pull requests to `v1-lean` are checked by its check at the branch's tip, not by the pull request's version of it.
6. `README.md`, `AGENTS.md` and `docs/architecture.md` describe what is left, and what v1 no longer does.
7. `v1-poc` and `main` are unchanged, and there is no new tag.

## Notes

- The limit of criterion 3 is 750 now, as the spec's Size section says.
