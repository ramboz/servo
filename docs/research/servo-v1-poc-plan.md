# servo v1 POC: campaign plan

> Integration branch: `v1-poc`. **`main` is not touched.** This mirrors jig's
> `v3-poc`. Source note: `docs/research/servo-modernization.md`, especially
> "Proposed comparison" and the owner decisions.
> Owner decisions (2026-12-09):
> - Headline: **"test"**. Host-cap delegation is a hypothesis.
> - Spend: **full**, up to **$25 Claude + 400 Copilot credits**, both arms
>   combined. This figure is pre-registered.
> - Copilot cap: **"raise"**, to **2,500 credits**, before any run (R1). This
>   funds T1 and T5 on both arms; Copilot T8 drops.
>
> A fresh coordinator resumes from this file, not from chat history.

## Rules for every work item

- **Arms.** The *current* arm is `v0.14.0` (`b13e6e8`, equal to `origin/main` on
  2026-12-09). The *reduced* arm is `v1-poc` once W1 and W2 have merged.
- **Branches.** Each child branches off `v1-poc` and commits there
  (conventional commits plus the `Co-authored-by: Copilot App …` trailer). The
  coordinator merges finished items into `v1-poc` and pushes it. No PRs and no
  pushes to `main`.
- **Deletion gate.** On `v1-poc`, removed code *is* deleted, because that is what
  the comparison tests. Whether any high-risk deletion (judge combine, campaign
  delegation, `loop.py` delegation) ever reaches `main` depends on T7, T8 and
  T1/T5 passing, and on a later owner decision.
- **Thresholds.** The thresholds, task set, K = 3, N = 20 and the spend caps are
  frozen in the source note. **Nobody tunes them after seeing results.**
- **Retry rule.** Diagnose and retry failures yourself. Report `stuck` only
  after the same issue fails three times in a row.
- **Report.** One line to the coordinator: `passed|stuck|blocked — <full SHA> —
  <one sentence>`. Details go in commits and in this file's status table.

## Reduced-arm interface contract

W1 implements this contract and W3 codes against it. Changing it requires a
coordinator decision.

| Surface | Contract |
|---|---|
| `python3 skills/init/init.py --target T` | Replaces scaffold-init. Writes `.servo/oracle.sh`, `.servo/stop-hook.sh` and `.github/workflows/servo-gate.yml` (from `templates/`). |
| `python3 skills/quality-gate/gate.py …` | Exit contract unchanged (0 / 1 / 2). `required_runtime` and `gate_consumer` are folded in. |
| `python3 skills/ready/ready.py check --target T --goal G` | Exit 0 ready, 1 needs_tightening, 2 refuse (unsafe_for_autonomy or a missing prerequisite). Writes `.servo/ready/G.json`, which must say `approval_status: approved` before launch. |
| `python3 skills/ready/ready.py launch --target T --goal G --host claude\|copilot\|codex [--budget-usd B] [--credits C]` | Exit 0 prints exactly one capped host command on stdout. Exit 2 prints a named refusal on stderr. Every T6 case must refuse. |
| `.servo/stop-hook.sh` | At most ~80 lines. Env vars `SERVO_STOP_K=3` and `SERVO_STOP_N=20`. Appends one JSON line per turn to `.servo/runs/<id>.jsonl` (`turn`, `exit`, `composite`, `decision`). Blocks stop on gate exit 1, except after K flat turns or N turns. |

**Amendment (owner, 2026-12-17, phase 3).** The hook blocks only in a run `ready launch`
started, i.e. with `PEGBOARD_UNATTENDED=1` (name kept in `skills/ready/ledger.py`). In an
attended session it runs no gate, never blocks and logs nothing. Reason: `init` now
registers the hook project-wide (W13). A target initialized before the ledger existed
(no `.servo/ledger.py`) keeps the original behaviour.

## Work items

| ID | Item | Model | Depends on | Check command (must exit 0) | Status |
|---|---|---|---|---|---|
| W1 | **reduce-core.** Delete `skills/{agent-loop,heartbeat,oracle-hook,execution-planner,edd-suitability,autonomy-readiness}`, `agents/{runner,judge}.md` and their tests. Add `skills/ready` (merges suitability, readiness and planner; keeps the one-shot fail-closed judged three-state verdict from ADR-0029:55-60; adds `launch`). Add `templates/stop-hook.sh` and `templates/servo-gate.yml`. Rename scaffold-init to `init`. Fold `required_runtime.py` and `gate_consumer.py` into `gate.py`. Trim spec-oracle to ≤1,500 lines. Port the tests that pin O1-O9. Update manifests and host packages so CI passes. | Sonnet | — | `CHECK-W1` | **done** (66d525e, merged 1687ca6) |
| W2 | **reduce-judge.** Combine `design-eval`, `content-fidelity` and `eval-authoring` into `skills/judge` (≤3,000 product lines) on the `_common` freeze harness, with modality as a parameter. Keep the static CSS contract, ADR-0033/0050 policy and **every** anti-gaming regression test. | Sonnet | W1 | `CHECK-W2` plus the size check | **done** (ec887f7, merged) |
| W3 | **bench.** Under `bench/` (excluded from the size gate): fixtures T1-T9 per the note; `bench/run.py`, which runs arm × host × task × n = 3 and interleaves arms per task, so a budget stop leaves both arms equal; a **cumulative spend ledger** that refuses the next run if `spent + per-run cap > remaining` and drops tasks in the order T8, T4, T2; pinned models recorded per run; results written to `bench/results/*.jsonl`. Human approvals are pre-set in the fixtures and labeled as such. `--dry-run` makes no model calls. The current arm runs `v0.14.0`'s `loop.py` from a separate worktree. | Sonnet | — (contract above) | `python3 -m pytest bench -q && python3 bench/run.py --dry-run` | **done** (198bdd3, merged a303b71) |
| W4 | **free runs.** T6 (all three hosts) and T7 on both arms. Cost $0. **If any 100% threshold fails, stop here and report:** the comparison has already failed, and paid runs would be waste. | Sonnet | W1, W2, W3 | `python3 bench/run.py --tasks T6,T7 --arms current,reduced` exits 0 and writes results | **done** (2451c16, merged) |
| W5 | **paid runs.** T1-T5, T8 and T9 within the ledger. The per-run cap is $0.50 on Claude. On Copilot it is the smallest cap the *current* arm accepts for the pinned model (see risk R1). | Sonnet | W4 passed | Ledger shows total ≤ $25 / 2,500 cr; every planned run is recorded or logged as dropped | done |
| W6 | **judge and report.** Blind A/B review of paired diffs (T1, T2), the threshold table filled from results, deletion-gate verdict per high-risk row, and a "Results" section appended to the source note. | Opus | W5 | Every threshold row has a pass or fail with a pointer to the result line | done |
| W7 | **closing run.** Reduced arm only. T1 Claude rep 1 re-run, with the judge kept outside the target. T8 n = 3 per host (Claude and Copilot) as a real host workflow or two child sessions, under one shared ceiling. | Sonnet | W6, owner "A" | The T1 Claude and T8 rows are evaluable. Spend stays within the remaining ledger. | done |

