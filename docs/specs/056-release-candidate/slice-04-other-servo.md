---
status: done
tests: acceptance/test_056_04.py
needs: 056-02
---

# 056-04: A word when GitHub uses another servo

The command on the computer is a clone of servo, and the workflow names servo by a commit. Each can be older than the other. Then one of them can refuse what the other lets pass, such as a setting that only the newer one knows, and nobody knows why.

`servo check` compares its own version with the one in main's workflows: the files `*.yml` and `*.yaml` right in `.github/workflows/`, in each line `uses: ramboz/servo/check@…`, with or without `- ` in front and quotes around the value. A line that is a comment doesn't
count, and neither do other actions, `ramboz/servo/check/unclaimed` among them, or files in a folder below it: GitHub doesn't run those.

## Acceptance Criteria

1. **Another version** is said among the lines `not checked here`:

   ```
   not checked here: GitHub uses servo 9.9.9-rc.2, this is servo 1.0.0-rc.1 (.github/workflows/servo.yml)
   ```

   The workflow's version is a tag, `ramboz/servo/check@v9.9.9-rc.2`. Or it stands at the start of the comment behind a full commit: `ramboz/servo/check@0123…4567  # v9.9.9-rc.2`, also with more text after it, behind a blank or a comma (`# v9.9.9-rc.2, the newest`). It has the form that
   056-02 gives it, with a `v` in front.
2. **No version** in the line: a full commit without such a comment, a branch, a short tag such as `v1`, or a tag or a comment whose number has another form or goes on, such as `v9.9.9-alpha` or `v9.9.9.1`. A comment behind a branch or a tag doesn't count, as those can move. A commit is shown with its first 12 characters:

   ```
   not checked here: which servo GitHub uses is not known, .github/workflows/servo.yml names no version: 0123456789ab
   not checked here: which servo GitHub uses is not known, .github/workflows/servo.yml names no version: main
   ```
3. **Nothing is said** if the versions are the same, if no workflow uses servo, and in GitHub Actions (`GITHUB_ACTIONS` is `true`).
4. Main's workflows count, not those of the pull request. Each line that differs or names no version is said, with its file. It is also said when main's `servo.json` is not valid for this servo, such as `` `from_the_future` is not a setting ``: that is when it helps most.
5. With `--json` the same text is in `not_checked`. The verdict, `reasons` and the exit code are as without it.
6. In `check/README.md`, the section "Before you push" says that the version goes behind the commit, with `uses: ramboz/servo/check@<commit>  # v1.0.0-rc.1`. The workflow in "Set it up" stays as it is until there is a release,
   so until then everybody who follows the guide sees "names no version".

What doesn't count is in the [spec](spec.md#where-it-ends).

## Notes

- The versions are compared once main and the merge are read. If servo stops before that, such as at a conflict, nothing is said.
- Only a commit of 40 characters counts as a full one. A shorter one is shown as it stands, and its comment doesn't count.
