---
status: done
---

# 055-03: No secret goes in

jig's scan moves here with its rules (`v3/plugin/jig/scan.py` in jig).

## Acceptance Criteria

1. A line that any commit of the pull request adds, with a private key or a token in one of the known formats, fails the job, also when a
   later commit removes it. A token counts wherever it stands: `{"Authorization": "Bearer ghp_…"}` is caught, which jig's rules miss today.
2. The message names the commit, the file, the line and the rule. It never shows the value, and says to revoke it: it has been pushed.
3. Placeholders such as `sk-your-key-here` and `<token>` pass, as they do in jig today.
4. Exceptions are read from main's `.jig/secret-allow`, in today's format. One added in the pull request doesn't count.
5. It also looks at pull requests that change only `docs/`.
6. The set-up page tells the owner to turn on GitHub's push protection, which can refuse a known token before it is public. servo can't.

## Notes

- Three of the rules have jig's names, and the new one is "token in a known format", which finds a token anywhere in a line. An entry in
  `.jig/secret-allow` for a "secret-named assignment" goes on counting: name, digest and text are still the same.
- What counts as such an assignment now differs from jig. A value needs a digit and, after the start of a known format, 16 characters. Names
  that a program would use, such as `OAuth2TokenProvider`, and paths don't count. New are a secret key of AWS with `/` or `+` in it, and a value
  with a comment behind it. So jig's hook may stop a line that servo lets through, and the other way round.
- As in jig, a value without a known format is only found when the line starts with its name: not in JSON, where the name is in quotes, and
  not after `const`.
- After a hit nothing of the project runs, as a failing check could print the value. Whatever servo prints has the found values replaced by
  `[hidden]`. The name of a new file is looked at too, under the file name `file name`.
- A token in a known format or a private key also counts in a file such as `.env.example`, which jig skips whole. There, only values that
  merely stand behind a name like `password` pass.
- The first line of a key counts when nothing else follows on its line, or when content of a key follows there or in the next five lines. So
  code that looks for `-----BEGIN PRIVATE KEY-----` passes, which jig refuses.
- jig looked for the changed lines inside a key only beside its first line. Here the usual first line of a key's content counts by itself.
- An entry's digest is of the token, of the assignment's whole line, or of the key with all its lines. jig's digest of all lines added to a file
  isn't taken over. The failure prints the entry that the owner can add.
- In a merge commit, a line counts when none of its parents has it. What a merge brings in from main is not the pull request's.
- Commit messages are looked at too, under the file name `commit message`.
- History that was cut off by a shallow fetch is not known, if a commit of the pull request is where it was cut.
- The scan runs before the config is read for anything, so also without a valid `servo.json`.
- A value behind a name, without a known format, is not looked for in lines of 2,000 characters or more. Tokens are.
- In GitHub Actions the reasons also show on the pull request's page: at most 10 error annotations and the job's summary (cut at 500 kB, as the
  runner drops one above 1 MiB), both with the found values hidden like the log. Their text can be the pull request's, so `%` is escaped, and
  the summary is one indented block of code. The annotations come last, in the log's stream, so that none lands between a line and its details.
  (Not about secrets only: it holds for every reason.)
- The runner also obeys `##[…]` wherever it stands in a line. Whatever servo prints has `## [` in its place, also in `--json`, where it is written
  as `##\u005b` and means the same. The log changes only in lines that had it.
- The set-up page recommends the program `pytest`, not `python -m pytest`: the module form loads a file of the project folder, such as
  `pluggy.py`, in place of a part of pytest, which can report every test as passed. servo adds no guard. With `pythonpath = ["."]` a file
  such as `readline.py` or `pdb.py` there still gets through. An installed project closes that for Python's modules, but its folder is on the
  path then, and `sitecustomize.py`, or a `*.dist-info` with a pytest plugin, in it replaced the runner too. The page now lists those as owner
  files. Code written to deceive, such as in the module that a test imports, isn't stopped by the check: the review and the owner are there for that.
