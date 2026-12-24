---
adr: 0054
pass: frame-critique
verdict: pass
reviewer: reviewer
reviewed_at: 2026-12-24T20:00:56Z
prompt_source: /tmp/claude-0/s/295480656558/scratchpad/fc/servo-0054.r27.prompt.md (round 27)
---

Round 27 frame-critique (the ninth on the owner's 2026-12-24 three-layer redesign): pass.

The reviewer attacked the assumption the approach rests on: that a loop run's influence over its own score can be closed by a set of files. Those are the oracle closure, the host config and the plugin set. They are pinned at the run's start commit and re-hashed around every gate call and after `oracle.sh` exits. The other channels a shortcut could use are each stated and bounded, or sent to a probe:
- Project tests and check config go to layer 3, which is report-only and measured by kill criterion 1 (constraint 8).
- A write made and undone between two checks is scored (owner, 2026-12-23).
- The host-CLI runtime outside the target is not pinned.
- 045-01's live closure trace checks two things: that the closure is complete, and that honest scoring writes only declared output.

The code claims checked match the code:
- The dirty brake skips untracked files and filters no tracked oracle path (`loop.py:2068-2097`).
- Every run end records `halt_fingerprint.head` (`:2307-2320`).
- The loop driver scores with servo's own `GATE_PATH` (`:3784-3787`).
- The judge's tool set and session split are as stated.

The Claude Code facts checked match the local docs:
- the `autoAllowBashIfSandboxed` default;
- `--settings` overriding repository sandbox entries;
- `Bash(git commit *)` matching;
- `--bare` and auto-memory precedence.

Non-blocking notes:
(1) The strongest attack survives as a stated residual. A spec-oracle `command` check runs a project test (`skills/spec-oracle/SKILL.md:64-65`, `checks.py:300-319`), so the pin covers the command line but not the test it runs. Constraint 8 states this, required mode can opt in to pinning it, and 045-03's labelled set targets it.
(2) Following every `@` import into the host-config set would pin a file such as `package.json` that an honest install rewrites. Each such install would end the run as `oracle_modified_during_run` and feed kill criterion 2(a) a false adoption. Applied after the verdict: the host config follows only Markdown imports. A non-Markdown import is project content, which the judge reads like the source it judges (045-01 AC1 and its probe, 045-02 probe C, the ADR's Harder line).

Earlier rounds on this design fixed:
- r19: sandbox side effects;
- r20: closure writes from design-eval, and CI dilution, the gate copy and env THRESHOLD;
- r21: halted `.servo/` writes being re-pinned;
- r22: runner commits;
- r23: host config the judges load, and CI's fresh clone;
- r24: CI's refusal deadlocking under the arming; CI now reports to Code Owner review, mirroring jig ADR-0082;
- r25: the judge's run-start baseline, and fresh-session answers;
- r26: `--allow-dirty` re-pinning a halted tracked edit.
