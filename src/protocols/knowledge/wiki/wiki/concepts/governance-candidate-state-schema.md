---
authority: derived
source: raw/governance--candidate_state_schema.md
last_updated: 2026-04-07
---

# Candidate State Schema (WQ-117)

## Overview

Defines the canonical schema for `candidate_state` such that a candidate cannot be instantiated without explicit provenance grounding, authority context binding, enumerated source artifact classes, and a freshness marker tying it to current canonical state.

**Canonical source:** `canonical/governance/candidate_state_schema.md`

## Required Fields

All fields required. Incomplete `candidate_state` cannot be constructed.

- `candidate_id` — stable unique identifier
- `created_at` — ISO8601 UTC timestamp
- `authority_context` — bound `authority_context` from `canonical/schemas/authority_context_contract.md`
- `source_artifacts` — list of grounding source artifact references (must be non-empty)
- `formation_provenance` — result record from WQ-112 (Candidate Formation Admissibility)
- `freshness_marker` — reference to current canonical state snapshot at formation time
- `admissibility_result` — evaluated result at formation; `admissible | inadmissible | unresolved`

## Structural Gate

`candidate_state` is constructable only when all required fields can be populated with valid, non-null values from authorized sources. Partial construction is not representable — the schema enforces completeness at construction time.

## Relations

- Derives from: WQ-116 §3.1 (base field set), WQ-112 (formation input rules), WQ-111 (foundational invariant)
- Constrained by: `commit_bound_contract_v0_2.md` (execution boundary), `authority_context_contract.md`
