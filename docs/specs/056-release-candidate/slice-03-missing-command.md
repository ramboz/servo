---
status: done
tests: acceptance/test_056_03.py
---

# 056-03: Fix: a missing `gh` looks like a bug in servo

Without `gh`, `servo review 7` says `servo itself failed: FileNotFoundError: [Errno 2] No such file or directory: 'gh'`. Without git, `servo check` says the same about `git`.

## Acceptance Criteria

1. If there is no `gh` in `PATH`, `servo review 7` prints this and exits with 2. With `--json`, `why` is `the command gh is not installed`, and `verdict` is `unknown`:

   ```
   servo-review: unknown. the command gh is not installed
   cost: $0.00
   ```
2. If there is no `git` in `PATH`, `servo check` prints `NOT KNOWN the command git is not installed` and exits with 2, and `servo review 7` says `the command git is not installed` in the same way as in criterion 1. Neither shows
   `servo itself failed`, `FileNotFoundError` or `Errno`.
3. What a command says itself is still shown: `gh` that wants a login (`… gh auth login`), and git's `not a git repository`. The exit code is 2, and nothing is called "not installed".

What doesn't count is in the [spec](spec.md#where-it-ends), and so is how to raise the limits on lines. No page has to change.

## Notes

- "Not installed" is said only if the system finds no such file and the command isn't found in `PATH`. A `gh` that is there, but whose interpreter is missing, is still `servo itself failed`.
- With `SERVO_GH`, the message names what that variable says, such as a path.
- `review.py` now has 239 of its 240 lines, so no limit was changed.
