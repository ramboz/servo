---
status: draft
needs: 059-01
---

# 059-03: Large direct work is read too

## Acceptance Criteria

1. `review.direct` is a whole number above 0. Without it, a pull request that claims nothing passes as today. Another value is refused by both commands, with the field's name.
2. With `direct` at 400, a pull request that claims nothing and changes 399 lines passes as "nothing claimed". One with 400 waits for `servo review`. Added and removed lines count, in files that servo calls code today. Files in `docs` and `tests`, and the owner's files, don't.
3. Lines are counted as the reviewer sees them: a file with a NUL byte, or one that the pull request's `.gitattributes` calls binary, counts with all its lines. A file that moves counts in full, unless it was code before too.
4. The job on GitHub that runs without a login doesn't call such a change "nothing claimed". It sets the status to waiting, and leaves a verdict that is there already.
5. The reviewer is told that there is no slice, and that the author's text is no measure. They judge decisions, behaviour that broke, weakened tests and harm.
6. A pull request that claims a slice or a fix is reviewed as before, whatever its size. A plan only, with all its acceptance tests, passes as today.
7. Rounds, `servo: accept` and the label `stuck` work as for a slice. With `at_once` at 2, the first round has two reviewers.
8. Once it is reviewed, the status no longer says that code changed without a review.
9. The number is read from main. A pull request that changes `servo.json` is judged by main's.
