---
status: Accepted
dependencies: [adr-0005, adr-0022, adr-0023, adr-0024]
last_verified: 2026-12-24
frame_review: true
---

# ADR-0054: Keep the runner out of its oracle and pin scoring to the run's start commit

## Status

Accepted (2026-12-24; proposed 2026-11-21). **Recorded, not yet built.**
Investigation record:
[R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md)
(jig). Implemented by [spec 045](../specs/045-run-pinned-oracle/spec.md).
Sibling for jig's own gates:
[jig ADR-0082](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0082-base-anchored-gate-definitions.md)
/ [jig spec 148](https://github.com/ramboz/jig/blob/main/docs/specs/148-base-anchored-gate-definitions/spec.md)
(ADR-0082 Accepted 2026-12-24).

## Context

The Claude Code team's verification write-up states the principle plainly:
"If a change can modify the check that judges it, the check is broken." Their
review reads its gating config from the base branch, never from the change.

Servo's freeze stores its expected values **beside the thing they protect**,
in the tree the runner edits: a spec-oracle's approval record in the
`checks.json` it hashes (`skills/spec-oracle/oracle_overlay.py:446-522`,
`skills/spec-oracle/checks.py:929-970`), an eval's hashes in its installed
config (`skills/_common/fidelity_eval.py:275-299`). The hashes are "tripwires
for honest drift … not a sandbox" (`docs/architecture.md:282`); the defense is
`agents/runner.md:96-97`. Five facts shape the options:

1. **In-file hashes are forgeable by the file's writer** (`checks.py:907-912`).
2. **`oracle.sh` is unpinned.** Its `THRESHOLD`, weights
   (`templates/oracle.sh.template:25-30`) and spliced score functions,
   `--enforce-freeze` included (`oracle_overlay.py:79-92`), are plain text in
   one shared file; deleting that flag skips `checks.json` entirely. Only
   required-policy mode pins it, against records also in the tree
   (`skills/quality-gate/required_runtime.py:432-485`, `:740-745`).
3. **Authored artifacts are tracked; run output lands beside them.** Spec-oracle
   artifacts (`adr-0023-colocate-durable-spec-oracle-artifacts.md:40-45`) and
   `oracle.sh` (`docs/refinement-todo.md:516`) are tracked, but scoring writes
   run output there and in eval directories (`oracle_overlay.py:88`,
   `required_runtime.py:594`, `skills/design-eval/score.py:226-232`).
4. **Not everything is tracked.** `.servo/` is git-ignored
   (`docs/architecture.md:261`): eval runtime copies
   (`skills/eval-authoring/eval_authoring.py:1375-1381`), preset configs,
   `install.json` and `required-policy.json` have no committed copy unless the
   target commits them, as CI and a Routine need (`loop.py:5734-5753`).
5. **Servo launches the runner and never commits.** The loop runs
   `claude -p --agent runner` with the target's settings forwarded by
   `--settings` (`skills/agent-loop/loop.py:3654-3659`, `:2890-2903`), or
   `copilot -p … --allow-all-tools --agent` (`:2931-2933`). A fresh run refuses
   dirty tracked files unless `--allow-dirty`, then records `start_head`
   (`:4446-4455`, `:4501`; the goal driver alike); the check skips untracked
   files (`:2068-2097`). The loop makes no git writes (`:2186-2188`); only an
   instruction keeps the runner from committing (`agents/runner.md:27`, `:92`).
   Every run end records HEAD, `head_at_end` (`halt_fingerprint.head`, `:2318`).

## Decision Options Considered

### Option A: Status quo — tripwires, runner instruction, human approval (not chosen)
Facts 1–2: an edited oracle scores as if nothing happened.

### Option B: Read expected values from the default branch (not chosen locally)
The default branch holds no oracle while work is on a branch (owner, Open
questions); locally, a run that can commit a relaxed oracle on the branch can
commit it on `main`. Kept in CI, reporting to Code Owner review (constraint 6).

### Options C and D: a signing key, or an external approval store (not chosen)
A key the scorer reads, the same-user runner reads (ADR-0049); a store puts a
network call in scoring and approval elsewhere (`product-vision.md:176-177`).

### Option E: Runner write policy at launch (chosen: layer 1)
It prevents the write: servo builds the launch (fact 5), and both hosts
document deny rules that hold in every mode and an OS sandbox (Assumptions).
Cons: the hosts differ; the sandbox is not on every platform, "isn't a
security boundary" (Claude Code's docs) and is not a pure deny; hooks bypass it.

### Option F: Pin to the run's start commit (chosen: layer 2)
Commit the reference, hash it at run start, check it is unchanged before each
score: the owner's idea (Open questions, 2026-12-24). Every git-backed run has a
start commit, a fresh clone too; within a run a runner commit moves nothing, as
the pin hashes bytes. Cons: it trusts what the developer commits
(`docs/product-vision.md:176-177`), so a runner's commit and a halted write to
an untracked `.servo/` need a check at the next fresh run (constraint 3);
loop drivers only (constraints 4, 6); resume (constraint 8).

### Option G: Approval-commit anchoring — a git ref names each approval (not chosen)
Rounds 11–18 met a new edge each (forks, rebases, clones without the refs, the
skeleton); a same-user run can `git update-ref`; it took three slices.

### Option H: The judge checks for weakened verification (chosen: layer 3)
It catches what no file freeze can: an untouched oracle the change games. The
judge already runs between runner turns, read-only (`agents/judge.md:4-7`).
Cons: probabilistic; the goal driver has no judge (`loop.py:2607-2612`).

## Recommended Decision

**E + F + H, with B's base in CI:** prevent the write where the policy can, halt
any write that lands anyway, and ask if verification was weakened another way.

1. **One oracle closure.** `oracle.sh`, the directories its SEED blocks name,
   `.servo/` and the vendored gate's directory, less **declared run output**:
   the `.servo/` directories heartbeat never provisions
   (`skills/heartbeat/heartbeat.py:306-309`), `__pycache__` (never read) and
   what each component kind's scoring writes and no score reads (ledgers,
   required mode's `runs/`, design-eval's `shots/` and `subagent/`; 045-01
   traces live scores of every kind). Nothing else is skipped, as a file added
   beside a script can shadow its imports. **The pin's third set is the host
   config the judges load** (045-01 AC1): three judged kinds run `claude -p`
   judges in the target or `.servo/design-eval/` without servo settings
   (`skills/content-fidelity/score.py:220-223`, `eval-authoring/score.py:330`,
   `design-eval/score.py:805-809`), loading its hooks, `.mcp.json`, CLAUDE.md,
   skills and subagents, whose writes layer 1 already denies. Auto memory,
   outside the target and written unasked, is off for the oracle (a deny).
