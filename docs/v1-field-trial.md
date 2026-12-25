# servo v1 field trial: run it next to main

v1 is in **beta**. It installs as **`servo-v1`** (version `1.0.0-beta.5`, tag
`v1.0.0-beta.5`), from the `v1-poc`
branch. The main plugin stays `servo`. Different plugin, marketplace, skill and
state-directory names mean neither shadows the other: skills are `/servo-v1:init`
vs `/servo:init`, and the availability marker lives in `~/.local/state/servo-v1/`.

One rule is not automatic: **never point both versions at the same target.**
Both write `<target>/.servo/`. `init` refuses (`v0_scaffold_present`, nothing
written) when the target already holds a v0.x scaffold; pass `--force` only if you
mean to take it over.

## Install and uninstall

### Claude Code

```text
/plugin marketplace add ramboz/servo#v1-poc
/plugin install servo-v1@servo-v1
```

The marketplace list is read from the `v1-poc` branch, and it installs the plugin from the
latest release tag, so this never pulls `main` or unreleased work.
Remove: `/plugin uninstall servo-v1@servo-v1` then
`/plugin marketplace remove servo-v1`.

### GitHub Copilot CLI

Copilot has no documented way to pin a marketplace ref, so use a clone pinned to
the beta tag:

```bash
git clone -b v1.0.0-beta.5 https://github.com/ramboz/servo.git ~/servo-v1
copilot plugin marketplace add ~/servo-v1
copilot plugin install servo-v1@servo-v1
```

Remove: `copilot plugin uninstall servo-v1` then
`copilot plugin marketplace remove servo-v1`. Copilot loads the plugin live from
the clone (nothing is copied), so to move to a later beta run
`git -C ~/servo-v1 fetch --tags && git -C ~/servo-v1 checkout <tag>` and start a
new session.

### Moving a target from beta.2 to beta.3

**Do this before the next unattended run.** An approved spec-oracle points at the
plugin's `checks.py`, and beta.3 changes that file. After the update:

- a target with required checks returns an environment error (exit 2);
- on Claude Code, which installs each version in its own folder, so does any spec-oracle
  once the old folder is gone.

`ready check` and `launch` then refuse `oracle_env_error` until you follow the steps below
(beta.3's `launch` runs the oracle once more; beta.2's did not). A run already going when
you update is not protected: the Stop hook lets it stop unchecked on exit 2.

1. Replace the hook: copy `templates/stop-hook.sh` from the plugin over
   `.servo/stop-hook.sh`. `gate.py` and `ledger.py` did not change.
2. For each spec-oracle, run `oracle_overlay.py` from the new plugin with the same
   target, spec directory and spec id: `generate`, then `approve`, then `install`, with
   the options you first used (such as `--weight` and `--enable-required`). `checks.json`
   is kept.
   If `approve` now refuses a check, fill in its missing `path` or `command`.
3. Run `/servo-v1:quality-gate`. It must not report an environment error.
4. Commit, then repeat `ready check` and `approve` for every goal. Commit again if
   `.servo/ready/<goal>.json` is tracked.

`ready check` is stricter in beta.3: it refuses an oracle that already passes, crashes,
or fails without printing a score.

### Moving a target from beta.4 to beta.5

**Nothing in the target has to change.** A goal approved with beta.4 launches with beta.5 as it
is, and the run ends as `pass` or is blocked as before. The Stop hook and the check engine are the
same in both; the gate and the `servo-gate` workflow are not, but beta.4's keep working. Rehearsed
on a target with required checks and on one without. Update the plugin between unattended runs, not
during one.

**If a pull request that only prepares an oracle turns `servo-gate` red**, refresh the CI job. It
then leaves out the spec-oracles of slices marked `draft` or `ready` (bug 018):

1. Update `.servo/gate.py`. **Without required checks**, copy `skills/quality-gate/gate.py` from the
   plugin over it. **With required checks** (`.servo/required-policy.json` exists), do not copy it:
   the gate and `install` then refuse (`approved artifact modified`). Run `generate`, `approve` and
   `install --enable-required` of `oracle_overlay.py` for each of them instead, with the `--weight`
   you first used, and commit the changed files.
2. Add `--only-done-slices` to the `gate.py` command in `.github/workflows/servo-gate.yml`. Do it in
   the same pull request: beta.4's `gate.py` does not know the flag and fails on it.
3. Commit, then run `ready check` and `approve` again for each open goal: `launch` refuses the old
   approval (`frozen_hash_mismatch`).

That job then trusts a slice's `status:`. A built slice still marked `ready` is not held to its
checks there, so check the `status:` lines a pull request changes.

**If the target enables jig, do this too**, or its worker still cannot run jig's own checks
(bug 016):

