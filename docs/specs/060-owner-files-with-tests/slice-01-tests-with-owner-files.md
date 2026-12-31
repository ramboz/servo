---
status: draft
---

# 060-01: Tests may come with the owner's files, and are run

## Acceptance Criteria

1. A pull request that changes owner files and files in `tests`, with or without documents, isn't refused for that. The job lists the owner files as it does for a plan, and says that the owner's approval is what counts for them.
2. Its checks run, and so do the acceptance tests of the slices that are `done` on main. Owner files are those of the pull request, also one that it adds or removes. If a check or a test fails, or can't be known, the job fails.
3. A script of the owner that is changed together with its test passes, if the test passes with the new script. If the script is left out of the pull request, the same test fails.
4. The commands are those of main's `servo.json`. A pull request that removes `lint` there, or puts another command in its place, is still judged by main's `lint`.
5. From a worker's branch it is refused, with the files listed, as today.
6. With code in it, whoever it comes from, it is refused, with the files listed, as today. Then main's version of the owner files is used for what runs.
7. A pull request with only owner files and documents passes without a run, as today, and the job says so.
8. An acceptance test that the pull request changes runs in the changed version. The job names it among those that were changed or removed.
9. `servo check` before a push says the same as the job on GitHub, for the same commit.
10. The README and `docs/architecture.md` say what such a pull request may hold, and that servo runs the tests.