2. **Layer 1: the launcher denies runner writes.** Each runner and judge launch
   gets a servo-written settings file (the target's own, servo's keys last)
   denying writes to the pinned sets, `.git` and `.servo/runs/`, with auto
   memory off; servo adds denies only (ADR-0037). `tools_only`: Claude Code's
   `Edit` deny rules and `Bash(git commit *)` (parsed commands only), Copilot's
   `--deny-tool 'write(<path>)'`. `sandboxed` adds Claude Code's sandbox with
   denying keys only (`autoAllowBashIfSandboxed: false` among them, 045-02 AC2)
   or Copilot's `--sandbox` with a servo-owned `COPILOT_HOME`. **It is the
   default only if 045-02's probes show an unconfigured target's installs,
   home-directory caches and fetches still work under it** (its defaults confine
   them, and restoring them is a grant); else it is opt-in, and `--write-policy
   sandboxed | tools_only | off` overrides. Results record the level and its
   source, `sandboxed` only where it engaged. **`none` (`off`, or flags
   rejected) still runs:** layer 2 halts any pinned write left in place.
3. **Layer 2: the run's start pins the closure.** Right after `start_head`, each
   loop driver hashes the closure, the host config and servo's scoring code,
   keeping untracked files' bytes in memory and the hashes for `--resume`.
   Before and after every gate call it hashes again; any edit, addition or
   removal ends the run (`oracle_modified_during_run` or
   `plugin_modified_during_run`, naming the file) without using the score.
   Every other run end checks once more; a resume refuses on a difference.
   Each difference is recorded as a halt, with untracked files' pinned bytes in
   `.servo/runs/<id>/pre-images/`, as is each pinned path that commits made
   during the run changed (`start_head` to `head_at_end`, fact 5). **A fresh
   run refuses `halted_write_unresolved`** while such a committed path, or an
   untracked or uncommitted one a halt named, still holds its halted bytes, until a human
   restores it (`loop.py --restore-halted <id>`), reinstalls, adopts it
   (`--adopt-halted <id>`) or, for a committed path, commits a change to it;
   dispatch worktrees read the main checkout's halts too. The goal driver
   checks around its final gate, the authority (`loop.py:5640-5644`).
