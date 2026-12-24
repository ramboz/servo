---
status: Proposed
dependencies: [adr-0005, adr-0022, adr-0023, adr-0024]
last_verified: 2026-12-21
frame_review: true
---

# ADR-0054: Freeze verification anchors to the base ref

## Status

Proposed (2026-11-21). Investigation record:
[R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md)
(jig). Implemented by [spec 045](../specs/045-base-anchored-freeze/spec.md).
Sibling for jig's own gates:
[jig ADR-0082](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0082-base-anchored-gate-definitions.md)
/ [jig spec 148](https://github.com/ramboz/jig/blob/main/docs/specs/148-base-anchored-gate-definitions/spec.md)
(not merged yet; numbers provisional).

## Context

The Claude Code team's verification write-up states the principle plainly:
"If a change can modify the check that judges it, the check is broken." Their
review reads its gating config from the base branch, never from the change.

Servo's freeze stores the values it checks against **beside the thing they
protect**, in the same working tree the runner edits:

- **Spec-oracle.** `approve()` writes `approval_status`, `approved_artifacts`
  and `approved_content_hash` into the very `checks.json` it hashes
  (`skills/spec-oracle/oracle_overlay.py:446-522`). `checks.py --enforce-freeze`
  then compares the working-tree file against values read from that same file
  (`skills/spec-oracle/checks.py:929-970`, `:1048-1054`).
- **Eval components.** `validate_freeze` compares an installed config against
  hashes stored in that config (`skills/_common/fidelity_eval.py:275-299`). The
  config, the `score.py` the spliced block runs and its harness are copies under
  the git-ignored `.servo/<component>/`
  (`skills/eval-authoring/eval_authoring.py:1333`, `:1375-1381`).
- **`oracle.sh`.** On the ordinary path nothing pins it: the `THRESHOLD`
  default (`templates/oracle.sh.template:25`), the `COMPONENTS` weights
  (`:28-30`) and the spliced score functions — including the `--enforce-freeze`
  flag itself (`oracle_overlay.py:79-92`) — are plain text. It is also shared:
  every spec-oracle `install` and eval-authoring `emit --target` splices its own
  SEED block and COMPONENTS entry into the one tracked file
  (`oracle_overlay.py:277-309`, `eval_authoring.py:1383-1386`). Required-policy
  mode does pin `oracle.sh` and the threshold default
  (`skills/quality-gate/required_runtime.py:432-485`, `:740-745`), but against
  records that also live in the working tree.

`docs/architecture.md:282` calls the hashes "tripwires for honest drift … not a
sandbox"; the defense is the `agents/runner.md:96` instruction plus human
approval.

Six facts shape the options:

1. **An in-file integrity value is forgeable by a writer of that file**
   (`checks.py:907-912` says so). A run that relaxes a check and recomputes
   `approved_content_hash` passes the freeze today.
2. **The cheapest bypass skips `checks.json` entirely:** deleting
   `--enforce-freeze` from the spliced block in the unpinned `oracle.sh`.
3. **The tracked artifacts already have an anchor outside the working tree: the
   commit graph.** ADR-0023 colocated spec-oracle artifacts with the spec so "a
   spec and its oracle travel together in git/review"
   (`docs/architecture.md:262`); eval-authoring freezes a tracked spec-dir copy
   before installing (`eval_authoring.py:1404-1446`); `oracle.sh` is tracked
   (`docs/refinement-todo.md:516`); read-only git reaches it (Assumptions).
4. **Not everything is tracked.** `.servo/` is git-ignored
   (`docs/architecture.md:261`, `:701`), so installed runtime copies, the preset
   eval configs (`skills/design-eval/design_eval.py:82`,
   `skills/content-fidelity/content_fidelity.py:69-70`), `install.json` and
   `required-policy.json` have no base copy.
5. **The loop never commits** (`agents/runner.md:92`, `loop.py:2186-2187`), so
   an obedient runner's edits stay uncommitted, out of reach of any committed
   copy. A runner that commits anyway moves `HEAD`, and the default branch too
   when it is checked out: the loop has no branch precondition
   (`loop.py:4442-4501` checks only for a dirty tree).
6. **The loop already records a start commit.** Both drivers refuse a fresh
   run whose tracked files are dirty, then record `start_head` in `state.json`
   (loop driver `loop.py:4442-4455`, `:4501`; goal driver `:5396-5403`,
   `:5452`). With fact 5, that commit's copy of a tracked artifact is the copy
   the run started from. Two gaps: the dirty check ignores untracked files
   (`loop.py:2068-2097`), and `--allow-dirty` skips it.

## Decision Options Considered

### Option A: Status quo — worktree tripwires plus runner instruction and human approval
- **Pros:** no change; zero workflow cost; catches honest drift (an incidental
  edit to an approved artifact).
- **Cons:** facts 1 and 2 — a run that edits the oracle and its hash, or the
  spliced block, is scored as if nothing happened. The only barrier against a
  deliberate rewrite is a prose instruction, which servo's own record shows
  cannot fail on its own.

### Option B: Base-ref anchoring — expected values read from the base commit (chosen, layered with F)
For tracked gating artifacts, read the approval record from the copy at a base
ref (`git show <base>:<path>`, read-only) instead of the working-tree copy, with
an explicit, recorded fallback to the working tree when no base copy exists.
- **Pros:** closes facts 1 and 2 for every tracked artifact with no new
  infrastructure (the loop's brakes already use read-only git); matches the
  post's mechanism; oracle changes become ordinary diffs against the base that
  a reviewer sees.
- **Cons:** workflow cost — an approval or install must land on the base before
  a run on a branch can rely on it (the load-bearing assumption); covers
  tracked files only (fact 4); needs a resolvable base (shallow clones, unset
  or diverged default branches fall back); a merge-base from `HEAD` moves with
  it (fact 5; fixed at run start by constraint 2); not a sandbox (constraint 6).

### Option C: Sign the approval record with an HMAC key held outside the worktree
Approval signs the frozen record with a keyed hash (HMAC, hash-based message
authentication code); verification needs the key from user config or the OS
keychain.
- **Pros:** covers untracked `.servo/` files too; works without git history.
- **Cons:** the runner runs as the same OS user, so a key in `~/.config` or a
  keychain the scorer can read is readable by the runner — the protection is
  nominal without privilege separation servo does not have (ADR-0049 found no
  servo-held secret either), and it adds key distribution for teams and CI.
  B+F shares the same-user weakness for writes outside the target, servo's
  plugin install included (constraints 5–6): its edge, that the runner must
  write rather than read, holds only where a host sandbox limits writes to the
  workspace (Option E), and a direct write under `.git/` gets past unless the
  host guards it too.

### Option D: External approval store (service, pushed git notes, or a forge check/status)
- **Pros:** the anchor sits outside the change's reach; can carry reviewer
  identity.
- **Cons:** a network dependency in the score path; moves approval state out of
  the project's own artifacts (`docs/product-vision.md:176`); forge-specific;
  heavy for a single-developer target.

### Option E: Read-only mounts or a runner sandbox
- **Pros:** real enforcement — the runner cannot write the oracle at all.
- **Cons:** servo does not own the runner's sandbox; Claude Code, Codex and
  Copilot CLI sandbox differently, and macOS/Windows have no portable
  equivalent. Worth adopting where a host offers it, not as servo's contract.

### Option F: Run-start anchoring — expected values read from the run's recorded start commit
Read the approval record from `git show <start_head>:<path>`, the commit the
loop recorded before its first iteration (fact 6).
- **Pros:** available on every git-backed loop run with no default branch, no
  fetch and no land-first workflow; catches every edit the run leaves,
  committed or not, since a runner commit moves `HEAD`, not the recorded
  `start_head` (fact 5); layered under B, it fixes B's merge-base (constraint 2).
- **Cons:** trusts whatever the branch committed before the run — a check
  relaxed and re-hashed in an earlier branch commit becomes the expected value;
  only the loop drivers have one (constraint 5); an oracle left untracked at
  start has no copy; under `--allow-dirty` the starting tree differs from
  `start_head`; a resumed run reads it back from a runner-writable `state.json`.

B guards everything the branch changed since it left the default branch, F
only what the run changed: B covers F's gap (earlier branch commits), F covers
B's (no base copy; a merge-base that moves with `HEAD` on the default branch).

## Recommended Decision

**Option B, layered with Option F**, with six load-bearing constraints. The
exact mechanism (resolver home, field names, environment plumbing) is spec
045's work, under test.

1. **Expected values come from the anchor copy.** Where a tracked gating
   artifact has a copy at the anchor commit (constraint 2), its approval record
   — status, recorded hashes, and in required mode `approved_required_binding`
   — is read from that copy. The working tree's own recorded values are not
   consulted. *What* the freeze hashes does not change (ADR-0022, ADR-0005
   clause 2) beyond constraint 5's pins and engine-path placeholder.
2. **The anchor is layered and uses no network.** For each artifact, the
   anchor is the first of these that has a copy of it:
   1. an explicitly configured base (`SERVO_FREEZE_BASE`, or
      `loop.py --freeze-base`; the loop resolves either to a commit at run
      start), recorded with the result; one that does not resolve is an
      error, not a fallback;
   2. else the merge-base of the default branch with the run's recorded start
      commit (fact 6) when the caller has one, else with `HEAD`;
   3. else the run's recorded start commit, when the caller has one;
   4. else the working tree (constraint 3).

   Resolution is per artifact, and per region in `oracle.sh` (constraint 5). A
   configured base replaces layer 2, not layer 3. Every resolver git call
   passes `--no-replace-objects` and a `GIT_GRAFT_FILE` that does not exist, so
   a replace ref or a grafts file cannot swap the content or parents it reads
   (probed, Assumptions).

   **With a start commit, layer 2 is computed from it, once:**
   `merge-base <start_head> <default>` is `start_head` or an ancestor of it,
   even with the default branch checked out, where `merge-base HEAD <default>`
   is `HEAD` (fact 5; probed, Assumptions). The loop resolves it right after
   recording `start_head` and, on a fresh run, hands both to the gate from its
   own memory, not from a file. So no commit or ref move during the run changes
   the expected value at layers 1–3.

   **The default branch is read locally, from both refs:** layer 2 is the
   later of the merge-bases with `refs/heads/<name>` and
   `refs/remotes/origin/<name>` (named by `origin/HEAD`, else `main`, else
   `master`), whichever exist, so an unpushed local approval the branch holds
   counts and a local branch a landing left behind (spec 045 Assumptions) does
   not. If neither contains the other, layer 2 is not used
   (`default_ref_diverged`). Stamps name the winning `default_ref` and
   `local_behind_remote` (045-01 AC1).
3. **Fallback is explicit, never silent.** An anchor below layer 2 says so on
   every result (`source: start_commit` or `kind: worktree`, with a reason why
   layer 2 was not used) and in one stderr line. So does a layer-2 anchor
   computed from `HEAD` that *is* `HEAD` (no start commit): stamped `source:
   merge_base`, reason `merge_base_is_head`, it is not a full layer-2 anchor,
   since a commit made in the scored session would be its own anchor. A stamp
   comes from the code that ran the anchored check (constraint 5).
4. **The first copy found is authoritative.** A copy that is draft, stale, or
   approved with different hashes wins over the working tree, and a merge-base
   copy wins over the start commit's even when the branch holds a newer
   approval; constraint 2 keeps both at or before the start commit. Workflow
   implication: **commit the approval before a run relies on it**: for layer 2,
   on either default ref in a commit the branch contains (local is enough; CI
   sees it once pushed and fetched); on the branch for layer 3, its
   `oracle.sh` block included (constraint 5), so edits during the run are
   refused but earlier branch commits are not; or configure the base to a
   reviewed commit. Under `--allow-dirty`, a gating artifact edited but not
   committed before the run is refused like a runner's edit.
5. **Servo's gate anchors unattended scoring; `oracle.sh` region by region.**
   The loop and the heartbeat and campaign re-checks ask the gate to anchor
   the score; an attended bare `gate.py` run keeps today's behaviour ("The
   dev's `oracle.sh` is theirs", `docs/product-vision.md:176`). Only the loop
   drivers' verdict gate calls have a start commit (`loop.py:3776`; `:4866`,
   `:5644`). The meta-judge only stamps, recording what it would refuse: its
   hook fails open on any refusal, so a refusal would only stop it blocking
   (`templates/meta-judge.sh.template:90-97`), and the interactive agent can
   edit the vendored `gate.py` it runs (Open questions).

   Each component's SEED block and COMPONENTS entry is compared at the commit
   that anchors the component's own definition (the overlay `checks.json` its
   block names; from 045-03, its eval definition), else at the first layer
   whose `oracle.sh` has a block of its name (baseline and preset blocks name
   none); the skeleton (`THRESHOLD`, the driver), at the first layer with a
   copy of `oracle.sh`. **A copy that exists and differs is refused; no copy is
   stamped.** Differs: a region changed, moved or present on one side only
   (`oracle_modified_vs_base`, naming it), so a change to the skeleton or to a
   landed component lands on the default branch first. No copy: a component
   no layer holds scores as `kind: worktree` (`no_base_copy`), left out of the
   comparison (constraint 3; stamp first, Open questions), unless the start
   commit has an `oracle.sh`: the run began from that tree (fact 6), so the
   component came after it and is refused (constraint 4). A block is bash and
   can reach the whole file, so when any component sits on layer 3, earlier
   branch commits are unchecked for all of `oracle.sh`, and when any sits on
   the worktree, all of it is; the stamp shows it.

   **The gate also runs constraint 1's spec-oracle check.** A referenced block
   names `checks.py` by the plugin install's absolute, version-keyed path
   (`oracle_overlay.py:85`, `:97`, `:148-149`; Assumptions): a check there would
   be whichever servo installed the block, and CI or another machine lacks the
   path. So before the oracle runs, the gate checks each spec-oracle block's
   `checks.json` against its anchor's record and stamps the component; the
   block's `checks.py --enforce-freeze` stays a working-tree tripwire. Region
   equality and the fragment hash read that path as a placeholder, so an
   upgrade or a reinstall elsewhere is no oracle change (required mode, which
   pins its evaluator, excepted: `required_runtime.py:447`); in the working
   tree's `oracle.sh` it must still be servo's own `checks.py` or the anchor's,
   never a script of the run's (045-01 AC9).

   **An eval-authoring block pins its runtime:** it carries the installed
   runtime's judge-code hash (ADR-0053 constraint 3); before running the oracle
   the gate rehashes the files that block's `score.py` loads, at the paths its
   loader resolves (so a planted `.servo/_common/fidelity_eval.py` is what gets
   hashed), and refuses a mismatch (`eval_runtime_modified`). The block runs
   `python3 -I` with no cached bytecode, so nothing else planted beside the copy
   loads, whenever it was planted (probed, Assumptions).

   **The loop pins the plugin code that checks it.** Both checks run in servo's
   own `gate.py` (`loop.py:411`, `heartbeat.py:317`; the goal driver's final
   gate from 045-01 AC8), an install the runner can write (servo's fix hint
   grants it Bash and Edit/Write, `loop.py:327-334`; Copilot runs
   `--allow-all-tools`, `:2931`) and `_invoke_gate` starts afresh per call
   (`:3805`). So at run start each loop driver hashes the plugin directories
   holding `gate.py`'s closure and each `checks.py` a block names (all but
   `__pycache__`, so a planted module counts), keeps the hashes in memory as it
   keeps the anchor (constraint 2), and refuses before each `_invoke_gate` if
   any changed (`plugin_modified_during_run`), as required mode pins its
   evaluator (`required_runtime.py:447`). It runs `gate.py` `-I` with no cached
   bytecode, as an eval block runs its runtime (probed); the gate loads its
   closure before the oracle runs. Other callers have only the post-check
   (constraint 6).

   **The gate checks again once the oracle exits.** The change's own tests run
   inside the oracle (`command` checks, `checks.py:300-319`) and can rewrite a
   file it reads or runs later. So the gate then re-hashes each `checks.json`
   with its recorded hash, its approved artifacts, those plugin directories,
   `oracle.sh`, and each pinned runtime file where its loader now resolves
   it. A difference is an anchored refusal (exit 2, `env_error`,
   `oracle_modified_during_run`, naming the file), not a score, and stamps no
   `kind: base`. An anchored stamp thus means the anchored files matched the
   anchor before the oracle ran and after it exited, not in between
   (constraint 6).
