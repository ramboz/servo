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
  then compares the working-tree file against values read from that same
  working-tree file (`skills/spec-oracle/checks.py:929-970`, `:1048-1054`).
- **Eval components.** `validate_freeze` compares an installed config against
  hashes stored in that config (`skills/_common/fidelity_eval.py:275-299`); the
  installed copy lives under the git-ignored `.servo/<component>/`
  (`skills/eval-authoring/eval_authoring.py:1375-1381`).
- **`oracle.sh`.** On the ordinary path nothing pins it: the `THRESHOLD`
  default (`templates/oracle.sh.template:25`), the `COMPONENTS` weights
  (`:28-30`) and the spliced score functions — including the `--enforce-freeze`
  flag itself (`oracle_overlay.py:79-92`) — are plain text. The loop checks only
  that `oracle.sh` exists (`skills/agent-loop/loop.py:1872`) and that the tree
  is clean *at start* (`loop.py:4447`). Required-policy mode does pin `oracle.sh`
  and the threshold default (`skills/quality-gate/required_runtime.py:432-485`,
  `:740-745`), but against records that also live in the working tree.

`docs/architecture.md:282` is honest about this: the hashes are "tripwires for
honest drift … not a sandbox — a runner that writes arbitrary files could
rewrite both an artifact and its recorded hash." The defense is the
`agents/runner.md:96` instruction plus human approval.

Six facts shape the options:

1. **An in-file integrity value is forgeable by a writer of that file**
   (`checks.py:907-912` says so). A run that relaxes a check and recomputes
   `approved_content_hash` passes the freeze today.
2. **The cheapest bypass skips `checks.json` entirely.** Deleting
   `--enforce-freeze` from the spliced block in `oracle.sh` disables the freeze,
   and nothing pins `oracle.sh` on the ordinary path.
3. **The tracked artifacts already have an anchor outside the working tree: the
   commit graph.** ADR-0023 colocated spec-oracle artifacts with the spec so "a
   spec and its oracle travel together in git/review"
   (`docs/architecture.md:262`); eval-authoring freezes a tracked spec-dir copy
   before installing (`eval_authoring.py:1404-1446`); `oracle.sh` is tracked
   (`docs/refinement-todo.md:516`). Read-only git reads a base copy from a
   linked worktree or a subdirectory target (probed — see Assumptions).
4. **Not everything is tracked.** `.servo/` is git-ignored
   (`docs/architecture.md:261`, `:701`), so installed runtime copies, the preset
   eval configs (`skills/design-eval/design_eval.py:82`,
   `skills/content-fidelity/content_fidelity.py:69-70`), `install.json` and
   `required-policy.json` have no base copy.
5. **The loop never commits.** `agents/runner.md:92` ("Don't commit or push")
   and `loop.py:2186-2187` ("The loop performs no git writes"), so an obedient
   runner's edits during a run stay uncommitted — out of reach of any committed
   copy. A runner that commits anyway moves `HEAD`, and with the default branch
   checked out it moves that branch too: the loop has no branch precondition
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
  infrastructure — the loop's brakes already use read-only git (the dirty-tree
  preflight, the 042-04 content fingerprint); matches the post's mechanism
  directly; oracle changes become ordinary diffs against the base that a
  reviewer sees.
- **Cons:** workflow cost — an approval or install must land on the base before
  a run on a branch can rely on it (overlays are per slice,
  `docs/architecture.md:262`, so a slice planned on its own branch has no base
  copy); covers tracked files only (fact 4); needs a resolvable base (shallow
  clones and unset default branches fall back); computed from `HEAD`, the
  merge-base is `HEAD` itself when the default branch is checked out, so there
  a runner's commit becomes its own anchor (fact 5; constraint 2 computes it
  from the start commit where one exists); still not a sandbox (a process that
  can write git refs can move the base).

### Option C: Sign the approval record with an HMAC key held outside the worktree
Approval signs the frozen record with a keyed hash (HMAC, hash-based message
authentication code); verification needs the key from user config or the OS
keychain.
- **Pros:** covers untracked `.servo/` files too; works without git history.
- **Cons:** the runner runs as the same OS user, so a key in `~/.config` or a
  keychain the scorer can read is readable by the runner — the protection is
  nominal without privilege separation servo does not have. Adds key
  distribution for teams and CI. ADR-0049 reached the same conclusion for
  host-driven campaigns: there is no servo-held secret to anchor to.