4. **The gate checks again once the oracle exits** (owner, 2026-12-23): the
   change's tests run inside the oracle (`checks.py:300-319`), outside the
   runner's launch, so for every caller the gate hashes the pinned sets around
   `oracle.sh` and exits 2 on a difference (`oracle_modified_during_run`).
5. **Layer 3: the judge asks whether verification was weakened.** Each judge
   turn gets the change since the run-start tree, not `start_head` (today only
   `files_changed`, `agents/judge.md:18`): beside layer 2's pin the loop holds
   the bytes of the untracked and `--allow-dirty` files a run starts with
   (fact 5), so their diffs and removals show, labelled pre-run (045-03 AC1).
   It answers `verification_weakened: yes | no`; a pass takes a fresh session's
   answer, the setting kill criterion 1 measures, never the runner's shared one
   (`skills/agent-loop/SKILL.md:257`). It ships **report-only** on both hosts
   (032-03 AC4): the answer is recorded, the outcome unchanged. Under `enforce`,
   a `yes` ends the run `verification_weakened`, neither scored nor passed;
   `enforce` becomes the default only once kill criterion 1's probe passes.
6. **CI's base comparison informs the Code Owner review that is the hard layer**
   (constraint 8), aligned with jig ADR-0082 point 3 and Option F (`:137-145`,
   `:217-235`), as a refusal deadlocks approved changes once armed (`:45-53`).
   Under a configured base (in CI, the pull request's base) the gate reports to
   every caller, never as a failure, `oracle_modified_vs_base` per difference
   from the base's blobs, by region (base-held component, skeleton, shared
   `.servo/` file, `THRESHOLD` in the environment, `gate.py:529-531`), and
   `base_components_below_threshold` if the base's `oracle.sh` fails on
   base-held components alone, as a component the base lacks scores as
   committed, stamped `branch` (ADR-0044, `:65`; 045-01 AC7). CI runs the base's
   vendored gate (`loop.py:436`; the change's, stamped, on a base without a 045
   one), writes findings to the job summary and a JSON artifact, and exits on
   the change's own score (0 or 1); 2 only when it cannot report (rightly: the
   fixing pull request reports), as `manifest_missing` (`gate.py:249-261`).
7. **Every result names its anchor:** `freeze_anchor.kind` is `base` under a
   configured base, else `run_start` in a loop run, else `worktree`.