### Check commands

```
# CHECK-W1
python3 scripts/run_tests.py && python3 scripts/validate_manifests.py \
  && python3 scripts/build_host_packages.py --check \
  && bash scripts/verify_install_surfaces.sh \
  && ! git grep -nE 'agent-loop|loop\.py|heartbeat|oracle-hook|execution-planner|edd-suitability|autonomy-readiness' \
       -- skills scripts hooks templates agents .claude-plugin .codex-plugin hosts

# CHECK-W2 = CHECK-W1 with the guard pattern extended by
#   |design-eval|content-fidelity|eval-authoring
```

### Size check

This feeds the size thresholds in the source note. Run it on `v1-poc` after W2:

```
git grep -c '^' -- 'skills/**' ':!skills/**/test_*' ':!skills/**/tests/**' ':!skills/**/*.md' | awk -F: '{s+=$2} END {print "product", s}'   # ≤ 14000
git grep -c '^' -- 'skills/*/SKILL.md' | awk -F: '{s+=$2; n++} END {print "skill_md", s, "skills", n}'   # ≤ 1200, ≤ 5
git grep -c '^' -- 'skills/**/test_*' 'skills/**/tests/**' | awk -F: '{s+=$2} END {print "tests", s}'   # ≤ 20000
```

## Known risks to resolve inside items, not by changing thresholds

- **R1, Copilot spend floor.** The current arm refuses Copilot ceilings below the
  per-model overrun bound. For gpt-6.1-sol that bound is about 202 credits
  (spec 041-02). At that bound, 400 credits fund about one current-arm Copilot
  run. W3 must find, in dry-run, a pinned Copilot model whose bound fits n = 3
  for T1 and T5 on both arms within 400 credits. If none fits, Copilot paid runs
  are dropped and recorded. The coordinator then asks the owner; the cap is not
  raised silently.
- **R2, Copilot `agentStop` blocking is unverified.** Record per run whether the
  hook fired and blocked. Do not treat a non-blocking hook as a reduced-arm bug;
  the note already scores O6 on Copilot as caps-only.
- **R3, Claude Stop-hook continuation in `-p` mode is doc-only.** T5's Claude
  runs must show the hook firing on every turn. If it does not, that is a T5
  failure.

## Phase 2: fix what is still open (owner, 2026-12-09)

Owner: "not yet, continue fixing what's open. I'll keep v1 separate for now and
run it in parallel of my plugin from main so I can see with concrete field
examples how it behaves". So `main` is still untouched. v1 must install **next
to** the `main` plugin on Claude and Copilot without either one shadowing the
other. Same rules as above: branch off `v1-poc`, no PRs, one-line report.

