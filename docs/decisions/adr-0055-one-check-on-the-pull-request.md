---
status: accepted
---

# ADR-0055: servo is one check on the pull request, run by main's rules

## Context

servo v1 judges a run from inside it: a copied gate, a stop hook, an oracle compiled from the spec, a readiness gate, command grants and
a spend ledger. By one count, 12 of the 18 bugs from 008 to 025 are in that plumbing, not in judging.

In a comparison on 2026-12-25 (`ramboz/hopper`, branch `claude/exciting-ride-2m5xz3`, `bench/lean/results/`), ordinary acceptance
tests with a fresh review let nothing wrong through in ten slices, and neither did servo v1 with jig v3. servo v1 cost more, and twice
held up work that was right. Once it refused to start a slice whose bug an earlier slice had fixed.

## Decision

1. **servo is one required check**, `servo`, on a GitHub pull request. It reads its config and the acceptance tests from the branch the pull
   request goes to, never from the pull request.
2. **The acceptance tests are the oracle.** They are ordinary test files that the owner approves with the plan.
3. **Unknown is never a pass**: a command that can't run, a time-out, no tests found, or a review without a verdict fails the check.
4. **A required check can't be averaged away.** There are no scores or thresholds, so ADR-0044 holds by construction.
5. **A fresh agent reviews** each slice and bug fix once per version, at most twice. Then the owner decides. It runs where the work is
   started, today the owner's computer with their Claude login, and reports as a second required status, `servo-review`. GitHub
   Actions runs no AI and holds no key for one. Moving it there later changes who starts it, not what it does.
6. **The judge for visuals and text stays** as an optional extra that a project calls as one of its checks.

## Options rejected

- **`pull_request_target`**, whose workflow always comes from the default branch. GitHub warns against running a pull request's code
  under it, and has blocked it by default in public repos since 2026-12-02.
- **A stop hook as well.** It is a second gate, inside the session it judges. The worker can run the same check by hand.
- **The review in GitHub Actions from the start.** It needs a key or the owner's subscription token as a secret (owner, 2026-12-25: "My
  computer first").
- **Merging jig's checker into the old gate.** Its trailers and pins are what made it hard to use (jig ADR-0090).

## Consequences

- With `pull_request`, the workflow file comes from the pull request. servo can't defend that file. Branch rules, the owner's review of
  `.github/`, and later a worker without the right to change workflows have to.
- Anyone with write access can post the status `servo-review`. It means something only while a worker holds no GitHub login, which hopper
  has to see to.
- The check defends against shortcuts and mistakes. Code written to deceive runs in the same job as the tests, so a person or a
  policy still decides to merge.
- This replaces for v1 the ADRs on what goes: 0002 and 0006 (gate and stop hook contracts), 0022 and 0023 (the spec oracle),
  0029 (readiness), 0051 (run ledger and repeat-failure stop), and 0014 to 0016, 0018, 0021, 0036 and 0050 as far as they put
  compiling an oracle or a suitability verdict before the work. ADRs on the judge and on packaging stand.
- Spending is capped per run by whoever starts it (hopper, phase 2), not by servo.