6. **Scope is stated, not implied.** Tracked artifacts, each eval-authoring
   component's installed runtime and, in a loop run from its start, servo's
   plugin code (constraint 5). Other untracked `.servo/` copies (preset configs
   and runtimes, `install.json`, `required-policy.json`) stay tripwire-only,
   and off required mode (`assertion_closure`, `required_runtime.py:342-365`)
   nothing pins the files a `command`-family or baseline component runs (tests
   and their config, package and verifier scripts; a spec 045 non-goal,
   `spec.md:156-161`): an anchored stamp is no tamper resistance for them. Nor
   is this a sandbox. In a fresh loop run no commit, ref move, replace ref or
   graft changes the expected value (constraint 2), and no edit to servo's
   scoring code left in place changes the check. What still gets past: a direct
   write under `.git/` (an overwritten object is served as-is); for a resumed
   loop, a commit plus a `state.json` edit pointing `start_head` and the
   layer-2 commit at it; for a caller with no start commit, a default ref moved
   to a commit the run made (stamped `merge_base_is_head` only when it is
   `HEAD`), or every default ref moved back to an ancestor with a weaker
   approved oracle or `THRESHOLD` (a rollback, unstamped); servo's plugin code
   edited or added to before a loop starts or resumes, or before the gate
   starts for any other caller (heartbeat, the meta-judge, campaign re-checks,
   a bare CI gate), where an edited `checks.py` passes every check and an
   edited `gate.py` can forge stamps and the ledger rows kill criterion 1
   counts; for a `checks.py` block, which runs without `-I`
   (`oracle_overlay.py:85`), a file planted beside a vendored one (`:142-148`),
   bytecode planted in the install's `__pycache__`, or a user site-packages
   hook; any file the post-check covers, rewritten during the oracle run and
   restored before it. None is a write an honest runner makes (`runner.md:92`,
   `:96-97`); only a branch or `HEAD` moved through git leaves a reflog entry
   (probed). The last is ordinary: an install puts its component first
   (`oracle_overlay.py:305`, `fidelity_eval.py:406`), so a branch's tests run
   before the landed components they can rewrite, and no component order closes
   it, as any `command` check runs change code (probed). Closing these needs
   privilege separation servo does not have (Options C, E). The guarantee is
   strongest where CI configures the base to the pull request's base commit,
   which the change cannot write, the change adds no component, and nothing
   from the change runs before the gate.

