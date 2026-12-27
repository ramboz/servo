"""One check on a pull request, run by main's rules (spec 055, ADR-0055).

- **Main is trusted.** The config, slices with their `tests:` and statuses, decisions and owner files are read from the base branch as git
  objects, never from the working tree or the pull request.
- **The pull request is data.** servo compares main's files with those of the merge, name by name, so a rename is a file less and a file
  more. No git config, attribute, filter or hook of the pull request takes part.
- **The project's commands are not trusted.** All that can be settled without them is settled first and kept in memory. They run in a copy:
  main's owner files over the pull request's others, with no remote, an empty HOME and only the environment that `run.PASSED_ON` names. By
  then servo has loaded its code and can load no more, so overwriting it changes nothing. The verdict is the exit code; no file carries it.
- **A report** is written to a new folder for each run, and read once the run and its process group are gone.

Not stopped: the commands run as the same user in the same job. Code written to deceive can fake a report from inside the test runner, leave
a process outside the group behind, or read what this user can read. A person or a policy still decides to merge.
"""
from pathlib import Path

# read on import: before anything of a project runs
__version__ = Path(__file__).resolve().parent.parent.joinpath("VERSION").read_text(encoding="utf-8").strip()
