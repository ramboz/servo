---
status: DONE
severity: medium
reported: 2026-12-22
regression_test: skills/ready/test_launch_copilot.py::test_a_copilot_worker_may_edit_only_its_perimeter
---

# Bug 020: a Copilot worker may edit files outside its approved perimeter

> Found on 2026-12-22 while preparing the first Copilot run with beta.5. The owner asked for the fix.

## Symptom

`launch --host copilot` prints `--allow-tool write`, with no path. The worker may then edit any file in the
trusted folder. The approved perimeter is only text in the artifact, and the worker is not told about it. On Claude
the printed command enforces the perimeter per path (bug 008). The Stop hook blocks a Copilot run that changes the
oracle, the approved checks or servo's own files (bug 012), and nothing else.

## Root cause

Bug 008 recorded that Copilot has no per-path write rule. `copilot help permissions` now documents one:
`write(<path>)`, with globs. Copilot's changelog names it in 1.0.107.

## Fix

The printed command grants the `allow` globs as `write(...)` rules. It denies the `deny` globs and the files that
are protected on Claude. The `ready` skill describes the rules and their limits; the worker gets a note with them.

- **Older CLIs fail closed.** `launch` reads `copilot --version` and refuses one before 1.0.107, or one it cannot
  read (`copilot_version`). A CLI that takes a glob for a plain name would deny nothing by it.
- **Globs fail closed too.** One that no Copilot rule says exactly is refused (`copilot_path_rule`). The first
  review found that `app/\[id\]/**` in `deny` had become a rule that matched nothing. The second found that
  `src/**/` in `allow`, which means only what is in the subfolders, also allowed the files directly in `src`. The
  third found that a backward range such as `[a-Z]` made a `deny` match nothing.
- **The environment.** `COPILOT_ALLOW_ALL` and `COPILOT_ASSISTED_APPROVAL` are set to `false` in the command.

## What was measured

Not a real run: no `copilot -p`, no model and no account. The CLI's own SDK ran its `create`, `edit` and `bash` tools
in a throwaway folder, under rules set with `session.permissions.configure`. On macOS, 1.0.120-2 and 1.0.128 agreed:

| Rule | Result |
|---|---|
| allow `/t/src/**` | allows `/t/SRC/a`, not `/t/x/src/a` |
| allow `src/**` | also allows `/t/x/src/a` |
| allow `/t/src/**`, path given as `/t/src/../other` | **allowed**; `--deny-tool 'write(/**/../**)'` stops it |
| deny `/t/oracle.sh` | also denies `/t/Oracle.sh` |
| deny `/t/.servo/**` | also denies a link in `/t/src` that leads there |
| deny `/t/src` | does not deny `/t/src/a` |
| allow `/t/{a,b}/**` | allows `/t/a/x`; `[{]` is a literal brace |
| allow with the target's path through a link | allows nothing |
| a path with `(` or `)` | not a valid rule: Copilot does not start |
| allow by path, then `ls > f` | denied (an unscoped `write` allows it) |

On both versions, the rules `launch` builds then gave the expected result for 33 edits, 3 redirections and 6
commands. `apply_patch`, which some models use to edit, obeys them too, except for a move (below).

On 1.0.129, 1,050 random globs were then compared with `git check-ignore`. `launch` refuses 406. The others gave 13,524
cases, and in none was an `allow` wider or a `deny` narrower than git reads it.

## Why `apply_patch` was turned off

*Bug 024 turned it on again: a hook refuses moves, and the Stop hook compares the files.*

The third review found that for `*** Move to:`, Copilot checks the destination only (1.0.128 and 1.0.129). With
`allow: ["src/**"]`, a worker could move `oracle.sh`, the run ledger or a test to `src/`. The Stop hook notices the
oracle (bug 012), but not a project's test: with the failing one gone, it recorded `pass`. So the command has
`--excluded-tools=apply_patch`.

The price, until bug 024: of 17 model names tried, `gpt-6.1-sol`, `gpt-5.4`, `gpt-5.5`, `gpt-5.1-codex` and `gpt-5.3-codex` then have
no tool to edit with; Copilot offers no other in its place. An owner whose administrator allows only such a model cannot
use a Copilot worker for now. Such a worker is told to say so and stop. A run that does nothing is seen; a wrong `pass` is not.

## Not checked

- A real `copilot -p` run with these rules, which costs credits.
- The command rules, which this fix leaves as they were. In a first live run Copilot refused `python3 -m pytest`
  although a `shell(...)` rule named it.
- The edit tools of a model as GitHub serves it: the names were tried without a model. So was a `general-purpose`
  subagent, which was then without `apply_patch` too; other kinds were not tried.
- Copilot's experimental dynamic workflows, which can run scripts. The review saw them refused, not run.
- Linux, and versions 1.0.107 to 1.0.119.
- Whether an approval saved for the repository adds to the printed rules. Since bug 023 `launch` refuses a worker's
  home that has one.