### Relationship to existing ADRs

Nothing is superseded.

- **ADR-0022** (freeze against parsed ACs) — unchanged (constraint 1);
  **ADR-0023** (colocated spec-oracle artifacts) — a prerequisite (fact 3).
- **ADR-0005** clause 2 / **ADR-0024** (frozen eval harness) — extended:
  eval-authoring definitions take their expected hashes from the tracked base
  copy, in the shared harness.
- **ADR-0053** (Proposed; parked 2026-12-24, so 045-03 ships the hash) — composes: an eval-authoring block carries its
  judge-code hash (constraint 3; one function); a re-copy that bypasses
  `install` is refused on anchored scoring, narrowing its "a re-copy stales
  nothing" (constraint 5).
- **ADR-0002** (gate contract) — anchored refusals are exit 2 with distinct
  reasons; the anchor is an additive payload field (clause 2).
- **ADR-0008** / slice 003-07 dirty-tree preflight, and spec 042-04's
  `start_head` — reused as layer 3 and the input to layer 2 (fact 6).
- **ADR-0049** (campaigns) — its per-item base sha is a natural configured base.

## Consequences

**Becomes easier:**
- On anchored scoring (constraint 5), a run that edits `checks.json` and its
  recorded hash, an anchored eval definition or the runtime that scores it, an
  anchored region of `oracle.sh`, or in a loop servo's own scoring code, and
  leaves the edit in place, is refused instead of scored; one undone mid-run
  is not (constraint 6).
