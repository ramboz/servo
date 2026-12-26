---
status: done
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

## Notes

- "How often it failed" is the number of failed rounds, as `failed once`, `failed twice` or `failed 4 times`. When main has lowered
  `rounds`, that can be more than `rounds`.
- Outside the last round, the number beside "of" is always main's. So a pass of round 3 that is repeated after main lowered `rounds` to 2
  says "pass in round 3 of 2".
- `before.md` lists the blockers under a heading for each round. Nothing is dropped from earlier rounds: the reviewer is told that a later
  round may have solved or dropped one, and to check that.
- A comment that names a round above 6 is not counted, as servo never writes one.
- `test_ac8_the_model_has_to_have_its_full_name` had `"rounds": 3` as a setting to refuse. It is one to take now.
- ADR-0056 says that hopper refuses to start without `rounds: 4` when `escalate` is set. That is hopper's to do.
