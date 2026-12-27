---
status: ready
tests: acceptance/test_056_02.py
---

# 056-02: servo says which version it is

`servo --version` ends with an error today, and nothing in a log says which servo judged.

## Acceptance Criteria

1. `servo --version` prints one line, `servo 1.0.0-rc.1`, and exits with 0. That works in any folder, also outside git, and when `servo` is started through a link.
2. The number is the only line of the file `check/VERSION`, and all of `check/` takes it from there: with `7.8.9-rc.10` in that file, `servo --version` prints `servo 7.8.9-rc.10`. It starts as `1.0.0-rc.1`. Its form is three numbers
   with dots, and after them nothing, or `-beta.` or `-rc.` and a number.
3. The first line of `servo check` becomes `servo 1.0.0-rc.1, judged by the rules of origin/main, 6e1d0fe603c2`.
4. `servo check --json` has the number as `"version": "1.0.0-rc.1"`, whatever the verdict is, also outside git.
5. All else stays: the exit codes, the other keys of `--json`, and `servo` without a command, which exits with 2.
6. In `check/README.md`, the section "Before you push" names `servo --version`. Put it between the table of options and the exit codes, and change no other section.

What doesn't count is in the [spec](spec.md#where-it-ends), and so is how to raise the limit on lines.

## Notes
