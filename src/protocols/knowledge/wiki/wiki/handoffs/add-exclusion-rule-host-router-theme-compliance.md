---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: Architect
---

# Add Exclusion Rule — Host Router Theme Compliance

Task goal: Define and document an explicit exclusion rule for `host_router_theme_compliance.py` in SYSTEM_LAYERS.md. File exists at `runtime/router/` but is not included in runpacks. Exclusion is currently undocumented, creating ambiguity.

## Inputs

- `innerlight_v_next/work_queue.md` (source item)
- `innerlight_v_next/runtime/router/host_router_theme_compliance.py` (file in question)
- `innerlight_v_next/SYSTEM_LAYERS.md` (target document)

## Constraints

- Do not modify `host_router_theme_compliance.py`
- Do not modify runpack manifests or inclusion rules
- Structural decision only — declare exclusion rationale
- Engineering will implement SYSTEM_LAYERS.md update
- No new roles, no scope expansion

## Stop Condition

- Architect produces clear exclusion rule declaration with rationale
- Decision is actionable for Engineering to add to SYSTEM_LAYERS.md

## Outcome

not stated in source
