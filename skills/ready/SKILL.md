---
name: servo-v1:ready
description: |
  Decide whether an unattended run may start, then launch it under the host's
  own spend cap. One fail-closed, three-state verdict (ready, needs_tightening,
  unsafe_for_autonomy) over deterministic prerequisites plus a one-shot judged
  review of the objective. Servo owns no run loop: continuation is the Stop
  hook's job and the cap is the host's.

  Fire this skill when the user wants to:

    - "is this goal safe to run unattended?"
    - "launch the run" / "start it with a budget"
    - "why was my launch refused?"

  Do not use for: setting up the oracle (use `/servo-v1:init`), running the gate
  (use `/servo-v1:quality-gate`), or authoring oracle components (use `/servo-v1:spec-oracle`).
---

# servo-v1:ready

Two commands, both in `ready.py`.

## `check` — the verdict

```
python3 skills/ready/ready.py check --target T --goal G --prompt "<objective>" \
  [--budget-usd B | --credits C] [--mutation-perimeter F] [--host H]
```

Writes `.servo/ready/G.json` with `approval_status: proposed`. Exit `0` ready,
`1` needs_tightening, `2` unsafe_for_autonomy or a missing prerequisite. `init` makes git
ignore this file, so a new worktree or clone does not have it: run `check` and `approve`
where the run will start, or commit the approved file with `git add -f`.

The brief is `--prompt`, `--brief-file`, `.servo/goals/G.md`, or a jig v3 slice:
`--slice docs/specs/NNN-name/slice-MM-x.md` (`--goal` defaults to `NNN-MM`). The slice
must say `status: ready`; its body becomes the objective, prefixed with its id, the advice to
follow jig's `build` skill and the `Jig-Spec: NNN-MM` trailer to commit with, and its hash is
pinned. servo reads the file only; it never imports jig. A Claude worker has the skill only if
the project's `.claude/settings.json` enables the jig plugin.

Deterministic checks: executable `oracle.sh`, at least one approved
component (a spec-oracle that `oracle.sh` runs, whose `checks.json` was approved with
`oracle_overlay.py approve`; its hash is pinned), a finite cap, a clean git tree (tracked files), a valid mutation
perimeter, and an `oracle.sh` that runs, prints a score (else `oracle_unscored`: it broke)
and does not pass yet (`oracle_already_passes`: the gate would accept the first stop with
nothing done). An oracle refused here skips the paid judge. Judged check: one fresh `claude -p` call (no tools, run from a temp
dir outside the target) scores precision, scope, stop conditions, safety surface and
contradiction. The judge is given the deterministic context (approved components as
the stop condition, cap, perimeter, `--host`) and judges the objective given it, so a
short goal whose stop condition is the oracle is not penalized. A missing, failed or
malformed judge reply is a concern, never `ready` (ADR-0029). Tests override the
binary with `SERVO_READY_CLAUDE_BIN`. `check` prints what the call cost and records it in the
run ledger, so it counts towards the ceiling. The call is capped at $1; a cost the host did
not report counts as that $1 until `spend record` settles it.

The mutation perimeter is a JSON object (bug 008). `allow` is a non-empty list of
path globs, relative to the target, that the run may edit. `deny` is an optional list of
globs it may never edit. What it may run is in the launch policy ("What a worker may run",
below). These are refused as `mutation_perimeter_invalid`:
- `commands` (since 2026-12-20 they go in `.servo/launch.json`), and any other key;
- an absolute, `~` or `..` glob;
- an entry that is not one line of printable ASCII, single-spaced (a newline would start
  a second rule no check sees).

`check` records the perimeter in the artifact and pins its hash, so editing it after
approval refuses the launch (`frozen_hash_mismatch`). The hash is part of the goal's
fingerprint, so a changed perimeter counts as new evidence for the repeat-failure stop.

A human then runs `ready.py approve --target T --goal G`. Nothing auto-approves.

## `launch` — one capped command

```
python3 skills/ready/ready.py launch --target T --goal G --host claude|copilot|codex \
  [--budget-usd B] [--credits C]
```

Prints exactly one host command (exit `0`) or a named refusal on stderr (exit `2`).
The command grants the worker its tools: edits from the approved perimeter, commands from
the launch policy (`.servo/launch.json`, below). A headless worker
with no granted tools can do nothing, and a folder's own settings are ignored where the
host does not trust it.

