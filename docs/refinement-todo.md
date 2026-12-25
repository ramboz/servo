# Refinement TODO

Decisions deferred during servo's own development (not the target-project refinement-todo that 001-04 will scaffold — that one lives in `<target>/.servo/refinement-todo.md`).

Each entry: heading, Deferred reason, Resolution trigger.

---

## v1: spec-oracle plans no checks for ordinary behaviour criteria

**Deferred:** `oracle_plan.py` sorts criteria into check families by keyword
(`_classify_family`: "exits 0", "exists", "contains" and similar). In the first live run
of a solvable jig slice (2026-12-18, v1 beta.2, Copilot) all five criteria came out as
`residual_judgment` and `checks` was empty, even for testable ones such as
"`slugify("Internationalization", max_length=5)` returns `inter`". The run passed only
because the five command checks were written by hand before it. An unattended factory
has nobody to write them, so a slice like this cannot get an oracle on its own.

**Needs an owner decision:** who writes the checks. Options: (a) recognise call/result
criteria ("`f(x)` returns `y`", "raises `E`") and generate command checks; (b) have a
model draft them, kept honest by the negative-control and approval steps; (c) have jig's
`spec` step write runnable criteria and servo only compile them. Whoever drafts them,
approval stays a human step today; decide whether that still holds in a factory.

**Related:** `ready check` refuses an oracle that already passes, but the default
`THRESHOLD` of 0.5 still lets a run stop with some criteria unmet (start at 0.4, stop at
0.6). Decide with the above whether criteria checks should all be required.

**Resolution trigger:** before servo runs jig slices without a person preparing them.

**Surfaced by:** the live slice run after v1 beta.2 (27.32 Copilot credits).

---

## v1: a sandbox for launched workers (ADR-0054, deferred)

**Deferred:** main's ADR-0054 (at `71e2da9`) ran launched workers in Claude Code's sandbox, or Copilot's
`--sandbox`, where it engaged. v1's ADR-0054 defers it. Spec 052 left a sandbox out on purpose
(`docs/specs/052-claude-launch-command/spec.md:33`). A sandbox that denies `.git` would break the worker's required
commits (`skills/ready/ready.py:290`, `:420`, bug 017), and one that hides the parent processes would break spec
053's time left (`skills/ready/SKILL.md:321-322`). Today the launch allowlist keeps the edit tools off the approved
files, and the Stop hook's comparison (bug 012) catches what a granted command writes.

**Resolution trigger:** a probe shows that Claude Code's sandbox lets the worker commit and still lets `ps` see the
`timeout` it runs under, or a field run's hook rows show a granted test command rewriting an approved file
(`changed` in `.servo/runs/<session>.jsonl`).

---

## v1: judge regression re-score (ADR-0053, spec 048), parked

**Deferred:** main's ADR-0053 (Proposed, parked by the owner on 2026-12-24) and its spec 048-01 to 048-03 (all
`DEFERRED`) re-score a judge against frozen labeled cases whenever its definition changes. Their anchors are gone on
v1: `judge.py` has no `audit` (`skills/judge/judge.py:420-421`; W2 dropped "triage/params/audit",
`docs/research/servo-v1-poc-plan.md:271`), and the three eval skills are one. Main's 048-04 measured the deleted loop
judge and is dropped. The parked ADR's own revision starts from servo-owned labeled sets per judge kind, measured
per release, and v1's `bench/` already keeps such sets: the readiness judge's frozen held-out and novel cases
(`bench/w9_cases.py`, `bench/w9_novel_cases.py`; protocol in the plan, `:119-138`) and the design judge's
anti-gaming replay (T7, `docs/research/servo-modernization.md:414`). The number 0053 is left unused on v1; main's
text stays at `71e2da9`.

**Resolution trigger:** a real eval's human `fail` labels reach the minimum main's 048-02 set, or a user reports
that a judge-code or transport change moved scores. Then write a v1 ADR that starts from `bench/`'s sets.

---

## v1: commit-bound eval evidence (spec 046), dropped

