---
status: done
tests: acceptance/test_056_05.py
needs: 056-03
---

# 056-05: Remarks of the reviewer reach the pull request

A reviewer sees more than blockers: a page that the change has made wrong, or a test that will fail at the next release. Today it is asked for a verdict and blockers only, and servo throws away the rest of its answer. So nobody hears of it, least of all when the
review passes.

The reviewer may now add remarks. servo shows them on the pull request, and they count for nothing.

The same text gets one more rule. In a trial with 20 planted faults the reviewer missed two, and both were a new test that can't fail for what it is named after. Its text called only a *weakened* test a blocker. Now such a new test is one too, but only
if no other test covers for it, and the reviewer is told to try each new or altered test on wrong code.

## Acceptance Criteria

1. **What the reviewer is told.** In `check/servo_check/review.md`, point 3 of what to check becomes this, word for word:

   ```
   3. Existing behaviour that broke, and tests that were weakened, removed or check nothing. For each test that the change adds or alters, think
      of the wrong code that it is there to catch, and follow the test through that code by hand: does it fail?
   ```

   The paragraph that starts with "A blocker is" becomes this, word for word. It is new that a test which checks nothing is a blocker:

   ```
   A blocker is a criterion not met, a bug not fixed, a decision broken, existing behaviour broken, or such harm, shown by an input that can
   happen under the decisions in force. A weakened test is a blocker too: show what it now lets through. So is a test that the change adds and
   that can't fail for what it says it checks, if no other test would fail for it either: name the wrong code that they all let through. Style
   is not a blocker.
   ```

   Right behind it stand these two paragraphs, word for word:

   ```
   A remark is anything else that a person would want to know before they merge the change, or later: a page of the project that the change
   has made wrong or incomplete, say, or something beside the change that will fail at a step the project has planned. Remarks are for people.
   They don't change the verdict, and nobody has to act on them. So settle the blockers first, as if there were no remarks. What the paragraph
   above calls a blocker is one, however small it is or easy to fix, and never a remark. If you aren't sure whether something is a blocker,
   follow the code until you are, and don't make a remark of it instead.

   Give at most five remarks, the most useful first, each in one or two sentences. None is a good answer, and the usual one. Don't remark on
   style, on what you checked and found right, or on what the slice or its spec leaves out on purpose.
   ```

   And the end of the file, from "End your reply" on, becomes:

   ```
   End your reply with one line of JSON and nothing after it, without a code fence:
   {"verdict": "pass", "fail" or "unknown", "read": "the word on the last line of change.diff", "blockers": ["file:line, what is wrong, and an input that shows it"], "remarks": ["file:line, what a person should know"]}
   A pass has no blockers, but it may have remarks. If you found no blocker but couldn't read all of the change, or can't tell what a part of
   it does, the verdict is "unknown", never "pass", and you say above that line what you couldn't read. For something that is missing, name
   the file and the line where it belongs.
   ```

   All else in that file stays. It says nothing about remarks in any other place.
2. **Where they stand.** The comment on the pull request has them after a pass and after a failure, below the blockers and in a block of their own:

   ````
   servo: **fail** for 0123456789ab, round 1 of 3

   ```
   - app.py:1, takes 11, which the slice forbids: `limit(11)`
   ```

   Remarks, which don't count for the verdict:

   ```
   - README.md:3, still says that the limit is 5
   ```
   ````

   Without remarks the comment is as today. `servo review 7` prints each as `  remark, doesn't count: README.md:3, …`, between the blockers and the cost. `--json` has the list `remarks`. It is always there, and empty if there are none.
3. **They count for nothing.** The verdict, `why`, `blockers`, the exit code, the status `servo-review` and the label are the same with and without them. They use up no round and ask no reviewer a second time. The next round's reviewer doesn't get them: `before.md` has blockers only.
   For the same commit, `servo review` gives them again with the verdict, for free.
4. **Bad ones never cost a verdict.** What is not a text that starts with `file:line`, as a blocker has to, is dropped, and so is a `remarks` that is not a list. Of the good ones the first five count. Each is cut at 500 characters. An answer without `remarks` is fine. All that was no
   verdict before is still none, such as a blocker without a line, and then its remarks are gone too.
5. **Cleaned as blockers are.** The reviewer's own folder and `project/` are taken off the front, and signs that a terminal or GitHub would obey are made harmless. If the comment would get too long for GitHub, remarks are left out before any blocker is cut shorter for them. `--json` then has those
   that the comment has.
6. **Older comments and an older servo.** A comment without remarks, or with something odd in their place, still counts as a review. An older servo can still read the new comments: `commit`, `round`, `verdict` and `blockers` in the hidden first line stay as they are, and `remarks` is one more key.
7. **The trial and the guide.** `ask` in `review.py` still returns four values. The second is now an object with `blockers` and `remarks`, as `bench/review/run.py` reads it. In `check/README.md`, the section "The review" gets a point that starts with `- **Remarks**` and says that they come after a pass too and don't
   count, and `remarks` in the list of what `--json` prints.

What doesn't count is in the [spec](spec.md#where-it-ends).

## How to build it

- It changes `review.py`, as 056-03 does, so it waits for that one. With 056-04 it shares only `check/README.md`, in another section, so the two can be built in any order.
- `review.py` has 239 lines after 056-03, and may have 250. A solution that was tried has 249, so keep it plain and short, but don't join lines to save room. The change needs these two lines in `test_size` of `check/tests/test_review.py`. No other test of today has to change:

  ```python
      """Spec 056: `servo review` has 250 lines of its own, without the empty ones."""
      assert sum(bool(x.strip()) for x in lines) <= 250
  ```
- New unit tests go into a file of their own, `check/tests/test_remarks.py`. The stand-ins `Hub`, `GH` and `CLAUDE` in `check/tests/test_review.py` can be imported.

## Notes

- **One more rule, approved by the owner on 27 December 2026.** A sentence about new tests that check nothing was tried on two known changes, and the reviewer found the weak test in none of 4 reviews. With point 3 as it is now it found it in 4 of 4, and passed the right change in 4 of 4 (hopper, `bench/judge/results.md`). The owner then set the slice to `ready` again. The rest of the slice is as it was approved.
- **Built.** `review.py` now has 249 lines of 250, so the next change to it has next to no room. Still open from the spec: hopper's `bench/judge` runs again. It was not run here.
