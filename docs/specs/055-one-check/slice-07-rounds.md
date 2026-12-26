---
status: ready
---

# 055-07: As many reviews as main says

By [ADR-0056](../../decisions/adr-0056-as-many-reviews-as-main-says.md). It changes criterion 5 of [055-04](slice-04-review.md).

## Acceptance Criteria

1. `review` in `servo.json` may have `rounds`, a whole number from 1 to 6. Anything else (0, 7, 2.0, "4", true) is refused with words that say what it has to be. Without it, all is as before: two.
2. With `rounds: 4`, a third and a fourth review are given after two failed ones. After the fourth failed review there is no fifth: running it again costs nothing.
3. Only after the last round does the pull request get the label `stuck`, does `--json` say `"stuck": true`, and does the status say that the owner decides, and how often it failed.
4. Where servo says "of 2" today, in the status, in its comment and in `--json`, it says the number of main.
5. `rounds` is read from main. A pull request that raises it in its own `servo.json` gets no further review by that.
6. A later reviewer sees the blockers of all earlier rounds, each with the number of its round, and the builder's answer since the last one. The reviewer's instructions fit a third and fourth review too.
7. Comments that servo wrote before this change still count as rounds. If main lowers `rounds`, a pull request that has had that many or more is stuck.
8. The set-up page and the README say it as it is now.
