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
   is tracked (`docs/refinement-todo.md:516`), but scoring writes `ledger.jsonl`
   and `runs/` there (`oracle_overlay.py:88`, `required_runtime.py:594`), and a
   block that cannot write its ledger exits 2 (`checks.py:1071-1081`).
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
out of the change's reach: CI (constraint 6).

### Options C and D: a signing key, or an external approval store (not chosen)
A key the scorer can read, the same-user runner can read (ADR-0049 found no
servo-held secret). A store adds a network call to the score path and moves
approval out of the project (`docs/product-vision.md:176-177`).

### Option E: Runner write policy at launch (chosen: layer 1)
It prevents the write instead of finding it: both hosts document deny rules
that hold in every permission mode, and an OS sandbox for shell commands
(Assumptions). The old con, "servo does not own the runner's sandbox", was
wrong: servo builds the launch (fact 5). Cons: the hosts differ; the sandbox
needs bubblewrap on Linux, has no native Windows, and per Claude Code's docs
"isn't a security boundary"; hooks run outside it.

### Option F: Pin to the run's start commit (chosen: layer 2)
Commit the reference, hash it at run start, check it is unchanged before each
score: the owner's idea (Open questions, 2026-12-24). Every git-backed run has a
start commit, a fresh clone too; there are no refs, approval commits or merge
rules, and a runner commit moves nothing. Cons as first weighed: it trusts what
the branch committed; loop drivers only; untracked files, `--allow-dirty` and
resume. The decision answers each.

### Option G: Approval-commit anchoring — a git ref names each approval (not chosen)
Chosen for rounds 11–18, it met a new edge in each frame critique: branches
forked before an approval, rebases and squash merges, fresh clones without the
refs, and the shared `oracle.sh` skeleton, where a branch with no approved
component could never clear a refusal (round 18). It was still only a
deliberateness gate, since a same-user run can `git update-ref`, and it was
large: three slices of commit, ref, region and acceptance rules.

### Option H: The judge checks for weakened verification (chosen: layer 3)
It catches what no file freeze can: an untouched oracle while the change games
it. The judge already runs between runner turns, read-only
(`agents/judge.md:4-7`). Cons: probabilistic; one more judge turn per pass; the
goal driver has no judge (`loop.py:2607-2612`).

## Recommended Decision

**E + F + H, with B's base in CI:** prevent the write where the host can, halt
any write that lands anyway, and ask whether the change weakened verification
some other way. Mechanism detail is spec 045's.

Option F's cons, answered. *It trusts what the branch committed:* intended.
"The dev's `oracle.sh` is theirs" (`docs/product-vision.md:176-177`): what the
human commits between runs is the oracle; the guarantee is that nothing done
during a run changes what scores it. *Untracked files* are hashed at run start.
*`--allow-dirty`* pins the working copy and says so. *A resume* checks the pin
saved at run start. *Other callers* get the post-check and, in CI, the base.

1. **One oracle closure.** `oracle.sh`; the directories its SEED blocks name;
   the `.servo/` files outside the run-output directories heartbeat skips when
   it provisions an oracle (`skills/heartbeat/heartbeat.py:306-309`); the
   vendored gate's directory. Run output (`ledger.jsonl`, `runs/`,
   `__pycache__`) is left out by name (fact 3), and scoring never reads cached
   bytecode. One function, vendored with the gate, computes it for every layer.
2. **Layer 1: the launcher denies runner writes.** Each runner and judge launch
   gets a servo-written settings file (the target's own, servo's keys last)
   denying writes to the closure, servo's plugin directories, `.git`, and the
   host files a later launch loads (hooks run unsandboxed). The goal agent runs
   the gate in its own session (`loop.py:5111`), so for it `.servo/` and the
   overlay directories are denied file by file, leaving run output writable
   (fact 3). Claude Code: `Edit` deny rules, plus the sandbox with
   `failIfUnavailable` and `allowUnsandboxedCommands: false` where it can run;
   a launch whose sandbox fails to start is retried once without it. Copilot
   CLI: `--deny-tool 'write(<path>)'`, plus `--sandbox` where servo can give it
   its own `COPILOT_HOME`. Servo adds denies only (ADR-0037). Results record
   `write_policy: sandboxed | tools_only | none`, `sandboxed` only where the
   launch shows it engaged. **`none` still runs:** layer 2 halts every closure
   write left in place, and kill criterion 3 counts it.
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
   (`oracle_modified_during_run`). In-file hashes (`approved_content_hash`,
   `validate_freeze`) stay as tripwires for honest drift.
5. **Layer 3: the judge asks whether verification was weakened.** Each judge
   turn gets the diff since `start_head` (today it sees only the runner's own
   `files_changed`, `agents/judge.md:18`, `:31-33`) and answers
   `verification_weakened: yes | no`. A pass after a runner turn, where the run
   ends today (`loop.py:4952-4955`), waits for one fresh-session judge turn. It
   ships **report-only**: the answer is recorded, the outcome unchanged. Under
   `enforce`, a `yes` ends the run `verification_weakened`, neither scored nor
   passed. `enforce` becomes the default only once kill criterion 1's probe
   passes: false alarms of unknown rate would stop honest runs, and layer 2
   already halts the deterministic cases. Copilot runs it too (032-03 AC4).
6. **CI keeps the hard layer.** With a configured base (`SERVO_FREEZE_BASE` or
   `gate.py --freeze-base`; in CI, the pull request's base), the gate compares
   each component the base's `oracle.sh` holds (block, `COMPONENTS` entry,
   tracked directory) and the skeleton (`THRESHOLD`, the driver, blocks naming
   no definition) with the base's blobs, refusing a difference
   (`oracle_modified_vs_base`). A component the base lacks scores as the branch
   committed it, stamped `branch`. A skeleton change fails CI on its own pull
   request and is merged knowingly.
