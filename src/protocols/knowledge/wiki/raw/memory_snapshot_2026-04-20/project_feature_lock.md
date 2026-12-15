---
name: Feature lock decision 2026-04-15
description: Feature lock declared — no new feature tickets after 2026-04-15. P0 integrity tickets, bug fixes, UX for Lisa session, and demo prep are exempt. Formalized as WQ-UNI-237.
type: project
originSessionId: 3169ed95-5b84-4644-ac46-1ad273f18796
---
**Decision:** Feature lock effective 2026-04-15. No new feature surface area.

**Why:** AmBar recommendation: "More features don't make you money. A clean UX and paying customers do. Feature lock." User agreed. The feature set as it stands — regulatory stack, lifecycle model, PRISM/EVF, WCAG 2.2 AA design — is more than any competitor has shipped.

**How to apply:** 
- All existing open tickets (WQ-UNI-177 through 238) are grandfathered.
- New feature proposals require explicit Product Steward + Architect approval with documented rationale.
- Exempt: P0 integrity tickets, bug fixes, UX improvements for Lisa session, demo preparation.
- Formalized as WQ-UNI-237 (feature lock declaration + post-lock change protocol).
- Other Claude instances must respect this — do not create new feature tickets without the protocol.

**Focus now:** Close P0s (184, 189, 190, 191, 192, 208, 228, 229, 230, 237), get UX navigable, get demo videos done, wire Stripe tiers.
