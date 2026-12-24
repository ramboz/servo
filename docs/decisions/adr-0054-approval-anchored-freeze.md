---
status: Proposed
dependencies: [adr-0005, adr-0022, adr-0023, adr-0024]
last_verified: 2026-12-21
frame_review: true
---

# ADR-0054: Freeze verification anchors to the approval commit

## Status

Proposed (2026-11-21). Investigation record:
[R-002](https://github.com/ramboz/jig/blob/main/docs/research/R-002-claude-code-verification-assessment.md)
(jig). Implemented by [spec 045](../specs/045-approval-anchored-freeze/spec.md).
Sibling for jig's own gates:
[jig ADR-0082](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0082-base-anchored-gate-definitions.md)
/ [jig spec 148](https://github.com/ramboz/jig/blob/main/docs/specs/148-base-anchored-gate-definitions/spec.md)
(ADR-0082 Accepted 2026-12-24).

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

Five facts shape the options:

1. **An in-file integrity value is forgeable by a writer of that file**
   (`checks.py:907-912` says so). A run that relaxes a check and recomputes
   `approved_content_hash` passes the freeze today.
2. **The cheapest bypass skips `checks.json` entirely:** deleting
   `--enforce-freeze` from the spliced block in the unpinned `oracle.sh`.
3. **The authored artifacts can have an anchor outside the working tree: the
   commit graph.** ADR-0023 colocated spec-oracle artifacts with the spec so
   they "travel together in git and review", run output staying under `.servo/`
   (`adr-0023-colocate-durable-spec-oracle-artifacts.md:40-45`); yet scoring
   writes `ledger.jsonl` and `runs/` beside them (`oracle_overlay.py:88`,
   `required_runtime.py:594`), as an eval's `audit` does its ledger
   (`eval_authoring.py:1775`). Eval-authoring freezes a spec-dir copy before
   installing (`eval_authoring.py:1404-1446`); `oracle.sh` is tracked
   (`docs/refinement-todo.md:516`); read-only git reaches them (Assumptions).
4. **Not everything is tracked.** `.servo/` is git-ignored
   (`docs/architecture.md:261`, `:701`), so installed runtime copies, the preset
   eval configs (`skills/design-eval/design_eval.py:82`,
   `skills/content-fidelity/content_fidelity.py:69-70`), `install.json` and
   `required-policy.json` have no base copy.
5. **The loop never commits** (`agents/runner.md:92`, `loop.py:2186-2187`), so
   an obedient runner's edits stay uncommitted. A runner that commits anyway
   moves `HEAD` and its branch.

## Decision Options Considered

### Option A: Status quo — worktree tripwires plus runner instruction and human approval
- **Pros:** no change; zero workflow cost; catches honest drift (an incidental
  edit to an approved artifact).
- **Cons:** facts 1 and 2 — a run that edits the oracle and its hash, or the
  spliced block, is scored as if nothing happened. The only barrier against a
  deliberate rewrite is a prose instruction, which servo's own record shows
  cannot fail on its own.

### Option B: Base-ref anchoring — expected values read from the default-branch merge-base (not chosen)
Read the approval record from `git show <merge-base>:<path>`, else the worktree.
- **Pros:** the post's mechanism; oracle changes become diffs a reviewer sees.
- **Cons:** guards only approvals that reach the default branch before branch
  runs, and servo's flow has no land step (`skills/spec-oracle/SKILL.md:84-98`):
  the owner's reason against it (Open questions, 2026-12-24). Locally it
  moves trust rather than closing the gap: whoever can commit a relaxed
  oracle on the branch can commit it on local `main`.

### Option C: Sign the approval record with an HMAC key held outside the worktree
Approval signs the frozen record with a keyed hash (HMAC, hash-based message
authentication code), verified with a key from user config or the OS keychain.
- **Pros:** covers untracked `.servo/` files too; works without git history.
- **Cons:** the runner runs as the same OS user, so a key in `~/.config` or a
  keychain the scorer can read is readable by the runner — the protection is
  nominal without privilege separation servo does not have (ADR-0049 found no
  servo-held secret either), and it adds key distribution for teams and CI.
  G shares that weakness for writes outside the target (constraints 2, 5–6);
  its edge (a write, not a read) holds only in a sandbox that guards `.git/`.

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

### Option F: Run-start anchoring — expected values read from the run's recorded start commit (not chosen)
Read the approval record from `git show <start_head>:<path>`, the commit the
loop records once a fresh run passes its dirty check (`loop.py:4501`, `:5452`).
- **Pros:** every git-backed loop run has one, and a runner commit does not
  move it (fact 5).
- **Cons:** trusts whatever the branch committed before the run; only the
  loop drivers have one; the dirty check ignores untracked files
  (`:2068-2097`), and `--allow-dirty` and a resume (from a runner-writable
  `state.json`) weaken it.

### Option G: Approval-commit anchoring — approving commits the oracle and a git ref names the commit (chosen)
Gates read the expected values from the approval commit's copy (constraint 2).
- **Pros:** works on any branch, with no default branch or land step, in
  servo's documented flows (`SKILL.md:84-98`, `:206`); the commit's copy is
  the hash the owner asked to check: every edit since approval is refused,
  committed or not, while a rebase or squash that keeps the content is only
  stamped; no edit or commit moves the ref.
- **Cons:** locally a deliberateness gate, since a same-user run can re-point
  the ref; anchoring holds only in clones that hold the ref, approved there or
  fetched (constraints 2, 6); one ref per component, and the skeleton's,
  serves every branch (constraints 4, 5); an oracle nobody approved has none.

## Recommended Decision

**Option G**, with six load-bearing constraints. The exact mechanism (resolver
home, field names, environment plumbing) is spec 045's work, under test.

1. **Expected values come from the anchor copy.** Where a tracked gating
   artifact has a copy at its anchor commit (constraint 2), its approval record
   — status, recorded hashes, and in required mode `approved_required_binding`
   — is read from that copy, never the working tree's. *What* the freeze hashes
   does not change (ADR-0022, ADR-0005 clause 2) beyond constraint 2's blob
   identity and constraint 5's pins and engine-path placeholder.
2. **The anchor is the approval commit, named by a ref.** The command that
   completes an approval commits the oracle's authored files and `oracle.sh`, by
   path, on the current branch (fact 3's run output stays untracked, which the
   dirty check skips: Option F) and points `refs/servo/approved/<component>` at
   the commit: one ref per component, named by its SEED block
   (`oracle_overlay.py:123-133`), as the owner's "per block" asks. That is
   `spec-oracle approve`, 045-03's `emit --target` after its splice, or for a
   `required_policy` plan the `install --enable-required` that must follow
   approval (`SKILL.md:206`): it checks the approved binding by hash, then
   splices the block and, on first enable, the driver
   (`oracle_overlay.py:319-322`, `:392`); there `approve` commits the overlay
   but neither `oracle.sh`, which lacks the block yet, nor a ref. **It anchors
   only what it checked:** the component's block must equal its fragment, which
   must be what install renders (`oracle_block_not_fragment`, 045-01 AC3, AC9);
   any other `oracle.sh` change since its anchors is shown and needs
   `--accept-oracle-sh`, or for another component's region that component's
   approval (045-02 AC9; in required mode `approve` runs it on the `THRESHOLD`
   and driver it binds). Only the user runs these (`SKILL.md:91`; 045-01 AC7),
   never the runner, so the commit is theirs, hooks and signing included; a
   plain reinstall, `uninstall`, preset install or re-scaffold writes no ref
   (045-02 AC1). `approve`'s source check compares parsed ACs, not the slice
   file's bytes as today (ADR-0022; `oracle_overlay.py:467-477`), so a jig
   lifecycle stamp or deviation log forces no re-plan, which would rewrite
   `checks.json` whole (`oracle_plan.py:588-589`); a changed AC still does. A
   component's anchor is a configured base that holds its copy
   (`SERVO_FREEZE_BASE` or `loop.py --freeze-base`, resolved at run start and
   recorded; one that does not resolve is an error), else its approval commit,
   else the working tree (constraint 3).

   **Content refuses, history stamps** (owner, 2026-12-24). The gate refuses
   (exit 2) when a component's anchored files at `HEAD` or in the working tree
   differ, by blob id, from their copies at its anchor commit (constraint 5
   sets how `oracle.sh` and an engine path compare). An approval commit off
   `HEAD`'s history (rebase, squash merge, amend) stays readable through the
   ref and is only stamped `approval_off_history`: ancestry adds no check,
   since re-pointing the ref off the branch is no worse than at a relaxed
   commit on it (below). Git reads pass `--no-replace-objects`, so a replace
   ref cannot swap their content (probed).

   **A loop holds its anchors in memory.** Each loop driver reads the refs
   once, right after recording `start_head`, and hands the commits to every
   gate call from memory (`loop.py:3776`; `:4866`, `:5644`), so no commit, ref
   move or rewrite during the run changes the expected value; a resumed run
   reads them afresh. Heartbeat, campaign re-checks and the meta-judge have no
   long-lived process and read the refs on each call, in dispatch and campaign
   worktrees too: those are linked worktrees (`heartbeat.py:1839`,
   `campaign.py:1773`), which share `refs/` (probed).

   **Locally the ref is a deliberateness gate, not tamper resistance:** a
   deliberate `git update-ref` or approving command, which a same-user run can
   make, re-points it, as with jig's spec gate
   ([jig ADR-0011](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0011-spec-gate-model.md)).
   **Refs are shared on request** (owner, 2026-12-24): anchoring holds only in
   clones that hold the ref. After writing one, the completing command prints
   `git push origin '+refs/servo/*:refs/servo/*'` and the matching `git fetch`,
   which teammates and schedulers run and heartbeat's recipes add at build
   time (045-01 AC7); nothing is pushed automatically. Pushed refs are as
   writable as branches, so this stays a deliberateness gate (both refspecs
   force: the last push wins, and a stale ref refuses newer content; a fetched
   skeleton ref refuses a branch without its skeleton, as Y is: constraint 5).
   CI's hard layer, a base configured to the pull request's base commit, covers
   only the components that base has; one the branch introduces, the usual case,
   falls back to its approval ref if fetched (`source: approval`: never weaker
   than the worktree, and the skeleton stays at the base, constraint 5).
3. **Fallback is explicit, never silent.** A component with no anchor (no
   copy at a configured base and no approval ref) scores against the working
   tree as today, and says so on every result (`kind: worktree`, with a
   reason) and in one stderr line.
4. **The approval commit is authoritative.** A newer approval counts only once
   it re-points the ref (constraint 2); an anchor copy that is draft, stale or
   approved with different hashes is refused, never replaced by the working
   tree's. Workflow implication: **complete the approval before a run relies
   on it**, as the documented flows do, and re-approve when, and only when,
   the oracle's content changes, its `oracle.sh` regions included (constraint
   5): a rebase, amend or squash merge that keeps it needs none, and a
   re-approval that changes it refuses other lines of history until they
   merge it or re-approve, and other clones until they fetch. Or configure the
   base to a reviewed commit.
5. **Servo's gate anchors unattended scoring; `oracle.sh` region by region.**
   The loop and the heartbeat and campaign re-checks ask the gate to anchor
   the score, with the refs their clone holds (constraint 6); an attended bare
   `gate.py` run keeps today's behaviour ("The dev's `oracle.sh` is theirs",
   `docs/product-vision.md:176`). The meta-judge only stamps, recording what
   it would refuse: its hook fails open on any refusal, so a refusal would only
   stop it blocking (`templates/meta-judge.sh.template:90-97`), and the
   interactive agent can edit the vendored `gate.py` it runs.

   Each component's SEED block and COMPONENTS entry is compared at its own
   anchor, whose `oracle.sh` holds the block (constraint 2); the skeleton
   (`THRESHOLD`, the driver, and blocks that name no definition: baseline and
   preset ones) at a configured base that holds `oracle.sh`, else at the
   commit one more ref names, `refs/servo/approved/_skeleton` (045-02 AC1). A
   completing command moves it only on the clone's first approval or to
   accept a skeleton difference: under `--accept-oracle-sh`, or in required
   mode the `THRESHOLD` and driver swap its binding holds. **A copy that
   exists and differs is refused; no copy is stamped.** Differs: a region
   changed, moved or removed, or a definition-less block the skeleton's commit
   lacks (a merged preset), in the working tree or at `HEAD`
   (`oracle_modified_vs_base`, naming the region). No copy: a component with
   no anchor scores as `kind: worktree` (`no_approval_ref`), left out of the
   comparison (constraint 3; stamp first, Open questions); so, with neither a
   skeleton ref nor such a base, do the skeleton and its blocks
   (`no_base_copy`). A block is bash and can reach the whole file, so while
   any block sits on the worktree, all of `oracle.sh` is unchecked; the stamp
   shows it.

   **Parallel branches:** once branch X accepts a raised `THRESHOLD`, branch Y,
   forked before, is refused (`region: "skeleton"`; approving,
   `oracle_sh_unreviewed`) until it merges X or accepts the difference, as
   constraint 4's other lines of history are. With both merged, `main` matches
   X and scores, whichever approved last, unless Y accepted the difference. A
   skeleton refusal offers restoring its hunks, which reverts to the last
   accepted skeleton, or re-approving with the diff reviewed and the flag.

   **The gate also runs constraint 1's spec-oracle check.** A referenced block
   names `checks.py` by the plugin install's absolute, version-keyed path
   (`oracle_overlay.py:85`, `:97`, `:148-149`; Assumptions): a check there would
   be whichever servo installed the block, and CI or another machine lacks the
   path. So before the oracle runs, the gate checks each spec-oracle block's
   `checks.json` against its anchor's copy and stamps the component; the
   block's `checks.py --enforce-freeze` stays a working-tree tripwire. Region
   equality and the fragment hash read that path as a placeholder, so an
   upgrade or a reinstall elsewhere is no oracle change (required mode, which
   pins its evaluator, excepted: `required_runtime.py:447`); in the working
   tree's `oracle.sh` it must still be servo's own `checks.py` or the anchor's,
   never a script of the run's (045-01 AC9).

   **An eval-authoring block pins its runtime:** it carries the installed
   runtime's judge-code hash (ADR-0053 constraint 3); before running the oracle
   the gate rehashes the files that block's `score.py` loads, at the paths its
   loader resolves, and refuses a mismatch (`eval_runtime_modified`). The block
   runs `python3 -I` with no cached bytecode, so nothing else planted beside
   the copy loads, whenever it was planted (probed, Assumptions).

   **The loop pins the plugin code that checks it, and `oracle.sh`.** Both
   checks run in servo's own `gate.py` (`loop.py:411`, `heartbeat.py:317`; the
   goal driver's final gate from 045-01 AC8), an install the runner can write
   (spec 045 Assumptions), and `_invoke_gate` starts afresh per call
   (`loop.py:3805`). So at run start each loop driver hashes the plugin
   directories holding `gate.py`'s closure and each `checks.py` a block names
   (all but `__pycache__`, so a planted module counts), and `oracle.sh`, which
   no step of a run changes (the loop only checks it exists, `loop.py:1872`);
   keeps the hashes in memory as it keeps the anchors; and refuses before each
   `_invoke_gate` if any changed (`plugin_modified_during_run`, or
   `oracle_modified_during_run` for `oracle.sh`, so a component the run adds
   ends the run). It runs `gate.py` `-I` with no cached bytecode, as an eval
   block runs its runtime (probed); the gate loads its closure before the
   oracle runs. Other callers have only the post-check (constraint 6).

   **The gate checks again once the oracle exits.** The change's own tests run
   inside the oracle (`command` checks, `checks.py:300-319`) and can rewrite a
   file it reads or runs later. So the gate then re-hashes each `checks.json`
   with its recorded hash, its approved artifacts, those plugin directories,
   `oracle.sh`, and each pinned runtime file where its loader now resolves
   it. A difference refuses (exit 2, `oracle_modified_during_run`, naming the
   file), stamping no `kind: base`: an anchored stamp means the anchored files
   matched before and after the oracle ran, not in between (constraint 6).
