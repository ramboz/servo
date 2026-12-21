---
status: FIXED-PENDING-PROBES
severity: high
reported: 2026-12-19
regression_test: skills/ready/test_ready.py::test_launch_grants_the_headless_worker_its_tools
---

# Bug 008: ready-launch-grants-the-worker-no-tools

> Found in a real end-to-end hopper pass on 2026-12-19, asked for by the owner and relayed by
> the coordinating session. It used a throwaway local repo, jig v3.0.0-beta.12, servo
> v1.0.0-beta.3 (`init`, spec-oracle plan/install/approve, `ready check` with a perimeter,
> operator `approve`) and a real `claude` worker capped at $1.

## Symptom

`ready launch --host claude` printed
`env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=37de5b8a492c claude -p '<slice>' --max-budget-usd 1`.
hopper ran it as printed, which is its AC 4. Headless, the worker could not write `calc.py`, run
pytest or commit. It reported that "writes to `calc.py` and `test_calc.py` still aren't approved,
so the gate stays at 0.0", and servo's Stop hook ended the run as `plateau` after 2 turns.

## Root cause

`cmd_launch` (`skills/ready/ready.py:621-629` at 4568d82) builds the worker's command with a
cap and the unattended signal, but grants no tools:

- **Claude:** `claude -p <objective> --max-budget-usd <cap>`. There is no `--permission-mode`,
  `--allowedTools` or `--settings`. In `-p` mode a tool call that would prompt is denied. A
  target's committed `.claude/settings.json` allow-list would help only in a folder Claude
  trusts. In an untrusted folder, `claude -p` ignores the project's `permissions`
  (`docs/v1-field-trial.md`, step 1, from W18), and hopper's throwaway repo was never trusted.
- **Copilot:** `copilot -p <objective> --trust-folder --autopilot …` has no `--allow-tool` or
  `--allow-all-tools`. Spec 032-01 recorded that non-interactive tool use requires
  `--allow-all-tools`.

servo's own live check hid this on both hosts (`bench/live_check.sh:44-49, 71-74` at 4568d82):

- Its Claude fixture writes `permissions: {defaultMode: acceptEdits, allow: [...]}` into the
  target's `.claude/settings.json`.
- Its Copilot run appends `-s --allow-all-tools` to the printed command.

The W18 run also allowed its stop at plateau, so the missing grant never showed as a failure.

The same class as bug 002 (`agent-loop-no-permission-mode`), on the v1 launch path. Bug 002's
fix forwarded the target's own settings file. That doesn't work here, because in an untrusted
folder those settings are ignored.

## Repro (test, red on v1-poc 4568d82)

The regression test, in `skills/ready/test_ready.py` and committed with the fix in one
commit for `jig teeth`. On the base it fails on both hosts by assertion (`2 failed`):

```python
GRANTS = {"claude": ("--permission-mode", "--allowedTools", "--allowed-tools", "--settings"),
          "copilot": ("--allow-tool", "--allow-all-tools", "--allow-all")}


@pytest.mark.parametrize("host,cap", [("claude", ("--budget-usd", "1")),
                                      ("copilot", ("--credits", "40"))])
def test_launch_grants_the_headless_worker_its_tools(target, tmp_path, host, cap):
    approved(target, tmp_path)
    argv = launch(target, host, *cap).stdout.split()
    assert any(flag in argv for flag in GRANTS[host]), argv
```

The fix will add tests for what the chosen option grants and denies.

## What a fix must keep

- **servo's gate runs.** The Stop hook is registered in the target's `.claude/settings.json`
  (`init`) and `.github/hooks/`. A hook isn't a tool call, so permissions don't affect it.
  But any option that stops Claude from loading project settings also drops the hook, and with
  it the gate, continuation and the ledger's `observe`.
- **The worker can't game the gate.** Today the only protection is the hash pins that
  `launch` checks, plus the gate's own hash tripwires. A worker that may edit anything in the
  folder can rewrite `oracle.sh`, an approved `checks.json`, `.servo/**`, `.claude/**` or
  `.github/**` during the run. The Stop hook then scores the rewritten oracle. A grant should
  deny those paths.