1. Add `"jig": "installed"` to `.servo/launch.json` (bug 022; beta.5 itself takes only the
   absolute path of the plugin's `bin/jig`). servo then finds the jig plugin that Claude has
   installed on this machine, so the file can be shared. Read the limits under "What a worker may run" in the `ready` skill first.
2. Commit it, then run `ready check` and `approve` again for each open goal: `launch` refuses the
   old approval (`launch_policy_changed`).

`check` pins the path it found. After a jig update, `launch` refuses (`jig_changed`) until
you run `check` and `approve` again. If you name a path yourself, an old
version that is still installed is not noticed. A Copilot worker is granted no jig command, and is
told to go on without them. beta.4 refuses a `launch.json` with this key, so update every machine
that launches this target first.

A finished slice can now be approved again without putting its old status back (bug 014). A
spec-oracle planned with beta.5 needs beta.5 or later to approve it.

**To let a Claude worker ask how much time it has left** (spec 053, after beta.5), copy
`skills/ready/ledger.py` and `templates/stop-hook.sh` from the plugin over the copies in `.servo/`,
commit, then run `ready check` and `approve` again for each open goal. Without this the target still
launches, and the worker is told only its limit.

### Moving a target from beta.3 to beta.4 or later

**Do this before the next unattended run.** Until then, `launch` refuses the target and
names what is missing, except for step 4, which nothing checks. A spec-oracle that points at the
plugin's `checks.py` returns an environment error (exit 2) once the old plugin folder is gone,
and always did in CI; step 3 repairs both. The steps were rehearsed on a target with required
checks and on one without.

1. Copy `templates/stop-hook.sh` and `skills/ready/ledger.py` from the plugin over the copies
   in `.servo/`. **Leave `.servo/gate.py` alone.** beta.4's only adds ignore files for its own
   logs, which step 4 covers. With required checks, `install` in step 3 replaces it for you, and
   refuses (`approved artifact modified`) if you copied it first.
2. Set the hook's timeout from 30 to 600 in `.claude/settings.json` (`timeout`) and
   `.github/hooks/servo-stop.json` (`timeoutSec`). The hook now blocks a stop when the gate runs
   out of time; beta.3's let the run stop unchecked. If your oracle can take more than 25
   seconds, also raise the limit: see "Gate time limit" in the `ready` skill.
3. For each spec-oracle, run `generate`, `approve` and `install` of the new plugin's
   `oracle_overlay.py`, with the options you first used (such as `--weight` and
   `--enable-required`). Your checks and `THRESHOLD` are kept. In a repo with the servo-gate
   workflow, this now puts a copy of the check engine beside the checks, so CI can run it.
   **A slice whose `status:` changed after it was planned**, such as a finished one: beta.4's
   `approve` refuses it (`source spec changed since planning`), although no criterion changed.
   beta.5 accepts it (bug 014). On beta.4, put the old status back in the slice file, run
   `approve`, then restore the new one.
4. Put `/ready/`, `/runs/`, `/gate-runs/`, `/judge/ledger.jsonl`, `/judge/shots/` and
   `__pycache__/` in `.servo/.gitignore`, one per line, as `init` now does. A file that git
   already tracks stays tracked until you run `git rm --cached` on it.
5. Write `.servo/launch.json`: the test commands the worker may run and how long it may run
   (`{"allowed_commands": ["python3 -m pytest"], "timeout_minutes": 40}`; see "What a worker
   may run" in the `ready` skill). Claude needs it and Copilot reads it too. Each command is
   granted as written and must start with a known test runner. Copilot can match only a few
   short forms, such as `pytest` or `npm test`, and `launch` refuses any other (bug 021): for both
   hosts, list `python3 -m pytest` and `pytest`. servo grants git and `./oracle.sh` itself. If the file names no command, the
   worker can run the tests only through `./oracle.sh`. If the target enables jig, from beta.5 on add
   `"jig": "installed"` (beta.5 itself: the absolute path of the plugin's `bin/jig`) so a Claude
   worker can run jig's turn check, board, tags and teeth (bugs 016, 022); without it, a worker under jig's unattended Stop hook hands
   off. Read the limits under "What a worker may run" first: jig runs a trailer's command
   outside the grant, and teeth needs the exact test-file command listed.
6. Make sure there is a perimeter file with only `allow` (required) and `deny`, both lists of
   path globs. What the worker may edit now comes from it (bug 008). Any other key is refused
   (`mutation_perimeter_invalid`), also a `note`, which beta.3 accepted.
7. Remove any `permissions.allow` rule for edits (`Edit`, `Write`) or for every command (`Bash`)
   from the project's `.claude/settings.json`: `launch` refuses it, since it would widen the
   perimeter.
8. Run `/servo-v1:quality-gate`. It must not report an environment error. Commit, then run
   `ready check` with `--mutation-perimeter`, and `approve`, for every goal. An approval from
   beta.3 is refused.

Throw away commands that an older `launch` printed: the hook compares the files that decide the
score with the versions you approved, and only a run started with a command from the new `launch`
can end as `pass`. From now on, a change to `oracle.sh`, the approved checks or servo's own files
in `.servo/`, including a new `gate_timeout_seconds`, needs `check` and `approve` again. So does a
change to `.claude/settings.json` or `.github/hooks/servo-stop.json`. The printed command is
complete: if a dispatcher of yours adds flags to it, drop them.

**If you ran `v1-poc` between beta.3 and beta.4**, also:

- copy `ledger.py` again, even if you did on 2026-12-21. On Python 3.9 to 3.12 the first copy can
  crash on a link that points to itself, and that stop is neither blocked nor recorded. On a Mac
  it also takes a file hidden by its permissions for a missing one, so a worker could still pass.
  `launch` cannot tell the two copies apart;
- remove `python3` and the `git` entries that `init` wrote to `.servo/launch.json`, and move
  `commands` from the perimeter to `allowed_commands` there. `launch --jig` is gone: name jig's
  checker as `jig` in `.servo/launch.json` instead (bug 016).

### Using an older target with Copilot (after beta.5)

`launch --host copilot` refuses a target without the two hooks of bug 024 (`stale_stop_hook`,
`copilot_hooks`). Claude runs need none of this.

1. Copy `templates/stop-hook.sh`, `templates/patch-hook.sh` and `skills/ready/ledger.py` from the
   plugin into `.servo/`. Do this again after a servo update that changes one of them.
2. Add to `hooks` in `.github/hooks/servo-stop.json`, beside the `agentStop` entry that `init` wrote:
   ```json
   "preToolUse": [{"type": "command", "bash": "sh .servo/patch-hook.sh", "cwd": ".",
                   "matcher": "apply_patch", "timeoutSec": 600}]
   ```
3. Commit, then run `ready check` and `approve` again for every goal.

### Moving a target from beta.1

Updating the plugin does not update a target: its gate, run ledger and Stop hook are
copies in `.servo/`. A beta.1 target has no run ledger, and its hook is registered only
if you did that by hand. To move it straight to the current beta:

1. Commit everything first. `init --force` rebuilds `oracle.sh` from the detected
   signals and rewrites `.github/workflows/servo-gate.yml`, so hand edits to either and
   installed spec-oracle and judge components are lost. It refuses on a target with a
   required policy installed; use a fresh target there.
2. Run init with `--force`. Then, for each overlay, run `generate`, `approve` and
   `install` again, and reinstall and re-approve the judges.
3. If an overlay's `ledger.jsonl` is tracked, run `git rm --cached` on it. beta.1 did
   not ignore it, every oracle run appends to it, and `launch` then refuses `dirty_tree`.
4. Commit, then repeat `ready check` and `approve`. Commit again if
   `.servo/ready/<goal>.json` is tracked, or `launch` refuses `dirty_tree`.

### Loading status (what was actually tried)

| Host | Status | Check |
|---|---|---|
| Claude Code 2.1.339 | **probed** | `claude plugin validate hosts/claude` passes; `claude --plugin-dir hosts/claude plugin list` shows `servo-v1@inline` loaded beside the installed `servo@ai-pegboard`; `plugin details servo-v1` lists the 5 skills. |
| Copilot CLI 1.0.125 | **probed** | `copilot --plugin-dir hosts/copilot plugin list` showed `servo-v1 (v1.0.0-poc.1)` under External Plugins beside installed `servo@ai-pegboard`. |
| Marketplace install, Claude | **probed** | With the marketplace file that names the tag, Claude Code 2.1.339 installed `1.0.0-beta.3` at the tag's commit (GH-100). |
| Marketplace install, Copilot | **probed** | 1.0.0-beta.1 installed from a local clone at the tag (owner-approved); `copilot plugin list` shows it beside `servo@ai-pegboard`. |
| Copilot ref pinning | **doc-only** | Handled by cloning the tag. |
| Codex | **not covered** | Manifests are renamed (`servo-v1`) but not probed. |

Repeat the probes any time without touching settings:

```bash
claude --plugin-dir hosts/claude plugin list
copilot --plugin-dir hosts/copilot plugin list
```

## One target, end to end

Use a small repo with tests and a git-clean tree. In a session on that target
(Claude shown; on Copilot the skills have the same names):

1. **init**: `/servo-v1:init`. Writes `oracle.sh`, `.servo/install.json`
   (stamped `servo_line: servo-v1`), the vendored gate, run ledger and Stop hook, and
   registers the hook (`.claude/settings.json` `Stop`, `.github/hooks/servo-stop.json`
   `agentStop`; opt out with `--no-register-hooks`). Commit them. Refuses on a v0.x
   scaffold. Earlier versions of this step did not register the hook, so a run
   that followed them had no Stop-hook continuation unless you registered it by hand.
   Claude needs no trusted folder for this: the Stop hook runs in one it has never trusted
   too. Claude ignores the project's own `permissions` there, and the plugin marketplaces it
   declares, so `ready launch` puts the worker's grant on the command line (`--settings`,
   built from the approved perimeter and launch policy; bug 008). A probe (2026-12-19) confirmed that the grant
   applies, and servo's Stop hook fires, in a folder Claude never trusted. Install the plugins
   that the worker needs beforehand, and enable them in the project's `.claude/settings.json`.
   A jig plugin loaded with `--plugin-dir` worked in an untrusted folder; a project-enabled
   one was not probed.
   Copilot skips a repository's hooks in a folder it does not trust, so `ready
   launch` prints `copilot -p` with `--trust-folder`, which trusts the folder for
   that run only. A Copilot worker also needs a Copilot home of its own, set up once per machine
   (bug 023): make it, sign in there and install the project's plugins, as the `ready` skill
   says under "Copilot". `launch` refuses without it (`copilot_home`).
2. **spec-oracle**: `/servo-v1:spec-oracle` against a short spec. It plans the
   evidence, then installs an overlay component. A criterion that already has
   `test_acN_*` tests in a file that names the slice gets the command that runs them.
   Review the checks and fill in each other one's `path` or `command` in `checks.json` (approve refuses one it can't run), then approve
   the overlay (`oracle_overlay.py approve <target> <spec-dir> <spec-id>`).
   Confirm with `/servo-v1:quality-gate`: it should fail, since the work is not done.
   If it passes, `ready check` refuses (`oracle_already_passes`): raise `THRESHOLD` in
   `oracle.sh` (default 0.5; 1.0 means every check must pass; a plain number, not `100%`)
   or add a failing check. Raise it before installing required checks: they pin that line
   of `oracle.sh`.
3. **ready check**:
   Write a perimeter file first, e.g. `T/.servo/perimeter.json`. The launched worker
   may edit only its `allow` globs, never the `deny` ones (on Copilot since bug 020, and only
   with Copilot CLI 1.0.107 or later: `launch` refuses an older one). It may run only the
   `allowed_commands` of `.servo/launch.json` (exactly as written on Claude; on Copilot with
   any arguments, and only the forms it can match), plus `./oracle.sh` and git
   add/commit/status/rev-parse/ls-files, plus `git branch --show-current`, `git diff`
   and `git log` exactly on Claude only; never `git push`. With a `jig` key there, on Claude also
   jig's `check --turn`, `status`, `tag` and `teeth -- <command>` (see the `ready` skill's limits).
   A Claude worker may also run the one command that prints its time left.
   `check` pins both files.
   ```json
   {"allow": ["src/**", "tests/**"], "deny": ["tests/fixtures/**"]}
   ```
   ```bash
   python3 <plugin>/skills/ready/ready.py check --target T --goal G \
     --prompt "<objective>" --budget-usd 2 \
     --mutation-perimeter T/.servo/perimeter.json --host claude
   ```
   Without `--mutation-perimeter` the check always flags `no_mutation_perimeter`
   and returns needs_tightening. (Copilot: `--host copilot`.) Exit 0 ready, 1 needs_tightening, 2 unsafe or a missing prerequisite. Writes
   `.servo/ready/G.json` with `approval_status: proposed`. Tighten the prompt and
   re-run until it is `ready`.
4. **approve** (you, not the agent):
   `python3 <plugin>/skills/ready/ready.py approve --target T --goal G`
5. **launch**:
   `python3 <plugin>/skills/ready/ready.py launch --target T --goal G --host claude --budget-usd 2`
   prints one capped host command, or a named refusal. Run the printed command.
   (Copilot: `--host copilot --credits <n>`.)

`<plugin>` is the plugin directory: `hosts/claude` in a clone, or the installed
plugin path.

`install-contract.json` still has `scaffold.skill_prefix` (`servo-`) and
`runtime_root` (`.claude/servo`) unchanged, so use one servo version per target.

## What to note per run

- **The run record**: `.servo/runs/<id>.jsonl`. Keep it; it is the evidence.
- **Ready verdicts**: `.servo/ready/<goal>.json`: verdict, which dimension flagged
  it, and the concerns. Note every `needs_tightening` and why you agreed or not.
- **Refusals**: any named refusal (`v0_scaffold_present`, launch refusals, gate
  refusals). Copy the reason string and whether it was right.
- Cost versus the cap, whether the Stop hook fired and blocked, and the final
  gate result (`.servo/gate-runs/<id>/gate.json`).
- Anything surprising next to what `main` does on the same kind of target
  (use a different target for each version).