- Every freeze result names what it was anchored to, which spec 046 can carry
  into evaluation evidence.

**Becomes harder:**
- Approving or installing an oracle becomes a commit made before an anchored
  run trusts it (constraint 4). A change to `oracle.sh`'s skeleton or to a
  landed component, an eval reinstall included, lands first. A loop cannot
  change the servo install it runs from (constraint 5).
- CI checkouts must fetch the base (a depth-1 clone falls back to the start
  commit when a loop runs there, else to the worktree).
- Each enforced score adds a few read-only git processes per component and
  re-hashes before and after the oracle (cost unmeasured).

## Assumptions

- **Probed 2026-11-21 to 12-22 (git 2.43, scratch repos; detail in spec 045
  Assumptions):** `git show <rev>:./<path>` reads from a subdirectory target
  and a linked worktree, and exits 128 for a missing path and a missing rev
  alike. With `main` checked out, `merge-base HEAD main` after a commit is
  that commit, while `merge-base <start> main` stays put, also on a branch
  that merges an advanced `main`; the later of the merge-bases with local
  `main` and `origin/main` is the one the branch was cut from (incomparable
  only once it merges both diverged tips). Replace refs and grafts change
  what `show`, `cat-file` and `merge-base` return unless the call passes
  `--no-replace-objects` and a missing `GIT_GRAFT_FILE`; replace refs and
  `commit-tree` commits leave no reflog entry, and an overwritten loose
  object is served as-is. Constraint 2 relies on this.
