---
status: ready
---

# Spec 050: servo's v1 line is built with jig v3

## Why

servo was set up with jig v2, which copies its scaffold into the repo. The v1 line moves to jig v3, used as a
plugin, as gauge already did. Since jig `v3.0.0-beta.11`, a repo that has not adopted jig does not get its
rules, so without this new branches would start without them.

The owner asked for this on 2026-12-19, on the v1 branch only.

## Slices

| # | Slice |
|---|---|
| 01 | jig v3 as a pinned plugin, checked in CI, with the old specs mapped |

## Not in scope

- `main`, which stays on jig v2.
- Branch protection: only the owner can make `jig-check` required.
- Rewriting old specs beyond what `jig lint` needs.
- Retiring v2's other docs (`docs/memory/`, `docs/refinement-todo.md`).
