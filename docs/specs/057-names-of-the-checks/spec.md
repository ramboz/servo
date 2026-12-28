---
status: ready
---

# Spec 057: names that say what is checked

## Why

See [ADR-0057](../../decisions/adr-0057-names-that-say-what-is-checked.md). hopper's spec 009 and gauge's spec 027 are the other two parts. None waits for another.

## Slices

1. [057-01](slice-01-both-names.md): servo works under the old and the new names.

## The change to the new names

It comes after 057-01, hopper 009-01 and gauge 027-01 are merged and released. These are the owner's steps, as they change workflows and branch rules:

1. Every computer that runs `servo review`, hopper or gauge gets the new releases. An older one looks for the old names only, so it would find no result in a project that has changed.
2. In servo's guide and in hopper's setup, the workflow gets the job `servo-tests-and-rules`, with the commit of that release, and the branch rules ask for the new names. For hopper that is its slice 009-02.
3. In each project, best while no other pull request is open, one pull request changes the job's name and both commits of servo in the workflow (`check` and `check/unclaimed`).
   Its own results have the new names already.
4. If the branch rules ask for the old names, the owner changes them to the new ones just before merging that pull request.
5. Every pull request that was open then has to take in main, with branch rules or without: its commit has results under the old names only. hopper does that by itself only where the
   rules ask for branches to be up to date.

## What stays

- The job `unclaimed` keeps its name. So do the commands `servo check` and `servo review`, and `servo: accept` in a comment.
- The hidden first line of servo's comments stays `<!-- servo-review …`, so that the rounds of an open pull request go on counting.
- The first word of what `servo review` and the job `unclaimed` print stays `servo-review`, under both names.

## What doesn't count

| Case | Example | What happens |
|---|---|---|
| The new name anywhere but on a job | in a comment, as the name of a step or of the whole workflow | the old names |
| Workflows in other forms of YAML | `jobs: {servo-tests-and-rules: …}`, quotes around the job's id, a name over several lines | the old names |
| A name that GitHub puts together | `name: servo-${{ matrix.x }}`, a job in a called workflow | the old names |
| Two workflows, one with each name | | the new names |
| A job with the new name that doesn't run servo | | the new names: servo reads the name only |
