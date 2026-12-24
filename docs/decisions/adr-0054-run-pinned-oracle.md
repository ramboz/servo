---
status: Proposed
dependencies: [adr-0005, adr-0022, adr-0023, adr-0024]
last_verified: 2026-12-21
frame_review: true
---

# ADR-0054: Keep the runner out of its oracle and pin scoring to the run's start commit

## Status

Proposed (2026-11-21). Investigation record:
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

1. **An in-file integrity value is forgeable by a writer of that file**
   (`checks.py:907-912` says so).
2. **`oracle.sh` is unpinned.** `THRESHOLD`, the weights
   (`templates/oracle.sh.template:25-30`) and the spliced score functions,
   `--enforce-freeze` included (`oracle_overlay.py:79-92`), are plain text in
   one shared file; deleting that flag skips `checks.json` entirely. Only
   required-policy mode pins it, against records also in the tree
   (`skills/quality-gate/required_runtime.py:432-485`, `:740-745`).
3. **Authored artifacts are tracked; run output lands beside them.** Spec-oracle
   artifacts travel with the spec in git
   (`adr-0023-colocate-durable-spec-oracle-artifacts.md:40-45`) and `oracle.sh`
   is tracked (`docs/refinement-todo.md:516`), but scoring writes run output
   there and in eval directories (`oracle_overlay.py:88`,
   `required_runtime.py:594`, `skills/design-eval/score.py:226-232`); a block
   that cannot write its ledger exits 2 (`checks.py:1071-1081`).
4. **Not everything is tracked.** `.servo/` is git-ignored
   (`docs/architecture.md:261`): eval runtime copies
   (`skills/eval-authoring/eval_authoring.py:1375-1381`), preset configs,
   `install.json` and `required-policy.json` have no committed copy.
5. **Servo launches the runner and never commits.** The loop runs `claude -p
   --agent runner` with the target's settings forwarded by `--settings`
   (`skills/agent-loop/loop.py:3654-3659`, `:2890-2903`; goal driver
   `:5185-5196`), or `copilot -p … --allow-all-tools --agent` (`:2931-2933`). A
   fresh run refuses dirty tracked files unless `--allow-dirty`, then records
   `start_head` (`:4446-4455`, `:4501`; goal driver `:5396-5403`, `:5452`); the
   check skips untracked files (`:2068-2097`). The loop makes no git writes
   (`:2186-2187`); the runner is told not to commit (`agents/runner.md:92`).

## Decision Options Considered

### Option A: Status quo — tripwires, runner instruction, human approval (not chosen)
Facts 1–2: an edited oracle scores as if nothing happened.

### Option B: Read expected values from the default branch (not chosen locally)
Work starts on a branch, so the default branch holds no oracle when branch runs
score (owner, Open questions), and locally it moves trust: a run that can commit
a relaxed oracle on the branch can commit it on `main`. Kept where the base is
out of the change's reach: CI, under a precondition (constraints 6, 8).

### Options C and D: a signing key, or an external approval store (not chosen)
A key the scorer can read, the same-user runner can read (ADR-0049 found no
servo-held secret). A store adds a network call to the score path and moves
approval out of the project (`docs/product-vision.md:176-177`).