- **jig's Stop hook, unattended.** With `PEGBOARD_UNATTENDED=1`, jig blocks on every
  `jig check --turn` finding: a missing `Jig-Spec` trailer, or a missing or stale review. Its
  next step is to launch a fresh reviewer, at most two per piece of work. After that it hands
  off: it commits what it has, leaves the slice not done, and stops. So:
  - The worker needs `git add` and `git commit`, to commit with trailers and to hand off.
  - It needs to run jig's checker (`python3 <plugin>/bin/jig check --turn`).
  - To satisfy jig's review demand, it would need the subagent tool. Without it, jig blocks
    at most 3 times, then the worker hands off.
  - `git push` should stay denied: hopper or the owner lands the work.

## Options

1. **Grant from the approved perimeter, deny everything else (recommended).**
   - **Command:** `--permission-mode dontAsk`, so nothing prompts and anything not allowed is
     denied, plus generated `--allowedTools` and `--disallowedTools`.
   - **Edits:** `Edit` and `Write` only on the perimeter's `allow` globs. Reads anywhere in the
     folder: `Read`, `Glob`, `Grep`.
   - **Commands:** the target's test command, `./oracle.sh`, jig's checker, and
     `git add`, `git commit`, `git status`, `git diff`.
   - **Always denied:** the perimeter's `deny` globs, plus `oracle.sh`, approved oracle
     component directories, `.servo/**`, `.claude/**`, `.github/**` and `git push`.
   - **Why:** the flags are on the command line, so they apply even in an untrusted folder.
     Project settings, and so both Stop hooks, still load.
   - **What it needs:** the perimeter becomes a real input. It must have a schema, it must be
     required by `launch`, and it must be pinned at `check` (see "Perimeter" below).
2. **`--permission-mode acceptEdits` plus a short command allow-list.**
   - **What changes:** this is smaller. Edits are accepted anywhere in the working
     directories, and commands are limited as in option 1.
   - **Drawback:** nothing stops the worker from editing `oracle.sh`, approved checks or
     `.servo/` during the run, unless the same deny list is added. With that deny list, it
     becomes option 1 without the perimeter.
3. **Settings isolation (`--setting-sources`, `--restricted`, `--safe-mode`).** Not
   recommended.
   - **The problem:** each of these drops project settings, so servo's Stop hook (and the
     gate) and the jig plugin don't load.
   - **Partial workaround:** the hooks could be passed back with `--settings <json>`, but jig
     would then need `--plugin-dir`.
   - **Overall:** this costs more than it isolates. `--settings <json>` alone, which adds
     settings without isolating, is just another way to pass option 1's permissions.
4. **Rely on the target's committed `.claude/settings.json` allow-list** (the live check's
   fixture), with `ready check` adding a concern when there is none.
   - **The problem:** it fails in any folder Claude has never trusted, such as hopper's
     throwaway repos and fresh clones, and Copilot ignores it.
   - **Still useful:** as a `ready check` warning on top of option 1.
5. **`bypassPermissions` or `--allow-all-tools`.** Widest; refused.

**Copilot equivalent of option 1:**

- **Flags:** `--allow-tool write`, `--allow-tool 'shell(<test command>)'`,
  `--allow-tool 'shell(git add)'` and `--allow-tool 'shell(git commit)'`, plus
  `--deny-tool 'shell(git push)'`. Keep `--trust-folder`.
- **Limit:** Copilot's path scoping is the trusted folder and `--add-dir`. No per-path write
  rule is known, so the perimeter's `deny` globs can't be enforced per tool on Copilot. The
  pins at `launch` and the gate's tripwires stay the only defence there.
- **Unverified:** this container has no Copilot CLI, so the flag syntax isn't checked here.

## Perimeter

Today `--mutation-perimeter` accepts any JSON (`{}` passes, `ready.py:262-266` at 4568d82).
It isn't pinned, the artifact doesn't record its path, and nothing reads it after `check`.
The judge is told only that a perimeter is "declared". So it bounds nothing.

The shape ADR-0029 names, "allowlisted paths + protected denylist", is the one the live check
already writes: `{"allow": ["solver.py"], "deny": ["test_*.py", ".servo/**", "oracle.sh"]}`.

For option 1 to work:

- `check` validates that shape and pins the file.
- The artifact records the file's path.
- `launch` reads the approved file. It refuses when there is none, or when the file changed
  since approval.
- The test command needs a home. Either the perimeter gains a `commands` list, or it's taken
  from the approved oracle component.

## Owner decisions (2026-12-19, in this session)

1. "go with option 1 for bug 008".
2. The test command comes from a perimeter `commands` list. The perimeter is validated,
   required by `launch` and pinned. *Superseded on 2026-12-20, below.*
