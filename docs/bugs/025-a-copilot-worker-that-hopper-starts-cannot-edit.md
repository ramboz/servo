---
status: DONE
severity: high
reported: 2026-12-22
regression_test: skills/ready/test_start.py::test_the_command_edits_in_the_worktree_it_starts_in
---

# Bug 025: a Copilot worker that hopper starts can edit nothing

> Found while fixing bug 024. The owner asked for the fix on 2026-12-23.

## Symptom

hopper runs the printed Copilot command in a new worktree. Every edit there is refused, and the Stop hook records no
`pass`: "the folder (this run was launched for another one)". The run uses credits and ends as `plateau`.

## Root cause

A Copilot `write` rule needs an absolute path, since a relative one matches in any folder (bug 020). `launch` wrote the
rules for the folder that it was run for, and listed the files that must stay as they are there (bug 024). hopper asks
`launch` first, then claims the slice, and only then makes the worktree, at the newest commit of the remote. So neither the
folder nor the commit is known when the command is printed.

## Fix

The printed command now begins with `ready.py start … --`, followed by the whole `copilot` command as before. `start`
settles the folder and then becomes Copilot (`exec`), so nothing of servo's stays running. hopper needs no change.

- **In the folder of the launch** the command runs as printed.
- **In the same folder of another worktree of the clone** the `write` rules are made for that worktree, and the record of
  its files is made there. First `start` checks that the worktree's tracked files are clean and that it holds what was
  approved: the oracle and its code, the slice, the perimeter, the launch policy and servo's hooks. It also checks
  Copilot's version and the worker's Copilot home, with the environment that the worker gets. Other files may differ from
  the owner's folder.
- **Anywhere else** it refuses (`wrong_folder`).

**A printed command starts once.** The first start claims the run. If it then refuses, it costs no credits and gives the
reservation back. Every later start is refused (`run_over`) and changes nothing, as is one of a run that was settled: hopper
settles a run at 0 when another worker has the slice. Before, a second start spent under a cap that was reserved once.

The review of the first version found that two starts could still spend twice, or that one could give back what the other was
about to spend. It also found that `start` in another worktree did not notice an approval withdrawn after `launch`.

Not chosen: a `launch` flag for the folder. hopper would have to change too, and to know the worktree's commit before it
claims the slice.

## What was measured

Not a real run: no `copilot -p` and no real model. On macOS, hopper itself (`run --once --host copilot`) ran the command in
its worktree, with a stand-in for `copilot` that passed the rules, the environment and the hooks to the engine of Copilot CLI
1.0.129. The model was a local stand-in, under the name `gpt-6.1-sol`; `gh` was a stand-in too.

- Before the fix: the edit was refused, and the run ended as `plateau`.
- After: the edit, `pytest`, `git add` and `git commit` worked, the run ended as `pass`, and hopper asked for its draft pull
  request.
- An edit outside `allow`, an edit in the owner's own folder and a move were refused.

## Limits

- The oracle runs once more at `launch`, in the owner's folder, and not in the new worktree. When it needs something there
  that git does not have, such as installed packages, the run can end as `env_error`. Claude runs have the same limit.
- Nor does `start` notice that the remote's newest commit already meets the goal. The run then starts, and may pass with
  nothing done. hopper opens no pull request for a run without a commit.
- When `start` refuses, hopper has claimed the slice already. It records exit code 2 and `not-passed`, and its claim branch
  stays until it is released.
- The printed command names this servo's `ready.py` and Python by their paths, so it is for the machine that printed it.

## Not checked

- A real `copilot -p` run, which costs credits.
- Copilot itself on Linux.
