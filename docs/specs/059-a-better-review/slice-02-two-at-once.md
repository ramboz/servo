---
status: draft
needs: 059-01
---

# 059-02: Two reviewers at once

## Acceptance Criteria

1. `review.at_once` may be 1 or 2. Without it, all is as today. Any other value is refused by both commands, with the field's name.
2. With 2, the first round of a slice starts two reviewers at the same time. Neither gets anything from the other. Each has a folder and a home of its own, with the owner's login.
3. Both pass: the verdict is "pass". One of them names a blocker: it is "fail", and the comment has the blockers of both. It counts as one round.
4. One of them has no verdict after a second try. If the other names a blocker, it is "fail", with a comment that says that one reviewer gave no verdict. If the other passes, there is no verdict, as today when there is none.
5. A later round has one reviewer, who gets the blockers of both. So has a bug fix.
6. The cost is the sum of all that ran, also of those without a verdict. Each has `max_usd` for itself.
7. Remarks: at most five from each, in one list.
8. The guide and the skill `review` say that a review costs at most four times `max_usd` with 2.