- **Probed 2026-12-22 (scratch target, `oracle_overlay.install`):** an install
  adds one SEED block (byte-equal to the overlay's `oracle.sh.fragment`, naming
  its `checks.json`) and one COMPONENTS entry and leaves every other non-blank
  line alone; eval-authoring splices through the same helpers (code read). A
  spec-oracle block's only absolute text is its version-keyed engine path
  (`oracle_overlay.py:79-92`, `:148-149`; spec 045 Assumptions) unless its spec
  dir is outside the target. Constraint 5 relies on this (045-01 AC9 and
  045-02 AC4 re-probe it).
- **Probed 2026-12-22 (Python 3.13, scratch target):** an installed `score.py`
  loads a planted `.servo/_common/fidelity_eval.py` over its own copy, a
  planted `json.py` beside it unless run `-I`, and a planted `.pyc` with the
  source's mtime and size unless `-X pycache_prefix` names a path that cannot
  exist; otherwise only the standard library and helpers it loads by path
  (`score.py:69-79`, `:121-142`). Constraint 5 relies on this (045-03 re-probes).
- **Probed 2026-12-23 (bash 5.2, template-built `oracle.sh`):** code written
  in place over the closing lines (`templates/oracle.sh.template:91-93`) runs
  after every component and can pass a failing score, then restore the file.
  Scoring writes only ledgers, which nothing hashes (`checks.py:1074`,
  `fidelity_eval.py:365`; code read). Constraint 5's post-check relies on both.
