---
status: done
tests: acceptance/test_057_01.py
---

# 057-01: servo works under the old and the new names

## Acceptance Criteria

1. **The workflow says which names count,** as it is in the pull request merged with main, which is what GitHub runs. If a file `.github/workflows/*.yml` or `*.yaml` there has a job that GitHub
   shows as `servo-tests-and-rules`, the new names count. In all other cases the old ones do, also without a workflow. GitHub shows the job's own `name:`, and its id if it has none:

   | Job | Names |
   |---|---|
   | id `servo-tests-and-rules`, no `name:` | new |
   | id `servo-tests-and-rules`, `name: Rules` | old |
   | id `check`, `name: servo-tests-and-rules`, also in single or double quotes | new |
   | the same with a comment behind it, on the line of the id or of the name | new |
   | id `check`, with a step that has `name: servo-tests-and-rules` | old |

   Any indentation that YAML allows counts.
   So the pull request that changes the name has its own results under the new one.
2. **The status gets the name that goes with it:** `servo-code-review` with the new, `servo-review` with the old. Both the job `unclaimed` and `servo review` keep to it, and only one of the two is set.
3. **`servo review` waits for the job of that name:** it asks GitHub for the check `servo-tests-and-rules` or `servo`, and names it when it hasn't passed.
   With the new names it adds `take in main if it still has the job servo`, for a pull request from before the change.
4. **The job `unclaimed` looks only at statuses of the name that counts** when it keeps a verdict from being replaced.
5. **What nobody read starts with "not reviewed":** `not reviewed, nothing claimed`, and then, as before, `: 1 code file changed without proof or review` and the like. This goes for both names, and the
   state stays `success`. A text of more than 140 characters is cut, as before.
6. **A status `nothing claimed …` from an older servo is still no verdict:** it doesn't keep `waits for `servo review`` away.
7. **Earlier rounds count on** when a pull request changes from the old names to the new.
8. `servo check` names the status that counts among the lines `not checked here`.

`check/README.md` says which names there are, and what "not reviewed" means. Its example keeps the old names until the release that has this slice.

## Notes

- `servo_check/review.py` has 250 lines and the rest 898, of 250 and 900 that are allowed.
- Tests of 055-04, 055-08 and 056-01 in `check/tests` that had the bare "nothing claimed" now have the new text.