6. **Scope is stated, not implied.** Tracked artifacts with an anchor, each
   eval-authoring component's installed runtime and, in a loop run from its
   start, servo's plugin code and `oracle.sh` (constraint 5). An approval adopts
   only its checked block and printed entry, the hunks accepted with
   `--accept-oracle-sh` and, with no skeleton ref yet, `HEAD`'s skeleton
   (constraint 2); an unapproved component's block stays unchecked (constraint
   5). Other untracked `.servo/` copies (preset configs and runtimes, the
   `required_runtime.py` the required driver runs, `required_runtime.py:20-22`,
   `install.json`, `required-policy.json`) stay tripwire-only, and off required
   mode (`assertion_closure`, `required_runtime.py:342-365`) nothing pins the
   files a `command`-family or baseline component runs (tests and their config,
   package and verifier scripts; a spec 045 non-goal, `spec.md:148-153`): an
   anchored stamp is no tamper resistance for them. A clone without a
   component's ref anchors it only at a configured base, which a scheduled run
   lacks (constraint 2). A `/goal` Routine with no local driver is unanchored:
   its verdict is the vendored gate its agent runs without `--freeze-anchor`
   (`docs/architecture.md:479`, `loop.py:5111`). Nor is this a sandbox. In a
   fresh loop run nothing done through git, and no edit left in place to servo's
   scoring code or `oracle.sh`, changes the check (constraints 2, 5). What still
   gets past: a direct write under `.git/` (an overwritten object is served
   as-is); an approval ref re-pointed (`git update-ref`, or approving a relaxed
   oracle) before a loop starts or resumes, or any time for a caller reading it
   per call (logged in the reflog its first write starts, unless the ref is
   deleted and recreated: probed); servo's plugin code edited or added to before
   a loop starts or resumes, or before the gate starts for any other caller
   (heartbeat, the meta-judge, campaign re-checks, a bare CI gate), where an
   edited `checks.py` passes every check and an edited `gate.py` can forge
   stamps and the ledger rows kill criterion 1 counts; for a `checks.py` block,
   which runs without `-I` (`oracle_overlay.py:85`), a file planted beside a
   vendored one (`:142-148`), bytecode in the install's `__pycache__`, or a user
   site-packages hook; any file the post-check covers, rewritten during the
   oracle run and restored before it, which is ordinary: an install puts its
   component first (`oracle_overlay.py:305`, `fidelity_eval.py:406`), so a
   branch's tests run before older components (probed). None is a write an
   honest runner makes (`runner.md:92`, "The user owns git"; `:96-97`). Closing
   these needs privilege separation servo does not have (Options C, E). The
   guarantee is strongest where CI configures the base to the pull request's
   base commit, which the change cannot write, the change adds no component, and
   nothing from the change runs before the gate.

