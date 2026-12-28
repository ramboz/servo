# Decisions, and which of them hold

Every decision, one line each. The files are in [docs/decisions/](../decisions/) and keep their text. Where a file's
status says something else, this list counts for the lean version on this branch. The old code in `skills/` still follows the old decisions until
slice 055-06 removes it.

- **Kept**: holds for the lean version, under the same number.
- **Replaced**: another decision took its place.
- **No longer relevant**: it is about a part that the lean version doesn't have.

New decisions continue the numbering from 0059.

## Kept

| Decision | What holds |
|---|---|
| 0044 A required check can't be averaged away | By construction: the lean servo has no scores (0055) |
| 0055 One check on the pull request | The decision that the lean version is built on. 0056 replaces how often a review may be tried, and 0057 the names of the two results |
| 0057 Names that say what is checked | Holds. The old names go on working |
| 0058 A small plugin that starts the program | `check/` is the plugin `servo`, with the skills `check` and `review` |
| 0056 As many reviews as main says | `review.rounds` in `servo.json`, 1 to 6, and 2 without it |
| 0020 Python 3.9 | The oldest version that has to work |
| 0007 Releases as in jig | For the versions on `main`: release-please and conventional titles. The betas of the lean version are tagged by hand |
| 0028 Packages in the repo, generated for each host | For the skills of the judge and of the old servo |
| 0038 Copilot CLI is a third host | As 0028 |

These are kept for the judge. How it judges doesn't change. That it is a part of `oracle.sh` ends with slice 055-06.

| Decision | What holds |
|---|---|
| 0005 A judged case is frozen | It is approved, hashed and scored several times; a failure to judge is not a zero |
| 0009 Comparing a screen with its design | One of the judge's three kinds |
| 0019 servo owns how cases are written | Not jig |
| 0024 One shared base for freezing cases | `skills/_common/` |
| 0026 One way to write all kinds of cases | The skill `judge` |
| 0031 Which browser takes the screenshots | Found before the run, and named in the log |
| 0032 Different ways to take a picture of an app | Web and `command`. Those for Android and iOS were dropped in v1 |
| 0033 Scores for named aspects, and a list of what to ignore | In place of free text |
| 0040 Copilot as a judge uses the settings it comes with | Agreed to in the case, for one exact version |
| 0042 Copilot as a judge reads named files | |
| 0046 Comparing styles with an approved list | Without a model, and not tied to one component |

## Replaced

| Decision | By |
|---|---|
| 0002 What the gate returns | 0055 |
| 0006 What the stop hook returns | 0055: there is no hook |
| 0014 servo compiles a plan into an evaluation | 0055: the acceptance tests are the measure |
| 0015 A verdict on whether work can be evaluated | 0055: a slice names its tests |
| 0016 A plan file between compiling and running | 0055 |
| 0018 Where that verdict is asked for | 0055 |
| 0021 The oracle first, the loop optional | 0055: neither is left |
| 0022 Freezing the oracle against the criteria | 0055: criteria and tests are read from main |
| 0023 Keeping the oracle's files beside the spec | 0055 |
| 0029 A check on whether an unattended run may start | 0055. hopper starts what the owner has merged |
| 0030 Quarantine for work that keeps failing | 0051, then 0055. After two failed tries, or two failed reviews, the pull request is labelled `stuck` |
| 0036 A frozen case counts as a signal | 0055 |
| 0041 No run with a limit in dollars when a cost is unknown | 0055: servo limits no run. hopper counts a run without a cost as its whole cap |
| 0050 A judged case doesn't make work evaluable | 0055 |
| 0051 Stop after the same failure twice | 0055 and 0056: main says how often a failed review may be followed by another, twice by default, and hopper starts at most two workers, or four with a stronger model for the last two |

## No longer relevant

| Decision | Why |
|---|---|
| 0001 Asking jig which test runner a project has | The project names its commands in `servo.json` |
| 0003 servo's own agents, `runner` and `judge` | They went with v1. The reviewer of 055-04 is new |
| 0004 The file with a run's state | The loop went with v1 |
| 0008 The loop on Claude Code's own functions | servo starts no work |
| 0010 The inbox for things found | It went with v1 |
| 0011 Hints for each host's working modes | servo starts no work |
| 0012 One cost limit for a pass | The limit for a day is hopper's |
| 0013 A file that says servo is installed | No other tool asks for it |
| 0017 Scores over time (never accepted) | It was never built |
| 0025 The worker notes what it assumed | There is no worker in servo. The judge skill doesn't use it |
| 0027 From a goal to criteria | jig's `spec` skill writes the criteria, and the owner's merge approves them |
| 0034 A subagent as the judge | Not part of the judge since v1 |
| 0035 Screenshots taken by hand | Not part of the judge since v1 |
| 0037 Noticing that a worker may not edit | servo starts no work |
| 0039 Handing over what the scheduled pass found | It went with v1 |
| 0043 What servo refuses to do on Copilot | It is about the loop and the gate |
| 0047 A model for each role, and a stronger one when stuck | servo starts no work |
| 0048 A limit in Copilot's credits | As 0047 |
| 0049 Working through a list of slices | As 0047; hopper does that |

There are no files 0045 and 0052 to 0054 on this branch. Drafts with these numbers on other branches don't count here.
