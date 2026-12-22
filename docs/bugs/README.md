# Bug Status Board

| ID | slug | severity | tier | status | reproduces? | regression test | claimed_by | escalated_to | Notes |
|----|------|----------|------|--------|-------------|-----------------|------------|--------------|-------|
| 001 | agent-loop-masks-auth-error-as-plateau | high | standard | DONE | yes | skills/agent-loop/test_loop.py::ClaudeErrorEnvelopeTests | main |  |  |
| 002 | agent-loop-no-permission-mode | high | standard | DONE | yes | skills/agent-loop/test_loop.py::LoopForwardsTargetSettingsTests | main |  |  |
| 003 | spec-oracle-parser-zero-acs-on-preamble | medium | standard | DONE | yes | skills/spec-oracle/test_oracle_plan.py::ACPreambleToleranceTests | main |  |  |
| 004 | goal-driver-masks-errors-and-drops-settings | medium | standard | DONE | yes | skills/agent-loop/test_loop.py::GoalDriverParityTests | claude/festive-payne-860961 |  |  |
| 005 | evaluation-model-stale-overlay-path | medium | standard | DONE | yes | skills/execution-planner/test_execution_plan.py::PlanShapeTests::test_evaluation_model_from_colocated_overlay | claude/actionable-specs-adrs-b28ed5 |  |  |
| 007 | agent-loop-overcounts-resumed-session-cost | medium | standard | DONE | yes | skills/agent-loop/test_loop.py::ResumedSessionCostDeltaTests | claude/model-tiering |  |  |
| 008 | ready-launch-grants-the-worker-no-tools | high | standard | FIXED-PENDING-PROBES | yes | skills/ready/test_ready.py::test_launch_grants_the_headless_worker_its_tools | claude/v1-launch-permissions |  | option 1; paid probes pending |
| 009 | claude-run-spend-left-unsettled | medium | standard | NOT-A-BUG | no | none (by design) | claude/v1-launch-permissions |  | settles 60 s after exit, at launch or spend status |
| 010 | servo-run-state-left-untracked-blocks-jig | high | standard | DONE | yes | scripts/test_stop_hook.py::test_the_run_log_is_not_left_untracked | claude/v1-launch-permissions |  | self-ignoring state dirs; owner: ignore approval record |
| 011 | oracle-component-run-output-left-untracked | medium | standard | DONE | yes | skills/judge/test_judge.py::RunOutputIgnoredTests | claude/v1-launch-permissions |  | follow-up from bug 010's review; self-ignoring runs/ and shots/, judge ledger in .gitignore |
| 012 | a-worker-can-pass-by-weakening-its-oracle | high | standard | DONE | yes | skills/ready/test_launch_pins.py::test_a_launched_worker_cannot_pass_by_weakening_its_oracle | claude/protect-oracle-6bb292 |  | the Stop hook compares the approved hashes |
| 013 | a-link-to-itself-crashes-the-stop-hook | high | standard | DONE | yes | skills/ready/test_launch_pins.py::test_a_link_to_itself_is_a_change_not_a_crash | claude/pr-112-leftovers |  | also: `check` notes a policy that names no test command |
| 014 | a-finished-slice-cannot-be-approved-again | medium | standard | DONE | yes | skills/spec-oracle/test_oracle_overlay.py::SpecStatusTests::test_a_new_status_is_not_a_changed_spec | claude/approve-done-slice-e0c08d |  | issue 117; the frontmatter status is left out of the comparison |
| 015 | permission-tests-fail-as-root | low | standard | DONE | yes | scripts/test_stop_hook.py::test_a_folder_that_cannot_be_listed_does_not_pass | claude/v1-root-tests |  | root ignores folder modes; the five cases skip as root, the guards still block |
| 016 | a-jig-slice-worker-cannot-run-jig | medium | standard | DONE | yes | skills/ready/test_launch_jig.py::test_launch_grants_jigs_checker_when_the_policy_names_it | claude/v1-jig-grant |  | `jig` in .servo/launch.json; never base or adopt |
| 017 | the-launch-rules-deny-jigs-review-commit | low | standard | DONE | yes | skills/ready/test_launch_jig.py::test_a_jig_worker_may_replace_its_review_trailer | claude/v1-gate-review-fixes |  | issue 121; exactly `git -c trailer.ifexists=replace commit` on Claude, never `git -c` in general; not on Copilot (unchecked prefix) |
