---
name: check
description: Judge your own committed work with servo before a push, as GitHub will. Use when the person asks to check their work with servo, or asks for a servo check before they push. Don't run it by itself on each push. Not for somebody else's pull request.
---

# Check the work before a push

servo judges the last commit, merged into the branch that the pull request goes to, by that branch's rules. You start it and say what came of it.
You judge nothing yourself. Run it only when the person asks, not on your own before every push.

**Only for the person's own work.** servo runs the project's commands as the person, with no wall around them. Don't run it on a stranger's pull
request or branch, such as one from a fork, also not to "just look". Say why.

## 1. Find the branch and the title

The branch that the pull request goes to isn't always `main`. Take the first of these that there is:

1. The branch of an open pull request: `gh pr view --json state,baseRefName,title`. It counts only if `state` is `OPEN`.
2. What the project's `AGENTS.md` or the person says.
3. The default branch on GitHub: `gh repo view --json defaultBranchRef --jq .defaultBranchRef.name`, or without `gh`,
   `git ls-remote --symref origin HEAD`.

The remote is `origin`, unless the person or the project names another one, such as in a clone of a fork.

The title is the one of the open pull request, or else the one that it will have. Ask if you can't tell. It matters: a title `fix: …`
asks for more, such as a changed test.

## 2. Fetch that branch

```
git fetch origin '+refs/heads/<branch>:refs/remotes/origin/<branch>'
```

Keep the single quotes here and below, and write a `'` in the name as `'\''`, so that the shell runs nothing that is in it.

If the fetch fails, say that the branch may be out of date, and still run the check.

## 3. Run the check

In the project's folder, with the program of this plugin and no other `servo`:

```
"${CLAUDE_PLUGIN_ROOT}/bin/servo" check --base 'origin/<branch>' --title='<title>'
```

The same goes for the title: keep the quotes, and write a `'` in it as `'\''`.

It takes as long as the project's tests. Run it in the background, or with a timeout of its own that is long enough. A run that was stopped is not a pass.

## 4. Say what came of it

Name the branch that you compared with. If something isn't committed (`git status --porcelain`), say first that only commits are judged.
Then give the result by the exit code:

| Exit code | Result |
|---|---|
| 0 | A pass |
| 1 | A failure. Give its reasons |
| 2 | The result is not known: something could not be found out. Say what |
| 3 | Nothing refused, but nothing run (only with `--static`) |

Only 0 is a pass.

- Pass on each line `not checked here`, such as what isn't committed, or that GitHub uses another version of servo.
- The check on GitHub decides. A pass here doesn't promise a pass there.
- **"not set up"** means that the branch has no `servo.json`, so the project isn't set up for servo. Say that. It isn't a failure of the person's
  work. How to set it up is in `${CLAUDE_PLUGIN_ROOT}/README.md`.

## If it finds a secret

**Don't push.** A new commit that deletes the secret is not enough, as the old commit would go along. It has to come out of the commits
themselves. Rewrite them only if the person agrees. If it was pushed before, it has to be revoked. Don't repeat the secret in your answer. If it
is no secret, servo prints a line for `.jig/secret-allow`, which the owner merges on its own.
