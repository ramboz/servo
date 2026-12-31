---
status: draft
---

# Spec 060: tests in the owner's own pull request

## Why

A pull request that changes the owner's files may hold nothing else but documents. The rule keeps a worker from changing its own exam. It holds for the owner's pull requests too, and there it costs something: a fix in one of the owner's scripts can't
bring its own test, and servo runs no test on it at all.

That happened once, on 2026-12-30, in hopper: a fix of one line, with a test of eight lines. The test had to wait for the next pull request. The owner said that it makes more sense to allow tests there, run before the push and again on GitHub.

## Slices

| # | Slice | Of use alone |
|---|---|---|
| 01 | [Tests may come with the owner's files, and are run](slice-01-tests-with-owner-files.md) | yes |

It replaces a part of criterion 4 of [055-01](../055-one-check/slice-01-mains-rules.md). It isn't tried yet.

## Chosen here

- **Only `tests`, and not code.** Then the owner's files still never change together with what they judge.
- **With the owner's files as the pull request has them.** Today main's version is laid over them. A test of a changed script would fail then, as it did in hopper.
- **The commands come from main's `servo.json`,** as always. So a pull request can't take a check out and pass by that.
- **A pull request with only the owner's files and documents stays as it is.** servo runs nothing there. A plan may bring a stricter rule before the code that meets it, and the two can't come together. If servo refused the rule, neither could ever be merged.

## Where it ends

| Case | What happens |
|---|---|
| An agent that works on the owner's computer, on a branch that isn't a worker's | servo can't tell it from the owner, as today. The files are listed, and the owner's merge is what counts |
| The pull request makes an acceptance test weaker, and it passes | servo lists the file. It doesn't say whether the change is right, as today |

## Limits of lines

The check, without `review.py`, has 899 of 900 lines, and spec 059 needs more too. The number comes with the acceptance tests.

## Open questions for the owner

1. Should servo also run the tests for the owner's files alone, and only report the result, without refusing? It would have shown that the fix in hopper works. The cost is a full run for each plan. I propose no, until it is missed.