### Option D: External approval store (service, pushed git notes, or a forge check/status)
- **Pros:** the anchor genuinely sits outside the change's reach; can carry
  reviewer identity.
- **Cons:** a network dependency in the score path; moves approval state out of
  the project's own artifacts ("Per-project artifacts beat plugin-owned
  runtime", `docs/product-vision.md:176`); forge-specific; heavy for a
  single-developer target.

### Option E: Read-only mounts or a runner sandbox
- **Pros:** real enforcement — the runner cannot write the oracle at all.
- **Cons:** servo does not own the runner's sandbox; Claude Code, Codex and
  Copilot CLI each have different sandbox models, and macOS/Windows have no
  portable equivalent. Worth adopting opportunistically where a host offers
  it, not as servo's contract.

### Option F: Run-start anchoring — expected values read from the run's recorded start commit
Read the approval record from `git show <start_head>:<path>`, the commit the
loop recorded before its first iteration (fact 6).
- **Pros:** available on every git-backed loop run with no default branch, no
  fetch and no land-first workflow; catches every edit made during the run,
  committed or not: the loop itself never commits (fact 5), and a runner commit
  moves `HEAD`, not the recorded `start_head`; layered under B, it also fixes
  B's merge-base for the run, since a merge-base computed from `start_head` is
  `start_head` or an ancestor of it (constraint 2); reuses a value servo
  already records.
- **Cons:** trusts whatever the branch committed before the run — a check
  relaxed and re-hashed in an earlier branch commit becomes the expected value;
  only the loop drivers have one (not the meta-judge, nor heartbeat's dispatch
  and campaign re-checks); an oracle left untracked at start has no copy; under
  `--allow-dirty` the starting tree differs from `start_head`; a resumed run
  reads `start_head` back from its `state.json` under the git-ignored
  `.servo/runs/`, which the runner can write.

B and F guard different things: B, everything the branch changed since it left
the default branch; F, only what the run changed. F's weakness (earlier branch
commits) is what B covers, and B's gaps (no base copy; a merge-base that moves
with `HEAD` on the default branch) are where F still works.

## Recommended Decision

**Option B, layered with Option F**, with six load-bearing constraints. The
exact mechanism (resolver home, field names, environment plumbing) is spec
045's work, under test.

1. **Expected values come from the anchor copy.** Where a tracked gating
   artifact has a copy at the anchor commit (constraint 2), its approval record
   — status, recorded hashes, and in required mode `approved_required_binding`
   — is read from that copy. The working tree's own recorded values are not
   consulted. *What* is hashed
   does not change (ADR-0022, ADR-0005 clause 2).
2. **The anchor is layered and uses no network.** For each artifact, the
   anchor is the first of these that has a copy of it:
   1. an explicitly configured base (`SERVO_FREEZE_BASE`, or
      `loop.py --freeze-base`), recorded with the result; a configured base
      that does not resolve is an error, not a fallback;
   2. else the merge-base of the default branch with the run's recorded start
      commit (fact 6) when the caller has one, else with `HEAD`;
   3. else the run's recorded start commit, when the caller has one;
   4. else the working tree (constraint 3).

   Resolution is per artifact, so a slice's new overlay can sit on layer 3
   while `oracle.sh` sits on layer 2. A configured base replaces layer 2, not
   layer 3. On a fresh run the loop hands the gate its start commit from its
   own memory, not from a file.

   **Layer 2 is computed from the start commit when there is one.** With the
   default branch checked out, `merge-base HEAD <default>` is `HEAD` itself, so
   a runner's `git commit` would become its own anchor (fact 5). A merge-base is
   an ancestor of both its inputs, so `merge-base <start_head> <default>` is
   `start_head` or an ancestor of it (probed, Assumptions): no commit made
   during the run can be the expected value at layer 2 or 3. On the default
   branch itself the two layers name the same commit, the start commit. A
   caller with no start commit computes layer 2 from `HEAD`; constraint 3 marks
   the case where that is `HEAD` itself.

   **The default branch is read locally, local branch first.** Its name is the
   target of `refs/remotes/origin/HEAD` when set, stripped of `origin/` (as
   `heartbeat.py:494-505` does), else `main`, else `master`. The ref is the
   local branch of that name when it exists, else `refs/remotes/origin/<name>`
   (a checkout that fetched only remote refs, as a CI checkout may). Local wins
   because the approval is the developer's own commit: counting it only after a
   push would push people toward configuring the base to the branch tip (kill
   criterion 2). Against the runner both refs are equally out of reach
   (constraint 6); the stronger guarantee comes from CI configuring the base to
   the pull request's base commit. Unlike `heartbeat.py:466-509`, the score
   path never calls `gh`.
