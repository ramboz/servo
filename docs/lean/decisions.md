# Decisions that hold

One line each. The files are in [docs/decisions/](../decisions/) and keep their text. Where a file says something else, this list counts for this branch.

| Decision | What holds |
|---|---|
| 0007 Releases as in jig | For the versions on `main`: release-please and conventional titles. The betas of the lean version are tagged by hand |
| 0020 Python 3.9 | The oldest version that has to work |
| 0044 A required check can't be averaged away | By construction: the lean servo has no scores (0055) |
| 0055 One check on the pull request | The decision that the lean version is built on. 0056 replaces how often a review may be tried, 0057 the names of the two results, 0059 its point 6, on the judge, and 0060 that only slices and bug fixes are reviewed (point 5) |
| 0056 As many reviews as main says | `review.rounds` in `servo.json`, 1 to 6, and 2 without it |
| 0057 Names that say what is checked | Holds. The old names go on working. 0060 replaces point 3 for large changes, where a project sets `direct` |
| 0058 A small plugin that starts the program | `check/` is the plugin `servo`, with the skills `check` and `review` |
| 0059 The judge goes too | There is no judge, and nothing gives a score |
| 0060 Every decision, the repair, and large direct work | Accepted, and not built yet: [spec 059](../specs/059-a-better-review/spec.md) |

New decisions continue the numbering from 0061.

The others up to 0051 were about the old servo and its judge. They were replaced, or are about parts that are gone. Their files are on the branch
[`v1-poc`](https://github.com/ramboz/servo/tree/v1-poc/docs/decisions). Their numbers aren't used again, nor are 0045 and 0052 to 0054, which drafts on other branches have.
