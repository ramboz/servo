---
status: DONE
severity: medium
reported: 2026-12-22
regression_test: skills/ready/test_launch_copilot.py::test_a_command_copilot_cannot_match_is_refused
---

# Bug 021: Copilot refuses test commands that `ready launch` allowed

> Reported as [issue 130](https://github.com/ramboz/servo/issues/130) after the first live Copilot run. The owner
> asked for the fix.

## Symptom

With `"allowed_commands": ["python3 -m pytest"]`, `launch --host copilot` prints
`--allow-tool 'shell(python3 -m pytest)'`. The worker then runs `python3 -m pytest` and Copilot denies it. The worker
cannot run the tests, except through `./oracle.sh`.

## Root cause

servo took a `shell(...)` rule for a prefix of the command line. Copilot compares the rule with a command's name, or
with that and one subcommand of the tools it knows. `python3 -m pytest` is neither, so the rule never matches.

## Fix

- **Refuse early.** `launch` refuses a policy command that Copilot cannot match (`copilot_command`) and says what to
  write instead; `check` notes it. When the policy also has the form that Copilot matches, the other one is for Claude
  and is left out, so one file serves both hosts.
- **Never widen.** `shell(python3)`, `shell(make)` and `shell(npm run)` would match, and would allow any code, target
  or script. `make test`, `bun test` and `python3 -m unittest` have no safe form: the worker uses `./oracle.sh`.
- `shell(git branch --show-current)` is gone from the command, since it never matched.
- The note to the worker says that the granted commands take any arguments and that no other form will do.

A target used with Copilot must add `pytest` beside `python3 -m pytest`. It must drop a command such as `make test`
for a Copilot run.

## What was measured

Not a real run: no `copilot -p`, no model and no account. The `bash` tool of Copilot CLI 1.0.128 and 1.0.129 ran on macOS in a
throwaway folder, with one rule at a time:

| Rule | Its own command |
|---|---|
| `pytest`, `py.test`, `jest`, `vitest`, `rspec`, `ctest`, `./oracle.sh`, `mkdir` | allowed |
| `test` of `npm`, `yarn`, `pnpm`, `go`, `cargo`, `mvn`, `gradle`, `dotnet`, `swift`, `mix` | allowed |
| `git add`, `git commit`, `git rev-parse`, `git ls-files` | allowed |
| `python3 -m pytest` (also as `python3 -m pytest:*`), `python3 -m unittest` | denied |
| `make test`, `make check`, `bun test`, `npm run test`, `go test ./...`, `pytest -q` | denied |
| `git branch --show-current` | denied |

A rule that matches allows any arguments.

## Not checked

- A real `copilot -p` run with these rules, which costs credits.
- Linux, and other versions of the CLI. A form that another version does not match is denied, not widened.