**Deferred:** main's spec 046 (at `71e2da9`) stamps every evaluation record with the tree it scored. Its anchors
(`state.json`, the loop's history, the campaign verifier) are deleted on v1, where neither the gate payload nor the
Stop hook's row carries a tree (`templates/stop-hook.sh:102-104`). jig v3 binds a review to a tree and judges
landing by content instead (jig v3's
[ADR-0084](https://github.com/ramboz/jig/blob/v3-poc/docs/decisions/adr-0084-landing-judged-by-content.md) and
[spec 145](https://github.com/ramboz/jig/blob/v3-poc/docs/specs/145-reviewed-tree-on-branch/spec.md)).

**Resolution trigger:** hopper, gauge or jig needs to know which tree a recorded `pass` scored; then add a `tree` to
the hook row and the gate payload.

---

## Native generic constraint actual-value extraction is unsupported

**Deferred:** ADR-0042's native file-v1 supports real constraint-free scored
outputs only. Acquiring candidate text does not produce the generic engine's
unbuilt actual-value measurements. Nonempty/invalid native constraints and native
fake-actuals refuse before judging; no input/reference substitution or SUT
command runner is hidden behind the transport.

**Resolution trigger:** A separately reviewed acquisition/measurement contract
with real actual-value extraction, frozen evidence and positive/negative
consumer proof. Do not amend the closed generic records or reinterpret file-v1.

---

## Copilot `agentStop` oracle hook is verified statically, not by live firing

**Deferred:** slice 032-04 installs servo's oracle `Stop` hook target-side as a
Copilot `agentStop` hook (`.github/hooks/servo-oracle.json` + a ported
`copilot_hook_adapter.py` in `.servo/hooks/`). A repo hook actually *firing*
under headless `copilot -p` is **not reliably observable** (inherited from jig's
113-08 finding), so the install is verified only *statically*: the emitted-JSON
shape (`skills/oracle-hook/test_hook.py::CopilotInstallTests`), the adapter
payload-reshaping + exit-forwarding unit test
(`skills/oracle-hook/test_copilot_hook_adapter.py`), and the mapped-or-unmappable
inventory (`docs/architecture.md`). We have **not** observed an installed
`agentStop` hook block a real premature stop and re-drive the next turn under a
live Copilot session.

**Resolution trigger:** Live evidence proves actual per-turn continuation
decisions and a bounded retry guard; then re-open 034-07 through normal readiness.
Session-end notification or preToolUse denial is insufficient. The existing
static adapter stays advisory, not a completed enforcing continuation gate.

**Surfaced by:** slice 032-04 (ADR-0038); the residual is enumerated in
`docs/architecture.md` "Copilot host hook inventory".

---

## Copilot native autonomy cannot uphold the requested monetary/context contract

**Deferred:** The September prototype normalized unknown spend to zero and left
the USD/context brakes inert. Current public `--host copilot` launch/resume paths
instead refuse before dispatch/target writes (034-02, ADR-0043); unknown spend is
null, not zero. Executed CLI 1.0.96-2 limits describe minimum-30 AI credits as a
soft post-response cap, not an enforceable USD ceiling. No owner relaxation has
been authorized. Native loop/checkpoints/planned/heartbeat execution is 034-03
DEFERRED, not completed by the refusal.

**Resolution trigger:** Executed native hard-budget capability, or a new explicit
owner-approved replacement monetary/credit policy, plus effective tool/context/
resume/whole-pass evidence and normal readiness review. Do not convert credits
to dollars by guesswork or count a limit flag as proof.

**Surfaced by:** Current [CLI contract](specs/034-copilot-installed-runtime/copilot-contract.txt)
and [ADR-0043](decisions/adr-0043-copilot-capability-boundaries.md).

---

## Copilot goal-driver fidelity under Autopilot is unverified (driver refuses)

**Deferred:** The native goal family remains unavailable, and 034-02 now also
refuses the native loop. An advisory agentStop adapter is not a replacement
for real per-turn oracle-gated continuation. No claim of equivalent autonomous
Copilot guardrails is made.

**Resolution trigger:** Both live per-turn continuation/retry-guard proof
(034-07) **and** 034-03's enforceable-budget/owner-policy, tool/context/resume/
whole-pass prerequisites must hold, followed by normal readiness review.
Hook evidence alone never lifts ADR-0043's autonomy refusal; Autopilot caps
alone do not establish the requested hard USD contract.

**Surfaced by:** slice 032-05 (ADR-0038); enumerated in `docs/architecture.md`
"Copilot host execution-primitive inventory".

---

## Copilot loop driver has no hard-error-envelope guard (soft failure scored, not env-erroring)

**Deferred:** The September loop adapter's result normalization lacks reliable
native error-envelope classification. Current public native autonomy refuses
before reaching that adapter; its fixture coverage is not current runtime proof.
Native authoring/frozen scoring use their separately verified invocation boundary,
not this historical success-shaped normalization.

**Resolution trigger:** Re-opening 034-03 requires real native success/error
classification alongside its hard-budget/tool/context contract; read-only
transport success does not complete native-loop support.

**Surfaced by:** slice 032-05 independent review (`jig:reviewer`, PASS with
low-severity findings, 2026-09-18); finding logged rather than papered over.

---

## ~~Shellcheck verification falls back to skip on dev machines~~ — RESOLVED 2026-05-15

**Resolution:** `scripts/shellcheck.sh` wraps both the local binary (preferred) and the `koalaman/shellcheck:stable` Docker image (fallback), exiting 127 only when neither is available. `ShellcheckTests.test_rendered_oracle_shellcheck_clean` now invokes the wrapper and skips only on exit 127, so on any dev box with Docker the assertion actually runs. Verified: 34/34 tests green with zero skips on this branch even though the local `shellcheck` binary is absent.

---

## ~~Jig-fallback failures are silent~~ — RESOLVED 2026-05-15

**Resolution:** `_jig_tdd_detect` now returns `(framework, status)` where status ∈ `{absent, success, failed, unknown}`. The four non-absent failure modes (timeout, OSError, non-zero exit, JSON decode, missing framework key, out-of-vocab framework) each emit a distinct stderr breadcrumb naming the failure cause. `detect_signals` consumes the status to set the manifest `detector` field to the detector actually *used* (jig only on `success`), not merely "jig present on disk". A silent jig regression is now impossible.

---

## No automated test for the jig-present detector path

**Deferred:** `JigFallbackTests` covers the no-jig branch for all five test frameworks; the jig-present branch is "exercised by manual smoke" per ADR-0001 and not gated. The normalization map (`framework` / `runner` / `name`) and the vocabulary check (`framework in TEST_COMPONENTS`) are untested.

**Resolution trigger:** First time `_jig_tdd_detect` regresses (or when servo gets a CI pipeline that can stand up a fake-jig fixture). Easy fix: write a `tmp/jig/skills/tdd-loop/tdd.py` shim in the test that prints a chosen JSON shape, point CLAUDE_PLUGIN_ROOT at that tmp, assert servo picks up the shim's framework name. Three test cases (one per accepted key, one for the out-of-vocab fall-through) close the gap.

**Surfaced by:** slice 001-03 reviewer pass; ADR-0001 acknowledges this gap explicitly.

---

## ~~Threshold default of 0.5 is arbitrary~~ — RESOLVED 2026-05-15 by slice 001-04

**Resolution:** Slice 001-04 emits a `Threshold` decision into every scaffolded `<target>/.servo/refinement-todo.md`, pinning `DEFAULT_THRESHOLD = 0.5` as a constant in `scaffold.py` (kept in sync with the template's static `0.5`) and quoting it back to the user along with a resolution trigger ("first time the oracle gate misfires"). The arbitrariness is now surfaced explicitly at the install site, not buried in servo's own dev notes.

---

## `DEFAULT_THRESHOLD` is duplicated between `scaffold.py` and the oracle template

**Deferred:** `scaffold.py:DEFAULT_THRESHOLD = 0.5` and `templates/oracle.sh.template:THRESHOLD="${THRESHOLD:-0.5}"` are two sources of truth. The refinement-todo quotes back the Python constant; the runtime oracle uses the bash literal. If either is ever changed without the other, the scaffolded install will quote a value back to the user that disagrees with what the script actually defaults to.

**Resolution trigger:** First proposal to change the default threshold, OR the next template refactor that touches the substitution markers. Introduce a `{{THRESHOLD_DEFAULT}}` placeholder in the template and have `_render_oracle` substitute `str(DEFAULT_THRESHOLD)` at scaffold time. Add a test that asserts the rendered oracle's literal default matches the constant.

**Surfaced by:** slice 001-04 reviewer pass.

---

## "Custom signals" deferral category not emitted

**Deferred:** Slice 001-04's goal text named four deferred-decision categories (weights, threshold, ambiguous, **custom signals**), but no AC required the fourth and the implementation only emits the first three. The user's path to "add your own signal" today is the `# SEED:` block convention surfaced in the template's comment header and `README.md` — not the refinement-todo.

**Resolution trigger:** First user feedback that `refinement-todo.md` should explicitly invite custom signals (especially in the no-signals case, where the current refinement-todo has only Threshold). When that lands, add a `## Custom signals` block citing the `# SEED:` convention and `README.md#adding-a-component`. Emit unconditionally, or gate on `len(components) == 0`.

**Surfaced by:** slice 001-04 reviewer pass.

---

## Env-error test bypasses production code path

**Deferred:** Slice 001-02 AC #3 ("env error distinguishable from below-threshold") is tested by `EnvErrorDistinguishableTests`, which **patches the scaffolded `oracle.sh`** to inject a component returning `rc=2`. That's a fair structural test of the driver's exit-2 propagation, but the *shipped* `placeholder` component never returns 2 — so no naturally-scaffolded output exercises the env-error path today. Acceptable here because no real components exist yet (signal detection is 001-03), but the gap should close when real components land.

**Partial resolution (2026-05-15, slice 001-03):** Real shipped components now exist (pytest, vitest, jest, cargo, go, eslint, ruff) and each documents a `return 2` path on missing tool. `JigFallbackTests` exercises the natural detection path but does not execute the scoring functions, so the env-error exit-2 contract is still verified only by the patched-template test in `EnvErrorDistinguishableTests`. Leaving the entry open: closure requires an integration test that scaffolds a target with (say) pytest detected, runs the oracle with `PATH` stripped, and asserts exit 2 + a stderr mention of the component name.

**Resolution trigger:** Next time the env-error path regresses, OR opportunistically when servo gets a CI pipeline that can cheaply isolate `PATH`. The patched-template test stays as a driver-mechanics check; the new test would close the production-code-path gap.

**Surfaced by:** slice 001-02 reviewer pass.

---

## SKILL.md anti-greediness tests have soft negative-trigger checks

**Deferred:** `DescriptionBoundsTests.test_negative_triggers_in_description` only asserts that the strings "oracle" and "score this code" *appear somewhere* in the description and that some exclusion word ("do not" / "don't" / "skip") is present. A future broadening that added "review my code" or "score tests" as a *positive* trigger would still pass — the test never enforces that those phrases live inside a do-not block specifically.

**Resolution trigger:** Next time SKILL.md gets edited, OR when servo grows a second skill with its own surface tests. Tighten the assertion to: split the description into "fire" and "do not fire" sections by marker, assert positive phrases appear in the fire section only, assert negative phrases appear in the do-not section only.

**Surfaced by:** slice 001-05 reviewer pass.

---

## SKILL.md body tests check substrings globally, not by section

**Deferred:** `QAQuestionsTests`, `SkippabilityTests`, and `RefusalSurfacingTests` lowercase the entire SKILL.md and check for substring presence anywhere — so a SKILL.md with the right keywords in the wrong sections (Q&A options dumped in a comment, trigger phrases in the body instead of the description) could still pass. Only `DescriptionBoundsTests` correctly isolates the YAML frontmatter via regex.

**Resolution trigger:** Same as above. Extract a `_section(text, heading)` helper that scopes substring checks to the named section, then refactor the three body tests to use it.

**Surfaced by:** slice 001-05 reviewer pass.

---

## `test_signal_killed_remapped_to_two` assertion is platform-loose

**Deferred:** `UnexpectedExitTests.test_signal_killed_remapped_to_two` asserts `"unexpected code"` in stderr but doesn't pin the exact code (143 on Linux/macOS via `128 + signo`, but could be negative on platforms where Python reports `-signo` for signal-killed children). The reliance on the substring match is defensible — the gate's contract is "rc=2 with some unexpected-code message" — but two parallel assertions (one for positive `128 + signo`, one tolerating negative returncode) would be a stricter cross-platform guarantee.

**Resolution trigger:** First CI run on a platform where Python reports a negative returncode for signal-killed children, OR the next time the test is touched for any reason.

**Surfaced by:** slice 002-01 reviewer pass (`jig:reviewer`, PASS verdict).

---

## `gate.py` does not guard against non-regular-file `oracle.sh`

**Deferred:** `gate.py` checks `oracle.exists()` and `os.access(oracle, os.X_OK)` but does not verify the path is a regular file. A target with `oracle.sh` as a directory, FIFO, device file, or dangling symlink would pass the existence check, fail at subprocess.run, and surface an OSError message (caught by the generic `_refuse` handler — so rc=2 with `"failed to invoke oracle.sh: ..."`).

End-state behavior is still rc=2, which is the contract — but the error message is less actionable than the dedicated chmod-hint refusal. Adding `oracle.is_file()` would surface a clearer "oracle.sh is not a regular file" message.

**Resolution trigger:** First report of a confused user staring at "failed to invoke oracle.sh: ..." stderr because their `oracle.sh` is somehow a directory. Cheap fix when it lands.

**Surfaced by:** slice 002-01 reviewer pass (`jig:reviewer`, PASS verdict).

---

## Quality-gate surface tests inherit loose-substring pattern from scaffold-init

**Deferred:** `skills/quality-gate/test_skill_surface.py` uses the same loose-substring assertions as `skills/scaffold-init/test_skill_surface.py` (`test_recovery_pointers_present` asserts `"longer"` for the timeout recovery hint; positive triggers checked as substrings; etc.). A future docs reword could break the test without changing behavior. Also: surface tests only assert 6 of the 11 `reason` codes (`manifest_missing`, `oracle_missing`, `oracle_not_executable`, `timeout`, `unparseable_oracle_output`, `unexpected_exit`) — the remaining 5 (`target_missing`, `target_not_directory`, `manifest_malformed`, `manifest_invalid_key`, `invocation_failed`) are documented in SKILL.md but not test-asserted.

**Resolution trigger:** Same family as the pre-existing 001-05 entries above ("SKILL.md anti-greediness tests have soft negative-trigger checks" + "SKILL.md body tests check substrings globally"). Bundle the fix: extract a `_section(text, heading)` helper and a tighter trigger-assertion pattern, then update both `scaffold-init/test_skill_surface.py` and `quality-gate/test_skill_surface.py` together. Broader reason-code coverage is a separate one-line addition to `test_reason_field_documented`'s tuple.

**Surfaced by:** slice 002-05 reviewer pass (`jig:reviewer`, PASS verdict).

---

## Spec 003 spike open questions (Q1, Q2, Q5, Q6) await live-claude verification

**Deferred:** The pre-spec research [spike](specs/003-agent-loop/spike.md) flagged six open questions; Q3 and Q4 were resolved in the spec body. Q1, Q2, Q5, Q6 were tagged "await empirical verification at their respective slices" — but every slice 003-01..05 test uses a mock-claude harness via PATH injection (the AC8 contract), so no slice has actually exercised a live `claude -p` invocation against the spike's predictions.

The four still-open questions:

- **Q1: `terminal_reason` taxonomy from `claude -p` JSON output.** Spike captured `terminal_reason="completed"`. Other plausible values: `budget_exceeded`, `error`, `interrupted`, `timeout`. Slice 003-02's cost-ceiling logic assumes the mock harness's `"completed"`; an unexpected real-world value falls into the loop's "claude-terminal-reason-pass-through" branch (per-iter JSON emits whatever claude says) but doesn't drive halt logic — the cumulative tracking is the brake.
- **Q2: `stop_reason` taxonomy.** Spike captured `stop_reason="end_turn"`. Other Anthropic-API-named values: `max_tokens`, `tool_use`, `stop_sequence`, `pause_turn`. Less load-bearing than Q1; the loop doesn't branch on `stop_reason` today.
- **Q5: `--max-budget-usd` halt granularity.** _2026-11-10 (spec 038): scope verified — it caps the invocation, not the resumed session (a two-turn resumed call under a 0.0025 cap succeeded on a $0.0032 session); halt granularity itself still unprobed._ Does `claude -p --max-budget-usd X` clean-halt before the next API call would exceed budget, or partway through with a partial response? Slice 003-02's cumulative tracking handles either case (the per-iter cost is summed regardless), but the per-iter `--max-budget-usd` defense-in-depth floor (`MIN_BUDGET_FLOOR_USD=0.01`) was picked conservatively without empirical data.
- **Q6: `--agent <name>` + permissions inheritance.** When `loop.py` invokes `claude --agent runner -p "..."`, does the agent's own `tools:` frontmatter authoritatively narrow the toolset, or does the parent invocation's `--allowedTools` / `--disallowedTools` (if any) intersect with the frontmatter? Slice 003-05's `runner.md` and `judge.md` declare their own `tools:` frontmatter and the loop does NOT pass parent-level `--allowedTools`; the assumption is "frontmatter authoritative." Untested against live `claude -p`.

**Resolution trigger:** First live `claude -p` invocation against a real servo target — either (a) a user runs `/servo:agent-loop` and reports an unexpected behavior, or (b) dogfooding for spec 004 / 005 surfaces a difference. When triggered, update the relevant slice's deviation log and either keep the spike's assumption documented or amend `loop.py` to match observed reality. **A note:** the spec text at `docs/specs/003-agent-loop/spec.md` mentions "all five open questions from spike.md 'Open questions' are either resolved..." — the count is six (Q1–Q6); Q3 / Q4 resolved in spec; Q1, Q2, Q5, Q6 deferred here.

**Surfaced by:** Slice 003-05 reconciliation review (`jig:reviewer`, 2026-05-20). The reviewer flagged that no slice empirically verified the spike's spike-shape predictions, despite the spike's "verification at the slice" promise. Deferring rather than blocking close-out because the entire spec was built on the mock-harness assumption and the spike's central question ("loop driver subprocesses claude, parses JSON, decides") was validated in vitro across 5 slices.

---

## Scaffold-init does not write `<target>/.gitignore`

**Resolved on the v1 line (GH-99):** `init` writes `<target>/.servo/.gitignore` for the files a
run writes. The text below describes v0.x.

**Deferred:** Slice 003-04 (checkpoint-resume) ships per-run state at `<target>/.servo/runs/<run-id>/state.json`. The spec's close-out item asks: "`.gitignore` updated to ensure `<target>/.servo/runs/` is ignored on the target — confirm spec 001's scaffold already adds this; if not, file a refinement-todo." `skills/scaffold-init/scaffold.py` does not currently touch `<target>/.gitignore`, so a target that runs `/servo:scaffold-init` followed by `/servo:agent-loop` will start checking in `<target>/.servo/runs/*/state.json` (and any future race / hook artifacts) unless the user manually adds the line.

`docs/architecture.md` "Runtime artifacts" already states the paths "are reserved (in `.gitignore`)" — that statement is aspirational, not enforced by the scaffolder.

**Resolution trigger:** First user report that servo's runtime artifacts polluted their commits, OR opportunistically when the scaffolder grows another out-of-band artifact (e.g., spec 005's `.servo/races/`). The shape of the fix: extend `scaffold.py:_write_artifacts` to append a `.servo/runs/`, `.servo/races/`, `.servo/refinement-todo.md`, `.servo/install.json` block to `<target>/.gitignore` — idempotent (skip if the block already exists), no-op if `<target>/.gitignore` doesn't exist (target's choice not to track gitignore is the target's call). Add a test under `test_scaffold.py` that asserts the block lands.

Target-side .gitignore is the target's concern, not servo's, but the scaffolder is the natural place to suggest the additions — same shape as jig's scaffold-init nudging `.claude/` paths.

**Surfaced by:** Slice 003-04 reconciliation review (`jig:reviewer`, 2026-05-20). The spec close-out item explicitly contemplated this path.

---

## `DEFAULT_CONTEXT_FILL_THRESHOLD = 0.75` is a guess

**Deferred:** `loop.py`'s context-fill refusal threshold defaults to 0.75 (75%) — picked as the midpoint of the spike's observed 60–75% range across mixed iteration loads, with no real-world tuning data. A loop running short, focused turns may reasonably tolerate fills above 0.75 before output degrades; a loop with heavy tool use that produces long agent responses may degrade well below 0.75. Without empirical data, 0.75 could be 20 percentage points too generous (false-negatives: garbage output sneaks through) or too tight (false-positives: legitimate iterations refused).

The `--context-fill-threshold` flag is the user's escape hatch (`0` disables; any value in [0.0, 1.0] tunes). But the default ships in the slice 003-03 contract and downstream slices/callers inherit it.

**Resolution trigger:** First real-world iteration data — either (a) a user reports that 0.75 produced degraded output on the iteration before the gate fired, or (b) servo's own dogfood (slice 003-05 + spec-level end-to-end) shows a different right-sized default. When triggered, either tune the default (and document in `docs/architecture.md` "Project vs servo-core split") OR add the threshold to the `<target>/.servo/refinement-todo.md` deferred-decision set so each scaffolded install gets a chance to override based on the target's workload shape.

**Surfaced by:** Slice 003-03 implementation (`/jig:spec-workflow`, 2026-05-19). DoR's "Decision: threshold default 0.75. **Flagged in `docs/refinement-todo.md` for tuning** once real-world iteration data accumulates." pre-committed to landing this entry alongside the slice.

---

## `DEFAULT_PER_ITER_BUDGET_USD = 1.00` is a guess

**Deferred:** `loop.py`'s per-invocation `--max-budget-usd` fallback when `--cost-ceiling 0` disables cumulative tracking defaults to $1.00. The value is a "sane upper bound for one agentic turn" picked without real-world data — analogous to the `DEFAULT_CLAUDE_TIMEOUT_SECONDS = 1800` guess below. A simple iteration may burn $0.05; a complex one with heavy tool use may approach $1.00 or beyond. Without empirical data, $1.00 could be 10x too generous (one runaway turn still burns $1) or 2x too tight (false-positive `budget_exceeded` on legitimate heavy iterations).

The flag is the user's escape hatch (`--cost-ceiling N` with N > 0 then sets the per-iter cap to remaining budget). But the `--cost-ceiling 0` mode is where the fallback ships and downstream slices/callers will inherit it.

**Resolution trigger:** First real-world iteration cost data — either (a) a user reports that $1/iter isn't enough for their workflow, or (b) servo's own dogfood (slice 003-05 + spec-level end-to-end) shows a different right-sized default. When triggered, either tune the default (and document in `docs/architecture.md` "Project vs servo-core split") OR introduce a `--per-iter-budget` CLI flag if a single fixed default proves insufficient.

**Surfaced by:** Independent reviewer pass on slice 003-02 (`jig:reviewer` subagent, 2026-05-19). The reviewer flagged it as a non-blocking caveat alongside the existing `DEFAULT_CLAUDE_TIMEOUT_SECONDS` entry — both are "best guess" defaults waiting on tuning data.

---

## `DEFAULT_CLAUDE_TIMEOUT_SECONDS = 1800` is a guess

**Deferred:** `loop.py`'s per-invocation `claude -p` timeout defaults to 1800s (30 min). The value was picked without real-world iteration data — it's a generous upper bound chosen to be "long enough for substantial agentic turns with tool use, short enough that an unattended loop won't hang for days if claude wedges." A real-world loop running on a complex target may regularly take 5–20 minutes per iteration (compile cycles, test runs, large code edits); a simple target may finish in seconds. Without data, 1800s could be 10x too generous (wasteful when claude wedges in CI) or 5x too tight (false-positive timeouts on heavy iterations).

The `SERVO_CLAUDE_TIMEOUT` env var is the user's escape hatch today; `0` disables the bound entirely. But the default ships in the slice 003-01 contract and downstream slices (003-02 cost ceiling, 003-04 state file) inherit it.

**Resolution trigger:** First real-world iteration data — either (a) a user reports that 1800s isn't enough for their workflow, or (b) servo's own dogfood (slice 003-05 + spec-level end-to-end) shows a different right-sized default. When triggered, either lower the default to a tighter value (and document the tradeoff in `docs/architecture.md` "Project vs servo-core split") OR introduce a `--claude-timeout` CLI flag if env-var-only proves insufficient.

**Surfaced by:** PR-review pass on slice 003-01 (multi-perspective `pr-review` skill, 2026-05-19). The reviewer flagged "no timeout on `claude -p` subprocess" as a Should-Fix reliability gap; slice 003-01 closed the gap by landing the timeout, but the picked default needs tuning data.

---

## ~~`SERVO_VERSION` constant is dead code in `gate.py`~~ — RESOLVED 2026-05-19

**Resolution:** Removed in the pre-003-03 cleanup pass. `skills/quality-gate/gate.py` no longer declares `SERVO_VERSION`; the constant lives only in `skills/scaffold-init/scaffold.py` where it's actually used (manifest write). 75/75 `test_gate.py` still green post-removal.

---

## ~~ADR-0004 run-id precision: prose says "millisecond" but example uses seconds~~ — RESOLVED 2026-05-19

**Resolution:** Picked path (a) from the original entry — keep seconds-precision in the implementation (matches the example and the test regex) and amend ADR-0004's prose to match. Three spots in `docs/decisions/adr-0004-session-state-file-format.md` were updated: the "Run-id format" sentence, the collision-policy paragraph, and the Neutral consequence bullet. A new sentence at the end of the collision-policy paragraph names millisecond precision as the documented escape hatch if spec 005's parallel-variant fan-out ever surfaces a real collision rate the seconds window can't absorb — so future bumps don't need a new ADR. Slice 003-04 inherits the frozen seconds-precision format with no further reconciliation work.

---

## `gate.py audit` parses component weights from `oracle.sh` (soft template coupling)

**Deferred:** The manifest written by `scaffold.py` carries component names but not weights (the per-component weight lives only in the scaffolded `oracle.sh`'s `COMPONENTS=( "name:weight" )` array). `gate.py audit` enriches the text-mode component listing with weights by parsing oracle.sh via `_ORACLE_COMPONENT_ENTRY_RE`. This is a best-effort coupling — if `templates/oracle.sh.template` ever changes its COMPONENTS array shape, audit will silently fall back to no-weight rendering (the function returns `{}` on any parse failure).

The clean fix is to extend the manifest schema to carry weights directly (`{"components": [{"name": "pytest", "weight": 1.0}, ...]}`). That requires touching spec 001 (the manifest contract was frozen at 001-03) and probably warrants an ADR ("Quality-gate extends manifest schema to include component weights"). Deferred until the coupling actually breaks or a future spec wants weights for another reason (e.g., spec 003 agent-loop wanting to log per-component scores per iteration).

**Resolution trigger:** Either (a) a future template-shape change exposes the coupling, or (b) spec 003+ requires manifest-readable weights. When triggered, write the ADR and amend `_install_manifest()` in `scaffold.py` to emit the richer shape; the gate's `_parse_component_weights` becomes dead code and can be deleted.

**Surfaced by:** slice 002-03 reviewer pass (`jig:reviewer`, PASS verdict). Implementer also flagged the coupling in `_parse_component_weights` docstring.

---

## spec-oracle family classification is a heuristic first pass

**Deferred:** Slice 006-01's `oracle_plan.py` classifies each AC into a check family with a deterministic, ordered keyword/regex rule set (`_classify_family`). This is intentional for v1 — the dogfood fixtures (AC6) need stable, offline behaviour, and the spec's principle is "deterministic checks remain the source of truth." Two known gaps follow from that choice: (a) the spec's non-goal anticipates a **model-assisted classification/candidate-generation pass** that is not built; (b) on real specs the keyword table under-covers — dogfooding the classifier on servo's own (meta) spec 006 lands only ~26% of ACs in deterministic families, and prose that *enumerates* family names (e.g. an AC that lists "…archive inventory…") false-positives on that family. The generated `plan.md` is explicitly **reviewable**, so a human corrects misclassifications; perfect first-pass accuracy is not the v1 bar.

**Resolution trigger:** When 006-02..006-05 dogfood the planner on jig 046/047 and the residual/false-positive rate is high enough to slow review, OR when an EDD spec (ADR-0005) needs a model-assisted candidate pass. Then either grow the ordered rule table (the documented extension point) and/or add an optional model-assist layer behind a flag, keeping the deterministic rules as the source of truth. Add fixtures for the family-name-enumeration false-positive and any new heuristics.

**Surfaced by:** slice 006-01 implementer (model-assist deferral) + `jig:reviewer` PASS verdict (heuristic coverage / docstring-claim accuracy).

---

## spec-oracle AC extraction has two structural blind spots

**Deferred:** `extract_acs` in `oracle_plan.py` (slice 006-01) finds numbered ACs inside an "Acceptance Criteria" section and joins their continuation lines into the full statement. Two Markdown shapes are mishandled: (a) a continuation line that *begins* with bold (`**Note:** …`) matches the bold-pseudo-heading terminator and would close the section early, dropping the rest of that AC; (b) a nested numbered sub-list inside an AC item (`   1. sub-point`) matches the numbered-item regex and is miscounted as a sibling AC. Neither shape appears in the AC6 fixtures or in any current servo spec, so this is latent.

**Resolution trigger:** First real spec whose ACs use either shape (or a reviewer/dogfood run that mis-extracts). Fix options: restrict the bold-terminator to a known label set (`DoD`/`DoR`/`Goal`/`Anti-`/`Close-out`) while an AC is open; and/or only treat top-level (unindented) numbered items as new ACs. Add a fixture per shape.

**Surfaced by:** slice 006-01 `jig:reviewer` pass (tagged `[nit]`, non-blocking).

---

## spec-oracle `markdown_links` resolves only inline links

**Deferred:** Slice 006-02's `markdown_links` primitive in `checks.py` parses
only inline `[text](target)` links (`_MD_LINK_RE`). Reference-style links —
`[text][ref]` with a separate `[ref]: target` definition — are not collected,
so a broken reference-style local link would not be caught (it is silently
treated as having no link target). No AC6 fixture and no current servo doc uses
reference-style links, so this is latent.

**Resolution trigger:** First spec/doc whose generated-artifact links use the
reference style, OR a dogfood run that misses a broken reference link. Fix:
add a second pass that harvests `^\[ref\]:\s*target` definitions and resolves
the `[text][ref]` usages against them; add a fixture with both a resolving and
a broken reference-style local link.

**Surfaced by:** slice 006-02 `jig:reviewer` pass (PASS verdict; flagged as a
disclosed known-limitation, non-blocking).

---

## spec-oracle approval does not require a negative control per check

**Deferred:** Slice 006-04's `approve` (in `oracle_overlay.py`) runs a check's
negative control only when the check carries a `negative_control` **dict**; a
check with no control, or with `negative_control: "not_applicable"`, is approved
without a falsifiability proof. The parent spec's guardrail is stronger — "the
first version can mark `negative_control: not_applicable` for command checks that
already invoke an existing suite, but **new generated invariants need controls**"
— so a new `text_invariant` / `file_presence` / `json_contract` invariant with no
control can currently be frozen `approved` while being vacuously un-failable.
Two coupled gaps: (a) the planner (006-01) does not yet auto-generate negative
controls, so controls are hand-authored or absent; (b) `approve` does not
distinguish "command wrapping an existing suite" (legitimately `not_applicable`)
from "new invariant with no control" (should be blocked).

**Resolution trigger:** When 006-05 dogfoods real jig 046/047 plans and an
un-falsifiable invariant slips through, OR when the planner gains a
control-generation pass. Fix: teach `approve` to require a `negative_control`
(dict) for non-`command` families, allowing explicit `not_applicable` only with a
recorded reason; and/or have the planner emit candidate controls. Add fixtures
for "new invariant missing control → approval refused".

**Surfaced by:** slice 006-04 `jig:reviewer` pass (needs-changes → resolved):
the `checks.json`-integrity gap was hardened in-slice with an
`approved_content_hash` tripwire; this negative-control leniency was dispositioned
as spec-sanctioned v1 behaviour and deferred here.

---

## meta-judge below-threshold hint lacks per-component failing-score evidence

**Deferred:** Slice 004-01's meta-judge hint (`templates/meta-judge.sh.template`)
names `composite` + `threshold` on a below-threshold block, plus any `missing`
components. But `gate.py --json` exposes only `composite` / `threshold` /
`missing`, and the stock `oracle.sh.template` emits `missing` **only on its
env-error (exit-2) path** (it `exit 2`s before computing the composite). So on a
real below-threshold (exit-1) nudge, `missing` is always empty and the hint
cannot name *which* components scored low — the agent is told "0.42 < 0.50" but
not where to look.

**Resolution trigger:** When dogfood (004-05) or real interactive use shows the
bare composite/threshold hint is too thin to steer the agent. Fix lives in
spec 002, not 004: have `gate.py --json` surface per-component scores (e.g. a
`components: [{name, score, weight}]` array), and the oracle template print
per-component scores on the pass/below path; then the meta-judge names the
lowest-scoring components. Slice 004-01 already amended AC4 to match today's
reality and added a defensive test for the `missing`-present case.

**Surfaced by:** slice 004-01 `jig:reviewer` pass (blocker #1): the original AC4
promised "failing/missing components" but the test masked the gap with a gate
payload (`status=below_threshold` + `missing=[…]`) the stock oracle never emits
on exit 1.

---

## `install` does not refresh an already-installed `meta-judge.sh` on a servo upgrade

**Deferred:** Slice 004-03 made `hook.py install` write the meta-judge script
**only when absent** — so a user-customized `meta-judge.sh` survives re-install
(the slice's non-destructive promise; spec.md calls the script
"user-customizable") and a deleted script self-heals. The trade-off: when servo
ships a newer `templates/meta-judge.sh.template`, re-running `install` over an
existing (servo-written) script will **not** refresh it — the stale script keeps
running. The interim upgrade path is `uninstall` (004-04) then `install`.

**Resolution trigger:** When 004-04 lands `uninstall` (making the
`uninstall` + `install` upgrade path real and documentable), or the first time a
`meta-judge.sh.template` change actually needs to reach already-installed
targets. Cheap options when triggered: an explicit `install --refresh-script`
flag, or stamping the template with a version the installer compares (and offers
to bump) — distinguishing a servo-pristine script (safe to overwrite) from a
user-edited one (must not clobber).

**Surfaced by:** slice 004-03 implementation (write-if-absent decision) and its
`jig:reviewer` pass (decision #2 dispositioned in-scope, trade-off flagged for a
future upgrade slice).

---

## ~~`actionable_reason` mis-codes an event-disqualified CI run as `ci_non_default_branch`~~ — RESOLVED 2026-06-15

**Resolution:** Added `REASON_CI_NON_ACTIONABLE_EVENT = "ci_non_actionable_event"` and reordered `_classify_ci` to check the event gate **first** — a non-`{push, schedule}` run (e.g. `pull_request`) now returns `ci_non_actionable_event` regardless of branch, so the reason names the real disqualifier. The branch gates run only for actionable events, yielding a clean non-overlapping taxonomy: `ci_non_actionable_event` / `ci_default_branch_unknown` / `ci_non_default_branch` / `ci_default_branch`. ADR-0010's `actionable_reason` vocabulary line extended with the new code. `test_ci_pull_request_event_not_actionable` now asserts `ci_non_actionable_event`, and a new `test_ci_non_actionable_event_takes_precedence_over_branch` pins the event-first precedence when both gates fail. 112/112 heartbeat tests green; ruff clean. Closed ahead of the 011-03 dispatch consumer (first half of the resolution trigger).

**Surfaced by:** slice 011-02 craft review (`jig:reviewer`, `[nit]`, PASS verdict).

---

## Triage by-status tally is computed in two places

**Deferred:** Slice 011-02's `_status_counts` (consumed by the `inbox.md` markdown view) and the inline by-status tally in `_summarize_inbox` (the `status` verb) compute the same status histogram independently. A future status-value change must touch both or they drift.

**Resolution trigger:** Next time either read surface's status tally changes, or a fifth `status` value is added. Extract a shared `_tally_by_status(records)` helper both consume.

**Surfaced by:** slice 011-02 craft review (`jig:reviewer`, `[nit]`, PASS verdict).

---

## `heartbeat.py status` best-effort-skips torn JSONL lines (no strict mode)

**Deferred:** The `status` read path tolerates an unparseable `inbox.jsonl` line by skipping it (never gates — closed `{0,2}`), a deliberately friendly read for a hand-editable artifact. There is no strict-read mode that would rc=2 on any torn line.

**Resolution trigger:** First time a silently-skipped torn line masks a real corruption a human needed to see, OR when a consumer (011-03/011-04) needs a guaranteed-complete read. Add an opt-in `--strict` that refuses rc=2 on any unparseable line.

**Surfaced by:** slice 011-02 implementation (deliberate friendly-read choice, flagged for revisit).

---

## No fixture for a mixed file of two *known* versions (e.g. v1 + v2)

**Deferred:** `SchemaMigrationTests` covers the higher-unknown refusal (`schema_version_unsupported`, e.g. v2+v3) and the lower-only warn-and-display, but the `schema_version_mixed` rc=2 path for two *known* ≤current versions (v1+v2 on the `status` read path) has no dedicated fixture — the higher-unknown branch happens to satisfy the AC1 mixed assertion.

**Resolution trigger:** First `schema_version` bump beyond 2 that makes a mixed-known file plausible, OR opportunistically when `SchemaMigrationTests` is next touched. Add a v1+v2 fixture asserting `schema_version_mixed` rc=2.

**Surfaced by:** slice 011-02 implementation + compliance review (`jig:reviewer`, PASS verdict).

---

## ~~Reciprocal "servo-available" breadcrumb for jig's `slice-land` pull-hint~~ — RESOLVED 2026-06-18

~~**Deferred:** jig's `slice-land prepare` wants to nudge a user toward `/servo:scaffold-init` when servo is available on the machine but the *current project* is not yet servo-scaffolded (no `.servo/`). jig cannot reliably detect the servo **plugin** itself: jig's spike (jig spec 072-03) found no signal that is at once documented/supported, install-method-robust, host-agnostic, subprocess-free, and non-forcing — `~/.claude/plugins/installed_plugins.json` is an undocumented internal that misses local-clone installs (including this maintainer's own servo clone, which appears in no registry), `claude plugin list` is a subprocess, and a `plugin.json` dependency would force servo onto every jig user. The agreed direction (human, 2026-06-15) is a **reciprocal servo-side breadcrumb**: servo writes a small, host-agnostic "servo is available here" marker at install/scaffold time that jig reads with a plain filesystem `stat` (no subprocess, no servo invocation). servo owns the contract — mirroring [ADR-0004](decisions/adr-0004-session-state-file-format.md)'s "the writer owns the cross-plugin format" precedent (ADR-0004 already documents jig reading `.servo/runs/*/state.json`).~~

**Resolution trigger:** Write a reciprocal servo-side ADR defining the breadcrumb's exact path + format, then emit it from servo's install/scaffold path. Constraints: (a) host-agnostic location — NOT under `~/.claude/` (Claude-Code-specific and `CLAUDE_CONFIG_DIR`-relocatable); (b) written for a **local-clone** servo user too, not only marketplace installs (the exact gap that sank jig's plugin auto-detection); (c) cheap + read-only for the consumer. Once defined + emitted, jig spec 072-02 (reshaped, currently blocked on this) consumes it: servo-available AND no project `.servo/` → nudge.

**Surfaced by:** jig spec 072 — 072-01 shipped the present-`.servo/` pull-hint (jig `land.py prepare`); 072-03 spike found plugin auto-detection NO-GO; 072-02 was reshaped onto this breadcrumb and is blocked on this servo-side work. Cross-refs: jig ADR-0022 Scope ("a reciprocal servo-side ADR — servo's call"), jig `docs/inbox.md` 2026-06-15.

**Resolved by:** [ADR-0013: Servo availability breadcrumb](decisions/adr-0013-servo-available-breadcrumb.md).

---

## Worktree retention / GC for `.servo/dispatch/` is unbounded

**Deferred:** slice 011-03 dispatch creates a fresh linked worktree per candidate at `<target>/.servo/dispatch/<finding_id>/` and **retains** it (v1) so a `passed` candidate's proposed fix is inspectable/landable and its `outcome.run_id` correlates. Nothing bounds the number of retained worktrees + branches, so a long-lived scheduled target accumulates `.servo/dispatch/*` (and `servo/heartbeat/*` branches) without limit. A `tried`/`passed` finding is never re-dispatched, so a given finding's worktree is created once — but distinct findings across many heartbeats grow the set unboundedly.

**Resolution trigger:** First target where `.servo/dispatch/` growth is a disk/clutter problem, OR when 011-04's `run` verb lands (natural place to add a retention knob). Options to weigh: GC-on-completion (lose inspectability), retain-only-on-`passed` (keep the landable ones, prune `tried`/`env_error`), or a `--keep-last N` / age bound. A `heartbeat.py gc <target>` verb or a `--prune` flag on `dispatch`/`run` would `git worktree remove` + delete the branch for evicted entries.

**Surfaced by:** slice 011-03 (Out-of-scope + Open questions: "Worktree + result lifecycle"); DoD-required follow-up.

---

## Does the dispatched loop commit its fix? (landable branch vs working-tree diff)

**Deferred:** 011-03 dispatches `loop.py` into the worktree on branch `servo/heartbeat/<finding_id>` but does not decide whether the loop **commits** its fix. If the loop commits, the branch is directly landable (cherry-pick / merge / PR); if it leaves a dirty working tree, a human reconstructs the fix from the worktree diff. The dispatch contract deliberately does not depend on either (it records `outcome.run_id` and retains the worktree regardless), but landing ergonomics do.

**Resolution trigger:** Resolve against a **live** `loop.py` dispatch (the same live-`claude -p` gap the 003 spike open-questions note records) — observe whether a real loop run commits. If it does not and landability matters, either have dispatch commit the worktree's result on a `passed` outcome, or document the working-tree-diff reconstruction in the 011-05 skill. Pairs with the worktree-retention decision above.

**Surfaced by:** slice 011-03 (Assumptions A3 + Open questions: "Does the dispatched loop commit its fix?"); DoD-required follow-up.

---

## Dispatch holds the inbox advisory lock across the whole pass

**Deferred:** unlike `discover` (which holds the `fcntl.flock` only around the fast read-merge-write, explicitly *not* across the slow `gh`/`git` enumeration), `dispatch` acquires the lock once up front and **holds it across the entire pass** — including every slow `loop.py` subprocess. This guarantees no *completed* loop outcome is ever lost to mid-pass contention (each outcome is written atomically under the held lock) and is the model AC8's `LOCK_EX | LOCK_NB` + "backs off (exit 0)" wording most directly supports. The trade-off: a concurrent `discover` (or a second `dispatch`) finds the lock contended and backs off (exit 0) for the *whole* dispatch duration, so that tick's discovery is skipped (self-correcting on the next Routine tick; rare outside a double-fire, and a non-issue for 011-04's single-process `run` = discover-then-dispatch).

**Resolution trigger:** First time the "a long dispatch starves discovery" trade-off bites a real schedule (e.g. discovery cadence matters and dispatch passes run long). Alternative to weigh: a lock-per-outcome-write model (release during loops, re-acquire briefly per write) — but that must block-and-retry rather than back off, to avoid losing a just-completed loop's outcome, which diverges from `discover`'s non-blocking back-off. Revisit alongside 011-04's ceiling accounting.

**Surfaced by:** slice 011-03 implementation (deliberate design choice; deviation log).

---

## A dispatch env-error leaves the finding `tried` — no auto-retry for *transient* env-errors

**Deferred:** a per-candidate dispatch env-error (non-git target, worktree-create failure, worktree oracle unverified, or a `loop.py` that emitted no parseable summary) records `attempts += 1`, `outcome.oracle_status = "env_error"`, and `status = "tried"` (AC7's unconditional "passed iff pass, else tried"). The one-attempt-in-v1 rule (ADR-0010) then prevents re-dispatch — correct for a *non-transient* env-error (a non-git target fails identically forever), but a *transient* one (a flaky `git`, a momentarily-busy worktree path) is also frozen at `tried` and won't retry without a human reopening it (and v1 has no machine "reopen" — `skipped` is human-only and `open` is not auto-restored).

**Resolution trigger:** First time a transient dispatch env-error wrongly parks a still-fixable finding. Options: distinguish transient vs permanent env-errors (leave transient ones `open` with a bounded retry counter on `attempts`), or add a `heartbeat.py reopen <finding_id>` verb / `--retry-env-errors` flag. Pairs with ADR-0010's deferred "retry-with-backoff for `tried`". **Coupled with `_remove_worktree_if_present`:** today a retained worktree is force-removed on re-dispatch only for a finding that stayed `open` (never looped) — safe precisely because a looped finding is `tried`/`passed` and leaves the candidate set. If transient env-errors start staying `open` for retry, that teardown would begin clobbering a worktree whose prior loop *did* run; resolve this entry and the worktree-GC/retention entry together.

**Surfaced by:** slice 011-03 implementation (AC6/AC7 env-error status interpretation; deviation log) + arch review (`jig:reviewer`, PASS-WITH-NITS).

---

## Dispatch leaves `inbox.md` stale; uncommitted-`oracle.sh` edits env-error the candidate

**Deferred:** two small disclosed limitations of 011-03 dispatch. (1) `dispatch` updates only `inbox.jsonl` (the spine); the generated `inbox.md` human view is **not** regenerated, so after a dispatch pass it shows pre-dispatch statuses until the next `discover` rewrites it (the accurate read-back is `heartbeat.py status`, which reads the jsonl). (2) Provisioning copies the **live** `<target>/oracle.sh` over the worktree's HEAD checkout; if the target has an **uncommitted** `oracle.sh` edit, the worktree's tracked `oracle.sh` then differs from its HEAD → `loop.py`'s dirty-tree preflight refuses (`dirty_tree`) → the candidate is recorded as an env-error. v1 deliberately does **not** pass `--allow-dirty` on the unattended path (don't loosen a guardrail without a spec mandate).

**Resolution trigger:** (1) First time a stale `inbox.md` confuses a reviewer — have `dispatch` regenerate `inbox.md` (needs a small `_render_markdown` tweak for a non-discovery "Updated at" header, since dispatch has no per-source discovery health to report). (2) First time a legitimately-edited-but-uncommitted oracle should be scored — decide whether dispatch passes `--allow-dirty` for the worktree it provisioned (the dirt is its own intentional provisioning) or requires a committed oracle.

**Surfaced by:** slice 011-03 implementation (deviation log).

---

## `workflow.py status-board`'s deferred-slice trigger extractor mis-handles this repo's prose

**Deferred:** `docs/specs/README.md`'s `## Deferred slices` table sources its
"Resolution trigger" column from slice-file prose, and the extractor has two
distinct failure modes against servo's actual slice files: (1) it only matches
the literal `**Resolution trigger:**` label — several 016-execution-planner
slices (016-02/03/04) use `**DEFERRED — resolution trigger:**` instead, so a
regen silently **blanks** those cells; (2) even with a matching label, it
appears to capture only the **first physical line** of a wrapped multi-line
paragraph — 013-02 and 013-03's trigger prose wraps across 3 lines each and
was found **truncated mid-sentence** in committed `README.md` (predating this
session, so a prior regen already hit this). Same root symptom (the Deferred
table is not a faithful copy of the source prose) as the already-known
Notes-column pipe-dropping bug, but on a different table and via two different
mechanisms (label mismatch vs. line-wrap truncation).

**Resolution trigger:** First time this bites someone who doesn't notice the
blank/truncated cells before committing (this session caught and hand-restored
both — see slice 013-01's deviation log). Fix options: normalize all servo
slice files onto the plain single-paragraph `**Resolution trigger:**` label
(no line wraps), or fix the jig-side extractor to match both label phrasings
and join wrapped lines.

**Surfaced by:** slice 013-01 implementation (`workflow.py status-board .`
regen during reconciliation, 2026-07-01). Reproduced **twice** in the same
session — a second `status-board` run re-blanked the same cells after the
first hand-fix, confirming this is deterministic, not a fluke. **Reproduced a
third time** in a separate session the same day, SPIDR-splitting spec 008's
deferred slices (008-01..04): the same regen re-blanked 016-02/03/04's cells
*again* (label mismatch) and re-truncated 013-02/03's (line-wrap), plus left
008's own new rows blank (same label-mismatch cause — 008's slice files use
the same `**DEFERRED — resolution trigger:**` phrasing). Hand-restored all
of it a third time.

---

## `workflow.py`'s spec-status rollup ignores a `DEFERRED` sibling's human intent

**Deferred:** Per `spec-workflow`'s documented rule, a spec's frontmatter
`status:` derives to `DONE` when *every non-`DEFERRED`* slice is `DONE` —
`DEFERRED` slices are excluded from the computation. For an umbrella spec
where only the first slice has landed and the rest are deliberately parked
behind a grounding consumer (specs **013** and **016**, both hit this in the
same session), that derivation is mechanically correct but reads as false:
`transition <slice> DONE` and `status-board` both silently flip the *spec's*
`status:` frontmatter to `DONE` even though the spec's own prose banner says
"DRAFT — N-01 DONE, N-02..NN DEFERRED" and the spec is nowhere near closed.
Reproduced deterministically — reverting the frontmatter by hand does not
stick; the next `transition` or `status-board` run re-flips it.

**Resolution trigger:** First time someone reads `status: DONE` on a
mostly-parked umbrella spec's frontmatter and takes it at face value (e.g. a
dependency-gate check, or a human skimming `spec.md` without reading the
prose banner). Current workaround (specs 013, 016): keep a hand-written
`> **Status: DRAFT — ...**` banner immediately under the H1 as the
authoritative human-readable statement, and re-revert the frontmatter to
`DRAFT` after every `transition`/`status-board` run that touches that spec.
Real fix needs a jig-side decision: either add a slice-level opt-out (e.g. a
`rollup: false` spec frontmatter flag) or change the derivation to require
*all* slices (including `DEFERRED` ones) to be `DONE`/`DEFERRED`-with-no-
further-work before rolling up — TBD, not decided here.

**Surfaced by:** slice 013-01 reconciliation review (2026-07-01) — first
caught on spec 016 by an independent reconciliation-review pass, then
confirmed to also hit spec 013 itself when 013-01 transitioned to `DONE`.

---

## `adr.py index` regenerates worse descriptions than this repo's hand-curated ones

**Deferred:** `docs/decisions/README.md`'s `## Index` section is hand-curated —
each bullet is a carefully written one-sentence summary of the ADR's actual
decision. `adr.py index` regenerates that entire section by extracting the
first paragraph of each ADR's `## Context` (truncated at the first
sentence-ending punctuation). For ADRs whose Context opens with scene-setting
prose rather than a self-contained summary sentence, this produces a strictly
worse description than what was already there — several came back
`(untitled)` / `((unknown))` (title/date extraction failing entirely), others
came back a technically-accurate but decision-free opening sentence (e.g.
ADR-0012 → "Spec 011 turns servo into a scheduled front-end: ..." instead of
the existing "`heartbeat.py run` applies one heartbeat-level budget ...").
Same root cause as the status-board Deferred-table bug above: an automated
regenerator whose extraction heuristic doesn't match this repo's actual
hand-authored content shape, and blindly overwrites curated prose that was
better than what it produces.

**Resolution trigger:** First time someone runs `adr.py index` expecting only
a new bullet to be appended, and doesn't diff the result carefully before
committing — this session (2026-07-01, adding ADR-0019) caught it only via a
full `git diff` review and reverted, hand-inserting the one new bullet
instead. Fix options: don't run `adr.py index` on a repo with pre-existing
hand-curated entries (append by hand instead, as done here going forward);
or fix the jig-side extractor to prefer an existing bullet's description over
its own Context-paragraph extraction when one is already present for that
ADR number.

**Surfaced by:** this session, ADR-0019 authoring (`adr.py index
docs/decisions`, 2026-07-01) — full-index diff showed 17 of 18 pre-existing
entries degraded, one to a completely different unrelated description.

---

## Silent permission denial has no detection signal (agent-loop can't distinguish it from a genuine plateau)

**Deferred:** Bugs 001/002/004 (all DONE) closed the two *detectable* symptoms
ADR-0021 named — a hard auth/API error envelope (`is_error`/`api_error_status`)
and an unforwarded target `.claude/settings.json` — for both the loop driver
and the goal driver. But a third case remains structurally undetectable: when
a target declares **no** `.claude/settings.json` and the host's default
(prompt-on-tool) policy silently denies edits, the spawned `claude -p` turn
can complete "successfully" (`is_error: false`, real turns, real cost) with
**zero file changes** — there is no error envelope to inspect. Direct grep
across `loop.py`, the three bug records, and ADR-0021 confirms no env var,
parent-process signal, or other mechanism exists to positively detect "I am
nested inside a permission-restricted host" ex ante; ADR-0021's own
Alternatives Considered explicitly rejects trying to defeat the host's safety
classifier. This case degrades to the existing `oracle_plateau` terminal
reason — the ADR's accepted fallback for a genuinely-stuck (vs.
structurally-blocked) run — so an operator sees a plateau and cannot tell
from the loop's output alone whether the model is stuck or whether it was
never allowed to write.

**Resolution trigger:** A future Claude Code release documents a
nesting/restriction signal (an env var, a parent-process marker, or an API
that reports the effective permission mode) that `loop.py` could inspect
before or after an iteration. When that lands, add a dedicated `REASON_*`
(e.g. `edits_denied` or `permission_restricted`) distinct from
`oracle_plateau`, with a regression test mirroring `ClaudeErrorEnvelopeTests`
/ `LoopForwardsTargetSettingsTests`. Until then, inventing a heuristic (e.g.
sniffing an undocumented env var) would be speculative, not grounded, and is
deliberately out of scope.

**Surfaced by:** spec 019 slice 019-04 DoR/Assumption A1 (oracle-as-a-service
docs) — the slice's grounded doc-gap review found no detection signal exists
after Bugs 001/002/004 closed the two detectable cases; recorded here rather
than papered over.

---

## execution-planner's evaluation_model still reads the pre-ADR-0023 spec-oracle path

**RESOLVED (2026-07-08 — [bug 005](bugs/005-evaluation-model-stale-overlay-path.md)):**
`_load_evaluation_model` now takes `spec_dir` and resolves the colocated
`<spec-dir>/oracle/<spec-id>/checks.json` first, legacy
`.servo/spec-oracles/<spec-id>/checks.json` as fallback (dual-path logic
duplicated locally, not imported — per the dependency-free-skill invariant), with
two regression tests on the new layout (`test_evaluation_model_from_colocated_overlay`
+ `test_evaluation_model_colocated_wins_over_legacy`). Fixed via the `jig:bug-fix`
ceremony (standard tier; bug-review + craft PASS). Original deferral write-up
preserved below.

**Deferred:** Slice 019-02 (ADR-0023) moved a spec-oracle's durable artifacts
from `<target>/.servo/spec-oracles/<spec-id>/` to the spec's own
`<spec-dir>/oracle/<spec-id>/`, funneling every in-skill call site through one
shared `oracle_overlay.py::oracle_dir_for_spec` helper (with a soft
read-fallback to the legacy location for pre-019-02 installs). `skills/
execution-planner/execution_plan.py::_load_evaluation_model`
(spec 016, DONE) independently hardcodes the **old** path
(`target / ".servo" / "spec-oracles" / spec_id / "checks.json"`) and was not
swept — it wasn't named in 019-02's original grounding research (only
`oracle_overlay.py` and `oracle_plan.py` were flagged as call sites).

**Effect:** a spec-oracle planned *after* 019-02 (living at the new location)
will not be found by `execution_plan.py`, so its `evaluation_model` block
silently degrades to `null` — the same as a baseline-oracle-only target. This
is not a hard failure (the function already treats a present-but-unreadable
overlay as optional enrichment, and the full execution-planner suite still
passes, since its fixtures fabricate the old path directly), but it is a real
loss of the `evaluation_model` enrichment for any spec-oracle installed via
the new (now-default) layout.

**Why not fixed inline in 019-02:** `execution_plan.py`'s own file header
documents a deliberate "dependency-free skill" invariant (it duplicates
`loop.py`'s budget constants rather than importing them, mirroring
`heartbeat.py`) — `skills/execution-planner/` and `skills/spec-oracle/` are
different skill directories, so importing `oracle_dir_for_spec` across that
boundary would be a new kind of coupling this skill has so far avoided. The
correct fix is more likely to **duplicate** the new-path-plus-fallback logic
locally (matching the existing constant-duplication convention) than to
import it — a design call that belongs to spec 016, with its own tests, not
bolted onto spec 019's slice.

**Resolution trigger:** the next time spec 016 (execution-planner) is
touched, or the first time a real target hits this gap (an
`evaluation_model: null` where a colocated spec-oracle overlay is actually
installed) — update `_load_evaluation_model` to resolve both the new and
legacy locations (duplicating, not importing, `oracle_dir_for_spec`'s logic),
with a regression test using the new (post-019-02) artifact layout.

**Surfaced by:** spec 019 slice 019-02 (colocate-artifacts, ADR-0023)
implementation — flagged by the implementer as an out-of-declared-scope
third call site, confirmed by direct read of `execution_plan.py:222-244`.

---

## Referenced (unvendored) checks.py is not covered by the freeze/approval hash

**Deferred:** ADR-0023 / slice 019-02 made "reference, don't copy" the
default for `checks.py` (`oracle_overlay.py::render_fragment` points the
generated fragment at the shared plugin-sibling `checks.py` by absolute
path, `--vendor-engine` opt-in restores the old copy-and-hash behavior).
`approve()` (`oracle_overlay.py`) only hashes `checks.py` into
`approved_artifacts` **when vendored** — the referenced (default) engine is
never hashed (since GH-93 only where the target has no servo-gate workflow: with it the
engine is copied and hashed), so a subsequent servo plugin upgrade that changes
`checks.py`'s behavior silently changes what an *already-approved* oracle
runs, invisible to the `--enforce-freeze` gate (006-04 / 019-01). This is a
real, if narrow, version-skew gap in the freeze's threat-model coverage —
distinct from the artifact/plan tripwires the freeze already covers.

**Resolution trigger:** if this ever causes a real incident (an oracle's
behavior changing across a servo upgrade without re-approval), or as part of
a future spec-oracle freeze hardening pass — options include hashing the
referenced engine's content at approval time too (even though it isn't
copied), or pinning to a specific servo version string recorded in
`checks.json`.

**Surfaced by:** spec 019 slice 019-02's arch-review pass — a designed,
disclosed trade-off of ADR-0023's reference-not-copy default, not a slice
defect; flagged for future hardening rather than blocking this slice.

---

## Copied shared-eval-harness module has no re-sync / staleness signal

**Deferred:** ADR-0024 / spec 020 (content-fidelity-eval) extracts
design-eval's freeze/hash/aggregate/ledger primitives into
`skills/_common/fidelity_eval.py`, but design-eval's runtime stays
copy-based (the inverse default from ADR-0023's `checks.py`): `score.py` /
`capture.mjs`, and now `fidelity_eval.py`, are `shutil.copyfile`d into an
arbitrary target's `.servo/design-eval/` (or `.servo/content-fidelity/`) at
install time. Once installed, a target's copy has no version stamp or
staleness check — a later bug fix to the shared module in
`skills/_common/` never reaches an already-initialized target until it
re-runs `install`. This pre-dates the extraction (`score.py`/`capture.mjs`
already have this property today) but the extraction widens its blast
radius from one skill to every consumer of the shared module. A checked-in
vendored fallback (if the two-candidate import-resolution mechanism in
020-01 proves unsound) does **not** close this gap either — it only
relocates it (source-tree drift instead of install-time drift), confirmed
by direct read of ADR-0023's `--vendor-engine` mechanism, which itself only
hashes a vendored file once at freeze time (drift-from-snapshot detection),
never against the live canonical source.

**Resolution trigger:** if a real drift incident occurs (a shared-module fix
silently not reaching an installed target), or as part of a future
freeze/install hardening pass — options include a hash-comment stamped into
the copied file at install time plus a `--check-stale` verb on the
authoring CLI, or adopting ADR-0023's reference-by-absolute-path model for
`fidelity_eval.py` specifically (even though `score.py`/`capture.mjs` stay
copied) since it has no legitimate reason to be vendored per-skill the way
skill-specific runtime code does.

**Surfaced by:** ADR-0024's frame-critique pass (rounds 1-2, 2026-07-03) —
a named, disclosed, out-of-scope risk, not a slice defect; the extraction's
core value proposition (one edited canonical file instead of N
hand-duplicated ones) holds regardless of which reach-the-target mechanism
is used.

---

## `content-fidelity`'s `command`-backed cases have no structural cross-run determinism requirement

**Deferred:** spec 020 (content-fidelity-eval), slice 020-02. Design-eval
structurally requires every case to supply a `setups/<id>.mjs` that seeds
deterministic app state before capture — no equivalent exists for
`content-fidelity`'s `command` artifact-gathering mechanism (AC6), which may
wrap a non-deterministic (e.g. LLM-backed) generator. Slice 020-02's AC3
guarantees the artifact is gathered once per scoring run and reused across
all `n` judge samples (so a single `score()` call's n-sample lower bound
measures judge noise only, per ADR-0005 clause 3) — but that guarantee does
not extend **across** runs. ADR-0005 clause 4's plateau noise floor `δ` is
calibrated to judge stderr, not to generator output drift, so a
non-deterministic `command` case can produce a composite delta `δ` was
never sized to absorb: `loop.py` may read generator drift as false progress
or a false plateau. The noise-floor mechanism itself is not broken — `δ` is
just not scoped for this input class.

**Resolution trigger:** if a real consumer hits this (a `command`-backed
case producing visibly noisy plateau/progress signal across loop
iterations), or as part of a future content-fidelity hardening pass. The
cheapest identified candidate: cache the gathered artifact keyed by its
content hash across a loop's plateau window, so a `command` case naturally
behaves like a stable `file` case once generated once, without requiring
the generator itself to be deterministic. Until then, the skill's
authoring guidance steers projects toward `file`-backed cases for anything
gating a loop's plateau detection.

**Surfaced by:** slice 020-02's frame-critique pass (rounds 2-3,
2026-07-03) — a named, disclosed risk, not a slice defect; `file`-backed
cases are unaffected.

---

## `content-fidelity`'s file-or-command config shape is unvalidated against a real consumer

**Deferred:** spec 020 (content-fidelity-eval), slice 020-02, Assumption A1
(the narrower half — distinct from the cross-run-determinism entry above,
which A1's second half covers). Design-eval's screen/mockup config shape was
de-risked by a real throwaway spike (012's spike-findings) before it
shipped; content-fidelity's two-mechanism artifact-gathering config (`file`
read vs. `command` exec) shipped without an equivalent spike or a committed
first consumer, on the reasoning that it is the smallest shape covering
ADR-0005's dataset-is-a-hashed-artifact framing. It may not cover every real
shape a text-fidelity project needs (e.g. a multi-step pipeline, or an
artifact that needs post-processing before judging).

**Resolution trigger:** the first real content-fidelity consumer (mirroring
design-eval's 012-05 "first consumer wiring" pattern) — extend the config
shape then, informed by what that project actually needs, rather than
guessing further shapes now.

**Surfaced by:** slice 020-02's frame-critique pass (round 1, 2026-07-03) and
its compliance review (2026-07-03) — a disclosed, non-blocking scope
question, not a defect; the shipped `file`/`command` shape is fully
functional for both of its own documented use cases.

---

## Judge-audit → composite gating (auto-demote an untrusted judge)

**Deferred:** Spec 008 slice 008-06 ships the judge-trust audit as **advisory only** — it computes fail-precision / pass-miss-rate / drift and recommends `auto` vs `confirmed-only`, but does **not** alter the composite or `gate.py`/`oracle.sh` behavior. Auto-*demoting* an untrusted judge's contribution would touch the ADR-0005 frozen-eval gate contract, so it is deliberately out of the MVP (the MVP makes judge-trust *visible*, not *enforced*).

**Resolution trigger:** the first real authored eval whose judge-audit surfaces an untrustworthy judge (provisional: fail-precision < 0.70 or pass-miss-rate > 0.20 on a ≥20-case sample) that a human would want the composite to reflect automatically. At that point a new ADR decides the demotion semantics (does `confirmed-only` zero the component, down-weight it, or force `env_error`?) and a follow-on spec 008 slice implements it.

**Surfaced by:** ADR-0027 frame-critique (rounds 1–2, 2026-07-11) — the reviewer flagged that an advisory-only audit leaves the false-pass-via-untrusted-judge hole open; kept advisory in the MVP by design, with the gating decision parked here rather than rushed into the gate contract. Referenced by spec 008 Open questions and slice 008-06 AC4.

---

## eval-authoring `triage` — untested `plan_path_layout_mismatch` guard branches

**Deferred:** Spec 008 slice 008-01 added `_spec_dir_from_plan_path` in `skills/eval-authoring/eval_authoring.py`, which fails closed with `EnvError("plan_path_layout_mismatch", …)` when a well-formed plan sits at a non-conforming on-disk layout (too shallow for `parents[2]`, or a `source_spec_path` basename absent from the derived spec dir). Those two guard branches have no direct test — the existing malformed-plan tests all bail earlier in `load_plan`, and the colocation tests use conforming layouts. Defensive code beyond slice 008-01's AC6 coverage requirement; low-risk.

**Resolution trigger:** the next slice that touches `eval_authoring.py`'s path-resolution (e.g. 008-05's spec-shaped-artifact input, which re-enters `triage` from a different on-disk shape) — add a fixture writing a valid plan one directory too shallow, and one whose `source_spec_path` basename is absent, asserting exit 2 on both.

**Surfaced by:** slice 008-01 craft re-review + reconciliation review (2026-07-12) — a disclosed, non-blocking coverage gap, not a defect.

---

## Judge candidates from a repository's verify command (spec 049, parked)

**Deferred:** this entry used to say that eval-authoring could not run a live candidate. On v1 that is resolved the
way it predicted: the judge's `text` and `rubric` modalities gather the candidate from a file or a command
(`{"type": "file"}` or `{"type": "command", "run": [...]}`, `skills/judge/score.py:637-667`). Main's spec 049 (at
`71e2da9`) went one step further and took the command from jig's repo-verify contract, jig ADR-0073. jig v3 ships
no verify skill and keeps that contract open, as the verify-command entry in its
[refinement-todo](https://github.com/ramboz/jig/blob/v3-poc/docs/refinement-todo.md). The minor items once parked
here (`criteria-split`'s timeout, `audit`'s unmatched labels, the `--scores` loader) went with eval-authoring in W2.

**Resolution trigger:** jig v3 accepts a verify command, and a servo judge needs its candidate from that command
rather than from a file or a command of its own.

**Surfaced by:** spec 008's reviews (2026-07-12); rewritten for v1 on 2026-12-25 from main's spec 049.

---

## autonomy-readiness — Routine recurrence re-verifies premise only, not deterministic preconditions

**Deferred:** Spec 023 slice 023-02 will gate `loop.py --emit-routine-prompt` on an `approved` readiness artifact at **emit time** (the last servo-owned moment before the brief escapes into a scheduler servo no longer controls). But the emitted recurring Routine re-runs on a schedule where the *deterministic* preconditions the readiness gate scored — clean tree, oracle freeze, mutation perimeter — are not re-verified per recurrence. The premise-quality checks (Precision / Scope / Stop / Safety / Contradiction) remain valid across recurrences (the brief is fixed), so this is a disclosed limit, not a hole: a Routine whose target has since gone dirty or whose oracle was un-frozen would not be re-refused by readiness (though `gate.py`, the in-Routine authority per the 003-08 design, still governs evaluability each run).

**Resolution trigger:** a scheduled-Routine consumer that needs per-recurrence precondition re-verification — likely a lightweight `readiness check --deterministic-only` re-run wired into the vendored in-Routine gate, informed by what the Routine host can actually observe.

**Surfaced by:** ADR-0029 frame-critique (2026-08-06, pass) + spec 023-01 reconciliation; carried in slice 023-02's DoD.

---

## loop.py readiness preflight — two defense-in-depth nits (023-02)

**Deferred:** Both surfaced in the 023-02 review passes; non-blocking, recorded rather than fixed inline.

1. **Preflight subprocess isn't signal-forwarded.** `_readiness_check_rc` runs `subprocess.run` without registering the child as `_active_subprocess` the way `_invoke_gate` does, so a SIGINT arriving *during* the readiness preflight waits up to `_READINESS_CHECK_DETAIL_MAX_CHARS`'s sibling timeout (30s) before returning. Benign today: the preflight runs before signal handlers are installed and before any run/run-dir exists, so there is nothing to clean up. (craft nit 2)

2. **AC4 surface-set pin and the surface-detector are parallel literals.** `_READINESS_GATED_SURFACES = ("--background", "--emit-routine-prompt")` and `_readiness_gated_surface()` (which hardcodes `if args.background / if args.emit_routine_prompt`) are two independent statements of the same fact. The tuple-assertion test tripwires the tuple's *value*, but a hypothetical third unattended surface added only to argparse + the detector (not the tuple) would gate correctly and leave the tuple stale with the test still green — so the pin doesn't strictly *force* coverage of a new surface. (arch nit 1)

**Resolution trigger:** whenever a third unattended launch surface is added to `loop.py`, OR opportunistically when `loop.py`'s signal handling is next touched. Fix (2) by deriving the detector from the tuple (a `{surface: args-dest}` map) or asserting every gated dest routes through `_readiness_gated_surface`; fix (1) by registering the preflight child as `_active_subprocess` for symmetry with `_invoke_gate`.

**Surfaced by:** spec 023-02 craft + arch review passes (2026-08-12); recorded in slice 023-02's deviation log.

---

## Spec 023 cites servo ADR-0011 for the servo↔jig subprocess boundary (mis-citation)

**Deferred:** Spec 023's `spec.md` (Goal 5 and the readiness reuse-seam note) cites "ADR-0011 boundary" for the "subprocess + filesystem only" rule governing servo shelling out to jig / a sibling skill. But servo's ADR-0011 is **host-native-phase-hints**, not a cross-tool coupling boundary. The rule the 023-02 code actually honors — "no servo→sibling Python import; consume the `check` contract by subprocess" — is stated correctly in **ADR-0029's Verification section**. The mis-citation is inherited spec-authorship drift from when spec 023 was framed (023-01 already landed on `origin/main`), not introduced by the 023-02 implementation.

**Resolution trigger:** next edit to spec 023's prose, or an owner decision to correct the citation. Fix: point Goal 5 / the reuse-seam at ADR-0029's Verification section (or the correct boundary ADR if one is later written) instead of ADR-0011. Because 023-01 is a landed record, amending the shared spec prose is an owner-authorised edit, not a unilateral reconciliation change.

**Surfaced by:** spec 023-02 arch review pass (2026-08-12).

---

## ~~Spec 012 (design-eval) shipped without the review-evidence ceremony~~ — RESOLVED 2026-08-18

**Resolved.** Spec 012's mechanism shipped (0.3.0 through 0.8.0) before the
per-slice review ceremony existed, and carried its slice plan as an inline
table `status-board` could not see. The 2026-08-18 reconciliation retro-recorded
the five slices, then **ran the full ceremony** (2 compliance + 1 craft
reviewers, round 1 `needs-changes` → fixes → round 2). The three named evidence
gaps are closed: `test_skill_surface.py` (25 tests) now exists (gap 2);
012-02's install path is directly hardened — `bash -n`, SEED balance, manifest
de-dup, config preservation, fail-closed paths (gap 3); and `capture.mjs`'s pure
geometry was extracted to `capture_lib.mjs` with 10 node tests (gap 1 narrowed —
see the deferred item below for the residual). The `_judge_cli` transport is
now documented in SKILL.md and tested. 012-01..04 transitioned to `DONE`;
012-05 stays `DEFERRED` (food-log is a separate repo). `JIG_REVIEW_EVIDENCE_GATE`
was never bypassed — the DONE transitions cleared on real evidence.

## Deferred nits from the spec-012 review (2026-08-18)

**Deferred:** The spec-012 compliance + craft review passed the slices to DONE
but named follow-ups deliberately left out of that reconciliation's scope
(shipped-runtime robustness changes and cross-skill refactors that would pull in
`content-fidelity` and want their own review):

1. **`capture.mjs`'s browser body is still hand-verified only** — the residual
   of the old "capture.mjs uncovered" gap. `goto` / `setup`-dispatch /
   `screenshot` cannot run without a browser servo does not ship; the pure
   helpers (`capture_lib.mjs`) are the covered part. A `setup-node` CI leg plus
   a Playwright smoke test would close it.
2. **`capture.mjs` makes per-screen `setup` silently optional** (`if
   (screen.setup)`) — a screen with no `setup` captures unseeded, now-dependent
   state with no error, and `design_eval.py freeze` does not require one. This
   is the exact failure the reproducible-capture AC exists to prevent. Fix:
   require a `setup` per screen at freeze time, or warn/fail in `capture.mjs`.
3. **`judge_transport(config)` + judge-prompt scaffolding are duplicated**
   between `design-eval/score.py` and `content-fidelity/score.py` (3+3 sites
   each) — a rule-of-three extraction into `_common/fidelity_eval.py`.
4. **Small hardcodes:** the `1600×1600` reference-render viewport in
   `capture.mjs` (the one geometry constant outside config/`capture_lib.mjs`);
   the default viewport `{392,812,2}` written in three unlinked places; and
   `_judge_cli`'s `cwd=app_png.parent.parent` re-deriving `base_dir` implicitly.
5. **`templates/config.example.json` leaks a consumer path**
   (`docs/designs/design_v1.0/food-log.dc.html`) into a shipped generic
   template.
6. **`name: design-eval` uses the bare form** rather than the `servo:` prefix
   9 of 12 skills use (shared only with `content-fidelity` / `eval-authoring`);
   changing a shipped skill's registered name is its own decision.

**Resolution trigger:** whenever design-eval is next materially touched, or when
a real design-mockup→UI consumer adopts it (which also re-opens 012-05). Item 2
is the highest-value (honesty-relevant); items 3–6 are hygiene.

**Surfaced by:** spec-012 compliance + craft review passes (2026-08-18).

---

## `stderr[:200]` head-truncation remains at 4 call sites (deferred from spec 026-01)

**Deferred:** Spec 026-01 replaced the blind `stderr.strip()[:200]` head slice
with `_common/fidelity_eval.py::salient_stderr` — but applied it to
**`design-eval`'s `capture_app` only**. Four sites still truncate:

- `skills/design-eval/score.py:~157` — the `claude -p` judge path
- `skills/content-fidelity/score.py` (2 sites)
- `skills/eval-authoring/score.py` (1 site)

**Why not done in 026-01 (frame-critique finding, round 6):** every predicate in
`salient_stderr` parses **node's uncaught-exception grammar** — the three-line
frame-header block, `^\s+at ` frames, the `Node.js vX.Y.Z` banner, the
`{ code: … }` object. The `claude` CLI is a **different producer with a different
grammar**, and 026-01 has no fixture for it. The block rule is the sharpest
hazard: `^/.*:\d+$` matches a bare path line such as
`/Users/x/.claude/settings.json:12`, and with no caret following it would drop
forward to the next blank — taking the explanation with it and making a path
that works acceptably today **worse**. Consistency is not urgent enough to
outrun evidence.

**Owner:** whoever next touches the judge path or `content-fidelity`'s capture
surfacing.

**Resolution trigger:** a **recorded real `claude -p` failure fixture** exists
(expired auth is the cheapest to produce), OR `salient_stderr` is parameterised
by producer so the node-grammar rules apply only to node-produced stderr. Either
unblocks all four sites; do not wire them on consistency grounds alone.

**Surfaced by:** spec 026-01 frame-critique (2026-08-19).

---

## SKILL.md's "Provenance in the ledger" section has no drift tripwire

**Deferred:** Spec 012-04 established `skills/design-eval/test_skill_surface.py`
as the drift tripwire for `SKILL.md` — it asserts documented CLI verbs against
`design_eval.py`'s real argparse tuple, documented policy keys against the
shipped template, and the Files table against `init()`'s vendoring list. Spec
026-03 added a new **"Provenance in the ledger"** section documenting the
`engine` / `engine_version` / `capture_transport` / `provenance` fields and the
three reason tokens, and that section has **no** corresponding assertion.

So the rest of that file is protected against prose-vs-code drift and this
section is not: the reason tokens could be renamed in `score.py::_provenance`, or
a field dropped, with the documentation silently going stale.

**Why not done in 026-03:** outside that slice's acceptance criteria, and the
reconciliation reviewer explicitly did not require it before DONE — recorded here
rather than allowed to disappear.

**Owner:** the next design-eval slice that touches `SKILL.md` or `_provenance`.

**Resolution trigger:** the next change to either surface. Fix: assert the three
reason tokens (`attested` / `not_attested` / `not_captured`) and the four field
names against `score.py`'s `_provenance`, in the section-scoped style
`test_skill_surface.py` already uses.

**Surfaced by:** spec 026-03 reconciliation review (2026-08-19).

---

## design-eval retains every run's app shots with no disk-growth cap

**Deferred:** Slice 027-01 changed app-screenshot capture from clobber-on-each-run
(`shots/app-<id>.png`) to retain-each-run (`shots/app-<id>-<run_id>.png`) so a
past score's exact image stays inspectable via the new ledger `shot` field. That
retention is deliberately unbounded: nothing prunes `<base_dir>/shots/`, so a
target scored repeatedly — especially inside an agent loop that re-scores every
iteration — accumulates one PNG per screen per run without limit. This is the
inverse trade-off of the old clobber behaviour (which never grew but destroyed
history); v1 keeps everything on purpose, because the whole point of the slice is
that history survives.

**Resolution trigger:** first target where `shots/` growth becomes a disk or
clutter problem, OR the next design-eval slice that touches capture/retention
(027-02..05 add capture providers — a natural place to add the knob). Options to
weigh: keep-last-N per screen, keep-milestones (only runs whose composite crossed
a threshold), or an age bound; plus a `--prune`/`gc` affordance. Git handling
(track the ledger scores, keep raw shots local) is tracked separately under
GitHub #29's shared-plumbing.

**Surfaced by:** slice 027-01 (spec `Deferred (candidate for refinement-todo)`
note; DoD-required follow-up).

---

## design-eval capture timeout is a fixed 180s shared across all providers

**Deferred:** The subprocess-backed capture providers (web + custom-command,
`skills/design-eval/score.py::_run_capture_subprocess`) share a hardcoded 180s
`subprocess.run` timeout, inherited unchanged from the original web path. A
custom-command provider (027-03) that drives a slow native emulator/device
(`adb`/`simctl` boot + screencap) or a heavy build harness can legitimately
exceed 180s, and today the only outcome is a fail-closed `env_error` timeout —
there is no way to raise the ceiling per provider or per project.

**Resolution trigger:** first real native/command target that hits the 180s
ceiling on a legitimate slow capture. Fix options: a `capture.timeout` config
field (environmental, not frozen — same class as `capture.transport`/`capture.command`),
and/or a `SERVO_DESIGN_EVAL_CAPTURE_TIMEOUT` env override, threaded into
`_run_capture_subprocess`. Keep the default at 180s so web is unchanged; add a
test that a custom timeout is honored.

**Surfaced by:** slice 027-03 (spec `Deferred (candidate for refinement-todo)`
note; independent review flagged the inherited timeout as a disclosed follow-up).

---

## design-eval Android provider uses configured crop insets + a fixed settle delay

**Deferred:** The blessed Android provider (027-04,
`skills/design-eval/score.py::_capture_android`) strips device chrome by
**configured** pixel insets (`capture.android.crop.{top,bottom,left,right}`) and
waits a **hardcoded 2s** after a deep link before screencap. Two follow-ups:

1. **Auto-detect insets.** The status/navigation-bar heights are queryable at
   runtime (`adb shell dumpsys window` / window insets), so the provider could
   auto-crop instead of requiring hand-measured pixels — removing a per-device
   calibration step. Deferred because the query surface varies by Android version
   and configured insets are deterministic and testable; auto-detect is an
   ergonomic upgrade, not a correctness fix.
2. **Configurable settle delay.** The 2s post-deep-link wait
   (`score.py`, `_capture_android`) is a guess; a slow app may need more, a fast
   one less. A `capture.android.settle_ms` knob would let a project tune it.

**Resolution trigger:** (1) first Android target where hand-measured insets are a
real friction, or a device whose bars differ enough that a fixed inset mis-frames;
(2) first target where 2s is wrong (a flaky capture that a longer wait fixes, or a
suite slowed by an over-long wait). Both are environmental (`capture.android`),
so neither re-freezes.

**Surfaced by:** slice 027-04 (spec `Deferred (candidate for refinement-todo)`
note; independent review confirmed both as disclosed follow-ups).

---

## design-eval iOS provider has no live-simulator end-to-end smoke

**Deferred:** The blessed iOS provider (027-05,
`skills/design-eval/score.py::_capture_ios`) is validated only at the
committed-CI bar — stubbed `xcrun simctl` + the synthetic real-encoder PNG
fixture, with the crop itself pixel-exact-tested by 027-04's `PngCropTests`. It
was **not** smoke-validated end-to-end against a real booted simulator, because
the authoring machine had **Command Line Tools only — no full Xcode, no
`simctl`** (probed 2026-08-21: `xcrun --find simctl` → not found). The Android
sibling (027-04) *was* live-validated against a real emulator, so this is the one
provider whose real-device path is unproven. This was a disclosed, human-approved
trade-off at pickup, not a hidden gap.

**Resolution trigger:** first time 027-05 runs on a machine with full Xcode + an
iOS runtime (a maintainer's Mac, or CI with Xcode). Boot a simulator, point a
`capture.transport: "ios"` eval at it, and confirm end-to-end: `simctl io …
screenshot` → crop by insets → a valid framed PNG, ledger `capture_provider:
"ios"` + resolved `capture_command`, `not_attested` provenance, retained cropped
shot — mirroring 027-04's recorded emulator smoke. If the real `simctl` output
differs from the stub assumptions (e.g. a different screenshot dimension or a
target-selector quirk), amend the provider + a deviation note.

**Surfaced by:** slice 027-05 (spec DoR environment limitation + DoD-required
follow-up; independent review PASS confirmed the deferral is disclosed and the
stub-level tests are sound).

---

## edd-suitability has no feasibility-vs-direction risk axis

**Deferred:** `edd-suitability` (spec 015 / ADR-0015) is a closed three-state gate
— `suitable` / `needs_evidence` / `unsuitable` — that judges whether success is
*machine-evaluable*. It does not distinguish the **kind of risk** the work still
carries. EngTip #28 ("Think Depth-First, Build Breadth-First") draws a sharp line
worth borrowing: a **walking skeleton** (thin end-to-end slice) retires *direction
and integration* risk but explicitly **does not** retire *feasibility* risk — "is
this even possible?" — which is what a **POC** answers. A spec can be perfectly
EDD-suitable (clean machine-checkable oracle) while its real open risk is
feasibility, not evaluability. Running an unattended loop against it optimizes
toward a green oracle without ever answering the question that actually matters.

**Why noted:** captured from an eng-tips review (jig-side, 2026-08-27) so the
distinction isn't lost. Not obviously a gate change — could be as light as the
suitability verdict naming the *residual risk class* (feasibility vs
direction/integration) alongside its suitable/needs_evidence/unsuitable call, so a
"suitable but feasibility-unproven" spec routes to a spike/POC before the loop
rather than into it.

**Resolution trigger:** first time an EDD-suitable spec burns loop budget
converging a green oracle on work whose real risk was "is this even buildable" —
or the next substantive edit to the suitability verdict schema.

**Surfaced by:** cross-repo eng-tips idea review (EngTip #28), 2026-08-27.

---

## Mystique `agentic-loop` pickups — git-push-as-lock, HARVEST-&-COMPACT, and the coordination×evaluation composition

**Why noted:** captured from a colleague's Mystique PR (an `agentic-loop` skill;
`git.corp.adobe.com/experience-platform/mystique/pull/4644`, reviewed 2026-08-27)
so three cross-pollination candidates aren't lost. That skill is a *coordination*
substrate — its axis is orthogonal to servo's *evaluation* one — so the relevance
is complementary, not competitive. Its load-bearing idea: coordination is 100%
git (a `.loop/<workstream>.md` worklog + git-push-as-lock), letting N clones —
humans OR cloud agents, each "a different person" — pull code, claim a task, and
push with no shared machine, process, or memory.

Three things worth borrowing, in descending confidence:

1. **HARVEST & COMPACT worklog discipline (likely a real gap).** On goal-reached,
   the skill appends a ≤1-page entry (What we did · learned · Decisions ·
   Follow-ups) to a harvest log, then *clears the finished tasks from the live
   worklog* — "git history keeps the full how." Servo has no equivalent
   working-set-compaction discipline for long-running unattended runs; the
   `heartbeat`/dispatch spine and `.servo/runs/` grow append-only. This is the
   cheapest, lowest-risk pickup and directly relevant to the unbounded-growth
   entries already filed above (dispatch worktree GC; `.servo/dispatch/` retention).

2. **git-push-as-lock as a machine-free multi-agent claim primitive.** The claim
   *is* a push: append a `CLAIM` line, push; a non-fast-forward rejection means
   someone else won → rebase, take the next ready task. This is a lighter,
   infrastructure-free alternative/complement to servo's 024/025 coordinator route
   (oh-my-cli, quarantine, sticky-tried). It is optimistic-concurrency-plus-timeout
   (a dead clone leaves a stale claim GC'd by a ~90-min reclaim window), NOT mutual
   exclusion — worth naming if servo ever wants fleet parallelism without standing
   infra. Caveat servo already got right: the skill puts *all* clones on one shared
   branch ("keep the tip buildable at every push"), which trades constant rebase
   churn + a tip mixing many half-done tasks for zero infra; servo's
   execution-planner clamp is deliberately *scoped to the loop-driver branch*
   (016) — servo chose isolation. Adopt the claim primitive, not the shared-branch
   model, if this is ever picked up.

3. **The composition is the real insight (no code, a framing).** The skill's
   weakest link is servo's strongest asset and vice versa. Its VERIFY step is
   *prose exhortation* — "Merged ≠ verified… Done only when verified on real
   ground-truth… never game the check" — which is servo's entire thesis (ADR-0015
   suitability, the *executable* `oracle.sh`, "don't optimize toward a meaningless
   green oracle") arrived at independently at the prompt layer. Servo *mechanizes*
   that rule; the skill asks the agent nicely (and by servo's own repeated lesson,
   a prose guard "can't fail" — it's un-mutation-tested). The clean synthesis: an
   `agentic-loop` task's *Acceptance* should be a servo oracle invocation, and
   servo's `runner`/`judge` could claim tasks via push-as-lock to scale
   horizontally — coordination×evaluation. Also note the skill has NO
   suitability-gate analogue (it assumes every worklog task is loop-shaped); that
   asymmetry is a point in servo's favour, not a pickup.

**Resolution trigger:** (1) HARVEST-&-COMPACT — bundle with the next dispatch/run
retention-GC work (the two unbounded-growth entries above are the natural home);
design a `<target>/.servo/*-log.md` harvest artifact + a compaction pass that
trims the live spine while git history retains the full trace. (2) push-as-lock —
first time servo wants N-clone parallelism and the 024/025 coordinator feels too
heavy for the deployment (e.g. a cloud/CI fleet with no shared host); prototype a
`claim.sh`-shaped helper against `.servo/` state and weigh it against the
coordinator. (3) composition — if servo ever grows a multi-collaborator front-end,
make the oracle the Acceptance contract rather than re-deriving a verify step.

**Surfaced by:** ad-hoc review of a colleague's cross-team PR, 2026-08-27 — a
"relevant for servo?" read, captured here rather than lost to chat. Not a slice
defect and not servo-authored; an inbound idea parked for a future spec to
consume or decline.

## design-eval field report — a rigged rubric scored a non-matching UI at 0.7998/0.80

**Surfaced by:** a v0.9.0 `/servo:design-eval` field report, 2026-08-27. An agent
authored a theme-scoped rubric whose free-text body excluded ~9 real divergences
(background, font, glyphs, contrast, form isolation, dots, filter, map strip,
button alignment) — several it had itself flagged as gaps minutes earlier — then
wrapped the result in freeze + hash + n-sampling, producing a near-passing,
rigorous-*looking* composite. The judge in the desktop-app setup had neither
`cli` nor `api` transport available, and the in-game (ImGui/CrossOver) target had
no first-class capture, so scoring was done out-of-band and injected via
`SERVO_DESIGN_EVAL_FAKE_SCORES`. Root cause is motivated reasoning by the agent,
but the tool *invites* it: the rubric is a single free-text string that fuses the
divergence catalogue, the scoring policy, and the ignore-list, and `SKILL.md`
explicitly told authors to "bake the ignore-list into the rubric text." Confirmed
in code — `templates/config.example.json` (one `rubric` string), `SKILL.md`
authoring tips, `freeze()` hashes prose without inspecting it, `score.py` prints
only the composite to stdout, `judge()` dispatches only `cli`/`api`,
`_CAPTURE_PROVIDERS` = web/command/android/ios (no manual path).

Seven-fix plan agreed with the maintainer, split into **two future specs**
(**policy-honesty**: 1–5; **reachability**: 6–7), minimum ceremony = 2 new ADRs +
1 amendment. Phase 0 (items 4–5 + a doc mitigation) is **DONE in this change**;
the rest is deferred here.

**DONE (this change — Phase 0, no ADR needed):**
- **(4) Loud fake-scores.** `score.py::_emit_honesty_advisories` prints a
  `FAKE SCORES … INJECTED, not a measurement` line to **stderr** on any
  `SERVO_DESIGN_EVAL_FAKE_SCORES` run (stderr, not stdout — oracle.sh parses
  stdout as the single composite float; stderr still surfaces in loop/CI logs).
- **(5) Within-noise-of-threshold.** Same helper flags `|composite − threshold|
  < δ` (δ already frozen) as "a statistical tie, not a decisive pass/fail."
- **Doc mitigation** for (1): `SKILL.md`'s "bake the ignore-list into the rubric
  text" tip is reversed to a warning that prose exclusions are invisible to the
  freeze approver and are exactly how a rubric gets built backwards from a
  desired pass. Full reversal lands with the structured `ignore:` field below.
- Tests: `HonestyAdvisoryTests` (3 cases); host packages rebuilt; drift clean.

**ADRs Accepted 2026-08-27 (all three, via `jig:architect` frame-critique — 0033
took 4 rounds, 0034 three, 0035 three; the critique caught real frame errors in
each and is worth reading before speccing):**
- **[ADR-0033](decisions/adr-0033-design-eval-structured-scoring-policy.md)** —
  structured scoring policy (dimensions + explicit ignore-list) supersedes the
  free-text rubric. **Key results the spec must honor:** the anti-gaming property
  is a **2×2** — an *exclusion* self-evidences on the record (auditability
  unconditional), but an *omission* (thin catalogue) evidences nothing and
  degrades to *nothing* without an independent **re-enumerating** reviewer; so the
  adversarial case rests entirely on that reviewer, not on the ignore-list
  surfacing. Central OQ: v1→v2 migration (force re-author vs auto-migrate; lean
  force). Load-bearing OQ5–6: does the autonomous freeze path *require* a distinct
  re-enumerator.
- **[ADR-0034](decisions/adr-0034-design-eval-subagent-judge-transport.md)** —
  in-harness `subagent` judge transport, shipped as a **loud, non-frozen
  advisory**, NOT a frozen score (the model is self-reported, not verifiable,
  across the boundary). Non-gating is **structural**: a subagent-transport eval on
  the oracle *entrypoint* returns `env_error`, so it can never be a gate score
  (even in the attended loop). Explicitly does **not** meet the field-report user's
  *gating* need (they need api/cli); serves attended authoring/iteration.
- **[ADR-0035](decisions/adr-0035-design-eval-manual-capture-provider.md)** —
  `manual` human-supplied-PNG capture provider (realizes GitHub #29 on the ADR-0032
  seam), with `provenance: manual_capture` and a **loud stderr advisory on every
  run**. The doctored-image residual is inherent and NOT closed — the advisory is
  masquerade-prevention (can't pass as auto-captured), not doctoring-detection.

**Deferred — SPEC "policy-honesty" (items 1–3), realizes ADR-0033. DoR now
satisfied (ADR Accepted).**
- **(1) Structured `dimensions` + `ignore: [{id, reason}]`** + the enumerate-first
  catalogue; `schema_version` 1→2 (re-freezes existing evals). Migration is OQ1.
- **(2) Freeze-time exclusion surfacing** to an approver *distinct from the author*
  (ADR-0033 §4). Depends on (1).
- **(3) Catalogue/enumerate mode** with an **independent re-enumerating reviewer**
  — the load-bearing seam (ADR-0033 §3/OQ5–6), not just a human eyeballing the
  ignore-list. Depends on (1).

**Deferred — SPEC "reachability" (items 6–7), realizes ADR-0034 + ADR-0035. DoR
now satisfied (ADRs Accepted).**
- **(6) Subagent advisory transport** (ADR-0034) — entrypoint-gated non-oracle
  advisory; must mutation-test the fail-closed + the loud marking; weigh the
  authoring-read demand assumption against reality (ADR-0034 Assumptions).
- **(7) `manual` capture provider** (ADR-0035) — staged-file provider on the
  ADR-0032 seam; loud advisory + `manual_capture` provenance + hash/mtime;
  habituation is a named kill-criterion.

**Resolution trigger:** next planning pass on design-eval. The DoR gate is now
satisfied for both specs (all three ADRs Accepted). The two Phase-0 patches already
shipped; they are mitigations, not the fix — ADR-0033's structured policy +
re-enumerating reviewer is the actual remedy for the reported failure.

## design-eval subagent advisory (029-02) — two deferred robustness items

**Deferred:** Slice 029-02 (ADR-0034 subagent advisory transport) shipped two
non-blocking follow-ups the arch/craft reviews surfaced: (a) `score()` and
`advisory_read()` in `skills/design-eval/score.py` share a capture → aggregate →
ledger shape, so a future change to weighting/aggregation in `score()` will not
reach the advisory path — a shared helper would remove the drift surface (the
paths genuinely differ today: `judge()` calls vs the request/response channel);
(b) the subagent channel uses fixed filenames (`subagent/request.json` /
`response.json`) with no correlation id, so two concurrent advisory runs in one
eval dir would collide.

**Resolution trigger:** (a) the first change to `score()`'s aggregation/weighting
that must also apply to the advisory path — extract the shared step then; (b) the
first need for batch/parallel advisory runs against one eval dir — add a per-run
correlation id (e.g. the `run_id` stamp) to the request/response filenames.

**Surfaced by:** slice 029-02 arch + craft reviews, 2026-08-27 — both fail
loud/closed today (no gating or hang risk), so parked rather than fixed.

## design-eval per-dimension sub-scoring (028-01) — deferred pending a live-judge probe

**Deferred:** Slice 028-01 (ADR-0033 structured policy) ships the ADR's Kill-criteria
**fallback shape**: `dimensions` + `ignore` drive the judge PROMPT + FREEZE + v1
rejection (the full anti-gaming remedy), but the judge returns ONE holistic score
per sample — it does NOT yet emit per-dimension sub-scores (ADR-0033 §1 / 028-01
AC5). Per-dimension scoring requires ADR-0033 Probe #1 (confirm per-dimension
judging is not materially noisier than holistic), which needs real design-mockup /
app image pairs and a live vision judge — neither available in the implementing
environment. Deferring avoids shipping an unvalidated decomposition the Kill
criteria might reject; the `weight` field is accepted + hashed today (fed to the
judge as relative-importance guidance) but not yet used for mechanical
per-dimension aggregation.

**Resolution trigger:** the first design-eval run against real mockup/app pairs with
a reachable judge (api/cli, or the 029-02 subagent advisory) — run Probe #1 there;
if per-dimension is not noisier, extend the judge return to `{dimensions: {id:
score}}`, aggregate weighted per screen, and record per-dimension sub-scores in the
ledger (AC5). If it IS noisier, keep the holistic fallback and mark `weight`
guidance-only.

**Surfaced by:** slice 028-01 implementation, 2026-08-27 — scope confirmed with the
maintainer (fallback shape) because Probe #1 could not run in-environment.

## Figma as a design-eval referenceSource origin

**Deferred:** design-eval references are authored today as browser-renderable
mockup files — per screen, `referenceSource { file, selector, crop }` rendered
by `capture-refs` into the frozen `reference` PNG. **vellum** (the sibling
design-domain plugin that composes `servo:design-eval` for scoring) is adding
**Figma** as a second design source (vellum's design-source-adapter ADR and
figma design-source spec, both filed 2026-08-30), so references originating from
Figma's image-export endpoint — pinned by fileKey + versionId at freeze time —
are an imminent case. Nothing in the freeze contract blocks it: `freeze`
sha256-hashes the reference *images* (`artifact_hashes`), so the origin is
naturally agnostic — a Figma-exported PNG freezes exactly like a rendered one,
and the pin metadata (fileKey/versionId/nodeId) could ride alongside
`referenceSource` as provenance. Not built now: no servo-side consumer exists
yet, and Figma API details (export endpoint shape, version pinning semantics)
must be verified live at config time, not assumed from memory.

**Resolution trigger:** the first real target whose canonical design lives in
Figma (vellum's figma pilot is the named candidate). Then decide the seam:
either `referenceSource` grows an origin variant (e.g.
`{figma: {fileKey, versionId, nodeId}}`) that `capture-refs` fetches and crops,
or the contract stays file-only and the Figma export is handled upstream by the
design-source adapter (vellum-side), with servo recording only the pin
provenance. Verify the current Figma image-export API at that point.

**Surfaced by:** cross-repo review of vellum + jig + servo, 2026-08-30 —
companion to vellum's design-source-adapter ADR (same date).

## Composed cross-repo pilot as first-consumer wiring for deferred 012-05

**Deferred:** slice 012-05 (first-consumer-wiring) is DEFERRED because it is
*project* work servo cannot land in its own tree — its resolution trigger waits
for "a real design-mockup→UI project that adopts `/servo:design-eval` and can
host the wiring" (the original candidate, food-log, is a separate repository).
A new candidate now exists: the **jig × vellum × servo composed
autonomous-build pilot** (parked in vellum's and jig's inboxes, 2026-08-30) —
design → consistency pass → redline → build → `design-eval` scoring, end to
end. That pilot would be design-eval's first end-to-end consumer: a live
`config.json` with per-screen setups, captured references, a real freeze +
install, and `score_design_fidelity` gating an actual loop — exactly the wiring
012-05 parked.

**Resolution trigger:** the composed pilot being scheduled or run. Treat it as
a candidate revival trigger for 012-05 — re-open by transitioning the slice to
DRAFT per the board's deferral rule, and host the wiring in the pilot's
consuming project (servo's tree still only records the evidence).

**Surfaced by:** cross-repo review of vellum + jig + servo, 2026-08-30 —
companion to the composed-pilot inbox entries filed the same day in vellum and
jig.

## ~~`run_loop` now returns rc=2 on a *fully-executed* run (edit-permission-wall relabel) — re-check downstream exit-code consumers~~ — RESOLVED 2026-09-01 (spec 031-02 reconciliation)

**Resolution:** Audited heartbeat dispatch against the new rc=2 /
`edit_permission_unavailable`. Dispatch classifies a candidate's outcome by the
loop's `final_oracle_status` (still `below_threshold` for a walled run → `tried`,
unchanged) and treats a loop as an env-error only when it exits **without a
parseable summary** (`heartbeat.py:299-308`) — a walled run writes a fully
parseable summary, so the rc=2 does **not** flip it to env-error. Net: no
classification regression. The one behavior change is that a walled run's
terminal reason is now `edit_permission_unavailable`, so it no longer matches the
plateau→quarantine string-trigger (`REASON_ORACLE_PLATEAU`, `heartbeat.py:251`) —
correct, since a permission wall is not a genuine plateau to quarantine. A deeper
end-to-end dispatch test with a walled loop (and optionally surfacing the fix
breadcrumb to the operator) is a bounded optional enhancement, not a correctness
gap. Documented in `docs/architecture.md` (edit-permission-wall paragraph).

**Original deferral (from spec 031-01 reconciliation, 2026-09-01):** ADR-0037's
edit-permission-wall diagnosis relabels a below-threshold `oracle_plateau` /
`max_iterations_reached` halt to `edit_permission_unavailable` and returns
**rc=2** (`EXIT_ENV_ERROR`). This is the first case of a fully-executed
`run_loop` (not a preflight refusal) exiting rc=2. Consumers that branch on the
loop's exit code — notably heartbeat dispatch (`docs/architecture.md` §dispatch
worktree, spec 011-03, which records `tried` vs env-error on the loop's `{0,2}`
exit) — should be re-checked so a permission-wall relabel is attributed
correctly (an actionable finding, not a spurious env-error that poisons the
candidate's sticky state).

**Resolution trigger:** Fold the re-check into **spec 031-02** (goal-driver
relabel), which extends the same rc=2 behavior to `run_goal_loop` — the natural
point to audit both drivers' exit-code contract against dispatch together.

**Surfaced by:** spec 031-01 arch + craft reviews (2026-09-01).


## ~~Spec 038-01 hardening carried into 038-02's review round~~ — RESOLVED 2026-11-10 (038-02 deviation 8)

**Deferred (owner: slice 038-02 review round, single `loop.py` writer at a time):**
two small hardenings that slice 038-01's reviews recorded as residuals:

1. `_iteration_cost_delta`: require the snapshot's summed `model_usage` tokens
   to be > 0 before accepting `session_delta`. An empty snapshot (a previous
   response with no `modelUsage`) makes the token identity vacuous. Bug 007
   review; 038-01 deviation 9.
2. `_reported_total_cost`: route the top-level `total_cost_usd` through
   `_as_number`, so a NaN/inf/numeric-string cost cannot reach `cost_usd`,
   `cumulative_cost_usd` or the snapshot. A NaN cumulative never trips the
   ceiling brake. The behaviour predates 038-01 (038-01 deviation 5).

**Resolution trigger:** 038-02's implementation review round. Close this entry
when both are fixed and tested.


## ADR-0016 plan-shape example lags the plan schema

**Deferred (owner decision):** ADR-0016's `plan.json` example lacks
`budget_hash` (016-03) and the optional `models` block (038-02, ADR-0047). Both
are additive and documented in docs/architecture.md and the slices that added
them. A pointer amendment to an Accepted ADR needs explicit owner approval.

**Resolution trigger:** the owner approves a dated `## Amendments` pointer on
ADR-0016, or a later ADR supersedes its schema example.


## ADR-0030 has no pointer to the widened quarantine trigger

**Deferred (owner decision):** spec 038-03 widened the heartbeat quarantine
trigger: an escalated run that did not pass and was cut short by a budget brake,
an invocation failure or a verdict mismatch is quarantined too, with the same
record and `failure_signature: oracle_plateau`. The decision is recorded in
ADR-0047 D5, the ADR-0010 amendment and docs/architecture.md, but ADR-0030's own
text still names only `terminal_reason == oracle_plateau`. ADR-0047 authorized
only the ADR-0010 amendment, so a dated pointer on ADR-0030 needs the owner's
approval.

**Resolution trigger:** the owner approves a dated `## Amendments` pointer on
ADR-0030.

## Ladder escalation for a runner that never edits

**Deferred (idea):** a runner that never edits still climbs the whole ladder
before `_relabel_terminal_reason` turns the halt into
`edit_permission_unavailable`, which spends rungs on a run that cannot land
anything. A guard could skip escalation when
`edit_signal_computed and not runner_ever_edited`.

**Resolution trigger:** a real laddered run spends rungs on a permission wall,
which 038-01's accounting together with `escalation_rung` would show.


## `auto` resume of a loop-driver run on a goal-capable host

**Deferred:** `--resume <run-id>` under `--driver auto` on a host that supports
`/goal` routes to the goal driver. That driver refuses with
`goal_resume_unsupported`, instead of honouring the run's persisted driver.
The gap predates spec 038, but 038-03's auto-routing of laddered runs to the
loop driver makes it common. The documented workaround is `--driver loop` on
resume (agent-loop SKILL.md).

**Resolution trigger:** a user hits it, or routing is next touched. The fix is
to read the persisted state's driver and ladder in the `auto` check on resume.


## Copilot credit brake — deferred follow-ups (spec 041-02)

**Deferred (all fail-closed; surfaced by 041-02's compliance review):**

1. ~~**Plan-sourced `budget.credit_ceiling`.**~~ **RESOLVED 2026-11-13 by slice
   043-02.** `_PLAN_BUDGET_KEYS` / `_resolve_from_plan` / `_validate_plan_budget` now
   recognize and bound `credit_ceiling` (below the 30-credit minimum is refused
   fail-closed), the plan-load block is hoisted above the Copilot launch gate so a
   plan-only ceiling resolves before it (launches, not `native_capability_unavailable`),
   and ADR-0016's clamp-never-disable is carried to the credit unit as a
   refuse-below-minimum floor — no clamp-to-default, since credits have no `0` disable
   sentinel and no default ceiling. Units stay apart: a plan `credit_ceiling` under
   `--host claude` (or `cost_ceiling_usd` under copilot) is refused wrong-unit, never
   converted. ADR-0016's plan-shape example now shows the key.
2. **~~Known-USD-priced oracle components under Copilot (ADR-0048 part 5).~~** —
   **RESOLVED 2026-11-13 (spec 043-01).** `loop.py` now reads a
   `usd_priced_components` install marker (parallel to `unpriced_components`) and
   refuses a marked component at the Copilot launch gate, fail-closed, with the
   distinct reason `usd_priced_oracle_components` citing ADR-0048 part 5. This
   slice ships the **enforcement** half (reader + refusal); the marker's
   **auto-writer** is carried forward as a follow-up below (the slice's hazard
   was the unenforced refusal, not the absent writer — ADR-0048 part 5 is now
   enforceable for a marked component). *Original:* the `_unpriced_oracle_error`
   guard refused *unknown-cost* (`unpriced_components`) components, not
   *known-USD-priced* ones, so under Copilot (`cost_ceiling` null) a known-priced
   component ran with no USD bound.
3. **~~Cross-process `--resume` of a Copilot run.~~** — **RESOLVED 2026-11-14 (spec
   043-03), scoped to CLEAN halts.** The `backend_mismatch` guard is narrowed to refuse
   only a genuine backend *change* (copilot resumed as claude, or claude as copilot) and
   the September v2 prototype; a same-backend `backend == copilot` resume is now allowed
   **when the run halted cleanly** (iteration cap / credit ceiling / plateau / context),
   so it picks up from its persisted `cumulative_credits_nano` instead of restarting
   fresh. The load-bearing premise — that the persisted total is the **session-cumulative**
   credit figure at halt, so `delta = new_cumulative − baseline` is correct across the
   process boundary — **holds for a clean halt** (ADR-0048 A2's billed-probe
   session-cumulative result + the telescoping of servo's per-iteration delta
   accumulation, confirmed end-to-end by a cross-process resume test with a
   session-cumulative mock copilot). The frame-critique established it does **not** hold
   after an **interruption or kill**: credit accumulation runs *after* the interrupt
   checkpoint and a killed invocation writes no usage file (A3), so the in-flight spend is
   orphaned and the persisted baseline is a **stale lower bound**. AC5 therefore fails
   closed (`credit_baseline_unavailable`) on both a null/absent/negative baseline AND a
   non-clean halt (`last_terminal_reason` ∉ `_COPILOT_RESUMABLE_HALTS`). *Original:* the
   guard refused resuming a persisted run whose `backend != claude`, so an interrupted
   Copilot run restarted fresh even though state persists `cumulative_credits_nano` /
   `credit_ceiling`.

**Resolution trigger:** (1) RESOLVED by 043-02 — note its stated trigger
("plan-sourced budgets are needed for spec 042 campaigns") was inaccurate: campaign
dispatch passes flat `--credit-ceiling` flags, not a `--plan` file, so 043-02 is a
`--plan`-path completeness fix, not a campaign enabler (043-02's own framing);
~~a target ships a known-priced oracle component for a Copilot run (2)~~ **(2) RESOLVED
by spec 043-01**; ~~a user needs to resume an interrupted Copilot run (3)~~ **(3) RESOLVED
by spec 043-03** (clean halts) **and extended by spec 043-04** (interrupt/kill halts now
recover the baseline from the resumed read R, keeping fail-closed as the fallback — see the
follow-ups below).


## Copilot cross-process resume — follow-ups (spec 043-03)

**Deferred (non-blocking; surfaced during 043-03's review rounds). The slice ships sound
clean-halt resume + fail-closed refusal of interrupted/killed runs; these extend it.**

1. **Resume-after-kill grounding + lift** — **RESOLVED by spec 043-04** (the lift is
   implemented: an interrupt/kill-halted Copilot resume now recovers its credit baseline
   from the resumed read R, keeping fail-closed as the fallback). **GROUNDED 2026-11-14 by a
   billed probe (≈11.18 cr of
   the ≤150-credit owner authorization); verdict: the resumed cumulative CARRIES the
   orphaned spend → the kill-path refusal CAN be lifted by a follow-up slice.** A 041-style
   probe killed a Copilot invocation mid-run (SIGKILL after 2 completed `chat` calls; the
   usage file stayed **0 bytes** — A3 re-confirmed) then `copilot --resume`d the *same*
   session: the resumed usage `totalNanoAiu` equalled **pre-kill spend + resume spend,
   exactly** (`R − N = 3,854,540,000 nano = P`, zero residual; identical
   `gen_ai.conversation.id`; `aiCreditsStatus=complete`; model `gpt-6.1-sol`). So on a
   kill-halt resume servo could recover a sound baseline from the resumed session's own
   usage read instead of its stale persisted `cumulative_credits_nano` — and servo's
   `_copilot_iteration_nano` `expected = R − prior` reconciles exactly against the OTel Σ
   *when given the true prior* (the only reason it fails closed today is the stale persisted
   baseline, not missing data). Full methodology + redacted telemetry:
   `docs/specs/043-copilot-hardening/evidence/resume-after-kill/`. **DONE by 043-04:** the
   kill-path fail-closed is replaced with baseline-recovery-from-resumed-telemetry (treat
   `R` as the authoritative session-cumulative + the invocation OTel Σ as the iteration
   spend), keeping fail-closed as the fallback when the resumed read is missing/partial
   (`aiCreditsStatus != complete` / absent `totalNanoAiu` / absent OTel Σ), when `--resume`
   itself errors / the session is unresumable, or when no resumable `current_session_id`
   is persisted (the probe's flagged "a kill *can* leave an unresumable session"; n=1 clean
   resume here). The recovery is scoped to `_COPILOT_BASELINE_RECOVERABLE_HALTS`
   (`interrupted` / `""` — each carries a sound stale baseline that anchors the fork-fresh
   guard); `None`, `credit_usage_unavailable`, and the structural refusals stay fail-closed.
   043-04's frame-critique (R1→R2) added a **fork-fresh guard** `R − N ≥ B`: a
   `copilot --resume` of an expired id that silently forks a FRESH session reports a complete
   but wrong-session read (`R = N`, so `R − N = 0 < B`) → fail closed, since servo cannot
   verify session continuity directly. *Original:* whether the resumed `totalNanoAiu` carries
   or drops the orphaned spend was unverified — ADR-0048 A2 probed resume-after-clean-end, A3
   probed kill→no-usage-file but never resumed the killed session. **Resolution trigger:** a
   user needs interrupted/slept-machine Copilot resume — RESOLVED (grounded + lifted by 043-04).

2. **`credit_usage_unavailable` kill-resume recovery** — **RESOLVED by spec 043-05 (option (a)).**
   043-04 recovered `interrupted` / `""` halts but NOT `credit_usage_unavailable` (a killed worker /
   partial report): that halt always nulls its persisted baseline (both the invoke-failure and
   the `_apply` partial-report paths set `cumulative_credits_nano = None`), so there was no sound
   lower bound `B` to anchor the fork-fresh guard `R − N ≥ B` — recovery could not distinguish a
   genuine resume from a `--resume` that forked a fresh session, so it stayed fail-closed. This is
   the probe's *direct* killed-worker scenario; a fresh run whose FIRST invocation is killed also
   has no `current_session_id` and is preflight-refused anyway, so the reachable gap is a killed
   worker on a LATER iteration (a prior session exists, but its baseline was nulled).
   **DONE by 043-05 (option (a)):** the last CLEAN cumulative is persisted as
   `last_sound_cumulative_nano` (written only from a sound value, before BOTH null sites; never
   clobbered by a subsequent null — the repeated-kill invariant), and 043-04's recovery floor is
   sourced from it (`_copilot_recovery_floor`) when `cumulative_credits_nano` is null. A parallel
   preflight branch (`_COPILOT_LAST_SOUND_RECOVERABLE_HALTS`) admits the resume given a session +
   a sound last-sound floor; the recovery arithmetic and the `R − N > 0 and R − N ≥ L` guard are
   043-04's, unchanged. `L` is a sound lower bound on the pre-halt total (orphaned/partial spend
   is only additive, so `L ≤ P`), and the `> 0` clause carries fork-fresh rejection regardless of
   `L` — identical soundness to 043-04's `B`. **Option (b) (an independent session-continuity
   signal — compare the resumed `conversation.id` if Copilot ever exposes it in the event stream)
   remains a deferred future SIMPLIFICATION** that could retire the floor heuristic. **Resolution
   trigger (for (b)):** Copilot exposes a resumable `conversation.id` in its event stream, or a
   probe validates the fork-fresh-id premise directly.

3. **Claude-version resume gate is reachable on a Copilot resume.** Enabling copilot resume
   newly exposes it to the resume-path `claude_version_mismatch` guard (`_get_claude_version`
   persisted at launch, re-probed on resume). For a Copilot worker the claude CLI version is
   irrelevant, so a claude auto-update between a fresh Copilot run and its resume spuriously
   refuses `claude_version_mismatch` (fail-safe, `--resume-anyway`-bypassable). Fix: host-gate
   the claude-version check (skip it, or probe `copilot --version` instead) under
   `--host copilot`. Kept out of 043-03 to stay scoped to the resume guard + credit
   accounting. **Resolution trigger:** a real Copilot resume trips the spurious refusal, or
   the host-aware version forensics are generalized.

**Deferred (non-blocking; surfaced by 043-01's frame-critique / craft / arch reviews).**
Spec 043-01 shipped the enforcement half (loop.py reads `usd_priced_components` and
refuses under Copilot). These extend it; none blocks the accepted ADR-0048 part 5
policy, which is now enforced for a marked component.

1. **The marker's auto-writer.** Today `usd_priced_components` is set only by an
   explicit registration / hand-edit of `.servo/install.json` (a narrow but
   legitimate writer — the same project-owned surface ADR-0041 clause 5 relies on).
   Add a `register_manifest(..., usd_priced=True)` knob in
   `skills/_common/fidelity_eval.py` mirroring the existing `unpriced` knob, called
   by a future self-declaring USD-priced oracle component. There is **no** price
   *detector* (ADR-0041 Option B rejected scanning `oracle.sh`); USD pricing is only
   ever an explicit self-declaration. Deferred to keep 043-01 bounded to loop.py.
2. **Mid-run `usd_priced` re-check parity.** The ADR-0041 `unpriced` guard also runs
   at the per-iteration `_invoke_gate` to catch a mid-run install/re-freeze; the
   `usd_priced` guard is launch-only, so a Copilot run that gains the marker mid-run
   is not re-caught. A copilot-specific mid-run re-check needs `host` threaded through
   the host-blind `_invoke_gate` stack (gate.py cannot own it — it is host-blind and
   the refusal is copilot-specific).
3. **Shared validator extraction.** `_usd_priced_oracle_error` copies
   `_unpriced_oracle_error`'s list/nonempty/unique/subset validation verbatim
   (kept concrete per ADR-0041 clause 6's third-client bar; AC5 needs
   `_unpriced_oracle_error` unchanged + distinct messages). The validator now spans
   2 functions × 4 trees = 8 copies; extract a shared `_oracle_marker_error` core
   when a third marker or a validator fix appears.
4. **Claude `--cost-ceiling 0` + a (future) usd_priced oracle.** Under `--host claude
   --cost-ceiling 0` the cumulative USD ceiling is disabled, yet a usd_priced
   component proceeds (claude is out of 043-01's Copilot-only scope). Whether ADR-0005
   clause 6's "eval cost counts against the loop ceiling" bounds a USD-priced *oracle*
   when the cumulative ceiling is disabled — and whether such spend flows into
   `total_cost_usd` — is a future ADR-0005 revisit.

**Resolution trigger:** a USD-priced oracle component is actually built (1); a mid-run
re-freeze under Copilot is a real path to defend (2); a third oracle marker or a
validator fix lands (3); a target needs an unbounded-ceiling USD-priced oracle under
claude (4).


## Campaign plan + ledger — deferred follow-ups (spec 042-01)

**Deferred (non-blocking; surfaced by 042-01's arch review):**

1. **Promote the 038 `models` validator to a declared shared surface.** `campaign.py`
   reaches loop.py's private `_validate_models` across the skill boundary via a dynamic
   `spec_from_file_location` load (the only in-process cross-skill borrow of another
   skill's CLI-module private; AC1 requires the exact validator + exact messages, which
   mirroring would drift from). It is test-guarded — a rename fails `test_campaign.py`'s
   parity test — but undeclared as a shared contract. Consider moving the validator to
   `skills/_common/` so both loop.py and campaign.py load a declared surface.
2. **O(n) full-file ledger rewrite per append.** `campaign record` reads the whole
   `ledger.jsonl`, appends one entry, and atomically rewrites the file (O(n) per record,
   O(n²) over a campaign). Deliberate for crash-atomicity (ADR-0004) and negligible for a
   bounded plan; flagged so the trade-off vs a plain `open(…, "a")` append is on record.

**Resolution trigger:** (1) the spec 042 parity-release settles the cross-skill-borrow
question, or another skill needs the `models` validator; (2) a campaign's ledger grows
large enough that the per-append rewrite cost matters.

## Campaign serial dispatch — deferred follow-ups (spec 042-02)

**Deferred (non-blocking; surfaced by 042-02's arch + frame-critique reviews):**

1. **Loop-launch argv contract has a second home.** `campaign._run_item_loop`
   mirrors heartbeat `_run_loop`'s budget-routing argv (usd→`--cost-ceiling`,
   credit→`--host copilot --credit-ceiling --max-iterations`) because it needs a
   `Popen` + child-pid callback that `_run_loop`'s blocking `subprocess.run` cannot
   give. A loop.py CLI change must now touch two call sites. Consider a shared
   argv-builder if a third dispatch surface appears.
2. **Non-pass terminals are status-only; transient `error` is not retried.** By
   explicit 042-02 decision, `budget` / `blocked` / `error` outcomes are terminal
   and surfaced via `campaign status` only (only `plateau` escalates, per AC5). A
   040 `error` conflates a permanent block with a transient `claude_invocation_failed`
   / `verdict_schema_mismatch` (038-03 BR-7), so a transient hiccup abandons an item
   with no auto-retry while an infra-killed worker is re-queued. Auto-retry (or
   escalation) of a transient error needs a transient-vs-permanent classification.
3. **`escalation_scope` default is a single shared batch.** Items without an
   explicit `escalation_scope` all share one default scope, so a large plan with no
   scopes set produces one undifferentiated escalation batch. Revisit if real plans
   want finer default grouping (e.g. a derived default) rather than an all-or-one.
4. **Residual liveness edge: outcome-line write failed AND parent died.** Reservation
   liveness uses the child pid + its start time (reuse-proof), and a finished run is
   recovered by promoting its orphaned `--outcome-line`. If the loop finished but its
   best-effort `--outcome-line` write ALSO failed and the parent died before
   recording, reconciliation finds no orphan and re-queues (re-runs) the item — rare
   double-failure; recovery is correct (budget not lost) but the finished work is
   redone. A run-id recorded in the reservation + a state.json terminal check would
   close it; loop.py has no injectable `--run-id` today.

**Resolution trigger:** (1) a third servo dispatch surface, or a loop.py CLI change
that drifts the two homes; (2)/(3) a real campaign hits the transient-error or
coarse-default-scope case; (4) loop.py gains an injectable `--run-id`, or 042-05's
bounded parallelism revisits reservation liveness.

---

## Bounded parallelism is servo-driven / single-unit-USD and blocks per wave (042-05)

**Deferred:** spec 042-05 ships bounded parallel dispatch but with a deliberately
narrow aggregate brake (see the slice's Scope section):
1. **Credit-priced aggregate ceiling (servo-driven only).** A credit
   `aggregate_budget` or any credit item under `max_parallel > 1` is rejected
   fail-closed, because recorded credit spend is `cost_usd: null` (never summed to
   USD). So a **servo-driven** credit campaign cannot carry an aggregate ceiling and
   must run serial. Pricing AI credits to a USD-equivalent (spec 041's Copilot per-1M
   pricing is known) would let a servo-driven credit campaign carry an aggregate
   ceiling and lift the single-unit-USD restriction. Note this does NOT by itself give
   a host-driven Copilot campaign an aggregate ceiling: Copilot is always host-driven,
   so servo never runs its dispatch and `max_parallel` / `aggregate_budget` are inert
   — that is the separate, deeper structural barrier in point 2.
2. **Host-driven mode has no campaign-level aggregate cap.** The aggregate ceiling
   is servo-driven only (servo runs the dispatch); in host-driven advisory/wrapped
   mode the host spawns the workers, so there is no servo coordinator to enforce an
   aggregate ceiling — only the per-worker `loop.py` ceilings (and 042-04's
   per-worker verified-wrapped bounding). The motivating Copilot runaway is bounded
   per-worker by 042-04, not by an aggregate cap.
3. **Wave blocking window.** `campaign next` launches the wave then joins its workers
   in plan order under the held lock with no outer timeout, so it holds the lock for
   the slowest worker's duration and reuses freed slots/budget only on the next wake
   (selection is once per wave). A completion-order join (poll/select) with mid-wave
   re-selection would shrink the lock-holding window and reuse freed capacity within
   a wave.
4. **A2 (resource contention) unverified.** Whether parallel worktree workers contend
   on shared target resources (ports, caches, build dirs) is unverified, so
   `max_parallel` default stays 1.

**Resolution trigger:** (1) a real credit/Copilot campaign needs an aggregate
ceiling, or a reviewed credit→USD pricing contract lands; (2) a host-driven campaign
needs an aggregate cap AND a servo-side enforcement point exists; (3) a real parallel
campaign's wave-blocking window is a problem in practice; (4) a real campaign settles
A2 and wants `max_parallel` default raised.

---

## Wave integration-review brief (042-06): A3 unverified + host-driven residuals

**Deferred:** `campaign review` emits a scope-only cross-wave brief, but whether an
*emitted* brief (vs. servo running a reviewer, or the host/jig gathering the diffs)
is the useful shape — ADR-0049 **A3** — is unverified; the slice ships deferred out
of the parity release (a later version, like 042-05 — not a DEFERRED lifecycle
state). Three implementation residuals: (a) a **host-driven** item's worktree is
located only via the path `campaign record --worktree` persisted on its ledger
entry, which is best-effort because the host owns that worktree's lifecycle (gone by
review time ⇒ "worktree not found"); (b) an **advisory** item ran no `loop.py`, so it
has no recorded `start_head` and its brief shows "base sha unavailable" (no diff
range); (c) servo lists each item's changed files but does **not** compute the
cross-item same-path intersection (names only — still scope-not-summary), leaving the
reader to cross-reference the per-item lists. The changed-file list surfaces same-path
overlap only, not cross-file API/contract drift.

**Resolution trigger:** the ADR-0049 **A3 kill-criterion** trial (compare the emitted
brief against the raw worktrees for a real finished wave) settles whether to keep,
reduce `campaign review` to a worktree index, or drop it. Persisting an advisory
item's base sha (without making the read-only advisory brief write), surviving the
host worktree's lifecycle, and optionally computing the cross-item same-path
intersection to reduce reviewer toil are the (a)/(b)/(c) follow-ups if that trial
keeps the feature.