### Relationship to existing ADRs

Nothing is superseded.

- **ADR-0022** (parsed-AC freeze) — unchanged, and applied to `approve`
  (constraint 2); **ADR-0023** (colocated artifacts) — a prerequisite (fact 3).
- **ADR-0005** clause 2 / **ADR-0024** (frozen eval harness) — extended:
  eval-authoring definitions take their expected hashes from the approval
  commit's copy, in the shared harness.
- **ADR-0053** (Proposed; parked 2026-12-24, so 045-03 ships the hash) —
  composes: an eval-authoring block carries its judge-code hash (constraint 3;
  one function); a re-copy that bypasses `install` is refused on anchored
  scoring, narrowing its "a re-copy stales nothing" (constraint 5).
- **ADR-0002** (gate contract) — anchored refusals are exit 2 with distinct
  reasons; the anchor is an additive payload field (clause 2).
- **ADR-0049** (campaigns) — its per-item base sha is a natural configured base.

## Consequences

**Becomes easier:**
- On anchored scoring (constraint 5), a run that edits `checks.json` and its
  recorded hash, an anchored eval definition or the runtime that scores it, an
  anchored region of `oracle.sh`, or in a loop servo's own scoring code or
  `oracle.sh`, and leaves the edit in place, committed or not, is refused
  instead of scored, on any branch; one undone mid-run is not (constraint 6).
