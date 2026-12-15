# Governance Implementation Progress — 2026-04-07

_authority: operational (derived query page)_
_Source: work_queue.md WQ-168 through WQ-175, canonical/governance/ contracts_

---

## Summary

8 work queue tickets (WQ-168 through WQ-175) closed on 2026-04-07. These tickets close the structural gap between canonical governance contracts and runtime enforcement. Prior to this work, governance contracts defined required fields and validation rules that had no runtime enforcement — candidates, queue items, and derived artifacts could pass construction without provenance, source classification, authority tracking, or chain integrity validation. That gap is now closed.

**Test suite: 814 passing, 0 failures. Zero regressions.**

---

## What Was Built

### Candidate State — Construction Gate Enforcement

| Ticket | What It Enforces | Failure Modes |
|---|---|---|
| **WQ-168** (P0) | Source artifact classes: every source artifact must be enumerated in `allowed_classes` and mapped in `grounding_map` | `MISSING_GROUNDING_MAP`, `UNMAPPED_SOURCE_ARTIFACT`, `DISALLOWED_SOURCE_CLASS` |
| **WQ-169** (P0) | Non-authoritative marker: candidates with non-authoritative inputs must carry explicit marking with reason and source of unverifiability | `MISSING_NON_AUTHORITATIVE_MARKER` |
| **WQ-170** (P1) | Formation input provenance: every candidate must declare the provenance of its formation inputs (source_id, authority_class, produced_at, canonical_state_at, provenance_chain) | `MISSING_FORMATION_PROVENANCE`, `INCOMPLETE_PROVENANCE` |
| **WQ-171** (P1) | Source reference fields: governance-critical claims on candidates and queue items must carry resolvable references to authoritative artifacts — wiki-only or derived-only grounding rejected | `MISSING_SOURCE_REFERENCE`, `DERIVED_SUBSTITUTION`, `UNRESOLVED_SOURCE` |
| **WQ-175** (P1) | Field-level authority tracking: every value-bearing field on a candidate must declare its source class, authority class, and source artifact — non-authoritative fields cannot silently promote candidates to authoritative status | `MISSING_FIELD_AUTHORITY_MAP`, `FIELD_AUTHORITY_DANGLING_REFERENCE`, `FIELD_AUTHORITY_CLASS_MISMATCH`, `FIELD_AUTHORITY_ILLEGAL_PROMOTION`, `FIELD_AUTHORITY_INCOMPLETE_MAP`, `FIELD_CANDIDATE_AUTHORITY_CONFLICT`, `UNMARKED_NON_AUTHORITATIVE_FIELD` |

### Queue Admission — Ingestion Gate Enforcement

| Ticket | What It Enforces | Failure Modes |
|---|---|---|
| **WQ-172** (P2) | Canonical reference resolution: queue items referencing `canonical/` paths are checked against the filesystem — unresolvable references produce warnings (non-blocking) | Warning-level findings on `IngestionResult.warnings` |

### Derived Artifact — Construction Gate Enforcement

| Ticket | What It Enforces | Failure Modes |
|---|---|---|
| **WQ-173** (P2) | Provenance chain integrity: derived artifacts must carry non-empty provenance chains where each entry has `source_id` and `authority_class`, and the terminal entry must trace to a canonical or source authority | `EMPTY_PROVENANCE_CHAIN`, `BROKEN_CHAIN_TERMINAL` |

### Design Specification

| Ticket | What It Produced |
|---|---|
| **WQ-174** (P1) | `canonical/governance/field_authority_tracking.md` — canonical spec for per-field authority tracking, defining `field_authority_map` schema, validation rules, 7 failure modes, enforcement point, interaction with `non_authoritative_marker`, and exempt fields. WQ-175 implements this spec. |

---

## What Gaps Were Closed

### Before (pre 2026-04-07)
- Candidates could be constructed from **any source type** without classification
- Non-authoritative candidates passed construction **without marking**
- Formation inputs carried **no provenance** — no timestamp binding, no authority declaration
- Governance-critical claims could be grounded by **wiki summaries or derived artifacts** with no traceability to canonical sources
- Derived artifacts with **empty or broken provenance chains** passed construction
- Queue items could reference **non-existent canonical artifacts** without detection
- **No per-field authority tracking** — individual fields on a candidate had no source or authority annotation, allowing silent authority promotion

### After (post 2026-04-07)
- Every source artifact must be **enumerated and classified** before construction
- Non-authoritative candidates must carry **explicit markers** with reason and source of unverifiability
- Formation inputs must carry **complete provenance** with 5 required fields including timestamp binding
- Governance-critical claims must reference **authoritative artifacts** — derived/wiki-only grounding is structurally rejected
- Derived artifact chains must be **non-empty and terminate at canonical or source authority**
- Queue items with canonical references are **validated against the filesystem**
- Every value-bearing field carries **explicit source class and authority annotations** — fail-closed default prevents implicit authority

---

## Governance Contracts Implemented

| Contract | WQ | Implementation Ticket |
|---|---|---|
| `candidate_state_schema.md` §4-§6 | WQ-117 | WQ-168, WQ-169, WQ-175 |
| `candidate_formation_admissibility.md` §2-§3 | WQ-112 | WQ-170 |
| `source_resolution_contract.md` §3-§5 | WQ-115 | WQ-171 |
| `queue_admissibility_contract.md` §1.3 | WQ-114 | WQ-172 |
| `persistence_construction_rules.md` §3 | WQ-118 | WQ-173 |
| `formation_admissibility_contract.md` §3.4 | WQ-116 | WQ-173 |
| `field_authority_tracking.md` §1-§9 | WQ-174 | WQ-175 |

---

## Test Coverage Added

| Ticket | Tests | File |
|---|---|---|
| WQ-168 | 10 | `test_wq168_source_artifact_classes.py` |
| WQ-169 | 6 | `test_wq169_non_authoritative_marker.py` |
| WQ-170 | 16 | `test_wq170_formation_provenance.py` |
| WQ-171 | 25 | `test_wq171_source_reference.py` |
| WQ-172 | 6 | `test_wq172_canonical_resolution.py` |
| WQ-173 | 11 | `test_wq173_provenance_chain.py` |
| WQ-175 | 12 | `test_wq175_field_authority_map.py` |
| **Total** | **86** | |

---

## Files Modified

| File | Tickets |
|---|---|
| `runtime/admissibility/construction_gates.py` | WQ-168, WQ-169, WQ-170, WQ-171, WQ-173, WQ-175 |
| `runtime/admissibility/queue_ingestion_gate.py` | WQ-172 |
| `runtime/admissibility/test_construction_gates.py` | WQ-168, WQ-169, WQ-170, WQ-171, WQ-175 (fixture updates) |
| `canonical/governance/field_authority_tracking.md` | WQ-174 (new) |

**Protected files untouched:** `host_router.py`, `admissibility_gate.py` — no modifications per governance constraints.

---

## What Remains Open

Zero open tickets. The governance implementation surface is structurally closed for the contracts listed above. Future work would involve:

- Runtime integration testing with live `/client` and `/profile` flows exercising the new gates
- Updating canonical docs where `provenance_chain` schema evolved from `string[]` to `list[dict]` (non-blocking observation from WQ-173 QA)
- Extending `validate_transition_to_open` in `QueueIngestionGate` to include canonical reference resolution (WQ-172 QA observation, low severity)
