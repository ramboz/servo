---
status: DONE
severity: medium
reported: 2026-12-21
regression_test: skills/spec-oracle/test_oracle_overlay.py::SpecStatusTests::test_a_new_status_is_not_a_changed_spec
---

# Bug 014: a finished slice cannot be approved again

> Reported as [issue 117](https://github.com/ramboz/servo/issues/117), found while moving a real target to beta.4.

## Symptom

Plan, approve and install a spec-oracle for a slice with `status: ready`. Mark the slice `done`. `generate` still
works, but `oracle_overlay.py approve` refuses:

```
error: source spec changed since planning (docs/specs/001-x/slice-01-x.md); re-plan before approving
```

Any other status change after planning does the same, such as `draft` to `ready`. An upgrade that changes `checks.py`
needs a new approval for each spec-oracle, so a target with a finished slice could not complete it.

## Root cause

The planner recorded `source_hash` as the SHA-256 of the whole spec file, and `approve` compared the whole file with
it. A jig slice keeps its `status:` in the frontmatter of that same file.

Nothing else compares that hash with the file. The gate compares it only with the copy in the approval, and `ready`
does not read it. Neither changes.

## Fix

- **New plans** record the hash of the spec with the value of its frontmatter `status:` left out. Any status may
  follow, also one that jig does not know.
- **Plans from beta.4 and earlier** hold the hash of the whole file. `approve` also tries that on the file as it is
  and with `status: draft`, `ready` and `done` in turn. A match means that the rest of the file is, byte for byte,
  what was planned.
- Everything else still needs a new plan: a criterion, other frontmatter, a `status:` line in the body, or a
  frontmatter `status:` that was added, removed or repeated.

## Limits

Both are refused, as before this fix. Put the old line back, run `approve`, then restore the new one.

**Frontmatter with a blank line or a numbered item** counts as body, so its status is compared too. Otherwise a
criterion between two `---` rules at the top of a file could change unseen, as this fix's first review found.

**An old plan made under another status line**, such as `IN_PROGRESS`, `Ready` or `ready  # a note`, once the status
changes. The hash does not say what the line was.

## Evidence

`Jig-Teeth` names the test of the reported change. It covers old and new plans. The tests beside it hold the edits that
must still be refused, for both kinds of plan; those also pass before the fix.