- Every freeze result names what it was anchored to, which spec 046 can carry
  into evaluation evidence.

**Becomes harder:**
- Approving makes a commit and moves a ref, which other clones hold once they
  fetch it (constraint 2); on the default branch the commit stays local until
  pushed (jig's land sync skips until then, jig `skills/slice-land/land.py:1396-1408`;
  a `pull --rebase` over it stamps). A content change, the skeleton's included,
  needs a re-approval, a changed AC a re-plan (constraint 4); a loop cannot
  change the servo install it runs from, nor `oracle.sh`.
- Each enforced score adds a few read-only git processes per component and
  re-hashes before and after the oracle (cost unmeasured).

## Assumptions

- **Probed 2026-11-21 to 12-24 (git 2.43, scratch repos; detail in spec 045
  Assumptions):** `git show <rev>:./<path>` reads from a subdirectory and a
  linked worktree; a `refs/servo/` ref is shared with linked worktrees, kept
  by `git reset --hard`, carried by no default push or clone (`--depth 1`
  too) but by `git fetch origin '+refs/servo/*:refs/servo/*'`, and keeps its
  commit through a rebase or squash merge that takes it off
  `HEAD`'s history (blobs unchanged), branch deletion and `gc --prune=now`;
  `update-ref --create-reflog` starts a reflog later updates append to; a
  replace ref changes what `show` returns unless disabled; an overwritten
  loose object is served as-is. Constraints 2, 5 and 6 rely on this.
