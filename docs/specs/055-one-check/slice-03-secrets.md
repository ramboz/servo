---
status: ready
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

- Three of the rules are jig's, with their names, so an entry in `.jig/secret-allow` for a commit's text goes on counting. The new one is
  "token in a known format", which finds a token anywhere in a line.
- A token in a known format or a private key also counts in a file such as `.env.example`, which jig skips whole. There, only values that
  merely stand behind a name like `password` pass.
- jig looked for the changed lines inside a key only beside its first line. Here the usual first line of a key's content counts by itself.
- An entry's digest is of the token, of the assignment's whole line, or of the key with all its lines. jig's digest of all lines added to a file
  isn't taken over. The failure prints the entry that the owner can add.
- In a merge commit, a line counts when none of its parents has it. What a merge brings in from main is not the pull request's.
- Commit messages are looked at too, under the file name `commit message`.
- History that was cut off by a shallow fetch is not known, if a commit of the pull request is where it was cut.
- The scan runs before the config is read for anything, so also without a valid `servo.json`.
- A value behind a name, without a known format, is not looked for in lines of 2,000 characters or more. Tokens are.
