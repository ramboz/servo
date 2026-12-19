# Bug Status Board

| ID | slug | severity | tier | status | reproduces? | regression test | claimed_by | escalated_to | Notes |
|----|------|----------|------|--------|-------------|-----------------|------------|--------------|-------|
| 001 | agent-loop-masks-auth-error-as-plateau | high | standard | DONE | yes | skills/agent-loop/test_loop.py::ClaudeErrorEnvelopeTests | main |  |  |
| 002 | agent-loop-no-permission-mode | high | standard | DONE | yes | skills/agent-loop/test_loop.py::LoopForwardsTargetSettingsTests | main |  |  |
| 003 | spec-oracle-parser-zero-acs-on-preamble | medium | standard | DONE | yes | skills/spec-oracle/test_oracle_plan.py::ACPreambleToleranceTests | main |  |  |
| 004 | goal-driver-masks-errors-and-drops-settings | medium | standard | DONE | yes | skills/agent-loop/test_loop.py::GoalDriverParityTests | claude/festive-payne-860961 |  |  |
| 005 | evaluation-model-stale-overlay-path | medium | standard | DONE | yes | skills/execution-planner/test_execution_plan.py::PlanShapeTests::test_evaluation_model_from_colocated_overlay | claude/actionable-specs-adrs-b28ed5 |  |  |
| 007 | agent-loop-overcounts-resumed-session-cost | medium | standard | DONE | yes | skills/agent-loop/test_loop.py::ResumedSessionCostDeltaTests | claude/model-tiering |  |  |
| 008 | ready-launch-grants-the-worker-no-tools | high | standard | OPEN | yes | skills/ready/test_ready.py::test_launch_grants_the_headless_worker_its_tools (planned; red, in the record) | claude/v1-launch-permissions |  | fix waits on the owner's choice |
| 009 | claude-run-spend-left-unsettled | medium | standard | NEEDS-EVIDENCE | unknown | none yet | claude/v1-launch-permissions |  | may be by design (lazy settle) |