- **Probed 2026-12-22 to 12-24 (scratch targets and plugin copy, Python 3.13,
  bash 5.2; detail in spec 045 Assumptions):** an install adds one SEED block
  (byte-equal to `oracle.sh.fragment`) and one COMPONENTS entry and leaves every
  other non-blank line alone (a first required install also swaps the driver;
  besides installs only `uninstall` and a re-scaffold write the file: code
  read); a spec-oracle block's only absolute text is its version-keyed engine
  path unless its spec dir is outside the target (`oracle_overlay.py:79-92`,
  `:148-149`); an installed `score.py` loads a planted
  `.servo/_common/fidelity_eval.py` over its own copy, and a planted `.pyc` or
  `json.py` unless run `-I` with no cached bytecode, as `gate.py` a `json.py`
  (both score as usual then; `score.py:69-79`, `:121-142`); code written over
  `oracle.sh`'s closing lines (`templates/oracle.sh.template:91-93`) runs after
  every component, can pass a failing score and restore the file; scoring writes
  only run output (fact 3; `.servo/` ledgers, `score.py:662`), which nothing
  hashes. Constraints 2 and 5 rely on this. **Unverified until 045-01 AC11's
  test:** the pinned directories hold all plugin code it loads.
- **Unverified:** every supported host runs the oracle with git on `PATH` and
  the object database readable (else the worktree fallback); today's
  `extract_acs` reads an unchanged AC as its plan recorded it, older plans
  too, else `approve` refuses for a re-plan (spec 045 Assumptions; 045-01 AC9);
  other branches merge an accepted skeleton change before they score
  unattended, else they refuse (constraint 5; kill criterion 2).