- **Unverified:** `merge_base_is_head` (constraint 3) is coarse: it also fires
  with no commit made (heartbeat's dispatch worktree, `heartbeat.py:1828-1839`)
  and misses a commit merged in, so it reads only as "not a full layer-2 anchor".
- **Unverified:** every supported host runs the oracle with git on `PATH` and
  the object database readable (else the worktree fallback), and typical
  targets have `main` or `master` (`origin/HEAD` is unset on many clones,
  `heartbeat.py:471-473`; else layer 3 or the worktree).
- **Probed 2026-12-24 (Python 3.13, scratch plugin copy):** a `json.py`
  planted beside `gate.py` loads unless the gate runs `-I`, which scores as
  usual. **Unverified until 045-01 AC11's test:** the pinned directories hold
  all the plugin code an anchored loop score loads.
- **Unverified, and load-bearing for layer 2:** approved oracles exist on the
  default branch before branch runs score them. Overlays are per slice
  (`docs/architecture.md:262`) and the documented flow has no land step
  between approve and run (`skills/spec-oracle/SKILL.md:84-94`), so a slice
  planned on its own branch has no merge-base copy unless its oracle lands
  first; no committed overlay shows which happens (no `*/oracle/*/checks.json`
  or root `oracle.sh` in servo's or jig's `git ls-files`, 2026-12-24). Kill
  criterion 1 says when and where it is read.

## Kill criteria

- **Approved oracles are not on the default branch when branch runs score
  them** (the load-bearing assumption above). Then a branch's new components
  score at a weaker anchor, counted, not refused: the start commit in a loop,
  else `worktree` (`no_base_copy`) (constraint 5). **Read** with 046-02's
  `gate.py evidence --summary` on the first target where a caller logs 20
  unattended evaluations with 045-01 and 046-02 built, then at each later 045
  slice: 045 does not wait for 046-02, this read does, and no such target
  means unread, not passed. A value **dominates** a caller when over half its
  evaluations carry it (callers under 20 are not judged). The ledger is
  runner-writable, and outside a loop so is the gate that writes it
  (constraint 6): the counts measure honest use, not tampering. If weaker
  anchors dominate, layer 2 protects little for that caller; revisit, for
  example with tooling that lands an approved oracle first, or by dropping
  layer 2 (`default_ref_diverged`, or `local_behind_remote: true` on a local
  `default_ref`, counts apart: a landing not pulled). If most are
  worktree-anchored for other reasons, the anchor protects nothing; revisit
  with Option C or E. If `merge_base_is_head` dominates, layer 2 stops
  nothing a commit can do there; give it a start commit (Open questions). If
  refusals dominate, the branch workflow fails for that caller and pushes
  users to kill criterion 2; reason and region say why;
  `oracle_modified_during_run` counts apart.
- **The base is routinely configured to the branch tip** to get past
  refusals. Anchoring has then degenerated to the status quo with extra steps.
- **A supported host cannot run read-only git** in the scoring process.

## Open questions

- Should unattended surfaces refuse a worktree anchor instead of stamping it?
  Proposed: stamp first, decide from kill criterion 1's counts (jig ADR-0070,
  once cited here for an observe rollout, has since dropped observe).

  **Resolved (owner, 2026-12-21):** not yet; stamp first, as proposed.
