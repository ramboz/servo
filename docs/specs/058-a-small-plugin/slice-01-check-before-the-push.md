---
status: done
tests: acceptance/test_058_01.py
---

# 058-01: The plugin, and a check before the push

## Acceptance Criteria

1. **`check/` is a plugin for Claude Code with the name `servo`.** The version in `check/.claude-plugin/plugin.json` is the one in `check/VERSION`.
2. **`check/.claude-plugin/marketplace.json` has the name `servo` and offers this one plugin:** from `https://github.com/ramboz/servo.git`, the folder `check`, at the tag `v` and the version.
3. **A copy of the folder alone is enough.** `bin/servo` in it does what `servo` beside it does, from any folder, also if there is a space in its path. `bin/servo --version` prints the version.
4. **It has no hook, no agent and no server,** and no skill but `check`, and `review` from slice 02.
5. **The skill `check` says how to judge the work before a push:**
   - It is for when the person asks to check their work with servo, or before they push. The agent doesn't run it by itself on each push.
   - It first fetches the branch that the pull request goes to. That is the branch of an open pull request, or what the project's `AGENTS.md` or the person says, or else the default branch on GitHub. It isn't always `main`. The answer names the branch.
   - It runs the plugin's own `servo check` with `--base` and `--title`. The title is the one of the pull request, or the one that it will have, as `fix: …` asks for more.
   - If the fetch fails, it says that the branch may be out of date, and still runs the check.
   - If the project isn't set up for servo, which the program calls "not set up", the skill says that. It isn't a failure of the person's work.
   - If something isn't committed, it says so before the result: only commits are judged.
   - It has the time it needs: the command runs in the background, or with a time limit of its own.
   - It is for the person's own work. The project's commands run as the person, with no wall around them. So it doesn't run on a stranger's pull request.
6. **The skill says what each result means:** exit code 0 is a pass, 1 a failure with its reasons, 2 not known, 3 nothing refused but nothing run. Only 0 is a pass. The lines `not checked here` are passed on, among them what isn't committed and another version on GitHub. The check on GitHub decides.
7. **A secret that it finds is not to be pushed.** The skill says so, and that a new commit which deletes it isn't enough, as the old one would go along.
8. What must not change: `check/servo`, the two actions for GitHub, and what `servo check` and `servo review` do.

`check/README.md` gets a short part on the skill. The commands for installing the plugin come with the release, not with this slice.
`docs/architecture.md` says that `check/` is a plugin too.

## Notes

- `check/bin/servo` was a symlink to `../servo` at first. Copilot CLI installs a link as a copy, which didn't find the program, so it is now a small file of its own that starts the same `servo_check`.
- The skill fetches with a full refspec, so that `origin/<branch>` moves also in a clone of one branch.
- The agent may start the skill when the person asks in words. Its description and text say not to do so by itself. It is not set to "by command only", as "check my work with servo" has to work.
- Not tried in a session of Claude Code: that `${CLAUDE_PLUGIN_ROOT}` in the skill's text is filled in. It is for the try before the release.
- The marketplace names the tag `v1.0.0-beta.7`, which doesn't have the plugin. It works only from the release that raises the version.
