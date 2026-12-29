---
status: done
tests: acceptance/test_058_02.py
needs: 058-01
---

# 058-02: A review from a session

## Acceptance Criteria

1. **The plugin has the skill `review`,** beside `check`.
2. **It starts only when the person asks for servo's review,** such as "have servo review pull request 12" or `/servo:review 12`. Its description says that a request to review a pull request which doesn't name servo is not for it: people have other skills for that.
3. **It is for a project with a `servo.json`.** Without one it says that the project isn't set up for servo, and stops.
4. **It runs the plugin's own `servo review` with the number.** Without a number it takes the open pull request of the current branch and says which one. If there is none, it asks.
5. **Before it starts, it says what that means:** it uses the person's allowance, up to twice `max_usd` of `servo.json`, and writes its result on the pull request, where others can read it. The person has asked, so it doesn't ask again.
6. **It has the time it needs:** it runs in the background, or with a time limit of its own.
7. **It says what came of it:** exit code 0 is a pass, 1 a failure, 2 no verdict. It names the blockers, the remarks and the cost. If the status starts with "not reviewed", nobody has read the change, and it says so.
8. **It runs once.** It doesn't start another review by itself, not even after it has repaired something.
9. **It leaves the owner's part to the owner:** it never writes `servo: accept`, never sets a status itself, and never replaces the review with its own opinion.

`check/README.md` gets a short part on the skill.

## Notes

- "A project with a `servo.json`" is read from the branch that the pull request goes to, not from the files that are checked out, as that file's `max_usd` is what a review costs. If `gh` or the fetch fails, the skill stops.
- Without `review` in that file, the skill says that nobody will read the change, and still runs: the person asked, and it costs nothing.
- The agent may start the skill when the person asks in words. As for `check`, it is not set to "by command only".
- Tried in sessions of Claude Code on 2026-12-28, without a person at the keyboard: "review pull request 5" leaves the skill alone, and "have servo review it" starts the reviewer from inside a session, runs it once and reports it.
- Three sessions with the first text of the skill, and three with a clearer one, didn't say what the review costs before they started it (criterion 5). Asked to put it in the description of the command, six of six did, and one of them wrote the message too. So the skill asks for both.
