# Static CSS source contract

`skills/judge/static_contract.py` keeps the pure comparison semantics of the
static CSS contract (`static-css-subset/1`). It is a deterministic helper for
checking observed computed style against an approved source contract. It is not
a model judge, a visual-quality score or an application approval.

The pinned-runtime workflow that used to surround it (candidate snapshots,
browser/native-link closure, `prepare`/`approve`/`verify-current`) is not part
of the v1 skill. A caller that needs an observation supplies it; this module
only normalises and compares.

## What it guarantees

- Text is literal, including whitespace and case.
- Font-family lists keep typed generic/named identity, named-family case and
  fallback order (`family`, `FAMILY_NORMALIZER`).
- Application normalizers (`APP_NORMALIZERS`) are explicit per property; raw
  keys outside `RAW_KEYS` are refused, and reserved names cannot be redefined.
- `compare(core, observed, policy)` returns a verdict whose unsupported or
  missing facts stay UNKNOWN rather than passing or failing.

## What it does not claim

No whole-view pixels, actual font face, interaction, occlusion, legibility,
backend authenticity, deployed build or lifecycle completion claim follows from
a pass. A contract result can contribute to the overall gate; it never passes
the gate by itself.
