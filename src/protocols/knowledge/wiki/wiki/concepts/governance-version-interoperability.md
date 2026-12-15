---
authority: derived
source: raw/governance--version_interoperability.md, raw/canonical--governance--version_interoperability.md
last_updated: 2026-04-07
---

# Version Interoperability (WQ-160)

## Overview

Defines structural contracts for cross-version consistency when nodes run different schema versions. Covers schema negotiation, compatibility classification, cross-version replay, version binding, and failure modes.

**Governing rule:** A decision produced under schema version N must be reproducible under schema version N+1 with explicit, machine-readable diff output showing any divergence. Mixed-version nodes must negotiate a common evaluation schema before adjudication. If negotiation fails, the system fails closed — it does not degrade to unversioned evaluation.

**Canonical source:** `canonical/governance/version_interoperability.md`

## Version Binding Rules

Every decision packet must declare the schema version under which it was evaluated. Version binding is required for replay, audit, and cross-node consistency — not optional metadata.

Required fields on every decision packet:
- `schema_version` — semantic version string
- `evaluated_at` — timestamp
- `version_binding_id` — stable reference to the schema snapshot used

## Compatibility Classification

- `compatible` — N+1 reproduces N result exactly
- `compatible_with_diff` — N+1 reproduces N result with documented divergence; diff is machine-readable
- `incompatible` — N+1 cannot reproduce N result; mixed-version adjudication blocked

## Failure Mode

Negotiation failure → system fails closed. No fallback to unversioned evaluation. `DenialRecord` emitted with reason `VERSION_NEGOTIATION_FAILURE`.

## Relations

- WQ-132 (Cross-System Admissibility Contract)
- WQ-146 (Admissibility Schema)
