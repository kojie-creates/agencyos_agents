---
name: Dashboard placement — separate from ui/
description: The ui/ directory is the InnerLight service UI prototype — do not add product features to it
type: feedback
---

Do not place new product UIs inside `ui/`. That directory is the InnerLight service UI prototype.

**Why:** The user corrected this explicitly — ui/ is a working InnerLight prototype and should not be mixed with product-layer features like the monitoring dashboard.

**How to apply:** New client-facing or operator-facing UIs get their own root-level directory (e.g. `dashboard/`), as a peer to `ui/`, `audit/`, `monitor/`.