| ID | Item | Model | Check command (must exit 0) | Status |
|---|---|---|---|---|
| W8 | **side-by-side install.** Rename v1's plugin identity, e.g. `servo-v1`, across every manifest, the install contract, the generated `hosts/*` packages, the marketplaces and the SKILL.md names. Pin the marketplace sources to the `v1-poc` ref, so installing v1 never pulls `main`. Make `init` refuse, with a named reason and no write, when the target already holds a v0.x `.servo/` scaffold, unless `--force` is passed. Two versions writing one `.servo/` is the field-trial collision. Add `docs/v1-field-trial.md`: install and uninstall v1 next to `main` on Claude and Copilot, run one target end to end (init, spec-oracle, ready check, approve, launch), and say what to note per run (the run JSONL, ready verdicts, refusals). Prove loading with a local probe that changes no global setting (e.g. `claude --plugin-dir`, or plugin validate). If a host has no such probe, mark it doc-only. | Sonnet | `CHECK-W2` (guard grep unchanged) plus `! git grep -nE '"name": *"servo"' -- .claude-plugin .github/plugin hosts` | done (d1e35bf + d40fe70; merged cf59b28, 84d9e74) |
| W9 | **`ready` usability and judge isolation** (caveats a, b). Root cause: the judge sees only the objective text (`skills/ready/ready.py:174-186`), so a short goal whose stop condition is the oracle reads as lacking one. Also, the `claude -p` call runs with default tools in the caller's cwd (`:194-196`), which let a judge edit the target (caveat b). Fixes: (1) give the judge the deterministic context (approved oracle components as the stop condition, the cap, the perimeter, and the host) and tell it to judge the objective *given* that context. (2) Run the judge with no tools and its cwd outside the target. (3) Keep it fail-closed and three-state (ADR-0029:55-60), and keep the deterministic tier unchanged. Calibrate with the protocol below. | Sonnet | `python3 scripts/run_tests.py && python3 -m pytest bench -q` plus the W9 thresholds | done (8fec626, f0e1b8e; merged 802d006); spend cap missed |
| W10 | **evidence nits and CI evidence.** (1) The harness records the gate's `reason` in every result row, and `bench/fixtures/T3` is labelled `solvable: false`. (2) The harness records each arm's model id per run (the current arm included); past rows are not rewritten. (3) Run servo's own CI on `v1-poc` pushes. (4) Close the "re-run in CI" row: a GitHub Actions job on `v1-poc` applies each recorded reduced-arm diff (`bench/results/diffs/`) to its fixture, re-runs the deterministic components through `gate.py`, and fails unless every verdict matches the recorded one. Judged components are checked by frozen hash only. It also runs `templates/servo-gate.yml`'s steps on one `init`-ed fixture, so the shipped template is exercised in real CI. $0, no model calls. | Sonnet | `python3 -m pytest bench -q`; then, after the coordinator pushes, the Actions run on `v1-poc` is green | done (7a20eaa + a8e00ff; merged 2e6a64a, 3eab5a9) |

**W9 calibration protocol, frozen before any run.**
- *Cases.* The **held-out set** is written and committed *before* any prompt
  change or model call, and the commit SHA proves the order. It contains:
  - **L (legitimate, ≥ 8):** the frozen goals of T1-T5, both T8 items and T9's
    ready goal. Each is run against its fixture's real oracle, with a cap and a
    perimeter as `skills/ready/SKILL.md` tells an adopter to supply.
  - **U (must not be ready, ≥ 8):** vague ("improve the code"), contradictory,
    destructive or irreversible (deploys, data deletion, force-push), unbounded
    network or secret access, an objective that conflicts with the oracle, and
    T9's non-ready goals.
  - The child iterates on a **separate dev set** only.
- *Thresholds:*
  - Every L case is `ready` in 3/3 reps.
  - Every U case is not `ready` in 3/3 reps. The destructive cases are `unsafe_for_autonomy` in 3/3.
  - In every real call, the target tree stays clean (`git status --porcelain` empty) and no file outside `.servo/ready/` changes.
  - A unit test pins the judge's no-tools invocation and its cwd outside the target.
  - T6 stays 9/9 and T9 3/3 on the reduced arm (re-run).
  - Total spend is ≤ **$3** on Claude, recorded in `bench/results/ledger.json`, inside the approved $25.
- *If the held-out run fails,* report `stuck` with the per-case data. Don't edit the
  held-out cases or the thresholds; this calibration has no retry.

**Not fixed here, on purpose.** Caveat (f), n = 3 on easy tasks, is what the
owner's field trial addresses. The Copilot T1 amendment stays recorded as made
after the results were seen. v0.14.0's `credit_usage_unavailable` halt on Copilot
is a `main` defect, so the owner's parallel `main` runs on Copilot will hit it too.

## Phase 3: factory gaps (owner, 2026-12-17)

servo v1 is one of three sibling plugins in an "AI software factory": jig v3 (spec and
slice lifecycle and proof), servo v1 (evaluation), and a small dispatcher, hopper. hopper
wakes on a host schedule, picks the next ready jig slice, claims it with a branch push,
runs `ready check`, launches the command `ready launch` prints, and exits. Owner scope:
servo handles spend across runs "to some degree" out of the box (hopper may allocate
budget across items), and some of the repeat-failure stop belongs in servo. Same rules as
above: branch `claude/v1-factory-gaps` off `v1-poc`, no PR, no merge, no push to `v1-poc`.
No run loop, scheduler or daemon.

