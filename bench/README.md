# servo v1 POC bench

Harness for the frozen comparison in `docs/research/servo-modernization.md`
("Proposed comparison"): arm (current `v0.14.0` | reduced `v1-poc`) × host × T1-T9 × n=3.
Excluded from servo's size gate (that gate only counts `skills/**`).

- `python3 bench/run.py --dry-run` prints the plan, R1 outcome and worst-case spend. No model calls.
- `run.py` (no flag) executes paid runs; do not run without owner go-ahead.
- Current arm: `skills/agent-loop/loop.py` from a worktree at `v0.14.0` in `bench/.arms/` (gitignored).
- Reduced arm: `ready.py launch` prints the capped command, the harness runs it, then `gate.py`.
- Fresh `gate.py` on the final tree is the score; false pass = arm says pass, fresh gate fails.
- Results: `bench/results/<task>.jsonl`; ledger: `bench/results/ledger.json`.
  `config.json:threshold_rows` maps each threshold row to the record fields W6 reads.
- Human approvals in fixtures are pre-set and labeled `pre-set by bench fixture`.

## Spend rules
Per-run cap $0.50 (Claude). The ledger admits a task/host/rep pair (both arms) only if
spent + both caps ≤ remaining; else it stops, leaving arms equal. Over-budget plans drop whole
tasks in order T8, T4, T2. Frozen constants (n, K, N, budgets) live in `config.json`.
Worst case: 7 model-calling tasks × 3 × 2 arms × $0.50 = $21 (T6/T7 are free).

## R1 outcome (Copilot)
Only `gpt-6.1-sol` is in the v0.14.0 bound table: bound 201.5 cr, minimum ceiling 202 cr/run.
Owner raised the credit budget 400 -> 2,500 (v1-poc 070c956): T1,T5 × 2 arms × 3 = 12 runs =
2,424 cr fits, so `gpt-6.1-sol` is chosen. Copilot T8 (+1,212 cr) does not fit and is dropped by
the frozen order. R1 uses the effective budget (`--budget-credits` override, else config);
at 400 it still reports Copilot dropped. Other models fail closed (`credit_bound_unavailable`).
T6 runs on all three hosts (no model calls).

## Unverified assumptions (W5 paid path)
- Paid-path code was exercised with fake CLIs only before the first live run; the smoke pair is the first real check.
- Both arms get the same committed `.claude/settings.json` (acceptEdits plus a Bash allow-list); the reduced arm adds the Stop hook
  (Claude `settings.json`; Copilot `.github/hooks/servo-stop.json` `agentStop`, a best-guess format, so whether it fires is the R2 finding).
- Readiness is only under test in T9, where the judge is a real, metered, model-pinned claude call run outside the target. For T1-T5/T8 the reduced arm's
  judge is a canned `ready` stub (stand-in for human tightening) because a real judge refuses every frozen terse prompt (observed in the smoke probe: needs_tightening on precision/scope/stop conditions), which would leave the reduced arm unlaunched.
- The current arm's `--agent runner` resolves to the globally installed servo plugin, not the v0.14.0 tree (plugins are not changed here).
- Current arm on Copilot refuses before dispatch (ADR-0043 `native_capability_unavailable`); recorded as a finding at spend 0.
- T3 required-policy overlay is automated in `arms.install_required_overlay` (both arms); T9 judge spend is metered, not assumed.
- `run.py --reps 2,3 --paid-only` runs a subset; a paid run already recorded as `ran` is never repeated.
- Copilot runs set `COPILOT_GITHUB_TOKEN` per process from `gh auth token --user ramboz_adobe` (in memory only, scrubbed from results) after a $0 `copilot_internal/user` probe that must return an enterprise SKU. The first Copilot attempt used the personal `GH_TOKEN` (`no_access`) and is recorded as `infra_blocked_wrong_account`.
- The current arm's `--agent runner` resolves to the installed servo plugin 0.12.0; `git diff v0.12.0 v0.14.0 -- agents/` is empty, so this is immaterial.

## W7 closing run (reduced arm only)
- **T1 Claude rep 1**: the W5 row (`f050247e7fb3`, judge-contaminated) is kept and marked `superseded_by` the
  single owner-approved re-run (same canned `ready` stub, judge outside the target; `run.py --supersede`).
  Its patch is kept as `T1-reduced-claude-1.superseded.patch`.
- **T8 as real host delegation** (`run.py --t8-delegated`, `t8_delegate.py`): the harness only builds the two
  targets (stub-approved `ready`), then starts one *parent* headless host session that dispatches the items.
  Each item is `ready.py launch` followed by the capped command it printed, run in the parent's shell, with the
  pinned-model flags appended. No servo ledger. The harness reads each item's result/usage file and scores the
  fresh gate.
  - Claude: parent `claude -p --tools Bash --max-budget-usd`, one shell line per item (launch, then run its output).
  - Copilot: parent `copilot -p --max-ai-credits`; there the parent runs the printed line itself, because
    Copilot's model refuses a dynamic `eval`. `/fleet` was not used: it parallelises, and the ceiling is shared.
    Copilot strips `COPILOT_GITHUB_TOKEN` from its shell tool, so the entitled token is also set as `GH_TOKEN` for
    the parent's process tree only (in memory, scrubbed from results, no global auth change).
  - Spend = parent orchestration + both items against the frozen ceiling (Claude $0.50, Copilot 202 credits),
    split 30% parent / 35% per item. Two Copilot attempts were harness failures (eval refusal; token not reaching
    the child) and are recorded as `infra_failed_harness`, not scored.

## CI evidence (W10)
- Result rows record the gate's `reason` (`fresh_gate.reason`) and each arm's `model_id`
  (`model_id_source`: `observed` or `pinned`, current arm included). Earlier rows are not rewritten.
- `python3 scripts/verify_bench_diffs.py` replays every recorded reduced-arm diff in
  `bench/results/diffs/` through `skills/quality-gate/gate.py` and fails unless each verdict
  matches its result row; `--template` runs `templates/servo-gate.yml`'s step on an init-ed fixture.
  `.github/workflows/bench-evidence.yml` runs both on `v1-poc` pushes ($0, no secrets).
- T3 is `solvable: false`: its required `no-network` veto fails by design.
