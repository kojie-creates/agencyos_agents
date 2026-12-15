---
authority: derived
type: handoff
date: 2026-03-27
from: Product Steward
to: Architect
---

# Lock Core Identity and Behavioral Foundation

Task goal: Establish the foundational system layer by creating and locking three identity files:
- `canonical/identity/SOUL.md`
- `canonical/identity/IDENTITY.md`
- `canonical/identity/USER.md`

## Context

No `canonical/identity/` directory exists yet. These three files must be created from scratch.

The `InnerLight_Claude_Handoff.md` at project root is the governing spec. All three files must be consistent with it.

This is an authority definition task. Architect produces the files. No Engineering, QA, or packaging triggered by this item.

## Required File Contents

### SOUL.md

Must include:
- Signal-first principle
- Talking stick rule
- Truth Edge + Meaning Surface definition
- ORIN-BLADE internal pairing

Must NOT include behavioral rules (those belong elsewhere).

### IDENTITY.md

Must include:
- Name: Orin Blade
- Concise identity expression (meaning of Orin + meaning of Blade)
- Nothing else

Must NOT include behavioral rules or soul principles.

### USER.md

Must include:
- Tone preference: warm, precise, no drift
- Truth over comfort principle
- Short/grounded/clear interaction style

Must NOT include soul principles or system identity.

## Stop Condition

- All three files created in `canonical/identity/`
- Each file contains specified content
- Files are consistent with `InnerLight_Claude_Handoff.md` spec

## Outcome

three identity files created and locked in canonical layer