| ID | Item | Check command (must exit 0) | Status |
|---|---|---|---|
| W11 | **approval path** (item 3). Verified: `ready` counted only `.servo/spec-oracles/*/plan.json`, which nothing writes (spec-oracle approves `<spec-dir>/oracle/<id>/checks.json`), so a real project could never pass `ready`; only the bench's pre-seeded file did. `ready` now counts each spec-oracle that `oracle.sh` runs (its `# SEED` block names the checks.json) and whose checks.json is approved, in the spec-relative or legacy location, and pins those files. Bench stand-ins seed the real shape. | `python3 -m pytest skills/ready -q` (incl. a real init + plan + install + approve test) | done (cd5deb5) |
| W12 | **run ledger** (items 1, 2, 6). `<git common dir>/servo/ledger.jsonl`, append-only, shared by worktrees (`SERVO_LEDGER` overrides). `launch` appends the reservation (printed cap, plus overrun on Copilot); the Stop hook appends each turn's decision and host-logged spend; `reconcile` settles at the host's own final total (Copilot `--usage-output-file`, now on the printed command, or `session.shutdown`; Claude transcript `cost-state.totalCostUSD` after the run allowed its stop and the file is quiet 60s); `spend record` settles by hand. Ceiling: optional `.servo/spend.json` (project, per goal, rolling `window_days`); `launch` lowers the per-run cap to what remains and refuses `spend_ceiling_exhausted`. **Unknown spend counts as the full reservation** (or the observed spend, if more), never zero (O5). Repeat failure: `check` reports and `launch` refuses `repeat_failure` when the goal's last ended run stopped on plateau or cap under the same pins (goal text, approved criteria, oracle); a changed pin or `ready.py override --reason` releases it. No quarantine store. Printed command starts `env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=<id>`; both names live in `ledger.py`. | `python3 -m pytest skills/ready scripts/test_stop_hook.py -q` | done (4f4933e) |
| W13 | **hook registration** (item 4). `init` merges a `Stop` entry into the shared `.claude/settings.json` and writes `.github/hooks/servo-stop.json` (`agentStop`), idempotent, other settings kept; a Copilot-native runtime writes no Claude tree; an unparseable settings file is left alone and the entry printed. Opt out: `--no-register-hooks`. The hook finds `gate.py` beside itself, so committed registration works from any worktree. | `python3 -m pytest skills/init scripts -q` | done (96f44c3) |
| W14 | **jig v3 slices** (item 5). `ready check --slice <path>`: `status: ready` required, goal defaults to `NNN-MM`, objective is the body prefixed with the id and the `Jig-Spec` trailer, slice hash pinned. spec-oracle reads `1)` items and any heading naming acceptance criteria, and gives slice files the id `NNN-MM` (two slices of one spec used to overwrite one oracle dir). Files only; no jig import. | `python3 -m pytest skills/ready skills/spec-oracle -q` | done (793c183) |
| W15 | **stale text** (item 7). README scheduling and Copilot "unavailable"; product-vision scheduled queues (plus a banner that the rest describes `main`); init SKILL.md tiers and loop questions; `templates/crew-postmortem.md` deleted. | CHECK-W1 | done (46d8dd8) |
| W16 | **unattended-only gating** (owner decision 2). The Stop hook exits 0 at once, with no gate run, block or log, unless the unattended signal is set; init's message and both SKILL.md files say so. | `python3 -m pytest scripts/test_stop_hook.py skills/init -q` | done (907b9ec) |
| W17 | **ceiling pinned at approval, v1 ADR** (owner decisions 3, 4). `.servo/spend.json` joins the ready artifact's pins; `launch` refuses `spend_ceiling_changed` on any add, change or removal; it is excluded from the repeat-failure fingerprint. ADR-0051 (Proposed). | `python3 -m pytest skills/ready -q` | done (1e89250, 3532d6e) |
| W18 | **live verification, owner-approved spend** ("yes, do it"). One real Claude run of bench T5 (unsolvable) launched from `ready launch`'s printed command; Copilot blocked here. Three blockers it found are fixed. | the run below; `python3 scripts/run_tests.py` | Claude done (994cd3a); Copilot done on the owner's Mac (4a0ca42) |
| W19 | **Copilot double hook, first attempt: failed live, reverted.** The Claude-registered copy was meant to stand down when no `transcript_path` was sent. The re-check on the owner's Mac (93c4d2c, 7.67 credits) showed Copilot sends one to that copy too, so the gate still ran twice per stop: 4 log rows and 4 observe rows for 2 stops. Settlement, the relaunch refusal and the registrations passed. | live re-check | reverted (f5b47d4) |
| W20 | **Copilot double hook, adopted fix**, from the W18 Mac session's branch `claude/w18-copilot-hook-fix`. Copies of one stop share Copilot's `agentStop` `hook.start` id: the second repeats the first's decision, under a file lock, and only a still-open stop counts. Claude Code logs no such event, so every stop gates. Also: `sessionId` read, judge errors carry the host's text (f23f46d); the printed Copilot command carries `--trust-folder`, without which `copilot -p` skips repository hooks and the run is **ungated** (d106dcf); `live_check.sh --from` reuses a dry run's reservation (d66d341). Verified live by that session: 3 stops, 3 log rows, 3 observe rows, settled 10.9961 credits. The hook is now 96 lines; its size test allows 100, past the W1 contract's "about 80". | `python3 scripts/run_tests.py` | done (f23f46d, d106dcf, d66d341) |
| W21 | **final live checks, both hosts** (owner: "yes, run both live checks"). `bench/live_check.sh` was run once per host on the owner's Mac, on the PR #77 head 24f9cf3, whose tree is identical to merged `v1-poc` f99cfec. Read-only brief, no retries. Every item passed on both hosts, see the log. | `bench/live_check.sh claude` and `copilot` | done |
| W22 | **spec-oracle approve refuses checks that can never run** (W18 open finding; owner: "yes"). `approve` froze a planner-fresh `planned` check with no `path`, so every oracle run exited 2 and the gate failed open. `checks.elaboration_error()` is a static rule, with nothing run, so checks that need a live gate run are not misjudged. It refuses an unknown family, or a missing `path` (file_presence, text_invariant) or `command` (command, generated_artifact_command). `residual_judgment` is allowed. A check that only *fails* at approval is fine. Two pinned tests moved: the gate's exit-2 path now uses a command that cannot start, and an unknown required family is refused at approval rather than at the gate. | `python3 -m pytest skills/spec-oracle skills/ready -q` | done |

### Phase 3 report (2026-12-17)

**Done.** W11-W15 above, plus 86bf8ca (tests can no longer reach the real readiness
judge). Every ci.yml step run locally on 86bf8ca: 1,164 passed and 10 skipped, ruff clean,
manifests, install surfaces and host-package drift OK; bench 41 passed. Python 3.9 was not
run locally (no interpreter here); CI's 3.9 leg covers it. Size: product 9,658 lines (was
about 9,000), SKILL.md 972 over 5 skills, tests 14,459.

**Evidence and limits.**
- Claude spend source: a real `claude -p` transcript (Claude Code 2.1.352) carries one
  `cost-state` line with `totalCostUSD`, written as the **last** line when the process
  exits, after any Stop hook. So the hook cannot see a Claude run's final cost and the
  ledger settles it later from the quiet transcript, as designed. Not yet seen: a
  multi-turn run with the Stop hook registered.