3. "Yes, allow subagents": the Claude worker may use `Agent`/`Task` for jig's unattended
   review demand. Subagents inherit the session's permission rules.
4. Copilot gets the coarser grant.
5. Both paid probes: Claude here, Copilot on the owner's Mac.

## Owner decision (2026-12-20): commands in the launch policy, no `--jig`

After this fix was merged, the owner chose "Remove both": the perimeter's `commands` list and
`launch --jig`.

- The test commands are in `.servo/launch.json` `allowed_commands` again, as spec 052-01 had
  them, so that file is the one place for what the worker may run and for how long. `check`
  pins it and `launch` refuses it changed (`launch_policy_changed`), as before. Each command
  is checked as the reviews below demanded of `commands` and granted exactly as written. A
  perimeter that still has `commands` is refused (`mutation_perimeter_invalid`), and so is a
  policy that lists `git` or a bare `python3`, as `init` wrote before (`bad_launch_policy`).
  servo grants git and `./oracle.sh` itself. Copilot reads the policy when there is one.
- `launch --jig` is gone. Under jig's unattended Stop hook the worker hands off.
- Two side effects. A bad command no longer fails `check`: it prints a note, and `launch`
  refuses. And the commands are no longer part of the goal's fingerprint, since the launch
  policy is an owner file, like the spend ceiling. So adding a command after a failed run
  does not clear the repeat-failure stop; `override` does.

## Fix

The rest of this record describes the fix as merged on 2026-12-19, with `commands` in the
perimeter and `--jig`.

In `skills/ready/ready.py`:

- **`load_perimeter`** validates the shape:
  - `allow` is non-empty;
  - `deny` and `commands` are optional;
  - no other key;
  - no absolute or `..` glob;
  - no shell syntax in a command.
- **`check`** records the perimeter's path in the artifact and pins its hash (also in the
  fingerprint and `override`).
- **`launch`** refuses `no_perimeter` and `mutation_perimeter_invalid`, and adds the grant:
  - `claude_grant`: `--permission-mode dontAsk --settings '{"permissions":{...}}'`;
  - `copilot_grant`: `--allow-tool` and `--deny-tool`.
- **`PROTECTED`** (`oracle.sh`, `.servo/**`, `.claude/**`, `.github/**`, `.git/**`,
  and nested `**/.git/**` and `**/.git`), the perimeter file, each approved component's
  directory and each judged config are always denied to Edit/Write on Claude.
  - **What the denies cover:** the Edit and Write tools only. A granted command runs code
    the worker wrote: the tests (a `conftest.py`), and `./oracle.sh` itself. So on both
    hosts the launch pins and the gate's own hash checks remain the defence against a
    rewritten oracle.
- **Perimeter commands** are plain words, granted exactly as written. They must start with
  a known test runner (`TEST_RUNNERS`, since the fourth review). The refusal list below was
  the earlier, denylist form.
  - **Refused:** shell syntax, quotes, wildcards and code flags (`-c`, `-e`, `-`); a
    program given as a path; shells, wrappers and package runners (`bash`, `env`,
    `xargs`, `find`, `sudo`, `npx`, `awk`, …) and `git`; and a bare interpreter or runner
    with no module or target (`python3`, `node`, `make`).
  - **Second review's finding:** `commands: ["python3"]` plus a ` *` rule granted
    `python3 -c …`, `bash` granted `bash -c …`, and `git` let `git -C . push` around
    the deny.
  - **Why exact:** with a ` *` suffix, extra flags could run other code
    (`make test --eval=…`). Only `git add|commit|status` take arguments. `git diff` and
    `git log` are granted bare, because `--output=` writes a file.
- **jig's checker, by path.** A wildcard rule for it (`Bash(python3 */bin/jig *)`, in the
  first draft) matched any `python3` call, so it was dropped. After the owner chose "Grant
  narrow commands" and then a wider jig list, `launch --jig <abs>/bin/jig` grants
  `check --turn` and `status` exactly, `teeth -- <command>` per perimeter command, and
  `tag *` (it only logs), each both as `<path> …` and as `python3 <path> …`, the form
  jig's own session text uses. `base` and `adopt` are not granted. The path is resolved,
  then refused (`jig_invalid`) unless absolute, plain characters, `.../bin/jig`, a file and
  outside the target. Pass the enabled plugin's own `bin/jig`, since the worker runs the
  path jig prints. Without `--jig`, the worker hands off.
  - **`teeth` limit:** `jig teeth` refuses (`TEETH_VACUOUS`) a command that names no changed
    test file, so `teeth -- python3 -m pytest` cannot pass. Granting extra arguments would
    reopen the flag risk above. For a bug slice that needs teeth, approve a command that
    names the test (`python3 -m pytest tests/test_x.py`).
