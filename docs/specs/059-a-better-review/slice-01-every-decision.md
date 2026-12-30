---
status: draft
---

# 059-01: An answer for every decision

## Acceptance Criteria

1. The last line of the reviewer's answer has `decisions`: for each decision in force that the prompt lists, its file and "not touched", "kept" or "broken".
2. An answer that leaves out one of them, or names one that isn't listed, is no verdict. As today, servo asks once more, and then says that there is none.
3. A decision that is "broken" has a blocker that names it, in the form of all blockers: a place, what is wrong, and an input that shows it. "Broken" without one is no verdict, and so is "pass" beside "broken". The place may be in a file that the change removes.
4. A project without decisions is reviewed as today, with an empty list.
5. `servo review` prints the answers, and `--json` has them. The comment names only what is broken.
6. A comment that an older servo wrote, without `decisions`, still counts for the rounds and for the verdict of its commit.