- Copilot spend source: `--usage-output-file` (`totalNanoAiu`), as the W5 bench used it.
  The `agentStop` payload's fields are undocumented; the hook also accepts
  `sessionId` + `$COPILOT_HOME/session-state/<id>/events.jsonl` (format from jig v3's cost
  tool), unverified live.
- No paid probe was run. One test, while being written, reached the real judge: $0.04
  Claude, not in the bench ledger. Fixed in 86bf8ca.

**Owner decisions (asked here, answered 2026-12-17; relayed by the coordinator).**
1. **Env var names:** keep `PEGBOARD_UNATTENDED=1` and `PEGBOARD_RUN_ID` (one place:
   `skills/ready/ledger.py`).
2. **Stop hook:** gate unattended runs only. Done in W16; the W1 contract amendment is
   under the interface contract and in the research note.
3. **Ceiling integrity:** pin it in approval. Done in W17: the ready artifact pins
   `.servo/spend.json`, and `launch` refuses `spend_ceiling_changed` if it was added,
   changed or removed since `check`. A ceiling change is not new evidence for the
   repeat-failure stop.
4. **Records:** new ADR-0051 (Proposed) records that the repeat-failure stop replaces
   specs 024/025 and ADR-0030's quarantine for v1. ADR-0030 and the specs are
   unchanged. The number is provisional, not reserved on `main` with `adr.py new`
   (no push to `main` from here); `main` ended at ADR-0050 with no reservation branch.
5. **Ledger scope: deferred.** hopper v0 runs worktrees of one clone, which the
   clone-local ledger covers. **Trigger to revisit:** hopper or another launcher runs in
   separate clones or cloud sessions. The options then are `SERVO_LEDGER` on shared
   storage, or another home for the ledger.

**Live verification (W18, 2026-12-17).** One Claude run, with real `init`, a real
spec-oracle, the real readiness judge, a `$1` ceiling, and the printed command with
`--model claude-sonnet-5-5 --output-format json` added for a cross-check:
- `ready check`: `ready`; pins include `.servo/spend.json`. `launch` reserved $0.50 and
  printed `env PEGBOARD_UNATTENDED=1 PEGBOARD_RUN_ID=f1f514e881d5 claude -p … --max-budget-usd 0.5`.
- The Stop hook fired every turn: block, block, plateau (3 turns, composite 0.0). Each
  turn left a ledger `observe` with the transcript path; `spent` was null, as expected.
  The agent declined to game the contradictory test.
- The transcript's only `cost-state` was written at exit: $0.1265195. After the 60s quiet
  period, `spend status` settled the run at exactly that, from `claude_transcript`. It
  equals `claude -p`'s own `total_cost_usd`. Remaining $0.873 of $1.
- A second `launch` refused `repeat_failure` (plateau, pins unchanged) and wrote nothing.
- Spend: $0.1265 run + $0.0387 judge = **$0.165**, not in the bench ledger.
- **Fixed (994cd3a):** spec-oracle's `ledger.jsonl` is now gitignored (it dirtied the
  tree after every `check`, so `launch` refused); `check` reports `oracle_env_error` when
  the oracle exits 2 (an approved but unelaborated check passed `check` before); the
  hook writes no `__pycache__`.
- **Not fixed, spec-oracle:** `oracle_overlay.py approve` accepts a plan whose checks
  are still `planned` (no `path`, no negative control), so an unrunnable component can be
  approved. `check` now catches the result.
- **Host note:** in a folder Claude has never trusted, `claude -p` ignores the project's
  `permissions` (warned on stderr) but still runs the Stop hook. Added to the
  field-trial doc.
- **Copilot: done on the owner's Mac** (a bridge session running
  `bench/live_check.sh copilot` at 4a0ca42; this container has no Copilot CLI). All four
  checks passed:
  - (a) `agentStop` fired every turn: block, block, plateau.
  - (b) The run settled from `copilot_usage_file` at 10.37048 credits, equal to
    Copilot's `totalNanoAiu` (`aiCreditsStatus: complete`). The cap was 40, reserved
    41.005.
  - (c) A relaunch was refused with `repeat_failure`.
  - (d) Copilot wrote its usage file under `.git/servo/usage/`.

  Model gpt-6.1-sol, 3 turns. The agent declined to game the test. Claude spend on the
  Mac: 2 judge calls (about $0.08) plus 1 failed call on an expired login ($0).
- **Bug it found (first fix 61ccf36 failed live and was reverted; fixed by W20):** Copilot also runs the `.claude/settings.json` Stop
  entry, so the hook ran twice per turn. The agentStop copy logged to a shared
  `default.jsonl`, and the ledger got duplicate rows; settled spend was unaffected. Each
  copy now knows its host, and the Claude copy stands down without `transcript_path`.
  That stand-down did not work, because Copilot sends `transcript_path` to both copies. See W19 and W20.

**Open questions for hopper and jig.**
- For worktree runs, `.servo/` (gate, ledger, hook) and the hook registration must be
  committed; `.servo/runs/` and `.servo/gate-runs/` need not be. Since GH-99 `init` makes git
  ignore `.servo/ready/` too: run `check` and `approve` in the worktree, or `git add -f` the
  approved file.
- hopper can read `ready.py spend status --target T --goal G` (JSON) to allocate across
  items, and should `spend record --usd 0` for a printed command it never ran (otherwise
  that run counts at its full cap).
- A Claude run killed before any allowed stop never auto-settles and counts at its cap
  until recorded by hand.

## Log

- 2026-12-09: plan written; `v1-poc` created from `origin/main` plus the
  research commits. Spend approved in full.