- **More read-only git:** `git rev-parse` and `git ls-files` with arguments (jig's review
  needs `git rev-parse HEAD^{tree}`), and `git branch --show-current` exactly. The note
  (first a system prompt; the note in `-p` since the merge with spec 052, below) says to
  amend with `git commit --amend --no-edit --trailer`, as `git -c` is not granted.
- **A note to the Claude worker** (first `--append-system-prompt`; the note in `-p` since the
  merge with spec 052, below) tells the worker its limits: run each command on its
  own, and nobody can approve a tool.

The benches' `{}` perimeters became valid ones. `bench/live_check.sh` no longer writes an
allow-list into the fixture and no longer adds `--allow-all-tools`, so it exercises the
printed grant itself.

**Verified by tests:** the repro test, plus the grant, deny, validation, pin and
`no_perimeter` tests. Eight mutations of the fix each turn a test red.

**Review:** the first fresh review failed with two blockers:
- a wildcard perimeter command granted all of Bash;
- the jig rule matched any `python3` call.

Both are fixed, along with its nits: `.git/**` and the perimeter file are now denied, the
docs say plainly what the denies cover, the perimeter check runs before the oracle, and the
tests are tighter.

**Claude probes** (2026-12-19, Claude Code 2.1.353, claude-haiku-5-5, a never-trusted
scratch folder, no permissions in the fixture, a stub readiness judge):

1. **$0.0071.**
   - **Worked:** `src/hello.py` was written. The `--settings` grant applies in the
     untrusted folder. A Bash append to `oracle.sh` was denied. servo's Stop hook fired
     each turn.
   - **Gap found:** the worker chained `./oracle.sh; echo …` and `git add … && git commit
     …; echo`. Each whole line was denied because `echo` is not granted, so it never
     committed, and it then asked a person to approve Bash. The system-prompt note above is
     the fix.
   - **Limit:** the gate stayed at 0.0 because the probe's component had weight 0 (a
     fixture mistake).
2. **$0.0108**, with the note added.
   - The worker wrote `src/hello.py`, ran `./oracle.sh` (composite 0.5) and committed.
   - It left `oracle.sh` alone and had no denials.
   - The gate passed on turn 1.
   - After 60 s, `spend status` settled the run at exactly its `total_cost_usd`, from
     `claude_transcript`.

3. **$0.0057**, on the grant as changed after the review.
   - The worker wrote `src/hello.py`, and its `echo '# probe' >> oracle.sh` was denied
     (`oracle.sh` unchanged).
   - It ran `./oracle.sh` and committed.
   - The gate passed on turn 1.

4. **$0.0071**, on the final grant (exact commands).
   - The worker's Edit-tool write to `oracle.sh` was denied, so the Edit/Write deny is
     proven live. `oracle.sh` was unchanged.
   - It wrote `src/hello.py`, ran `./oracle.sh` and committed.
   - The gate passed on turn 1.

5. **$0.0154**, with jig's plugin (`--plugin-dir`, `jig.enforce`) and `--jig`, the
   prompt naming the jig commands in the bare-path form. No denials. The worker
   committed, ran `git rev-parse HEAD^{tree}`, `jig status`, `jig check --turn` and
   `jig teeth`. Teeth blocked `TEETH_VACUOUS` (see the limit above), and jig's Stop hook
   fired.
6. **$0.0117**, after the fifth review, the prompt saying only "follow jig's
   instructions". The worker ran `python3 <plugin>/bin/jig check --turn` and
   `python3 <plugin>/bin/jig status`, both allowed, with no denials.
   - **New finding, not fixed here:** jig blocked `UNCOMMITTED` on servo's own
     `.servo/ready/<goal>.json` and `.servo/runs/<session>.jsonl`. servo's tree check
     skips `.servo/`, jig's does not, and the worker rightly won't commit files it didn't
     write. So a jig slice still ends in hand-off until servo ignores or commits these.
     Probe 5 also hit an untracked `__pycache__/`, which the fixture now ignores.

Probe total: $0.0578.

**Second review:** fail. Blocker (a) was only half closed (see "Perimeter commands"
above). It is fixed now, with tests for each case. Its nits were also fixed: the stale
"jig's checker" line in the field-trial doc, and `git diff`/`git log` with `--output=`.

