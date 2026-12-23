---
status: draft
---

# Spec 053: the worker knows its time limit

## Why

`ready launch` wraps a Claude worker in `timeout`, set from `timeout_minutes` in `.servo/launch.json`. The prompt never
says so: `grant_note` lists what the worker may edit and run, and nothing about time. A worker that is still going at the
limit is interrupted, the run exits 124, and hopper does not publish a run that exits non-zero. The time and money are
spent and nobody gets a pull request.

Anthropic's guide for [Opus 5.6](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/) (read 2026-12-23) recommends
giving a deadline together with a command that prints the time left. It also warns that some runs told to aim for a
duration ended before the work was finished. servo already covers that risk: its Stop hook sends a worker back while the
gate is below the threshold.

Read on `v1-poc` at 3e432e4. No run was made for this spec, and how often workers hit the limit has not been measured.

## Slices

| # | Slice | Depends on |
|---|---|---|
| 01 | [The worker is told its limit](slice-01-say-the-limit.md) | — |
| 02 | [The worker can ask how much time is left](slice-02-time-left.md) | 01 |

## Not in scope

- Copilot and Codex. servo sets no time limit for them; Copilot is bounded by credits and continues.
- Telling the worker its budget. The host enforces it, and nothing suggests that a worker can pace itself by dollars.
- Changing the limit, the 60-second grace, or what hopper publishes.
- Extending a run that is nearly done.

## Limits

- The note is an instruction. `timeout` stays the enforcement.
- A worker may commit partial work near the limit. It still has to pass the gate to be published.

## Open questions for the owner

1. Is slice 02 wanted now, or only if slice 01 does not reduce the runs that end at the limit? Proposed: build 01 first,
   look at real runs, then decide.
