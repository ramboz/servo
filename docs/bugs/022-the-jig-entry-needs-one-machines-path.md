---
status: DONE
severity: medium
reported: 2026-12-22
regression_test: skills/ready/test_launch_jig.py::test_the_policy_may_ask_for_the_installed_jig
---

# Bug 022: the `jig` entry needs one machine's path

> Reported as [issue 131](https://github.com/ramboz/servo/issues/131). The owner asked for the fix.

## Symptom

`jig` in `.servo/launch.json` (bug 016) takes only an absolute path, which names one user's home and one jig version. A
repository shared between machines cannot commit it. It goes without, and its worker cannot run jig's checks.

## Root cause

Bug 016 took the path from the policy so that the grant is exact. It did not separate what the owner approves (jig's
checker) from where that is on this machine.

## Fix

- **`"jig": "installed"`.** servo runs `claude plugin list --json` in the target. It takes the plugin that has a
  `bin/jig`, that the project's own settings enable (a worker loads no others) and that is installed for the user or for
  this very folder. The path then goes through the checks that a named one does.
- **Pinned.** `check` stores the path in the approval and `launch` refuses another (`jig_changed`), so an update of jig
  needs a new approval. This now holds for a named path too, when it is a link that leads elsewhere.
- **Refused when in doubt.** No such plugin, no list, or two different copies: `bad_launch_policy`. Which copy Claude
  loads when a user and a project install differ is not documented, and the worker would be granted the wrong one.
- **Copilot is granted no jig command.** `shell(<path> check --turn)` never matches (bug 021), and `shell(<path>)` would
  allow `jig base`, which moves what jig compares against. The worker is told to go on without jig's commands and never
  to write a `Jig-Teeth` line itself.

An approval made before this fix, for a policy with `jig`, needs `check` and `approve` again.

## Not checked

- A real `claude -p` run with the resolved path, which costs money. `claude plugin list --json` of Claude Code 2.1.339
  was read for real, and gave the path of the plugin that this repository enables.