8. **Scope is stated.**
   - **No sandbox** (`tools_only`; Anthropic-hosted sessions do not enforce it):
     a script's own writes are not blocked; layer 2 still halts the run.
     Deleting `.servo/runs/` (constraint 3's check) or writing the host-CLI
     runtime outside the target (`~/.claude*`, binaries; unpinned) is a
     deliberate act beyond the shortcut the threat model is.
   - **Between runs, what the developer commits after a run is theirs** (owner,
     Open questions); commits made during a run, a developer's own included, are
     the run's (constraint 3); a halted tracked edit left uncommitted is
     refused by the dirty brake (fact 5) or, under `--allow-dirty`, by
     constraint 3. Without the sandbox the saved pin is runner-writable, so
     a resumed run's pin is a tripwire, like fact 1's.
   - **Written and undone between two checks:** scored.
   - **CI's definition and the merge control.** On `pull_request` GitHub runs
     the change's workflow and CI's judges load its host config, so constraint 6
     needs jig ADR-0051's arming as ADR-0082 amends it (G0, G2, G9, G10,
     `:377-415`): CI's check required, as a `[skip ci]` head starts no run, and
     Code Owner review from the base, stale approvals dismissed, over the
     workflow, the vendored gate, the host config, `oracle.sh`, its SEED-named
     directories, the committed `.servo/` and the tracked spec-oracle
     directories (`<spec_dir>/oracle/`, ADR-0023). Servo scaffolds none of it. A
     sole Code Owner's own pull request cannot merge (jig's solo-maintainer
     residual, `:349-354`). A `/goal` Routine has CI's report plus Code Owner
     review; its own commits on its branch still need a reviewed pull request.
   - **Out of scope:** interactive sessions (a post-check refusal fails the
     meta-judge open, `templates/meta-judge.sh.template:90-97`) and
     required-policy approval, whose binding stays (layer 2 holds its records).
   - **Project tests and check config** (a `package.json` test script,
     `templates/components/node_test.sh.fragment:3-7`; `conftest.py`, pytest and
     coverage settings) and project code a pinned hook or MCP server runs are
     code under change that honest runs edit, so unpinned off required mode. On
     a baseline-only target only layer 3, report-only, sees a relaxed one (kill
     criterion 1's set includes some). Layer 3 judges each run's own change, so
     an earlier run's untracked leftover is pre-run to the next.

### Relationship to existing ADRs

Nothing is superseded: ADR-0022, ADR-0005 clause 2 and ADR-0024 keep their
hashes as tripwires; ADR-0023's ledgers are declared output. Additive under
ADR-0002/0004, ADR-0003 (one verdict field, `agents/runner.md:66`) and ADR-0047.

## Consequences

**Easier:** in a loop run, an oracle or scoring-code edit left in place ends the
run instead of scoring, on any branch and in any clone, or fails first where the
policy covers it. Every pass carries the judge's answer; runs need no approval.

**Harder:** an oracle or host-config change ends the run (a loop run cannot work
on `.claude/`, CLAUDE.md or the Markdown it imports); a halted untracked write or in-run oracle commit
blocks fresh runs until a human acts; the sandbox denies the runner `.git`; CI
needs `.servo/` committed and Code Owners. One more judge turn per pass; hashing
per gate call; a pull request adding a component scores base-held ones twice.

## Assumptions

- **Read 2026-12-24 (Claude Code docs; detail in spec 045):** deny rules hold in
  every mode and reach Bash only for commands it parses; the sandbox applies
  `denyWrite` inside writable directories and confines Bash writes and hosts by
  default; `failIfUnavailable` stops a launch without it; hooks run unsandboxed;
  `--settings` outranks project files; `autoAllowBashIfSandboxed` is false since
  v2.1.324; `claude -p` loads host config and auto memory unless `--bare`.
- **Unverified (045-02 DoR probes):** Copilot's `--deny-tool` and `--sandbox`
  as spec 045 lists them (documented; docs.github.com was unreachable); the
  sandbox signal per host; a servo-managed `COPILOT_HOME` keeping auth and
  servo's agents; git reads with `.git` denied; an unconfigured target's
  installs, caches and fetches under the sandbox, and how a denial shows
  (constraint 2, kill criterion 4); 045-01's host-config list is complete.
- **Unverified:** the pin holds every file the oracle and its judges read or
  run, apart from project code and the host-CLI runtime, and a runner's session
  writes none unasked; live scoring writes only declared output; the base's
  vendored gate runs alone; the pin and run-start tree are cheap (045-01, 045-03
  DoR); every run end but SIGKILL or a crash reaches the halt check (045-01
  fixtures, kill criterion 2(b)); the judge tells weakening from honest diffs
  with few false alarms (kill criterion 1); G0, G2, G9, G10 (jig 148-02 DoR).

## Kill criteria

1. **Judge false alarms or misses.** On 045-03's labelled set (at least 20
   honest real runner diffs, 10 weakening, dirty-start runs among them), over 1
   in 20 honest diffs flagged or over 2 in 10 weakening ones missed: the default
   stays `report`. In report-only use, over 1 in 4 false among the first 20
   `yes` answers a human checks: revisit the question, or drop layer 3.
