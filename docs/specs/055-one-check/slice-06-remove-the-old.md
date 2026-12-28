---
status: draft
---

# 055-06: The old machinery goes

Rewritten on 2026-12-26, after a look at what is there. It stays a draft until the owner has decided that the old servo goes. Each part below becomes a slice, or a pull request of the owner, in a later wave of
[spec 056](../056-release-candidate/spec.md).

## What was wrong in the first version

- **A judge that asks a model can't be one of the `checks`.** servo gives those commands no key and an empty home folder, and that has to stay. It also shows exit 2 of a check as failed, not as "not known". ADR-0055, point 6, says that
  a project calls the judge as one of its checks. That holds only for the part without a model, so a new decision is needed: part 1.
- **"Its own tests pass" isn't true as it stands.** Some of the judge's tests use `init`, `gate.py` and `oracle_overlay.py`, which go.
- **The threshold is applied by the old gate.** `score.py` prints the score and exits with 0, also far below the threshold.
- **A skill for the check in a servo plugin** wasn't planned. [ADR-0058](../../decisions/adr-0058-a-small-plugin-that-starts-the-program.md) has two, in `check/`, and [spec 058](../058-a-small-plugin/spec.md) builds them. They stay.
- **"Checked by the check at the branch's tip"** was replaced: this repo names servo by a commit, so that a change to servo can't change how it is judged.
- **"No new tag"** and the limit of 700 lines are out of date.

## Acceptance Criteria, as parts in this order

1. **The decision on the judge.** A new decision, with `status: proposed`, says who runs a judge that asks a model, when, with whose login and at whose cost, and what its verdict counts for on a pull request. It replaces point 6 of ADR-0055 for such a
   judge. Only the owner accepts it, and no other part starts before that.
2. **The judge runs alone.** `judge.py run <target>` exits with 0 at or above the threshold, 1 below it, and 2 without a verdict. Made-up scores never exit with 0. `install`, `uninstall` and `oracle.sh` are no longer needed. How it judges is unchanged. It
   changes `skills/`, which are owner files, so no worker can build it.
3. **The rules of this repo.** `hosts/**` and the plugin manifests become owner files, and the check `packages` goes. Without that, taking the old servo out is refused as owner files changed together with code. A pull request of the owner.
4. **The old servo goes:** the skills `quality-gate`, `ready`, `spec-oracle` and `init`, `hooks/`, `templates/`, `hosts/`, the plugin manifests, `bench/`, and the scripts and tests that serve them. A pull request of the owner.
5. **The release** stays as [ADR-0007](../../decisions/adr-0007-align-release-with-jig.md) has it, which [decisions.md](../../lean/decisions.md) keeps: release-please makes the version, the changelog, the tag and the GitHub release from the titles of merged
   pull requests. What changes in `release.yml` and its settings: the number is that of `check/VERSION`; a release needs green tests of `check/` on Python 3.9 and 3.12, on Ubuntu and macOS; and the packages of the old servo are no longer built. `.github/` is the
   owner's. ADR-0007 leaves the step to 1.0 to a decision of its own, so that comes first. If release-please can't do one of these, the same decision replaces ADR-0007.
6. **The pages** describe what is left, what v1 no longer does, and what somebody with servo 0.x or the 1.0 beta has to do.

## What must hold at the end

- `v1-poc` and `main` don't change until the owner says so. The plugin `servo` 0.x is read from `main` without a version, and stops loading if `main` offers no plugin of that name.
- The check and the judge have no old part of servo to run.
