---
status: draft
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