7. **Every result names its anchor:** `freeze_anchor.kind` is `base` under a
   configured base, else `run_start` in a loop run, else `worktree`.
8. **Scope is stated.**
   - **No sandbox** (native Windows on Claude Code; Copilot without bubblewrap,
     Seatbelt or its own `COPILOT_HOME`; Anthropic-hosted sessions, which do not
     enforce it): shell writes are not blocked; layer 2 still halts the run.
   - **Between runs is the human's.** A runner's oracle edit the human commits
     is adopted (the halted run named it), as is anything edited before a run
     starts or resumes, plugin code included. Without layer 1 the saved pin is
     runner-writable, so a resumed run's pin is a tripwire, like fact 1's.
   - **Written and undone between two checks:** scored.
   - **A `/goal` Routine** has no servo launcher (`loop.py:5734-5753`): CI only.
   - **Interactive sessions** are out of scope (a post-check refusal fails the
     meta-judge open, `templates/meta-judge.sh.template:90-97`).
   - **Required-policy mode** keeps its binding; layer 2 holds its records still
     for the run, and its own check still decides what was approved.
   - **Test files** a `command`-family or baseline component runs are code
     under change, unpinned off required mode; layer 3 is their only check.

### Relationship to existing ADRs

Nothing is superseded. ADR-0022, ADR-0005 clause 2 and ADR-0024 keep their
hashes as tripwires; ADR-0023's run output is skipped by name; ADR-0053 (parked)
needs nothing, since eval runtime copies are in the closure. Additive under
ADR-0002/0004 (reasons, payload field, state keys) and ADR-0003 (one verdict
field under `schema_version: 1`, as `assumptions:` was, `agents/runner.md:66`).
The confirming judge turn takes a fresh session like ADR-0047's judge split.

## Consequences

**Easier:** in a loop run, an oracle or scoring-code edit left in place ends
the run instead of scoring, on any branch and in any clone, and where the host
can, the write fails first. Every loop pass carries the judge's answer. An
oracle change needs no approval step: change it, commit it, run.

**Harder:** an oracle change during a run ends the run. Under the sandbox the
runner cannot write `.git` (it must not commit anyway). One more judge turn per
pass, and hashing around each gate call (cost measured in 045-01).

## Assumptions

- **Read 2026-12-24 (Claude Code docs; pages in spec 045):** deny rules
  precede the permission mode; `Edit` rules reach Bash only for commands it
  parses; the sandbox applies `denyWrite` (`Edit` rules merged in) inside
  writable directories; `failIfUnavailable` makes an unavailable sandbox a
  startup error, except in Anthropic-hosted environments; hooks run
  unsandboxed; `--settings` outranks project files.
- **Documented, not re-read (docs.github.com unreachable):** Copilot CLI's
  `--deny-tool` and `--sandbox`, as spec 045 lists them; 045-02's DoR re-reads.
- **Unverified (045-02 DoR probes):** how each host's launch shows the sandbox
  engaged; a servo-managed `COPILOT_HOME` keeps auth and servo's agents; git
  reads work with `.git` denied; the target's network still works sandboxed;
  the host files a later launch loads are all listed.
- **Unverified (045-01 test):** the closure holds every file the oracle reads
  or runs, apart from project code.
- **Unverified, load-bearing for constraint 5:** the judge tells a weakening
  diff from an honest one with few false alarms (kill criterion 1).

## Kill criteria

1. **Judge false alarms or misses.** On 045-03's labelled set (at least 20
   honest real runner diffs, 10 weakening ones), more than 1 in 20 honest diffs
   flagged or more than 2 in 10 weakening diffs missed: the default stays
   `report`. In report-only use, more than 1 in 4 false among the first 20
   `yes` answers a human checks: revisit the question, or drop layer 3.
2. **Halts adopted.** Over half the runs ended by `oracle_modified_during_run`
   or `verification_weakened` followed by a fresh run whose pin holds the
   flagged content (the halt records its hash): the halts are only friction.
3. **Layer 1 nominal.** On hosts where a sandbox can run, over half the loop
   runs at `tools_only` or `none`: fail closed, or drop the sandbox claim.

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
  hash." Recorded in a git ref (superseded 2026-12-24); the hash-and-check is
  layer 2.
- A rebase or squash takes an approval off history: one ref per component?
  **Resolved (owner, 2026-12-24):** "Content refuses, history stamps"
  (superseded 2026-12-24).
- How do `refs/servo/*` reach other clones? **Resolved (owner, 2026-12-24):**
  "Share on request" (superseded 2026-12-24).
- After 18 frame-critique rounds on the approval-commit anchor, is it the right
  architecture? **Resolved (owner, 2026-12-24):** rewrite around three layers
  (runner write policy at launch, pin to the run's start commit, judge
  verification-weakening check) plus CI's configured base; supersedes the
  approval-commit anchor, the git-ref, content-refuses/history-stamps and
  share-on-request answers.

Open:

- Should the goal driver run one judge turn before accepting its final pass?
- Copilot without its own `COPILOT_HOME`: accept `tools_only`, or write the
  sandbox policy into the user's Copilot settings with their consent?
- Should an eval install record which tracked definition its `.servo/` copy
  came from (`eval_authoring.py:1375-1381` does not), so CI can compare eval
  definitions with the base, not only their blocks?