- **Unverified, and load-bearing for constraint 2:** unattended runs score
  each oracle in a clone that holds its ref (approved there or fetched), as
  the documented flows and the printed fetch have it (`SKILL.md:84-98`,
  `:206`); a fresh clone that fetches none is constraint 6's scope. No
  committed overlay exists to check (no `*/oracle/*/checks.json` in servo's or
  jig's `git ls-files`, 2026-12-24). Kill criterion 1 probes it.

## Kill criteria

- **Oracles have no approval ref when runs score them** (the load-bearing
  assumption): they score `worktree` (`no_approval_ref`). Only persistent
  clones are seen, not fresh-clone schedulers, Routines or CI that keeps no
  ledger (constraint 6). **Read** with 046-02's `gate.py evidence --summary` on
  the first target where a caller has scored 5 distinct components unattended
  with 045-01 and 046-02 built, then at each later 045 slice; 045 does not wait
  for 046-02, and no such target means unread, not passed. Since approving
  writes the ref or fails aloud (constraint 2) and an unapproved spec-oracle
  refuses (`skills/spec-oracle/SKILL.md:116-118`), it is **falsified** by an
  installed component whose latest stamp is `no_approval_ref` at two successive
  reads: that clone lacks its ref, as for a pre-045 approval not re-run, a
  share not fetched, or a failed approval. Revisit: refuse unapproved
  components or share refs automatically (Open questions). Another worktree
  reason on over half the distinct components a caller scored (5 or more): the
  anchor protects nothing (Option C or E); refusals: the workflow fails for
  that caller, pushing users to kill criterion 2 (`oracle_modified_during_run`
  apart). The ledger is runner-writable, and outside a loop so is the gate
  that writes it (constraint 6): the counts measure honest use.
  `approval_off_history` alone triggers no revisit.
- **The base is routinely configured to the branch tip, or refusals met by
  re-approving or `--accept-oracle-sh`,** to get past them (the refs' reflogs
  count re-approvals, the approval commits' messages the flag): anchoring
  has then degenerated to the status quo with extra steps.
- **A supported host cannot run read-only git** in the scoring process.

## Open questions

- Should unattended surfaces refuse a worktree anchor instead of stamping it?
  Proposed: stamp first, decide from kill criterion 1's counts.

  **Resolved (owner, 2026-12-21):** not yet; stamp first, as proposed.
- Should the loop default the configured base to its recorded `start_head`
  (`loop.py:4501`) when no default-branch merge-base resolves?

  **Resolved (owner, 2026-12-21):** yes. *Superseded in part (2026-12-24,
  below):* the loop's run-start anchor is the approval commits it reads.
- Every install edits the one shared `oracle.sh` (Context): anchor it per
  region, or require installs to land on the default branch first?

  **Resolved (owner, 2026-12-21):** per block, so an oracle approved on a
  branch can run while the default branch's `oracle.sh` predates it
  (constraint 5). *Superseded in part (2026-12-24, below):* one ref per
  component, the skeleton its own ref, or a configured base.
- Preset eval configs and runtimes are untracked: give them a tracked home
  (ADR-0023-style)? A follow-up. Their blocks are refused until an approval
  accepts them with `--accept-oracle-sh`, which kill criterion 2 counts
  (constraint 5): should a preset install accept its own block?
- The `checks.py` a block runs need not be the gate's servo: a referenced one
  may be another version (`docs/refinement-todo.md:719`), and a vendored one
  loads modules planted beside it (`checks.py:96-103`; constraint 6). Require
  servo's own, at a reinstall per upgrade; pin a vendored one like an eval
  runtime and run blocks `-I`; or retire `--vendor-engine`?
- Anchored files are checked before `oracle.sh` runs, but the change's tests
  run inside it and can rewrite them mid-run. How is that gap handled?

  **Resolved (owner, 2026-12-23):** post-check plus residual: re-hash every
  anchored file once the oracle exits, refuse on a difference (constraint 5),
  and name a write undone before then (constraint 6). Not chosen: running
  anchor copies placed outside the work tree (redesigns 045-01–03, and a
  same-user test can still write them), or the residual alone.
- Work starts on a branch, so the default branch holds no approval when
  branch runs score (round 10). What anchors the expected values instead, and
  where is the approval commit recorded?

  **Resolved (owner, 2026-12-24):** "If we start all the work in a branch,
  main won't have anything. Maybe it's better to commit the reference and
  hash it, then run and check that the hash is the same after the new commit.
  A rewritten history would change commit ids and hash." Recorded in a git
  ref. Hence Option G (constraint 2); this supersedes in part the two
  2026-12-21 answers above. *Superseded in part (2026-12-24, below):* a
  rewritten history no longer refuses; only changed content does.
- A rebase or squash takes an approval off history: keep one ref per
  component, or one per approval (`refs/servo/approved/<component>/<sha>`)
  anchored at the newest ancestor of `HEAD`?

  **Resolved (owner, 2026-12-24):** "Content refuses, history stamps": an
  approval commit off `HEAD`'s history is stamped, a differing file refused
  (constraint 2). One ref per component stays: per-approval refs served only
  the ancestry refusal, and a rebase rewrites the commit they would name.
- No default push or clone carries `refs/servo/*`: how do refs reach others?

  **Resolved (owner, 2026-12-24):** "Share on request" (constraint 2). Not
  chosen: an automatic push and a gate-side fetch; approving-clone-only.
