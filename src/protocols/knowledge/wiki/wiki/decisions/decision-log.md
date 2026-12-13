---
authority: derived
type: decision
source: wiki/handoffs/architect-command-classification-boundaries.md, wiki/handoffs/runtime-state-layer-decision.md, wiki/handoffs/lock-core-identity-foundation.md, wiki/handoffs/host-router-theme-compliance-exclusion.md, wiki/handoffs/identity-context-loader.md, wiki/handoffs/grok-runtime-integration.md
last_updated: 2026-04-05
---

# Decision Log

Append-only. New entries at bottom. Dates are from source handoff packets.

---

## [2026-03-22] Host Router Theme Compliance — Exclusion Rule

**Decision:** `host_router_theme_compliance.py` is excluded from all runpacks. Its omission is intentional and formally documented in `SYSTEM_LAYERS.md`.

**Context:** The file lives in `runtime/router/` alongside `host_router.py` but is a diagnostics/validation sweep — not execution-critical. The category-level exclusion rule in SYSTEM_LAYERS.md already covered it, but no named reference existed, creating ambiguity.

**Constraint:** File location stays in `runtime/router/`. No runpack composition change. Documentation gap only.

**Source:** [Host Router Theme Compliance Exclusion](../handoffs/host-router-theme-compliance-exclusion.md)

---

## [2026-03-22] Grok Runtime Integration

**Decision:** Grok added as a supported host alongside Claude and GPT. Host wrapper, adapter, and runpack all extended to include Grok-specific behavior.

**Source:** [Grok Runtime Integration](../handoffs/grok-runtime-integration.md)

---

## [2026-03-23] Runtime State Layer — Valid Independent Layer

**Decision:** `runtime_state/` declared a valid fifth root-level layer in InnerLight, documented in `SYSTEM_LAYERS.md`.

**Context:** `runtime_state/` existed at root but was absent from the layer documentation. It is distinct from `runtime/` (execution code) and `workspace/` (non-authoritative scratch).

**Rules established:**
- Purpose: transient runtime data written during execution (profiles, session state)
- Lifecycle: written at runtime, not persisted to source, not packaged
- Never appears in runpacks
- Never treated as authoritative input by any role

**Source:** [Runtime State Layer Decision](../handoffs/runtime-state-layer-decision.md)

---

## [2026-03-27] Lock Core Identity Foundation

**Decision:** Three canonical identity files created and locked in `canonical/identity/`:
- `SOUL.md` — operating principles (signal-first, talking stick, Truth Edge + Meaning Surface, ORIN-BLADE pairing)
- `IDENTITY.md` — name and identity expression only (Orin Blade)
- `USER.md` — how the system meets the user (warm/precise, truth over comfort)

**Constraint:** Each file contains only its designated content. No cross-contamination (e.g. behavioral rules do not belong in SOUL.md; soul principles do not belong in USER.md).

**Source:** [Lock Core Identity Foundation](../handoffs/lock-core-identity-foundation.md)

---

## [2026-03-27] Identity Context Loader

**Decision:** Canonical identity files are loaded at `HostRouter` init and injected into every general conversation turn before the model sees it.

**Implementation:**
- `runtime/identity/identity_loader.py` reads all three canonical identity files and wraps them in `[INNERLIGHT IDENTITY CONTEXT]` block
- Loaded in `HostRouter.__init__()`, stored as `self._identity_context`
- Prepended to `raw_input` in `_handle_general_conversation()` before forwarding to model
- Missing files: logs warning, skips, never crashes

**Source:** [Identity Context Loader](../handoffs/identity-context-loader.md)

---

## [2026-04-03] Command Classification Boundary

**Decision:** Schema-missing commands must be classified as `invalid_command`, not `blocked`.

**Context:** `_route_command()` was returning `blocked` with `reason: schema_missing_or_unusable` for commands in the registry but lacking a usable schema. This erased the structural distinction between "not a command" and "command recognized but cannot execute."

**Boundary contract established:**

| Condition | Status |
|---|---|
| Slash token not in any registry tier | `invalid_command` |
| Command in registry, schema None or malformed | `invalid_command` |
| Command recognized, schema bound, gate/permission blocks | `blocked` |
| Command recognized, schema bound, inputs missing | `incomplete` |
| Command recognized, schema bound, all gates pass | `executed` |

**Rationale:** A missing schema is an authoring defect, not a resolvable runtime condition. `blocked` implies the command *could* execute if the blocking condition resolved — that is not true when the schema is absent.

**Source:** [Architect Command Classification Boundaries](../handoffs/architect-command-classification-boundaries.md)
