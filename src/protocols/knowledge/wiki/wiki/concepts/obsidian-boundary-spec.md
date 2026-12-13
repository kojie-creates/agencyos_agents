---
authority: derived
source: raw/obsidian_boundary_spec.md
last_updated: 2026-04-05
---

# InnerLight × Obsidian — Architectural Boundary Spec

**Governing principle:** InnerLight thinks. Obsidian keeps. The plugin translates.

---

## Ownership

| System | Owns | Tense |
|--------|------|-------|
| InnerLight | Guidance, reflection, decision support, next-step delivery | Present — live, unresolved, active |
| Obsidian | Storage, retrieval, knowledge graph, linking, search | Past — captured, linked, stored |
| Plugin | Context assembly inbound, artifact routing outbound | Boundary — reducing entropy at the seam |

---

## InnerLight Responsibilities

- Interpret the user's current state
- Surface the right reflection or reframe
- Deliver structured next-step artifacts
- Enforce boundary: does not store, retrieve, or link

---

## Plugin Responsibilities

- Assemble context packet from vault before session
- Route artifacts from session into vault after session
- Never let vault data bypass the context packet structure

---

## Note

This spec defines the integration boundary for the Obsidian plugin integration. See `raw/obsidian_boundary_spec.md` for full specification.
