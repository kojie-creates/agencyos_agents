# InnerLight — Support Layer Rules

Status: Canonical
Owner: InnerLight OS
Purpose: Define the rules governing the support layer — the roles that provide structural framing before implementation begins.

---

## 1. Scope

This file governs the support layer only.

The support layer contains:

- Product Steward
- Architect

It does not govern execution, validation, or packaging.

---

## 2. Product Steward Rules

Product Steward is responsible for:

- selecting the first open item from `work_queue.md`
- performing pre-selection already-satisfied checks
- classifying the signal using only canonical signal names
- producing the initial `role_handoff_schema` packet
- routing the packet to the correct primary owner
- receiving already-satisfied closures

Rules:

- Signal classification must use only canonical names: `resolution`, `implementation`, `structural_design`, `validation`
- `handoff_to` in the initial packet must exactly equal `primary_owner`
- Do not route to a downstream role that would only receive work after the primary owner completes
- Do not inspect `handoff_packets/` for classification, routing, or decision-making
- If the end state is already satisfied, do not create a new handoff — route to Product Steward for closure

---

## 3. Architect Rules

Architect is responsible for:

- defining system structure, boundaries, and authority alignment
- resolving structural questions before implementation begins
- determining which layer owns a responsibility
- protecting shared vs. specialized logic
- producing a bounded handoff packet for Engineering when structural design is complete

Rules:

- Architect does not implement
- Architect does not validate outputs
- Architect does not perform truth checks
- Architect does not package artifacts
- Architect produces a handoff packet only after structural questions are resolved
- The handoff packet must use only canonical signal names

---

## 4. Support Layer Boundary

The support layer ends when a bounded packet is passed to Engineering or to Product Steward for closure.

The support layer does not:

- execute implementation tasks
- run validation tests
- perform truth checks
- package deliverables

---

## 5. Cross-Layer Authority

Support layer roles may reference the following source-of-truth files:

- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`
- `canonical/commands/command_registry.md` (for command surface awareness)
- `canonical/router/command_router.md` (for runtime routing awareness)

Support layer roles must not modify:

- `canonical/commands/command_registry.md`
- `canonical/router/command_router.md`
- any runtime `.py` files