### Option E: Runner write policy at launch (chosen: layer 1)
It prevents the write instead of finding it. Servo builds the launch (fact 5);
both hosts document deny rules that hold in every permission mode, and an OS
sandbox for shell commands (Assumptions). Cons: the hosts differ; the sandbox
needs bubblewrap on Linux, has no native Windows, "isn't a security boundary"
(Claude Code's docs) and is not a pure deny (constraint 2); hooks bypass it.

### Option F: Pin to the run's start commit (chosen: layer 2)
Commit the reference, hash it at run start, check it is unchanged before each
score: the owner's idea (Open questions, 2026-12-24). Every git-backed run has a
start commit, a fresh clone too, and a runner commit moves nothing. Cons: it
trusts what the branch committed, as intended ("the dev's `oracle.sh` is
theirs", `docs/product-vision.md:176-177`); loop drivers only (constraints 4,
6); untracked files, `--allow-dirty` and resume (constraint 3).

### Option G: Approval-commit anchoring — a git ref names each approval (not chosen)
Chosen for rounds 11–18, it met a new edge each round (forks, rebases, clones
without the refs, the `oracle.sh` skeleton), stayed a deliberateness gate (a
same-user run can `git update-ref`), and took three slices.

### Option H: The judge checks for weakened verification (chosen: layer 3)
It catches what no file freeze can: an untouched oracle while the change games
it. The judge already runs between runner turns, read-only
(`agents/judge.md:4-7`). Cons: probabilistic; one more judge turn per pass; the
goal driver has no judge (`loop.py:2607-2612`).

## Recommended Decision

**E + F + H, with B's base in CI:** prevent the write where the policy can, halt
any write that lands anyway, and ask whether the change weakened verification
some other way. Mechanism detail is spec 045's.

1. **One oracle closure.** `oracle.sh`, the directories its SEED blocks name,
   `.servo/` and the vendored gate's directory, less **declared run output**:
   the `.servo/` directories heartbeat never provisions
   (`skills/heartbeat/heartbeat.py:306-309`), `__pycache__` (never read) and
   what each component kind's scoring writes and no score reads (ledgers,
   required mode's `runs/`, design-eval's `shots/` and `subagent/`). Nothing
   else is skipped, as a file added beside a script can shadow its imports.
   The earlier list, from three writers (spec 045 Assumptions), missed
   design-eval; 045-01 traces live scores of every kind. One module, vendored
   with the gate, holds the list; a test keeps heartbeat's equal to it.
2. **Layer 1: the launcher denies runner writes.** Each runner and judge launch
   gets a servo-written settings file (the target's own, servo's keys last)
   denying writes to the closure, servo's plugin directories, `.git`, and the
   host files a later launch loads (hooks run unsandboxed). The goal agent
   scores in its own session (`loop.py:5111`), so its `.servo/` and overlay
   denies are per file, leaving declared run output writable. Servo adds denies
   only (ADR-0037). `tools_only`: Claude Code's `Edit` deny rules, Copilot's
   `--deny-tool 'write(<path>)'`. `sandboxed` adds Claude Code's sandbox
   (`failIfUnavailable`, `allowUnsandboxedCommands: false`, and
   `autoAllowBashIfSandboxed: false` unless the target's own sandbox
   auto-allows, also a deny) or Copilot's `--sandbox` with a servo-owned
   `COPILOT_HOME`. **`sandboxed` is the default only if 045-02's probes show an
   unconfigured target's installs, home-directory caches and fetches still work
   under it**: its defaults confine them (Assumptions), and restoring them is a
   grant. Else it is opt-in; `--write-policy sandboxed | tools_only | off`
   overrides. Results record the level and its source (`default`, `flag`,
   `plan` or `fallback`), `sandboxed` only where the launch shows it engaged.
   **`none` (`off`, or flags rejected) still runs:** layer 2 halts any closure
   write left in place.
3. **Layer 2: the run's start pins the closure.** Right after `start_head`,
   each loop driver hashes the closure and servo's scoring code, keeps the
   hashes in memory and saves them for `--resume`. Before and after every gate
   call it hashes again; any edit, addition or removal ends the run
   (`oracle_modified_during_run` or `plugin_modified_during_run`, naming the
   file) without using the score. Closure files outside `.servo/` that
   `start_head` lacks or holds differently are listed as `uncommitted`. A
   resume refuses on a difference. The goal driver checks around its final
   gate, the authority (`loop.py:5640-5644`); heartbeat and campaign dispatch
   `loop.py` (`heartbeat.py:2114-2160`, `skills/heartbeat/SKILL.md:369-371`).
4. **The gate checks again once the oracle exits** (owner, 2026-12-23). The
   change's tests run inside the oracle (`checks.py:300-319`), outside the
   runner's launch, so for every caller the gate hashes the closure before and
   after running `oracle.sh` and exits 2 on a difference
   (`oracle_modified_during_run`).
5. **Layer 3: the judge asks whether verification was weakened.** Each judge
   turn gets the diff since `start_head` (today only `files_changed`,
   `agents/judge.md:18`, `:31-33`) and answers `verification_weakened: yes |
   no`. A pass after a runner turn, where the run ends today
   (`loop.py:4952-4955`), waits for one fresh-session judge turn. It ships
   **report-only**: the answer is recorded, the outcome unchanged. Under
   `enforce`, a `yes` ends the run `verification_weakened`, neither scored nor
   passed; `enforce` becomes the default only once kill criterion 1's probe
   passes. Copilot runs it too (032-03 AC4).
