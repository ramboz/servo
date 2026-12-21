---
adr: 0052
pass: frame-critique
verdict: pass
reviewer: reviewer
reviewed_at: 2026-12-21T21:00:26Z
prompt_source: review.py frame-critique docs/decisions/adr-0052-deterministic-components-gate-judges.md (round 2; round 1 needs-changes)
---

VERDICT: pass

REASONING:
The assumption carrying the most weight is that a `test`-kind component scoring below 1.0 means the tests ran and failed, and that rc 2 cleanly separates "could not run" from "red". Both the floor and every skip it triggers rest on that. The attack shows the signal is often wrong, but the error fails safe: an unverifiable suite still cannot pass, which matches the owner ruling. So the work is not misdirected. What it costs is a misleading reason and judges withheld. The other exposed premise is that judge spend is material. The ADR marks it unmeasured (Assumptions, kill criterion 3), and spec 047 considered would-have-skipped measurement and chose to count real skips instead, with a stated reason (spec.md:174-182). The skip only fires when the exit is already decided as a fail, so it holds up by construction. The frame survives; the issues below are corrections to make before Accepted, not blockers.

SPECIFIC ISSUES:
- Primary assumption: "a test component below 1.0 means the build is not done, and an unavailable runner is still exit 2" (ADR-0052:196-202, 396-401). The shipped fragments return rc 2 only when the top-level binary is missing from PATH. vitest and jest fall back to `npx --no-install …` (vitest.sh.fragment:5-6,11-15; jest.sh.fragment:5-6,11-15), so a package not installed locally scores 0.0, not rc 2. pytest's non-failure exits (usage/internal/collection error, no tests collected) also score 0.0 (pytest.sh.fragment:7-11). Heartbeat dispatches into fresh `git worktree add` checkouts and provisions only `.servo/` (heartbeat.py:242-246). Under the floor this conflation decides the verdict, gets its own reason (runner told to fix tests), and the skip withholds every judge; schema-2 payloads halt the loop on exit 2 (loop.py:4957-4963), exit 1 keeps paying for runner sessions. ADR-0044 also makes unavailable evidence an env_error that takes precedence (ADR-0044:35-37, 79-80). Ask: state this limit plainly under Assumptions, or have spec 047 map runner non-failure exits to rc 2 and give the floor reason neutral wording.
- ADR-0052:215-218 and 405-408: the "one named difference" is too narrow. Full scoring also exits 2 when a judged component returns any other non-zero rc (oracle.sh.template:66-72), an out-of-range or unparseable score on the required path (required_runtime.py:804-809, 820-821 → :707-708), or hits the gate timeout (gate.py:542-561). Widen both to "a skipped judged component that would not have returned a valid score".
- ADR-0052:454-457: "the judged component informs the runner but does not gate" is wrong for the agent loop. The loop breaks on exit 0 (loop.py:4952-4955); on the plain path the runner prompt carries only gate.py's JSON (loop.py:698-705), which has no per-component scores (gate.py:353-360). So at shipped defaults the judge never reaches a runner prompt or loop decision. "Rows b and j" mis-cited: row j is a red-tests row. The real reason not to skip into a pass is that a judge outage would otherwise become a pass instead of env_error (ADR-0044; constraint 6). State that reason instead.
- Option D cons (:121-125) and :256-257: "the saving on red tests now comes from the floor" holds only where the judge cannot fail a green build. At shipped weights, a judge that can fail a green build exists exactly when Option D's ceiling already skips on red tests (rows b/i, c/e). So where the judge actually gates the floor adds no savings; the floor-driven savings land on targets whose judge does not gate. Not decision-affecting; correct the rationale.

Round 2 (round 1 returned needs-changes: the red-tests premise was false at the
shipped defaults; the owner ruled that red tests can't pass, and the ADR was
revised to Option G). The four corrections above were applied before
acceptance: constraint 2's floor reason is neutral (`tests_not_passed`) and
points at the rc-2 limit; constraint 5's named difference and kill criterion 1
cover any judged component that would not have returned a valid score; the
savings rationale now says where the floor's savings land; the
"informs the runner" open question states the loop behaviour and the real
reason a skip never yields a pass; the red-runner assumption names the
fragments' rc-2 limit, with a follow-up open question.