- Should the loop default the configured base to its recorded `start_head`
  (`loop.py:4501`) when no default-branch merge-base resolves?

  **Resolved (owner, 2026-12-21):** yes; it is now layer 3 of the layered
  anchor (constraint 2). Refined, not changed: a layer of its own below the
  merge-base rather than the configured base, and the input to layer 2.
- Every install edits the one shared `oracle.sh` (Context): anchor it per
  region, or require installs to land on the default branch first?

  **Resolved (owner, 2026-12-21):** per block. The skeleton is checked against
  layer 2; each SEED block and its COMPONENTS entry where that component's own
  definition is found, so an oracle installed and approved on a branch can run
  while the default branch's `oracle.sh` predates it (constraint 5).
- Preset eval configs and runtimes are untracked: give them a tracked home
  (ADR-0023-style)? A follow-up.
- The `checks.py` a block runs need not be the gate's servo: a referenced one
  may be another version (`docs/refinement-todo.md:719`), and a vendored one
  loads modules planted beside it (`checks.py:96-103`; constraint 6). Require
  servo's own, at a reinstall per upgrade; pin a vendored one like an eval
  runtime and run blocks `-I`; or retire `--vendor-engine`?
- The meta-judge and heartbeat have no start commit, so on the default branch
  they stamp `merge_base_is_head`, heartbeat even for the dispatch worktree it
  has just created at `HEAD` (`heartbeat.py:2625-2644`). Should a session-start
  hook record one for the meta-judge (stamp-only until then, constraint 5),
  and heartbeat pass its dispatch commit?
- Anchored files are checked before `oracle.sh` runs, but the change's tests
  run inside it and can rewrite them mid-run. How is that gap handled?

  **Resolved (owner, 2026-12-23):** post-check plus residual: re-hash every
  anchored file once the oracle exits, refuse on a difference (constraint 5),
  and name a write undone before then (constraint 6). Not chosen: running
  anchor copies placed outside the work tree (redesigns 045-01–03, and a
  same-user test can still write them), or the residual alone.