3. **Fallback is explicit, never silent.** An anchor below layer 2 says so on
   every result — `source: start_commit` or `kind: worktree`, each with a reason
   saying why layer 2 was not used — and in one stderr line. A layer-2 anchor
   computed from `HEAD` that *is* `HEAD` (a caller with no start commit, on the
   default branch or on a branch with no commits of its own) is stamped
   `source: merge_base` with reason `merge_base_is_head`, with the same stderr
   line: a commit made in the session being scored would be its own anchor, so
   it is not counted as a full layer-2 anchor (kill criterion 1). With no layer
   holding a copy, today's working-tree check runs. An oracle never committed is
   therefore worktree-anchored, visibly, until it is.
4. **The first copy found is authoritative.** A copy that is draft, stale, or
   approved with different hashes wins over the working tree, and a merge-base
   copy wins over the start commit's, even when the branch holds a newer
   approval. That precedence is safe because, for a caller with a start commit,
   the merge-base is that commit or an ancestor of it (constraint 2), so it
   never holds a change made during the run. Workflow implication: **commit the
   approval before a run relies on it.** Committed on the local default branch
   before branching (no push needed), it is anchored at layer 2; a loop run on
   the default branch itself is anchored at layer 2 to its start commit.
   Committed only on the branch, it gets layer 3: edits during the run are
   refused, earlier branch commits are not checked. In a checkout with no local default branch (CI), layer 2 reads
   `origin/<name>`, so there the approval must be pushed and fetched. Or
   configure the base explicitly to a reviewed commit. Under `--allow-dirty`, a
   gating artifact edited but not committed before the run differs from every
   commit copy and is refused like a runner's edit.
5. **`oracle.sh` is anchored on unattended scoring only.** Servo-owned
   unattended callers (the loop, heartbeat and campaign re-checks, the
   meta-judge) ask the gate to compare `oracle.sh` with its anchor copy. An
   attended bare `gate.py` run keeps today's behaviour: "The dev's `oracle.sh`
   is theirs" (`docs/product-vision.md:176`). **Who has a start commit:** both
   loop drivers, which pass it on every `_invoke_gate` call (`loop.py:3776`;
   loop driver `:4866`, goal driver's final gate `:5644`). The review listed the
   goal driver among callers without one; it records `start_head` too
   (`loop.py:5452`). Its in-transcript gate runs are issued by the agent inside
   `claude -p` (`loop.py:5111`), are not the verdict (`:5640`), and keep the
   attended default, as do a Routine's (`:5734-5748`). The meta-judge
   (`templates/meta-judge.sh.template:55`) and heartbeat's `_run_gate_json`
   (`skills/heartbeat/heartbeat.py:1707`, reused by the campaign re-check) have
   no start commit: they use layers 1, 2 and 4, with layer 2 computed from
   `HEAD` (stamped `merge_base_is_head` when it is `HEAD`, constraint 3), and
   the meta-judge fails open on an anchored refusal like any gate env-error
   (`skills/oracle-hook/SKILL.md:71`).
6. **Scope is stated, not implied.** Tracked artifacts only; untracked `.servo/`
   copies stay tripwire-only. This is still not a sandbox. In a fresh loop run,
   no git write makes the run's own content the expected value: layers 2 and 3
   are the start commit or its ancestors, and moving the default ref only picks
   a different ancestor of the start commit. A resumed loop is bypassed by writing a commit and
   pointing its `state.json` `start_head` at it, which now steers layer 2 as
   well as layer 3. For a caller with no start commit, an ordinary commit on the
   default branch is enough: stamped `merge_base_is_head` when it is `HEAD`, not
   when it reaches the scored branch through a merge. Each is a git write the
   runner is told not to do (`runner.md:92`) and the reflog records; the
   meta-judge scores interactive turns (`skills/oracle-hook/SKILL.md:4-7`),
   which `runner.md` does not govern. The guarantee is strongest where
   the base comes from a remote the change cannot write (a CI checkout).

### Relationship to existing ADRs

Nothing is superseded.

- **ADR-0022** (freeze against parsed ACs) — unchanged. It fixes *what* is
  hashed; this ADR fixes *where the expected value is read from*.
- **ADR-0023** (colocated spec-oracle artifacts) — a prerequisite, not amended.
  Colocation is what gives a spec-oracle a base copy.
- **ADR-0005** clause 2 / **ADR-0024** (frozen eval harness) — extended: for
  eval-authoring components, the definition-hash expected values come from the
  tracked base copy; the change lands in the shared harness.
- **ADR-0002** (gate contract) — anchored refusals are exit 2 with distinct
  reasons; the anchor is an additive payload field (clause 2).
- **ADR-0008** / slice 003-07 dirty-tree preflight, and spec 042-04's
  `start_head` — reused unchanged: the preflight is what makes the start commit
  a faithful copy of the run's starting tree (layer 3, and the input to layer
  2); the anchor guards the middle.
