---
authority: derived
type: handoff
date: 2026-03-22
from: Product Steward
to: Architect
---

# Host Router Theme Compliance — Declare Exclusion Rule

Task goal: Declare an explicit exclusion rule for `host_router_theme_compliance.py` in SYSTEM_LAYERS.md so its omission from runpacks is formally documented and unambiguous.

## Architectural Decision

- `host_router_theme_compliance.py` is a diagnostics/compliance validation sweep file
- Lives in `runtime/router/` alongside `host_router.py` but is NOT execution-critical
- SYSTEM_LAYERS.md already excludes "diagnostics validation sweeps" at category level
- Ambiguity exists because file location doesn't match `runtime/diagnostics/` sub-layer
- Exclusion boundary is already correct — no runpack composition change needed
- What is missing: explicit named reference closing the documentation gap

## Constraints

- Do not modify `host_router_theme_compliance.py`
- Do not change actual runpack composition — file already correctly excluded
- Do not move file to `runtime/diagnostics/` — location not in scope
- Engineering must make exactly two additive changes to SYSTEM_LAYERS.md:
  1. In runtime/router/ sub-layer row, add `host_router_theme_compliance.py` to contents
  2. In distributions/ "Not included in runpack" list, add explicit entry with rationale

## Outcome

Not stated in source