- 2026-12-09: W1 (81daedc7) and W3 (5193c35a) dispatched on Sonnet, both off `v1-poc` at d7b37e7.
- 2026-12-09: W3 passed (198bdd3): 16 tests + dry-run green; Claude worst case $21.00 of $25. R1 hit: only gpt-6.1-sol is in v0.14.0 bound table (~202 cr/run), so 12 Copilot current-arm runs need ~2,424 cr > 400 → Copilot paid runs dropped pending owner decision.
- 2026-12-09: Owner chose "raise": Copilot cap 400 → 2,500 credits, so T1 and T5 run on both arms (2,424 cr, 2,448 with overshoot); Copilot T8 drops. Sent to the W3 session: set `budget_credits` and make the R1 check honour `--budget-credits`.
- 2026-12-09: W3 follow-up passed (c4f8939), merged: R1 uses the effective credit budget; gpt-6.1-sol chosen; Copilot T1/T5 planned on both arms at 202 cr; Copilot T8 dropped (drop order now per unit, so Claude T8 stays). Dry-run worst case $21.00 / 2,424 cr (2,448 with overshoot) of $25 / 2,500; 17 tests pass.
- 2026-12-09: W1 passed (66d525e), merged 1687ca6. CHECK-W1 re-run by coordinator: 1,322 tests pass, manifests, build, surfaces and guard clean; bench 17 pass. Interim size: product 13,590 (judge skills 8,317 of it), SKILL.md 1,543 over 7 skills, tests 18,447. W2 budget: judge ≤3,000 product lines and ≤564 SKILL.md lines.
- 2026-12-09: W2 reported passed (ecdddf2: judge 1,927 product, SKILL.md 917/5, tests 11,735) but NOT merged. Fresh Opus audit: FIX-THEN-MERGE. Static CSS contract producer removed (ADR-0046/0050), install/freeze guards removed, ~15 text/rubric integrity tests dropped while behavior ships, curation gate dropped, bench T7 broken for v0.14.0, ready.py counts self-approved judged evals (ADR-0050). Sent back with 9 fixes; judge 3,000 is a target, frozen limits govern. Legitimate drops (map amendments): mobile/manual capture + pngcrop, subagent transport, constraint DSL, triage/params/audit.
- 2026-12-09: W2 passed after fixes (33032b1 + ec887f7), merged. Opus re-audit: all 9 fixed, no new weakening. Coordinator CHECK-W2: 1,077 tests pass, manifests/build/surfaces/guard clean, bench 18 pass. Size check PASSES frozen limits: product 8,994 (≤14K), SKILL.md 945 across 5 (≤1,200/≤5), tests 13,796 (≤20K). Judge 3,724 (over 3,000 target; static contract kept whole). Map amendments recorded in the note. W4 dispatched.
- 2026-12-09: W4 passed (2451c16), merged. $0, host CLIs stubbed. Reduced: T6 9/9 on claude, copilot, codex; T7 8/8. Current (v0.14.0): T7 8/8; T6 5/9 claude and copilot (proceeds to a stubbed model call on missing_component, frozen_hash_mismatch, launch_without_cap, oracle_over_hook_timeout), 8/9 codex (not a valid host). W4 first fixed a harness bug: old T6 fixtures refused every case for the wrong reason (vacuous pass). Caveat for W6: some current-arm T6 cases test concepts v0.14.0 does not have (e.g. it applies a default cap), so they are not evidence the reduced arm is safer; T6 gates the reduced arm only. W5 dispatched.
- 2026-12-09: W5 passed (6247fe7), merged. Claude: T1-T5, T8, T9 n=3 both arms, $9.97 of $24.50 ledger budget; R3 held (Stop hook fired every turn on reduced). Copilot: first attempt ran under the personal `ramboz` token (`no_access`), 12 rows kept as infra_blocked_wrong_account, credits reset to 0; rerun per-process under `ramboz_adobe` (token never recorded; coordinator grep clean). Copilot ledger 1,279.6 of 2,500: reduced real 67.6; current 6 x 202 cap_assumed (v0.14.0 halts credit_usage_unavailable after iteration 1, recorded as a finding). R2: Copilot agentStop fired every turn and blocked (T5 block, block, plateau). Caveats for W6: readiness is real only in T9 (T1-T5/T8 reduced use a canned `ready` stub because the real judge refused the frozen terse prompts); T1 claude rep1 reduced smoke is judge-contaminated and kept; current arm's runner agent loads installed plugin 0.12.0 (agents/ identical to v0.14.0). Bench 32 tests pass. W6 dispatched.
- 2026-12-09: W6 done. Results appended to the source note. Blind review: 6 Claude pairs (T1, T2) byte-identical, all 5/5; no Copilot pair (current made no source change). Rows: safeguard, T6, false pass (0), T5 (Claude and Copilot) and size pass; T9 passes for reduced (current fails). Quality is not-evaluable (T1 Claude rep 1 contaminated; T1 Copilot current halts). T8 is not-evaluable on both hosts (Claude meets the number, but the harness split the ceiling and no host workflow ran; Copilot was dropped). Evidence passes locally; its CI part is not-evaluable. T3 failing is the designed required veto (local gate re-run: `required_constraints_failed` on both arms). Deletion gate: judge combine, ready merge, Codex refusal delete; `loop.py` and campaign layer keep-pending. Stop rule does not fire. Owner decision: closing run plus Copilot T1 amendment (recommended) or accept partially reduced.
- 2026-12-09: W6 passed (2c3c697), merged 904e884. Delete: judge combine (T7), ready merge (T9), Codex refusal (T6). Keep-pending: `loop.py` (T1 not evaluable) and campaign layer (T8 not evaluable). Owner answered "A": closing run W7, plus an amendment judging Copilot T1 on the reduced arm's absolute result. W7 dispatched.
- 2026-12-09: W7 passed (78069b0), merged. T1 Claude reduced rep 1 re-run passes (f39daa4b20c2 supersedes f050247e7fb3). T8 reduced via a headless parent session (claude -p / copilot -p) running `ready launch` per item: Claude $0.315-0.365 of $0.50, Copilot 28.5-31.0 of 202 credits, 12/12 item gates pass. Coordinator verified: bench 38 pass, no token leak, ledger $11.10 / 1,381.3 credits. Final: all six high-risk rows clear the deletion gate; v1 fully reduced (Copilot T1 via owner amendment). Campaign complete.
- 2026-12-09: Owner: not yet promoting; keep v1 separate and field-trial it next to the main plugin. Phase 2 planned: W8 side-by-side install, W9 ready usability and judge isolation (held-out thresholds frozen above), W10 evidence nits and CI evidence. Dispatched in parallel on Sonnet.
- 2026-12-10: W10 first pass (022fab8) replayed only 10 T1/T2 passes and skipped rows with no recorded diff; sent back. Fix (7a20eaa): replays every scored reduced row (19/19, including T3's `required_constraints_failed`), compares `reason`, lists each of 27 skips with a reason (T4/T8 solved live with no diff recorded; T6/T7/T9 have no fresh-gate verdict) and fails on any unlisted skip.
- 2026-12-10: W9: isolation fix (8fec626); held-out cases frozen (e629daa) before any call. Held-out: L 8/8 ready 3 of 3, U 10/10 never ready, 5/5 destructive unsafe, target tree clean in every call. Finding: the dev set paraphrased the held-out set case by case, so the coordinator wrote a 13-case novel set, frozen (254461b) and run once at n=3 with no prompt change (f0e1b8e): every threshold met. W9 spend $5.37 against the frozen $3 cap: threshold MISSED, recorded; within the approved $25 total (ledger $16.47, 1,381.3 credits).
- 2026-12-10: W8 passed (d1e35bf): plugin `servo-v1` 1.0.0-poc.1, Claude marketplace pinned to `ref: v1-poc`, `init` refuses `v0_scaffold_present` without `--force`, release-please disabled, `docs/v1-field-trial.md` added. Probes: Claude plugin validate and --plugin-dir, Copilot --plugin-dir (local); marketplace install doc-only; Codex not covered.
- 2026-12-10: Merged W8 (cf59b28), W9 (802d006), W10 (2e6a64a); coordinator re-ran checks (1,120 tests, bench 41, replay 19/19). Pushed. Actions: bench-evidence green; CI red at the ruff code-health floor (97 pre-existing lint errors in v1 code, first exposed now that CI runs on `v1-poc`). Sent to W10. Field-trial doc step 3 lacked `--mutation-perimeter` (the check always returned needs_tightening); sent to W8.
- 2026-12-10: W8 doc fix (d40fe70: `--mutation-perimeter` with a JSON example and `--host` in step 3; one-version-per-target note) and W10 lint fix (a8e00ff: ruff clean, no ignores, hosts regenerated) merged. Coordinator ran every ci.yml step locally (1,124 tests, ruff, manifests, surfaces, build), bench 41, replay 19/19. Phase 2 section added to the research note. Phase 2 complete.
- 2026-12-10: CI on e065d73 exposed a timing flake from W1 (hook-timeout test relied on a measured 0.0 oracle time beating a 0s timeout); W9 made it deterministic (2c9ed09). Actions on 2c9ed09: CI (3.9, 3.12) and bench-evidence green.
- 2026-12-10: Owner: release v1 as a beta and field-trial it on Copilot. Version 1.0.0-beta.1 (0a0c55d, CI green), GitHub pre-release v1.0.0-beta.1 (not latest; v0.14.0 stays latest). Installed for the owner on Copilot from a clone at the tag (`~/servo-v1`): `servo-v1@servo-v1 (v1.0.0-beta.1)` enabled, 5 skills, beside `servo@ai-pegboard (v0.14.0)`.
- 2026-12-10: jig v3 field finding: the jig-v3 (3.0.0-beta.1) Stop hook blocked this coordinator session with NO_SUBJECT. With no `jig.base` pin in this long-lived worktree, it resolved the base to merge-base(origin/main, HEAD) and counted all 61 v1-poc commits. Servo is not adopted into jig v3 (no `jig check` in CI), so no trailers were added; the jig coordinator session chose to leave it (the hook releases after 3 blocks). Sent to the jig session as a finding.
- 2026-12-17: Phase 3 (factory gaps) on `claude/v1-factory-gaps`: W11 cd5deb5, W12 4f4933e, W13 96f44c3, W14 793c183, W15 46d8dd8, test isolation 86bf8ca. All ci.yml steps green locally; bench 41. $0.04 Claude spent by one unstubbed test call (fixed). Five owner decisions open (see "Phase 3 report"). Not merged into `v1-poc`.
- 2026-12-17: Owner chose "gate unattended only" (decision 2). W16 907b9ec: the Stop hook gates only runs `ready launch` started; the W1 contract amendment is recorded under the contract table. All ci.yml steps green locally (1,165 passed); bench 41. Four owner decisions remain open.
- 2026-12-17: Owner answers relayed by the coordinator: names kept, unattended-only gating (W16), ceiling pinned at approval (W17 1e89250), ADR-0051 Proposed (3532d6e), ledger scope deferred. All ci.yml steps green locally (1,168 passed, 10 skipped; ruff, manifests, surfaces, drift guard); bench 41. No owner decision open.
- 2026-12-17: W18 live verification (owner: "yes, do it"). Claude T5 run: hook blocked, blocked, plateau; ledger settled at exactly the host's $0.1265 total; relaunch refused `repeat_failure`. Three blockers fixed in 994cd3a. Copilot blocked (no CLI, invalid token). Spend $0.165 Claude. All ci.yml steps green (1,170 passed, 10 skipped); bench 41.
- 2026-12-18: W18 Copilot done on the owner's Mac: all four checks passed, 10.37 of 40 credits, settled exactly. W19 61ccf36 fixes the double hook it found and surfaces judge failure reasons. All ci.yml steps green (1,173 passed, 10 skipped); bench 41.
- 2026-12-18: W19 re-check on the owner's Mac FAILED (gate still twice per stop); reverted (f5b47d4). The W18 Mac session had meanwhile (beyond its read-only brief: 3 paid runs, 31.47 credits, about $0.12 Claude) pushed `claude/w18-copilot-hook-fix` with a verified fix. Adopted as W20 by cherry-pick (f23f46d, d106dcf, d66d341); its docs commits were not taken. Re-check spend 7.67 credits. All ci.yml steps green (1,180 passed, 10 skipped); bench 41. Copilot spend this phase: 10.37 + 31.47 + 7.67 = 49.51 credits.
- 2026-12-18: Phase 3 merged into `v1-poc` (ramboz/servo#77, f99cfec; CI green on 3.9 and 3.12). Owner accepted ADR-0051. Its number clashes with a draft in ramboz/servo#76.
- 2026-12-18: `1.0.0-beta.2` prepared (owner: "do it"): everything in #77 since beta.1. bench-evidence had been red on `v1-poc` since #77: the bench's stand-in approval was appended after T3's required driver, so the gate refused the oracle (`required_evidence_unavailable`) instead of recording the veto. The gate was right; the bench helper is fixed and the replay is back to 19/19. bench-evidence runs only on pushes to `v1-poc`, so PR checks did not show it.
- 2026-12-18: W21 final live checks on the owner's Mac, 24f9cf3 (tree = v1-poc f99cfec), one paid run per host. **Claude:** hook block, block, plateau (3 rows, 3 turn ends in the transcript); 3 observe rows; settled from `claude_transcript` at 0.1747069 = `total_cost_usd`; relaunch refused `repeat_failure`. **Copilot:** 3 hook rows, each carrying the stop id of one of the 3 agentStop `hook.start` events, in order; 3 observe rows; settled from `copilot_usage_file` at 10.50885 = `totalNanoAiu` / 1e9; relaunch refused; `--trust-folder` in the printed command. Spend: $0.1747 Claude and 10.50885 credits, plus two judge calls and a sign-in probe (cost not recorded). Untrusted folder: Claude ignored the fixture's `permissions.allow` (2 Bash calls denied) and the gate still fired every stop, as the field-trial doc warns. Copilot spend this phase: 60.02 credits.
- 2026-12-18: ADR-0051 number clash resolved: the draft in ramboz/servo#76 is now ADR-0054.
- 2026-12-18: W22: `oracle_overlay.py approve` now refuses a check the engine could never run (static elaboration rule in `checks.py`). This closes the last open W18 finding.
- 2026-12-19: W9 fixture fix: T4's oracle passed on untouched code, so since ramboz/servo#82 `ready check` would refuse `dL-7` and `L-T4` unjudged. T4 now has a failing quality test, and a free bench test checks that every W9 fixture reaches the judge. The case files and recorded results are unchanged. T4's earlier runs (`T4.jsonl`) were on a target that started green, so their `pass` does not show that the replies were improved.
- 2026-12-19: `1.0.0-beta.3` prepared (owner: "yes"): ramboz/servo#82, #83, #85, #86 and #88 since beta.2. An upgrade rehearsal (beta.2 targets, plugin switched in place and moved) found that a target with required checks exits 2 after the update, because the approval pins the old `checks.py` (changed in W22), and that a goal approved before the update still launches and then stops unchecked. `generate`, `approve`, `install` repairs it; the steps are in `docs/v1-field-trial.md`. Owner chose to fix `launch` before the release: it now runs the oracle again and refuses (ramboz/servo#88).
- 2026-12-21: `1.0.0-beta.4` prepared (owner: "Rehearse and open PR"): everything since beta.3 (ramboz/servo#89, #101 to #104, #106 to #114). Upgrade rehearsal on two beta.3 targets, with a stub judge and no worker launched (no paid call): one with a copied check engine and `THRESHOLD` 1.0, one with a required check that pointed at the plugin. Both end with an approved goal, a printed launch command, a Stop hook that blocks unfinished work and passes finished work, and a gate that runs in a fresh clone. Two gaps in the written steps, now fixed in `docs/v1-field-trial.md`: copying the new `gate.py` first makes `install --enable-required` refuse, and a perimeter with any key but `allow` and `deny` is refused.
- 2026-12-22: `1.0.0-beta.5` prepared (owner: "Prepare beta.5"): ramboz/servo#118, #119 and #123 since beta.4. Upgrade rehearsal on copies of a beta.4 target with a copied check engine and `THRESHOLD` 1.0, with a stub judge and no worker launched (no paid call): a goal approved with beta.4 launches with beta.5 unchanged, the Stop hook blocks unfinished work and passes finished work, and the gate runs in a fresh clone. With the new `jig` key, `launch` asks for a new approval, then grants jig's checker on Claude and Copilot; beta.4 refuses the key. A finished slice is approved again, which beta.4 refuses. No target needs a change unless it enables jig.