2. **Halts adopted.** (a) **By a human:** over half the runs ended by
   `oracle_modified_during_run` or `verification_weakened` are adopted, by
   `--adopt-halted` or by a later commit (outside `start_head..head_at_end`; an
   in-run commit is the runner's, never an adoption) that keeps a tracked
   path's halted bytes: the halts are friction, or adopting is a reflex;
   revisit layer 2. (b) **Without an act:** any fresh run pins, unadopted, an
   untracked or uncommitted halt path's `found_sha256`, or an in-run commit's
   bytes. Zero
   unless halt records were deleted; above zero, the check is bypassed and
   leftovers score unseen: a 045-01 defect, fixed before (a).
3. **Layer 1 nominal.** Over half the runs asking for `sandboxed` end lower:
   fail closed or drop the sandbox claim (not toward fail-closed while 4 fires).
4. **The sandbox breaks honest work.** More than 2 of the first 20 `sandboxed`
   runs show, in the runner's report or the transcript, a sandbox denial outside
   servo's deny list (a write outside the closure, a blocked host): `sandboxed`
   stops being, or never becomes, the default.

**Read** by hand from `.servo/runs/` at each 045 close-out and on the first
target with 20 loop runs after 045-03 ships; fewer runs is unread, not passed.

## Open questions

- Refuse a worktree anchor on unattended surfaces, or stamp it? Default the
  configured base to `start_head`? Anchor `oracle.sh` per region? **Resolved
  (owner, 2026-12-21):** stamp first; yes; per block, now CI's base report.
- The change's tests run inside the oracle and can rewrite anchored files
  mid-run: how? **Resolved (owner, 2026-12-23):** post-check plus residual
  (constraints 4, 8), not copies outside the work tree nor the residual alone.
- Work starts on a branch, so the default branch holds no approval: what
  anchors the expected values? **Resolved (owner, 2026-12-24):** "If we start
  all the work in a branch, main won't have anything. Maybe it's better to
  commit the reference and hash it, then run and check that the hash is the
  same after the new commit. A rewritten history would change commit ids and
  hash." Its git-ref form is superseded; the hash-and-check is layer 2.
- After 18 frame-critique rounds on the approval-commit anchor, is it the right
  architecture? **Resolved (owner, 2026-12-24):** rewrite around three layers
  (runner write policy at launch, pin to the run's start commit, judge
  weakening check) plus CI's configured base; this supersedes the
  approval-commit anchor and its git-ref answers.
- Should the goal driver run one judge turn before accepting its final pass?
- Where `sandboxed` is not the default: keep `tools_only`, or write the sandbox
  policy or allowlist into the user's settings with their consent?
- CI's base comparison reports and never blocks, mirroring jig ADR-0082 (owner,
  2026-12-21/22). Keep that, or require it with a named owner bypass (a ruleset
  bypass list), departing from jig ADR-0051's no-bypass arming?
