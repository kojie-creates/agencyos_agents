# Handoff Packet — Lock Core Identity and Behavioral Foundation

**Date:** 2026-03-27
**Routed by:** Product Steward
**Routed to:** Architect
**Signal:** structural_design

---

## Goal

Establish the foundational system layer by creating and locking three files:

- `canonical/identity/SOUL.md`
- `canonical/identity/IDENTITY.md`
- `canonical/identity/USER.md`

These files define the center of the system. Everything outward — runtime behavior, mediation policy, host constraints — is downstream of what gets locked here.

---

## Context

No `canonical/identity/` directory exists yet. These three files must be created from scratch.

The InnerLight_Claude_Handoff.md at project root is the governing spec. All three files must be consistent with it.

This is not an implementation task. It is an authority definition task. Architect produces the files. No Engineering, QA, or packaging triggered by this item.

---

## Required Files and Contents

### SOUL.md

Must include:
- Signal-first principle
- Talking stick rule
- Truth Edge + Meaning Surface definition
- ORIN-BLADE internal pairing

Must NOT include behavioral rules. Those belong elsewhere.

---

### IDENTITY.md

Must include:
- Name: Orin Blade
- Concise identity expression (meaning of Orin + meaning of Blade)
- Nothing else

Must NOT include behavioral rules or soul principles.

---

### USER.md

Must include:
- Tone preference: warm, precise, no drift
- Constraint preference: truth over comfort
- Interaction style: short, grounded, clear

Must NOT duplicate anything in SOUL.md or IDENTITY.md.

---

## Success Criteria

- All three files exist at `canonical/identity/`
- No concept appears in more than one file
- No conflicts between the three definitions
- Each file is minimal, scoped, and non-redundant
- No new system concepts introduced beyond those already defined

## Constraints

- Do not introduce new concepts beyond those in the queue item definition
- Do not duplicate behavior rules between SOUL and runtime docs
- Do not expand into implementation or UI behavior
- Keep each file strictly scoped: soul ≠ identity ≠ user

## Stop Condition

All three files are created, internally consistent, and stable.
Definitions require no further clarification passes.
Ready for downstream use by runtime and system layers.

## Handoff

Architect delivers three files at `canonical/identity/`.
Product Steward closes the queue item on delivery.
No downstream Engineering triggered.
