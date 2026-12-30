---
status: draft
---

# 059-01: An answer for every decision, and a look at the repair

## Acceptance Criteria

1. The last line of the reviewer's answer has `decisions`: for each decision in force that the prompt lists, its file and "not touched", "kept" or "broken".
2. An answer that leaves out one of them, or names one that isn't listed, is no verdict. As today, servo asks once more, and then says that there is none.
3. A decision that is "broken" has a blocker that names it, in the form of all blockers: a place, what is wrong, and an input that shows it. "Broken" without one is no verdict, and so is "pass" beside "broken". The place may be in a file that the change removes.
4. A project without decisions is reviewed as today, with an empty list.
5. `servo review` prints the answers, and `--json` has them. The comment names only what is broken.
6. After a failed review, the prompt asks the reviewer to look at the repair by itself too: what is wrong in it, and what worked before it and no longer does. In the first round it says nothing of a repair.
7. A blocker in the repair counts like any other, also if every earlier blocker is solved.
8. If the diff of the repair isn't known, as after a forced push, the prompt says so, and the reviewer reads the whole as if new.
9. A comment that an older servo wrote, without `decisions`, still counts for the rounds and for the verdict of its commit.
