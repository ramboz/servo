---
status: ready
---

# Spec 058: a small plugin for servo

## Why

See [ADR-0058](../../decisions/adr-0058-a-small-plugin-that-starts-the-program.md). With the plugin, servo installs and updates like jig, gauge and hopper, and a session knows how to start it.

## Slices

1. [058-01](slice-01-check-before-the-push.md): the plugin, with the skill `check`. It is of use alone: it costs nothing, and hopper can find the program in it.
2. [058-02](slice-02-review-a-pull-request.md): the skill `review`.

hopper finds the program in the plugin with [its spec 010](https://github.com/ramboz/hopper/tree/main/docs/specs). Neither waits for the other.

## Chosen here

- **The skills name no command `servo`, but the program in their own plugin,** by `${CLAUDE_PLUGIN_ROOT}`. So an older clone in the `PATH` can't be started by mistake.
- **The plugin has the program as `bin/servo` too.** Claude Code puts that folder in the `PATH` of a session, which hopper's skill `setup` needs, and hopper looks for it there.
- **The tests in `check/tests` come along in the plugin.** They are small, and leaving them out would need a second folder.
- **The old plugin's files stay for now:** `servo-v1` in the marketplace files at the top. The check `packages` of this repo demands them, and its script is an owner file. They go with slice 055-06. The guides for `servo-v1` name the branch `v1-poc`, so nobody
  is sent to them here.

## What doesn't count

| Case | Example | What happens |
|---|---|---|
| Codex and Copilot CLI | | The plugin has no manifest for them. Later, and only after a try there. The program works beside any agent |
| Somebody who has servo 0.x | the marketplace `servo` from `main` | Claude Code refuses a second marketplace of that name. The old one has to be removed first, which takes servo 0.x out of all their projects. `main` doesn't change |
| `servo` in a terminal | `servo review 12` outside a session | The plugin's command is there only in a session of Claude Code. A clone goes on working for this |
| Skill text that says the right thing in other words | | The tests look for the commands and a few words. Whether an agent does the right thing shows only in a real session |
| The plugin and GitHub have different versions | | `servo check` says so already, and the skill passes it on. A review runs only on the computer, so there is nothing to compare |
| A pull request into another repo | from a fork | `check` compares with the branch of the remote that the person or the project names |

## The release

These are the owner's steps, after both slices are merged:

1. **A try in a real session,** as no test can show it. `check` costs only the session. `review` may cost up to twice `max_usd`, which is $1.20 in this repo, so the owner says yes to it first. A request to "review this pull request" without the word servo must not start it.
2. The release raises `check/VERSION`, and with it the plugin's version and the tag in its marketplace. The tests hold the three together.
3. The new branch `beta` starts at the commit of the release. People add this marketplace: `https://raw.githubusercontent.com/ramboz/servo/beta/check/.claude-plugin/marketplace.json`. From then on the branch moves only from release to release, and is
   protected.
4. The README and `check/README.md` name the plugin first and the clone second. jig's page "try it", and the steps for changing over, come later and all at once: they are in
   [jig's spec 002](https://github.com/ramboz/jig/tree/v3-lean/docs/specs/002-plain-name/spec.md).