- **ADR-0049** (campaigns) — the persisted per-item base sha is a natural
  configured base; Option C is rejected here for the same reason ADR-0049 found
  no servo-held secret.
- **ADR-0001** — `docs/architecture.md:282` cites its "filesystem-only trust
  model". ADR-0001's subject is jig coupling; this ADR keeps the posture it is
  cited for (filesystem plus read-only git, no new trust infrastructure).

## Consequences

**Becomes easier:**
- A run that edits `checks.json` and its recorded hash, an anchored eval
  definition, or `oracle.sh` is refused instead of scored.
- Every freeze result names what it was anchored to, which spec 046 can carry
  into evaluation evidence.
- Changes to an oracle show up as ordinary diffs against the base, so review
  sees them.

**Becomes harder:**
- Approving or installing an oracle becomes a commit that has to exist before
  an anchored run trusts it: on the default branch for the full anchor, on the
  branch for in-run protection only (or the base is configured explicitly).
- CI checkouts must fetch the base (a depth-1 clone falls back to the start
  commit when a loop runs there, else to the worktree).
- Each enforced score adds a few read-only git processes per component.
- The threat-model paragraph in `docs/architecture.md` has to be rewritten to
  match.

## Assumptions

- **Probed 2026-11-21 (git 2.43):** `git show <rev>:./<path>` resolves a
  repo-relative path from a subdirectory target and from a linked worktree. A
  missing path and an unknown rev both exit 128, so the resolver must verify the
  rev (`rev-parse --verify <rev>^{commit}`) before testing the path
  (`cat-file -e`).
- **Probed 2026-12-21 (git 2.43, scratch repo):** with `main` checked out,
  `git merge-base HEAD main` after a commit is that commit, while
  `git merge-base <start> main` stays at the start commit. On a branch, both
  stay at the fork point after a commit on the branch; after a merge of an
  advanced `main` into the branch, `merge-base HEAD main` moves to `main`'s tip
  and `merge-base <start> main` stays at the fork point. Layer 2 relies on this
  (constraint 2).
- **Unverified:** `merge_base_is_head` (constraint 3) is a coarse signal. It
  also fires when no commit was made, for example on heartbeat's dispatch
  worktree, created at `HEAD` on its own branch (`heartbeat.py:1828-1839`),
  and it misses a commit that reaches the scored branch through a merge
  (constraint 6). It is read only as "not a full layer-2 anchor", never as
  evidence of tampering; kill criterion 1 counts it by caller.
- **Unverified:** every host servo supports runs the oracle with git on `PATH`
  and the object database readable. A host sandbox without git gets the
  worktree fallback.
