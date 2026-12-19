# servo: agent guide

Read [README.md](README.md) for what servo is and [docs/architecture.md](docs/architecture.md) for how it
is built. Decisions are in [docs/decisions/](docs/decisions/), specs in [docs/specs/](docs/specs/).

## How we build: jig v3 as a plugin

jig is installed as a plugin, never copied into this repo.

- **Claude Code:** `.claude/settings.json` declares the `jig-v3` marketplace at a release tag and enables
  `jig-v3@jig-v3`. Trust the folder, then run `claude plugin install jig-v3@jig-v3 --scope project` once per
  clone. Cloud sessions ignore marketplaces that a repo declares: add the plugin to your claude.ai account.
- **GitHub Copilot CLI:** `copilot plugin marketplace add ramboz/jig#v3.0.0-beta.12`, then
  `copilot plugin install jig-v3@jig-v3`.
- **Codex:** `codex plugin marketplace add ramboz/jig#v3.0.0-beta.12`, then
  `codex plugin add jig-v3@jig-v3`.

The workflow:

1. **Features:** the `spec` skill, then `build` per slice (test first, `Jig-Spec: NNN-MM`), a fresh `review`,
   then `status: done`.
2. **Bugs:** the `fix` skill, with `jig teeth` proving the test fails before the fix.
3. **Decisions:** the `decide` skill.
4. Keep `jig lint` clean. `jig status` lists the open slices.

Specs written before this used jig v2. Parked or dropped ones are `draft` now and keep their v2 status in a
note. `docs/specs/README.md` is v2's board, frozen.

## What CI enforces

`jig-check` runs `jig lint`, then `jig check --pr --strict`. Since jig v3.0.0-beta.12 (jig spec 152),
`jig check --pr` without `--strict` fails only on a committed secret, a test or review claim shown to be false,
or no base to compare with; any other gap, such as a missing review, trailer or `Jig-Teeth` proof, is only a
warning. With `--strict` every gap fails the PR. The owner chose strict for servo on 2026-12-19: "servo likely
needs it too, no?" (after "Use strict in CI" for gauge and "Strict in hopper too"). Keep `--strict` when
upgrading jig (spec 051).

When upgrading jig, change the tag (`ref`) in `.claude/settings.json`, `JIG_REF` (the commit of that tag) in
`.github/workflows/jig-check.yml`, the two commands above, and the expected commit and tag in
`scripts/test_jig_pins.py` together.

The owner turns on the branch settings that make this binding: a required `jig-check` check, code owner
review, and up-to-date branches.
