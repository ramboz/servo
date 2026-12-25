---
status: draft
---

# 045-03: CI lists the approved files a pull request changed

`servo-gate` runs the head's own `oracle.sh` and gate (`templates/servo-gate.yml:18`), so a weakened oracle passes
there. v1 asks a person to review such changes (`skills/ready/SKILL.md:383-385`). This slice gives that person a list.
It reports only: CODEOWNERS review stays the control.

The target's CI has only its own copies in `.servo/`, not the plugin, so whatever builds the list must be among
them.

## Acceptance Criteria

1. The `servo-gate.yml` that `init` writes has a step that lists every approved file the pull request added, changed
   or removed compared with its base.
2. An approved file is one that `ready check` records as scoring code: `oracle.sh`, the gate's files and hook
   registrations, the approved components, the judged configs and the code beside them
   (`skills/ready/ready.py:213-227`). A path counts if it is one at the base or at the head.
3. The list goes to the job summary, one line per file. For `oracle.sh` the line names the part that changed where it
   can tell: `THRESHOLD`, `COMPONENTS`, a named `# SEED:` block, or the rest. With nothing changed the summary says
   that no approved file changed.
4. The step never changes the job's result. The gate step still decides it, as today. When the step cannot build the
   list (no base commit, an unreadable file), the summary says why, and the job's result is still the gate's.
5. It runs neither the base's oracle nor its gate, and makes no model call.
6. It works with the checkout that the template uses, also when the clone is shallow.
7. A test runs the step's command on a fixture repository whose head changes `THRESHOLD`, a judged config and an
   unrelated file. The summary names the first two and not the third.
8. `skills/ready/SKILL.md` and `docs/v1-field-trial.md` say that the list informs a code owner's review and protects
   nothing alone, since the pull request's head supplies the workflow. The field-trial doc says how an existing target
   takes the new step.