- **Unverified:** typical targets resolve a default branch locally.
  `heartbeat.py:471-473` notes `origin/HEAD` is unset on many clones; the
  `main`/`master` names, local branch first, cover the common case, and a
  target with neither falls to layer 3 or the worktree, visibly.
- **Unverified, and load-bearing for layer 2:** approved oracles exist on the
  default branch before branch runs score them. Overlays are per slice
  (`docs/architecture.md:262`), so a slice planned on its own branch has no
  merge-base copy unless its oracle lands first, and servo has no committed
  overlay of its own to show which happens (no `*/oracle/*/checks.json` in
  `git ls-files`, 2026-12-21). **Observed by** the anchor stamps: the share of
  enforced evaluations with `source: merge_base` and no `merge_base_is_head`
  reason, against `source: start_commit` or `kind: worktree` with reason
  `no_base_copy`, counted over the spec-oracle ledger rows (spec 045-01), the
  eval ledger records (045-03) and the gate ledger spec 046 writes
  (`.servo/gate-ledger.jsonl`). `merge_base_is_head` stamps are counted apart,
  by caller. Kill criterion 1 reads this count.
- **Unmeasured:** the per-score cost of the extra git calls is small next to
  component runtime.

## Kill criteria

- **Approved oracles are not on the default branch when branch runs score
  them** (the load-bearing assumption above). If most enforced evaluations come
  out at the start commit or the worktree with reason `no_base_copy`, layer 2
  protects little and earlier branch commits to an oracle go unchecked;
  revisit, for example with tooling that lands an approved oracle on the
  default branch first, or by dropping layer 2 for the start commit alone. If
  most come out worktree-anchored (oracles never committed, bases unresolvable,
  callers with no start commit), the anchor protects nothing; revisit with
  Option C or E. A `merge_base` stamp with reason `merge_base_is_head` does not
  count as layer 2. If those make up most of a caller's results, layer 2 is
  `HEAD` for that caller and stops nothing a commit can do; revisit by giving it
  a start commit (Open questions).
- **The base is routinely configured to the branch tip** to get past
  refusals. Anchoring has then degenerated to the status quo with extra steps.
- **A supported host cannot run read-only git** in the scoring process.

## Open questions

- Should unattended surfaces refuse a worktree anchor instead of stamping it?
  Proposed: stamp first, decide from the evidence spec 046 records — the same
  observe-before-enforce rollout as
  [jig ADR-0070](https://github.com/ramboz/jig/blob/main/docs/decisions/adr-0070-gate-modes-off-observe-enforce.md).

  **Resolved (owner, 2026-12-21):** not yet. Stamp the worktree anchor now and
  decide from the evidence spec 046 records, as proposed.
- Should the loop default the configured base to its recorded `start_head`
  (`loop.py:4501`) when no default-branch merge-base resolves?

  **Resolved (owner, 2026-12-21):** yes; it is now layer 3 of the layered
  anchor (constraint 2). This revision refines the answer: the start commit is
  its own layer below the merge-base, not the configured base, and it applies
  when the merge-base has no copy of the artifact as well as when none
  resolves. Round 3 adds, without changing the answer: when the caller has a
  start commit, layer 2 is computed from it too (constraint 2).
- Untracked `.servo/` copies (preset eval configs, installed runtime): give them
  a tracked home (ADR-0023-style), or pin them from the base-anchored
  `oracle.sh`? A follow-up, not this ADR.
- Version skew of the referenced, unvendored `checks.py`
  (`docs/refinement-todo.md:719`) is orthogonal: plugin files have no base copy.
  It stays open.
- The meta-judge has no start commit (constraint 5), so a Stop-hook score of
  an oracle committed only on the branch is worktree-anchored, and on the
  default branch its layer 2 is `HEAD` (`merge_base_is_head`). Should a
  session-start hook record one for it?
- heartbeat verifies a dispatch worktree it has just created at `HEAD`, before
  the loop runs there (`heartbeat.py:2625-2644`), so when the target is on the
  default branch it stamps `merge_base_is_head` though nothing has run there
  yet. Should it pass that commit as its start commit? (Campaign re-checks
  already have a natural configured base, ADR-0049's per-item base sha.)