6. **CI keeps the hard layer.** With a configured base (`SERVO_FREEZE_BASE` or
   `gate.py --freeze-base`; in CI, the pull request's base), CI runs the base's
   copy of the vendored gate (`loop.py:436`). It compares each component the
   base's `oracle.sh` holds (block, `COMPONENTS` entry, tracked directory) and
   the skeleton (`THRESHOLD`, the driver, blocks naming no definition) with the
   base's blobs (`oracle_modified_vs_base`), and refuses an environment
   `THRESHOLD`, which the gate passes on (`gate.py:529-531`). A component the
   base lacks scores as committed, stamped `branch`, but cannot buy off a failed
   base-held one (ADR-0044, `:65`): the base's own `oracle.sh` (its weights, its
   `THRESHOLD`, base-held components only) must pass too
   (`base_components_below_threshold`). A skeleton change fails CI on its own
   pull request and is merged knowingly (precondition: constraint 8).
7. **Every result names its anchor:** `freeze_anchor.kind` is `base` under a
   configured base, else `run_start` in a loop run, else `worktree`.
8. **Scope is stated.**
   - **No sandbox** (`tools_only`, whatever the source; Anthropic-hosted
     sessions, which do not enforce it): a script's own writes are not blocked;
     layer 2 still halts the run.
   - **Between runs is the human's.** A runner's oracle edit the human commits
     is adopted (the halted run named it), as is anything edited before a run
     starts or resumes, plugin code included. Without the sandbox the saved pin
     is runner-writable, so a resumed run's pin is a tripwire, like fact 1's.
   - **Written and undone between two checks:** scored.
   - **CI's own definition.** On `pull_request` GitHub runs the change's
     workflow (jig ADR-0082 G0, `:377-379`), so constraint 6 needs Code Owner
     review and branch protection over that file and the vendored gate (jig
     ADR-0051's control; G2, `:380-382`). Servo scaffolds neither; a `/goal`
     Routine, CI only (`loop.py:5734-5753`), inherits the precondition.
   - **Interactive sessions** are out of scope (a post-check refusal fails the
     meta-judge open, `templates/meta-judge.sh.template:90-97`).
   - **Required-policy mode** keeps its binding; layer 2 holds its records still
     for the run, and its own check still decides what was approved.
   - **Project tests and check config** are code under change that honest runs
     edit, so unpinned off required mode, including what defines a baseline
     check (`npm test` runs a `package.json` script,
     `templates/components/node_test.sh.fragment:3-7`; `conftest.py`, pytest and
     coverage settings). On a baseline-only target only layer 3, report-only,
     sees a relaxed check config; kill criterion 1's set includes config edits.

### Relationship to existing ADRs

Nothing is superseded. ADR-0022, ADR-0005 clause 2 and ADR-0024 keep their
hashes as tripwires for honest drift; ADR-0023's ledgers are declared output.
Additive under ADR-0002/0004 (reasons, payload fields, state keys) and ADR-0003
(one verdict field, `agents/runner.md:66`); the judge turn takes a fresh
session like ADR-0047's.

## Consequences

**Easier:** in a loop run, an oracle or scoring-code edit left in place ends
the run instead of scoring, on any branch and in any clone, and where the
policy covers it, the write fails first. Every loop pass carries the judge's
answer. An oracle change needs no approval step: change it, commit it, run.

**Harder:** an oracle change during a run ends the run. Under the sandbox the
runner cannot write `.git` (it must not commit anyway). One more judge turn per
pass; hashing around each gate call (cost measured in 045-01); a pull request
that adds a component scores the base-held ones twice.

## Assumptions

- **Read 2026-12-24 (Claude Code docs; pages in spec 045):** deny rules precede
  the permission mode and reach Bash only for commands it parses; the sandbox
  applies `denyWrite` inside writable directories, confines Bash writes to the
  working directories, `$TMPDIR` and a few paths, and denies an unlisted host in
  a `-p` run unless the mode approves it; `failIfUnavailable` makes its absence
  a startup error, except Anthropic-hosted; hooks run unsandboxed; `--settings`
  outranks project files; `autoAllowBashIfSandboxed` is false since v2.1.324.
- **Documented, not re-read (docs.github.com unreachable):** Copilot CLI's
  `--deny-tool` and `--sandbox`, as spec 045 lists them; 045-02's DoR re-reads.
- **Unverified (045-02 DoR probes):** how each host's launch shows the sandbox
  engaged; a servo-managed `COPILOT_HOME` keeps auth and servo's agents; git
  reads work with `.git` denied; whether an unconfigured target's installs,
  caches and fetches work sandboxed, and how a denial shows (constraint 2,
  kill criterion 4); the host files a later launch loads are all listed.
- **Unverified:** the closure holds every file the oracle reads or runs, apart
  from project code, live scoring writes only declared output, and the base's
  vendored gate runs alone (045-01 DoR); the judge tells a weakening diff from
  an honest one with few false alarms (constraint 5, kill criterion 1).

## Kill criteria

1. **Judge false alarms or misses.** On 045-03's labelled set (at least 20
   honest real runner diffs, 10 weakening ones), more than 1 in 20 honest diffs
   flagged or more than 2 in 10 weakening diffs missed: the default stays
   `report`. In report-only use, more than 1 in 4 false among the first 20
   `yes` answers a human checks: revisit the question, or drop layer 3.