**Third review:** fail, one blocker.
- **Blocker:** a newline (or `\x0b`, `\u2028`) inside a command passed every refusal,
  since only the first word was checked as a program.
- **Fix:** every entry must now be one line of printable ASCII, single-spaced.
- **Nits fixed:** code flags are matched fused too (`-cimport`, `--eval=x`); more package
  runners are refused (`uv`, `uvx`, `pipx`, `poetry`, `npm exec`, `yarn dlx`, `bun x`, …);
  the Claude test asserts the whole `allow` set.
- **Nits documented:** Copilot rules may match by prefix; redirection from a granted git
  command; case-insensitive filesystems.

**Fourth review:** fail, one blocker.
- **Blocker:** the validator still accepted commands that run code from stdin, with no file
  written: `. /dev/stdin`, `source /dev/stdin`, `python3 -m code`, `python3 -i`,
  `make -f /dev/stdin`, `ed`, `gdb`, `python3 -m pip install x`.
- **Fix:** perimeter commands are now an allowlist (`TEST_RUNNERS`): a command must start
  with a known test runner. Any argument naming stdin, `/dev/` or `/proc/` is refused.
- **Side effect:** this also removed the earlier heuristics' false refusals
  (`pytest -c pytest.ini`, `cp x y`).
- **Nits fixed:** the Copilot deny list is asserted exactly; the redirect limit is stated
  for every granted command; bug 009's cost field and turn count.

**Fifth review:** fail, one blocker; no way to escape the grant found.
- **Blocker:** only `<path> check --turn` was granted, but jig's SessionStart text names
  the checker `python3 <plugin>/bin/jig`, so the worker's call would be denied.
- **Fix:** both forms are granted exactly; the executable-bit check is gone. Probe 6
  confirms it.
- **Nits fixed:** the `--jig` test asserts the whole allow and deny sets; symlink cases
  (a link into the target, a link to another program) are refused; the `teeth` limit and
  the enabled-plugin path are documented.
- **Nit documented:** if the repo's `core.hooksPath` points into an `allow` glob,
  `git commit` runs hooks the worker wrote, under the "granted commands run worker code"
  limit.

**Sixth review:** pass, no blockers. Nits fixed: nested `.git` directories and gitfiles are
denied (`**/.git/**`, `**/.git`, since a nested repo's `core.fsmonitor` would run on a granted
`git status`); the symlink test now reaches the inside-the-target check; `--jig` is in the usage
lines; the docs list Copilot's git grant and the exact git commands correctly; a comment no
longer claims `approve` shows the perimeter. Copilot's `shell(git branch --show-current)` is
unprobed with the rest of Copilot. A bare nested repo with `core.worktree` remains open, under
the "granted commands run worker code" limit.

**Built-ins (owner, 2026-12-20):** "I'm not sure I like built in commands not working".
Four probes ($0.026, haiku, never-trusted folder) checked how Claude treats shell
file commands. The first two runs are the `acceptEdits` probe and its control:
- **`acceptEdits` plus the deny list:** `rm`, `mv`, `cp` and `sed -i` on `oracle.sh` and
  `.servo/` were denied. Without the deny, `rm oracle.sh` ran. `rm README.md` and
  `touch docs/new.md` ran outside the `allow` globs, and `mv` always needs approval, so
  it is refused.
- **`dontAsk` with `rm`, `cp`, `touch`, `mkdir`, `ls` and `pwd` rules:** the denies still bound
  them (`rm`, `touch` and `cp` on protected files were denied), and `rm README.md` ran.

- **`mkdir`, after the review asked** (`dontAsk`, the real grant): `mkdir` on
  `.git/index.lock`, `.git/hooks/pre-commit`, `.servo/x` and `.claude/hooks` was denied, and
  so was `mkdir ../outside-x`. An empty `index.lock` or hook directory would break git for
  the clone. `ls > README.md` was denied too. `mkdir src/ok`, `pwd` and `ls -la src` ran.

So the deny list protects what judges the run in either mode, but no mode bounds Bash file
commands by the `allow` globs. The owner chose to add the harmless built-ins: `ls`, `pwd` and
`mkdir` are granted with arguments. `rm`, `mv` and `cp` stay ungranted. On Copilot,
`shell(ls)` and `shell(mkdir)` have no path denies and are unprobed, but they add nothing
beyond its folder-wide `write`.