- **Claude:** `--permission-mode dontAsk` plus `--settings` with `permissions`, so
  nothing prompts and any tool call not allowed is denied.
  - **Allowed:** `Edit`/`Write` on the `allow` globs; `Read`, `Glob`, `Grep`;
    subagents (`Agent`/`Task`, for jig's unattended review); the launch policy's
    `allowed_commands` and `./oracle.sh`, exactly; `git add|commit|status|rev-parse|ls-files`
    with arguments; and `git diff`, `git log` and `git branch --show-current` exactly
    (`--output=` would write a file); and `ls`, `pwd` and `mkdir`; and
    `python3 -I .servo/ledger.py` exactly, which prints the time left ("Time left", below).
    `rm`, `mv` and `cp` are
    not granted. A probe (2026-12-20) showed the Edit/Write denies bind them, but the
    `allow` globs do not bound them. `Read`, `Glob` and `Grep` are not limited to the
    folder.
  - **Denied:** `Edit`/`Write` on the `deny` globs, `oracle.sh`, `.servo/**`,
    `.claude/**`, `.github/**`, `.git/**` (nested ones too), the perimeter file, each approved component's
    directory and each judged config; and `git push`.
  - The denies bind the Edit and Write tools only. A granted command (the tests,
    `./oracle.sh`) runs code the worker wrote. So, as on Copilot, the Stop hook's comparison
    with the approved hashes is the defence against a rewritten oracle (see "Approved files
    during the run").
  - In a folder Claude trusts, `permissions.allow` in the project's `.claude/settings.json`
    adds to the printed rules. `launch` refuses one that allows edits or every command
    (`project_allows_edits`), as it would widen the perimeter. Rules for single commands stay
    in force.
  - jig's checker only when the launch policy names it (`jig`, below; bug 016), else under
    jig's unattended Stop hook the worker hands off.
    If `core.hooksPath` points into an `allow` glob, `git commit` runs hooks the worker
    wrote.
  - A note after the approved objective in `-p` (spec 052-03) tells the worker these
    limits, names each granted command, and says that nobody can approve a tool. The
    artifact's objective and the goal's fingerprint do not change.
  - The grant applies in a folder Claude has never trusted, and project settings, so
    servo's Stop hook, still load (probe, 2026-12-19). jig's plugin loaded with
    `--plugin-dir` fired its Stop hook there too (probes 5-6); a project-enabled one was
    not probed.
- **Copilot (CLI 1.0.107 or later; bug 020):** in a `-p` run, what no rule allows is denied.
  - **Allowed:** `--allow-tool 'write(<path>)'` for each `allow` glob; `shell(<command>)` for
    `./oracle.sh`, the test commands that Copilot can match (bug 021, below), `git add`, `commit`,
    `status`, `rev-parse` and `ls-files`, `ls`, `pwd` and `mkdir`. Each allows any arguments. No
    rule is given for `git diff` and `git log` (`--output=` writes a file), or for jig (bug 022).
  - **Denied:** `--deny-tool 'write(<path>)'` for the `deny` globs and the same protected files
    as on Claude, any path with `..` in it, and `shell(git push)`.
  - Each path is absolute, under the target's real path, since Copilot matches a relative one in
    any folder.
  - **The printed command also works in another worktree of the clone, as hopper starts it (bug
    025).** It begins with `ready.py start … --`, which makes the rules and the record of the files
    for the worktree it is started in, and then becomes Copilot. The worktree may be at another
    commit, but must hold what was approved, with its tracked files clean. Else `start` refuses with the reason
    that `launch` would give, or `wrong_folder` (not the target, nor the same folder in a worktree
    of its clone), `approval_changed`, `no_copilot` or `cannot_start`. That costs nothing and gives the
    reservation back, unless the ledger cannot be written. **A printed command starts once,** in any folder; after that, also after a
    refusal, it is refused (`run_over`): run `launch` again. Do not run `start` yourself.
  - `allow` is never wider than written: `README.md` is the target's own (Claude also matches it
    in subfolders), and a folder needs `src/**` or `src/`; plain `src` is refused. A `deny` covers what it covers on
    Claude: a name without a slash at any depth, and a folder with what is in it. One with a slash,
    also `./x`, starts at the target. Braces are literal.
  - A glob that no Copilot rule says exactly is refused (`copilot_path_rule`), as is a target
    folder with a parenthesis or backslash in its path:
    - a backslash, which Copilot reads as a separator. For a folder named `[id]`, write `[[]id]`;
    - a parenthesis in `allow`: write `?`, as in `app/?group?/**`. In a deny, servo does that;
    - `[` together with a parenthesis or a brace;
    - in a deny, a `**` that is only part of a folder's name (`a/b**/c`);
    - three or more `*` together, a range followed by `-` (`[a-c-e]`), or one that runs
      backwards (`[a-Z]`; write `[a-zA-Z]`), or a named class (`[[:digit:]]`);
    - an `allow` with `//` or a `.` folder (`./src/**`);
    - an `allow` that ends in `**/`: write `src/*/**` for what is in the subfolders of `src`, or
      `src/**` for everything in it.
  - An older Copilot, or one whose version cannot be read, is refused (`copilot_version`): it
    could read a glob as a plain name, and deny nothing. `launch` asks `copilot --version`, so
    run it where the command will run. Tests override the binary with `SERVO_READY_COPILOT_BIN`.
  - The command sets `COPILOT_ALLOW_ALL` and `COPILOT_ASSISTED_APPROVAL` to `false`: either, set
    in the caller's environment, could approve what no rule allows.
  - **The worker has a Copilot home of its own (bug 023),** since Copilot has no flag that leaves
    out your skills or instructions. The command sets `COPILOT_HOME` to
    `~/.local/state/servo-v1/copilot` (under `$XDG_STATE_HOME` when that is set), or to
    `SERVO_READY_COPILOT_HOME`, and turns off the built-in MCP servers. The worker gets the
    project's own instructions, skills, hooks and MCP servers, and none of yours. Set the home up
    once; servo never copies a sign-in:
    ```bash
    H=~/.local/state/servo-v1/copilot; mkdir -p "$H"
    COPILOT_HOME="$H" copilot login
    COPILOT_HOME="$H" copilot plugin marketplace add <source>            # each plugin that the
    COPILOT_HOME="$H" copilot plugin install <plugin>@<marketplace>      # project enables
    ```
  - `launch` refuses (`copilot_home`), and `check` notes it, when that home:
    - is your own `~/.copilot`, is in the target, or does not exist;
    - has no sign-in, unless `COPILOT_GITHUB_TOKEN`, `GH_TOKEN` or `GITHUB_TOKEN` is set: Copilot
      would then use the account active in `gh`, which may be another one;
    - has instructions, skills, agents, hooks, extensions, MCP or language servers, or model
      providers of your own (Copilot's credit cap may not count their use);
    - has a setting other than plugins, the model and a few harmless ones, or an approval you saved
      there ("don't ask again", in `permissions-config.json`), which would allow its command in
      every run;
    - lacks a plugin that the project's `enabledPlugins` turns on, whose hooks would then not run,
      or has one on that the project does not name. Projects with different plugins need a home
      each. A jig slice in a project that does not enable jig's plugin runs without jig's hooks.

    It refuses too when the target has a `settings.local.json` of yours with plugins, hooks or
    skill folders, or project settings with `disableAllHooks`.
  - A note after the objective tells the worker these limits, as on Claude.
  - Limits: the rules bind the edit tools and a command's own redirection (`ls > f` is denied),
    not what a granted command writes.
  - **Moves (bug 024).** When a patch (`apply_patch`, the only edit tool of some GPT and Codex
    models) moves a file, Copilot checks only where the file goes, so a worker could take a failing
    test out of its place. Two things guard against that:
    - `.servo/patch-hook.sh`, a `preToolUse` hook, refuses a patch that moves a file or that it
      cannot read. In a session that `launch` did not start it does nothing;
    - the Stop hook records no `pass` when a file outside `allow` changed or is gone since
      `launch`, in the folder or in a commit, or when a ledger line from before the run or its launch
      changed. It holds also when the first hook times out, which lets a patch through.

    `launch` refuses unless the hook entries are the ones that `init` writes (only the time may
    differ) and the scripts are this servo's (`copilot_hooks`, `stale_stop_hook`), and says what to
    write. It also refuses when the oracle rewrites a tracked file outside `allow`
    (`oracle_changes_files`). New files, and what git ignores, do not count. **A test command that
    rewrites any other file outside `allow` that was there at launch keeps the run from passing.**
    On Claude no edit tool moves a file, and there is no such check.
  - `mkdir` may make a folder that a deny names. An `allow` glob
    covers a link inside it that points elsewhere, unless a deny covers where it points.
  - The `write` rules were checked on Copilot's own permission check (1.0.120-2, 1.0.128 and
    1.0.129, macOS) without a model, not yet in a real run.
- **Limits on both hosts:** if Claude's matcher ignores output redirection, any granted
  command (a test runner, `./oracle.sh`, a git command) may write its own output to a
  file there. On a case-insensitive filesystem (default macOS), whether Claude's deny
  `Edit(oracle.sh)` also covers `Oracle.sh` was not probed; Copilot's does.
  A program a granted interpreter runs (`python3 src/x.py`) is code the worker can write,
  like a `conftest.py`. The Stop hook notices when one of these changes an approved file that
  decides the score, and nothing else.

Refusals: no oracle, an approval with no perimeter (`no_perimeter`, e.g. one from
before bug 008), an invalid perimeter, a missing approved component, an unapproved ready artifact,
a dirty tree, a frozen-hash mismatch on `oracle.sh` or a judged component, no
cap (Copilot needs `--credits` of at least 30 plus the 1.005 soft-cap overrun),
an oracle slower than the limit the Stop hook gives it, a registered hook timeout too short
for that limit (`hook_timeout_too_short`), hook files from an older servo
(`stale_stop_hook`), an oracle that no longer works or already passes (`launch` runs it once
more; a judged component makes its model calls again), `--bg`, Codex (unless
`--allow-codex`), `spend_ceiling_exhausted`, `spend_ceiling_changed`, `bad_spend_ceiling`
and `repeat_failure`. For Claude also `no_launch_policy`, `project_allows_edits`,
`no_timeout_command` and `jig_changed`; for Copilot `copilot_version`, `copilot_path_rule`,
`copilot_command`, `copilot_home`, `copilot_hooks`, `oracle_changes_files`, `no_file_list` and
`no_usage_folder` (the folder of its usage file, which `launch` makes, cannot be made); `bad_launch_policy` for Claude and Copilot; `launch_policy_changed` for
every host (see "What a worker may run").

Claude: `env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=<id> SERVO_APPROVED_PINS=<hashes> timeout …
claude -p … --max-budget-usd B …`.
Copilot: the same `env` prefix with more settings (above), then `python ready.py start … -- copilot -p …
--autopilot --max-autopilot-continues N
--max-ai-credits C --usage-output-file <ledger dir>/usage/<id>.json`. Any plugin's
Stop hook can read `PEGBOARD_UNATTENDED=1` to know no human is attending (the names
are a proposal, kept in `ledger.py`). The Stop hook (`.servo/stop-hook.sh`) is the
only continuation driver, and it gates only runs carrying that signal: in a session a
person is attending it runs nothing and allows the stop.

**What a worker may run.** The printed command is complete: run it exactly as printed.
The owner commits `.servo/launch.json` (`init` writes one with only the time limit if there
is none) and adds the project's test commands:

```json
{"allowed_commands": ["python3 -m pytest"], "timeout_minutes": 40}
```

- *Commands:* each one is granted as written: exactly on Claude, with no extra arguments
  since extra flags could run other code (`make test --eval=…`), so list each variant it
  needs; on Copilot see the next point. It must be
  plain words that start with a known test runner (`TEST_RUNNERS` in `ready.py`: `pytest`,
  `python3 -m pytest`, `npm test`, `go test`, `cargo test`, `make test`, …), an allowlist,
  since a list of refused programs kept missing ones that run code from stdin
  (`. /dev/stdin`, `python3 -m code`): no shell syntax, quotes, wildcards, stdin or `/dev/`
  and `/proc/` paths. A bad command is noted by `check` and refused by `launch`. `check` also
  notes a policy that names no command: the worker can then run the tests only through
  `./oracle.sh`. servo grants `./oracle.sh` and git itself, so a policy naming `git` or a bare
  `python3`, as `init` wrote before 2026-12-20, is refused (`bad_launch_policy`). Claude
  needs the file; Copilot reads it when there is one and needs no `timeout_minutes`; Codex
  is granted no command. `check` pins it.
- *Commands on Copilot (bug 021):* Copilot compares a rule with a command's name, or with that and
  one subcommand of the tools it knows. So it can be granted only `pytest`, `py.test`, `jest`,
  `vitest`, `rspec`, `ctest`, and the `test` of `npm`, `yarn`, `pnpm`, `go`, `cargo`, `mvn`,
  `gradle`, `dotnet`, `swift` and `mix`, each with any arguments. Any other command in the policy is
  refused (`copilot_command`) with what to write instead, unless that is in the policy too: for a
  target used on both hosts, list `python3 -m pytest` for Claude and `pytest` for Copilot.
  (`python3 -m pytest` also puts the folder on Python's path; for `pytest`, set `pythonpath` in
  pytest's configuration.) `make test`, `bun test` and `python3 -m unittest` have no such form: a
  Copilot worker runs those tests with `./oracle.sh`. servo never grants a bare `python3` or `make`,
  which would allow any code.
- *jig:* optional, for a target that enables jig. `"jig": "installed"` grants jig's checker (bugs
  016, 022) from the plugin that Claude has installed, so a repository shared between machines can
  commit it; `"jig": "/abs/path/to/jig/plugin/bin/jig"` names one yourself. For `installed`, servo
  runs `claude plugin list --json` in the target. It takes the jig plugin that the project's
  `.claude/settings.json` enables, installed for the user or for this very folder. None, or two
  different ones, is refused (`bad_launch_policy`). `check` pins the path it found, and `launch`
  refuses another (`jig_changed`), so after a jig update run `check` and `approve` again.
  It is granted as the path and as `python3 <path>`: `check --turn` and
  `status` exactly, `tag` with arguments, and `teeth -- <command>` for each `allowed_commands`
  entry, exactly. Never `base` or `adopt`, which move what jig compares against. On Copilot
  none is granted: a rule for one jig command never matches, and one for the path alone would
  allow `jig base`. There, when the goal is a jig slice or the policy names jig, the worker is told
  to go on without jig's commands. The worker reads its tree with the
  granted `git rev-parse` and amends trailers with `git -c trailer.ifexists=replace commit
  --amend --no-edit --trailer`, the form jig's `review` skill uses, so a second review replaces
  the stale `Jig-Review` line (bug 017); the note says so. On Claude that one `-c` is granted,
  with arguments, and no other: settings such as `core.fsmonitor` run a command. The path must be
  absolute, plain characters (no spaces or shell syntax), name `jig` in a `bin/` folder (after
  links are followed), exist, and lie outside the target, where the worker could rewrite it;
  otherwise `bad_launch_policy`. Without it, nothing of jig's is granted. Limits:
  - The rules are exact, not what jig then runs: `check --turn` runs the command a commit's
    `Jig-Teeth` trailer names, outside the host's permissions, as jig's Stop hook does on
    every stop. Naming `jig` trusts jig's trailer-driven commands, like a granted test runner
    trusts the tests the worker writes.
  - `teeth` passes only when its command names the changed test file (else
    `TEETH_VACUOUS`). On Claude the rule is exact, so a worker fixing a bug (jig's `fix`)
    can prove teeth only if `allowed_commands` lists that exact variant. A
    spec slice needs a review, not teeth.
  - Copilot is not granted the `git -c` form either: its rules cannot name one setting. A
    Copilot worker amends without `-c`.
  - To let the worker mark its slice `done`, add the slice's file to the perimeter's `allow`.
  - `check` pins the path of the checker, after links are followed, not what is in the file:
    jig replaced in the same place after approval is not caught. If you name a path yourself,
    name the plugin's own `bin/jig`, the one the host loads: jig's session text names that path,
    and a different one is not granted. `installed` does that for you.
- *Permissions:* edits are the approved mutation perimeter's grant, above (bug 008). It
  supersedes spec 052-01's `acceptEdits`. A perimeter that names `commands` is refused.
- *Time limit:* after `timeout_minutes` (a week at most) the run is interrupted, and killed 60 seconds later if
  it is still there. The exit code is 124 for an interrupted run and 137 for a killed one. It
  needs `timeout` or `gtimeout` (GNU coreutils). stdout is one JSON object
  (`--output-format json`) with `total_cost_usd`.
  The note after the objective tells the worker this limit, what happens then, and how long the
  final check may take (`gate_timeout_seconds`, below). It asks for commits of work that passes
  its tests along the way, and says not to stop early because of the limit (spec 053). The
  approved objective and the fingerprint do not change.
- *Time left:* `python3 -I .servo/ledger.py`, granted exactly, prints one line for a Claude worker:
  `10 minutes left`, whole minutes rounded down, or seconds below one minute. When the Stop hook
  blocks, its reason ends with the same words; what it decides does not depend on them.
  - Nothing is stored. The command asks `ps` for the `timeout` that it runs under, whose words
    hold the limit, and for how long the `claude` below it has been running. So the time counts
    from when the printed command starts, two runs never mix, and what a worker writes in the
    target cannot move the limit: `timeout` alone enforces it.
  - Without `ps`, or where a sandbox hides the parent processes, the command prints
    `The time left is unknown` and exits 0, and the Stop hook leaves the time out.
  - The command is in the target's own `ledger.py`. A target whose copy is from an older servo
    still launches: the worker is told its limit, but is given no such command. To add it, copy the
    plugin's `skills/ready/ledger.py` and `templates/stop-hook.sh` over the copies in `.servo/`,
    commit, then run `check` and `approve` again.
- *Dispatchers:* the printed command spans several lines, because the objective does. Give all
  of stdout to a shell. To stop a run early, send TERM or INT, never KILL: `timeout` cannot
  pass KILL on, so Claude would keep running, with no time limit.
- *Isolation:* the worker loads the project's settings, plugins and instructions, and none of
  the user's: no personal plugins, MCP servers, claude.ai connectors, auto-memory, `CLAUDE.md`
  or rules. `--strict-mcp-config` also leaves out MCP servers from the project's `.mcp.json` and
  its plugins. So enable a plugin the worker needs in the project's `.claude/settings.json`.
  Settings kept only in the user's own file do not reach it, such as a cloud provider's
  credentials: put those in the environment of the dispatcher.
- *Approval:* the file is pinned at `check`. Adding, changing or removing it afterwards
  refuses `launch_policy_changed` until `check` and `approve` run again. It is not new
  evidence for the repeat-failure stop.

**Approved files during the run** (bug 012). Edit rules cannot stop a script that the worker may
run from changing a file. So `launch` puts the approved state (a hash, and where a link leads) of
these files in the worker's environment (`SERVO_APPROVED_PINS`):

- `oracle.sh`, the approved `checks.json` files, judged configs, `install.json` and
  `required-policy.json`;
- every file in `.servo/` and in each approved component's folder, at any depth, that is not
  plain data such as `.json`, `.md` or an image: servo's gate, ledger and Stop hook, the check
  engine, the judge and its setup scripts. `package.json` counts. Run output, dotfiles,
  `node_modules` and `venv` are left out;
- `.claude/settings.json` and `.github/hooks/servo-stop.json`, which register the Stop hook.

The Stop hook compares them before and after it runs the gate. If one differs, committed or not,
it blocks the stop, names the file and does not score the run; putting the approved content back
clears it. A listed file that was missing at approval, or new code in one of those folders,
counts too, since a check could load it in place of another. So does a folder there that cannot
be listed. The hook also deletes `__pycache__` in
those folders, since cached bytecode can be forged. The plateau and turn brakes still end the run, and it is never recorded as
`pass`. A run without these hashes is not either: it ends as `env_error` with
`"unapproved": true`.

This is no sandbox. It does not cover:

- a script that rewrites `.servo/stop-hook.sh`, which does the comparing, or the host settings so
  that another hook or another `python3` runs, or that writes to the run log or the run ledger
  itself;
- variables that such a script leaves behind: on Claude, one that sets `env` in
  `.claude/settings.json`, such as `THRESHOLD` or `PATH`, and then puts the file back still
  changes the environment the gate runs in;
- installed dependencies inside the target, such as `node_modules` or a virtualenv;
- code that the oracle runs, such as the project's tests, when it changes a file and puts it
  back, or fakes its own result or a later check's. The same goes for a process that the worker leaves running;
- weaker tests or test settings, and scripts or data in the project that an approved check runs
  or reads. They are the worker's to change unless `deny` lists them (on Claude). The gate does
  compare a required check's `evaluator_artifacts`;
- files outside the target, such as the plugin's check engine and scripts of your own that
  `oracle.sh` calls;
- what a judge loads by itself from the target: its `claude` may read a `CLAUDE.md`, and for a
  visual judge the root `package.json` can swap Playwright. On Claude, list both in the perimeter's
  `deny`, which stops the edit tools;
- what lies in a folder that was already a link at approval. Where the link leads is compared,
  its contents are not.

CI cannot check it. The `servo-gate` job runs the branch's own `oracle.sh` and gate, and knows no
approval, so a weakened oracle passes there. Have a person review changes to `oracle.sh`,
`.servo/`, `.github/` and the approved checks, for example with CODEOWNERS.

The `servo-gate` job also leaves out the spec-oracles of slices marked `draft` or `ready` (bug
018), so a pull request that adds the oracle of a `ready` slice is not red by design. Its log
names each spec-oracle left out. CI reads the status the pull request gives: a worker that builds
its slice but leaves it `ready`, or a pull request that moves a `done` slice back, passes there
without those checks. Review the `status:` lines a pull request changes in the slices' spec
files, as well as the paths above, and check that a worker's pull request marks its slice `done`.
The Stop hook scores every component.

**Gate time limit.** The Stop hook gives each gate run 25 seconds, or what the repo sets as
`"gate_timeout_seconds"` in `.servo/install.json` (`SERVO_GATE_TIMEOUT` overrides both; after a
change there, run `check` and `approve` again). A
gate that runs out of time blocks the stop, like a failing score, and the plateau and turn
brakes still end the run. Any other environment error still allows the stop. The host's
own hook timeout must be at least 10 seconds longer, or its cut-off would let the run stop
unchecked: `init` registers 600, and `launch` refuses a shorter one. A target set up before
this has 30 there and needs two changes: set 600 in `.claude/settings.json` (`timeout`) and
`.github/hooks/servo-stop.json` (`timeoutSec`), and copy the plugin's
`templates/stop-hook.sh` and `skills/ready/ledger.py` over the copies in `.servo/`. `launch`
refuses the old copies (`stale_stop_hook`). A check with its own `timeout` in `checks.json`
still reports an environment error when it runs out.

## Across runs — the run ledger

`launch` appends each run's reservation (the printed cap; on Copilot plus the
overrun) to `<git common dir>/servo/ledger.jsonl`, shared by every worktree
(`SERVO_LEDGER` overrides). The Stop hook adds the run's decision and the spend the
host has logged so far. A run settles at the host's own final total: Copilot's usage
file or `session.shutdown`; Claude's transcript `cost-state` once the run allowed its
stop and the transcript has been quiet for 60s. Servo keeps no price table.

**Unknown spend counts as the full reservation** (or the observed spend, if more)
until it settles. Settle by hand with `ready.py spend record --target T --run R
--usd X` (e.g. `total_cost_usd` from `claude -p --output-format json`, or 0 for a
command that never ran). `ready.py spend status --target T [--goal G]` prints the
ceiling, the charged and remaining budget, every run and every judge call as JSON.

Ceiling, optional, in `.servo/spend.json` (commit it):
`{"usd": 20, "credits": 1000, "window_days": 7, "goals": {"<goal>": {"usd": 5}}}`.
`launch` lowers the per-run cap to what remains and refuses when nothing usable
remains (Copilot keeps its 31.005-credit floor). The ceiling is pinned at `check`: adding,
changing or removing it afterwards refuses `spend_ceiling_changed` until `check` and
`approve` run again (a run cannot raise its own budget). It is not new evidence for
the repeat-failure stop.

**Repeat-failure stop.** If a goal's last ended run stopped on plateau or cap,
`check` reports `repeat_failure` and `launch` refuses while the goal text, approved
criteria and oracle (the pins) are unchanged: new evidence is required. To relaunch
unchanged, the owner records `ready.py override --target T --goal G --reason "…"`,
then re-runs `check` and `approve`.