2. **Halts adopted.** Over half the runs ended by `oracle_modified_during_run`
   or `verification_weakened` followed by a fresh run whose pin holds the
   flagged content (its `found_sha256`, never declared output): only friction.
3. **Layer 1 nominal.** Over half the runs asking for `sandboxed` end lower:
   fail closed or drop the sandbox claim (not toward fail-closed while 4 fires).
4. **The sandbox breaks honest work.** More than 2 of the first 20 `sandboxed`
   runs show, in the runner's report or the transcript, a sandbox denial outside
   servo's deny list (a write outside the closure, a blocked host): `sandboxed`
   stops being, or never becomes, the default.

**Read** by hand from `.servo/runs/` at each 045 close-out and on the first
target with 20 loop runs after 045-03 ships; fewer runs is unread, not passed.

## Open questions

Answered:

- Refuse a worktree anchor on unattended surfaces, or stamp it? **Resolved
  (owner, 2026-12-21):** not yet; stamp first.
- Default the configured base to the loop's `start_head`? **Resolved (owner,
  2026-12-21):** yes.
- Anchor the shared `oracle.sh` per region, or land installs first?
  **Resolved (owner, 2026-12-21):** per block, so an oracle approved on a
  branch can run while the default branch's `oracle.sh` predates it. Now CI's
  base only (constraint 6).
- The change's tests run inside the oracle and can rewrite anchored files
  mid-run: how is that handled? **Resolved (owner, 2026-12-23):** post-check
  plus residual (constraints 4, 8); not running copies outside the work tree,
  nor the residual alone.
- Work starts on a branch, so the default branch holds no approval: what
  anchors the expected values? **Resolved (owner, 2026-12-24):** "If we start
  all the work in a branch, main won't have anything. Maybe it's better to
  commit the reference and hash it, then run and check that the hash is the
  same after the new commit. A rewritten history would change commit ids and
  hash." Its git-ref form is superseded; the hash-and-check is layer 2.
- After 18 frame-critique rounds on the approval-commit anchor, is it the right
  architecture? **Resolved (owner, 2026-12-24):** rewrite around three layers
  (runner write policy at launch, pin to the run's start commit, judge
  verification-weakening check) plus CI's configured base. This supersedes the
  approval-commit anchor and the git-ref answers: "Content refuses, history
  stamps" (one ref per component) and "Share on request" (other clones).

Open:

- Should the goal driver run one judge turn before accepting its final pass?
- Where `sandboxed` is not the default (Copilot without its own `COPILOT_HOME`;
  Claude Code per probe A): keep `tools_only`, or write the sandbox policy or
  allowlist into the user's settings with their consent?
- Should an eval install record which tracked definition its `.servo/` copy
  came from (`eval_authoring.py:1375-1381` does not), so CI can compare eval
  definitions with the base, not only their blocks?