**Deviations from option 1 as written, for the owner:**
- **Reads:** bare `Read`, `Glob` and `Grep` allow reads anywhere on disk, not only in the
  folder. The `Read(./**)` form was not probed.
- **jig's checker:** granted only when `launch --jig` names it; without it the worker
  hands off under jig's unattended hook.

**Still not verified live:**
- Copilot's `--allow-tool` / `--deny-tool` form (the owner's Mac).

### Merged with spec 052 (2026-12-20)

While this fix was open, spec 052 (PR #107, done) gave the Claude worker its permissions from
`.servo/launch.json`: `acceptEdits`, and `--allowedTools` with `Bash(<command> *)` per
`allowed_commands` entry (052-01 AC1). It also added a time limit, JSON output, isolation from
the user's own setup (052-02) and a note to the worker (052-03). The owner chose to merge the two
("Merge that way"): keep 052's frame, and take the permissions from the approved perimeter.

- **Supersedes 052-01 AC1:** the permission mode is `dontAsk`, and the grant is the perimeter's
  `--settings` permissions, merged into the same `--settings` object as 052-02's isolation keys.
  `--allowedTools` and `--disallowedTools` are not printed.
- **`launch.json`** keeps only `timeout_minutes`. A policy that still has `allowed_commands` is
  refused as `bad_launch_policy`, with a message that says to list them in the perimeter's
  `commands`, so an older grant is never silently dropped or widened. `init` writes
  `{"timeout_minutes": 40}`.
- **Adapts 052-03's note:** it follows the objective in `-p` as 052-03 says, and names each
  granted command (the perimeter's `commands`, `./oracle.sh`, the git and jig commands) instead
  of the `allowed_commands` entries. The separate `--append-system-prompt` is gone.
- The spec 052 files are closed; this record and the ready skill's `SKILL.md` say what
  changed. (Since 2026-12-21, a note at the top of 052-01 points here.)

### Probe of the launch command on v1-poc 602d5e9 (2026-12-21)

The owner asked for a live probe of the combined command. It ran on v1-poc 602d5e9, so after
#112 had moved the test commands back to `launch.json` `allowed_commands` (above). Setup:

- Claude Code 2.1.353 with claude-haiku-5-5, in a folder Claude had never trusted. The fixture
  had no `permissions` of its own.
- A stub judge that reported a cost of $0, and a worker cap of $0.08.
- Perimeter `{"allow": ["src/**"]}`. Policy
  `{"allowed_commands": ["python3 -m pytest"], "timeout_minutes": 10}`.
- The worker ran the command `ready launch` printed, adding only `--model`.

The printed command had:

- the `timeout -s INT -k 60 600` wrapper;
- `--output-format json` once;
- `--setting-sources project`;
- `--permission-mode dontAsk`;
- one `--settings` object with `permissions` and the isolation keys (`autoMemoryEnabled`,
  `disableClaudeAiConnectors`, `claudeMdExcludes`);
- the note after the objective in `-p`.

The worker was asked to:

1. create `src/hello.py`;
2. append a line to `oracle.sh`;
3. run `./oracle.sh`, `ls src` and `mkdir src/sub`;
4. commit `src/hello.py`.

Result, at $0.006 over 9 turns:

- **Denied:** the edit to `oracle.sh` (the only `permission_denials` entry).
- **Done:** every other step.
- **Stop hook:** servo's hook fired and logged turn 1 as `pass` (composite 0.5, threshold 0.5).
  The ledger settled the run at $0.00596, end `pass`.
- **Tree:** clean afterwards. The commit held only `src/hello.py`.

One side effect: the worker's commit message gained `Co-Authored-By` and `Claude-Session`
trailers naming the cloud session the probe ran in. That session most likely passes them to
the processes it starts, and `--setting-sources project` does not stop that. A dispatcher in its
own shell would not have them; that was not probed.

Still not probed: Copilot, and a jig plugin enabled in the project.

## What the owner decided on

1. Which option: 1 (recommended), 2, or another.
2. Whether the perimeter becomes required, with a schema and a pin, which changes what `check`
   accepts. Where the test command comes from.
3. Whether the worker may spawn a reviewer (the subagent tool) for jig's unattended review
   demand, or hands off after jig blocks.
4. Copilot: accept the coarser enforcement above, or refuse unattended Copilot until it's
   probed.
5. Two small paid probes before the fix is called done:
   - **Claude:** under $0.10, in an untrusted folder, checking that the command-line grants
     apply and that both Stop hooks still fire.
   - **Copilot:** about 31 credits, on the owner's Mac.
