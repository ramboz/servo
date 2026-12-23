---
status: DONE
severity: high
reported: 2026-12-22
regression_test: skills/ready/test_launch_moves.py::test_a_worker_may_use_apply_patch
---

# Bug 024: a Copilot model that edits only with `apply_patch` can change nothing

> The owner asked for this fix as a pull request of its own.

## Symptom

Bug 020 turned `apply_patch` off, since Copilot checks only where a patch moves a file *to*. `gpt-6.1-sol` and some other
GPT and Codex models have no other edit tool, so a worker with one of them can do no work.

## Root cause

Bug 020 closed one hole by taking the whole tool away. Nothing in servo saw a move, or a file that was gone, so the tool
could not be left on.

## Fix

`apply_patch` is on again, and two things guard against moves.

1. **`.servo/patch-hook.sh`, a `preToolUse` hook, refuses the patch** if it moves a file or is not plainly a patch. This
   keeps a worker from a mistake that would cost it the run. It is not the safeguard: Copilot lets a call through when
   the hook times out. It answers only in a run that `launch` started, so a person who uses Copilot in the repository
   is not affected.
2. **The Stop hook records no `pass` when a file outside `allow` changed or is gone.** `launch` writes down the state of
   each such file, in git or not (but not those that git ignores), the commit and the branch. The worker's environment
   holds the hash of that record (`SERVO_LAUNCH_FILES`), so the record cannot be changed unnoticed. The Stop hook compares
   the folder, HEAD, the branch and what the next commit would hold, before and after the gate runs. This holds without
   the first hook.

The run ledger is compared too, up to and including the line of this run's launch. Other runs of the clone add lines
after it, so what comes later is not compared.

`launch` refuses a Copilot run unless servo's own hook entries are in `.github/hooks/servo-stop.json`, word for word but
for the time limit (`copilot_hooks`), and the two scripts and `ledger.py` in `.servo/` are the plugin's (`copilot_hooks`,
`stale_stop_hook`). It also refuses (`oracle_changes_files`) when the oracle itself rewrites a tracked file outside
`allow`, since no run could then pass.

The review of the first version found ways around it, each now a test: a rename that changes only the case of a letter,
which macOS does not see as a missing file; a folder replaced by a link to its moved copy; a commit left on the run's
branch; an edited ledger line; and hook files that Copilot loads without running servo's script. It also found that the
hook refused honest edits near a line with `***`.

What it leaves alone:

- **New files outside `allow`.** A test run leaves reports and caches behind. The `write` rules already keep the worker
  from adding one itself.
- **What servo, jig and hopper write.** servo's records in `.servo/` and beside the approved checks are left out. jig
  writes to `.git/` and new files. hopper writes to `.hopper/` in the repository, which is left out too.
- **Claude Code.** Its edit tools check the file that they change, and none moves one, so there is no such hole to close.
  The check would also stop runs that pass today, where a test command rewrites a tracked file outside `allow`. That
  is a decision of its own.

## What was measured

Not a real run: no `copilot -p` and no real model. With Copilot CLI 1.0.129 on macOS, its SDK ran whole turns against a
local stand-in for the model, under the name `gpt-6.1-sol`. The rules, the environment and the hooks were those of a
printed `launch` command.

- The model is offered `apply_patch`, not `create` or `edit`. An edit and a new file inside `allow` work, and the run ends
  as `pass`.
- An edit, a deletion or a new file outside `allow`, or inside a `deny`, is refused by the `write` rules. **A patch that
  touches several files is applied in part:** the file inside is written, the one outside is not.
- A move is refused by the hook, also when a subagent asks for it.
- A hook that fails, or whose script is missing, refuses the patch. **One that times out lets the move through.** The Stop
  hook then blocked the stop twice and ended the run as `plateau`, naming the test that was gone.
- Copilot also carries out a move whose line is indented (by a space, a tab, a no-break space or a byte-order mark),
  follows a lone carriage return, or stands in a heredoc. It takes no other spelling that was tried. The hook refuses
  them all.
- Which files are outside `allow` is worked out by servo. On 103,873 random cases it agreed with what Copilot let its
  `create` tool write. `launch` now also refuses a glob with a `[` that begins no list of characters, or one with a `/`,
  such as `[a/b]`, which git and Copilot read differently.

## Limits

- **This is no sandbox.** The worker may run the project's tests, and so any code that it writes in `allow`. Such code
  can add a file that changes what the tests do, such as a `conftest.py`, or add a false line to the ledger.
- What git ignores is not compared, such as `.env`. Nor is the rest of `.git/`, such as its hooks, or anything outside the
  repository. Only the first hook and the `write` rules guard those.
- A worker cannot put back a file that is outside `allow`. The run then ends as `plateau` or `cap`, for the owner to look at.
- A test command that rewrites a file outside `allow` that was there at launch, such as a snapshot, keeps the run from
  passing. That includes a report that git neither tracks nor ignores. If the oracle does it too, `launch` refuses for a
  tracked file, and leaves another one out.
- A run whose branch was renamed or deleted cannot pass. The worker has no rule for that.
- Files in a submodule are not compared, only the commit that the repository records for it.
- The files are hashed at launch and twice for each stop, outside the gate's time limit: about 5 seconds for each time with
  40,000 files. If Copilot cuts the Stop hook off, the run ends without a `pass`.
- After a servo update that changes one of the three files, copy it to the target again.

- **The printed command works only in the folder that `launch` was run for.** The `write` rules name that folder (bug
  020), so in another worktree every edit is refused, and the Stop hook now records no `pass` there. hopper starts the
  command in a new worktree, so a Copilot worker that hopper starts cannot do any work yet.

## Not checked

- A real `copilot -p` run, which costs credits.
- Linux, and other versions of Copilot. An earlier one sent several calls to the hook at once (seen by jig in 1.0.123-2).
  The hook reads that form too; only a unit test covers it.
