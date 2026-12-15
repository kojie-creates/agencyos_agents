---
authority: derived
source: raw/governance--terminology_consistency_enforcement.md
last_updated: 2026-04-05
---

# Terminology Consistency Enforcement (WQ-142)

System guarantees must match actual implementation semantics. Terminology that implies stronger guarantees than are implemented communicates incorrect assurance levels. Using "proof" without a formal proof system, or "complete" without full closure evidence, is a terminology violation — not a stylistic choice. Incorrect terminology has governance consequences.

Source: `raw/governance--terminology_consistency_enforcement.md`

---

## Terms Under Enforcement

| Term | Rule |
|---|---|
| `proof` (as formal verification claim) | Must not appear implying mathematical proof unless a formal proof system is implemented |
| `complete` / `full` / `complete enforcement` | Must be scoped to the specific governance dimension closed |
| `guaranteed` / `guarantee` | Must name the specific invariant and scope boundary |
| `replayable admissibility` | Preferred term for describing InnerLight's admissibility evidence capability |
| `verification` | Acceptable for procedural checks; must not imply formal proof |
| `certif*` | Must not appear in governance-critical contexts without defining the certifying authority |

---

## Key Rules by Term

### "Proof"

InnerLight does not implement a formal proof system as of 2026-04-05. `proof_emitter.py` produces structured admissibility evidence records — not formal mathematical proofs.

- Schema field names (`admissibility_proof`, `proof_integrity`, `proof_hash`) — **retain unchanged**
- Documentation, white paper, human-readable outputs — do not describe as "proof" in the formal sense

Prohibited: "The system provides cryptographic proof of admissibility," "This proof guarantees the state is valid," "Proof of correctness."

Required replacements: "admissibility evidence record," "replayable admissibility record," "structured admissibility evaluation result."

### "Complete" / "Full"

Scoped use only:
- ✓ "Complete enforcement at the internal execution boundary (Dimension 1)"
- ✗ "Complete enforcement of the admissibility constraint" (unscoped — prohibited)

Current status per WQ-136: Dimensions 1–4 closed. Dimensions 5 and 6 are architectural, not fully implemented.

### "Guaranteed" / "Guarantee"

Required format: *"The [invariant name] is guaranteed within [scope boundary] as evidenced by [evidence reference]."*

### "Replayable Admissibility" (Preferred)

Use in documentation descriptions and white paper language. Accurate because: result recorded with sufficient structure for re-evaluation; independent system can replay (WQ-132); evaluation is deterministic given same inputs and governance version; does not claim formal mathematical proof.

---

## Audit Surfaces

Terminology must be consistent across: `canonical/governance/*.md`, `canonical/schemas/*.md`, runtime output strings, proof emission artifacts, white paper, handoff packets, work queue entries, all canonical artifacts from prior WQ tickets.

### Known Violations from WQ-135

| Location | Violation | Required Correction |
|---|---|---|
| White paper — System Boundary section | "Full control / complete enforcement" without scope | Add: "scoped to internal execution boundary (Dimension 1–4); external enforcement pending" |
| White paper — Governance Extension section | "0 open tickets" — outdated | Replace with: "See work_queue.md for current status" |

---

## Failure Modes

- `PROOF_WITHOUT_PROOF_SYSTEM` — "proof" appears implying formal verification when none is implemented
- `UNSCOPED_COMPLETENESS_CLAIM` — "complete" / "full" / "complete enforcement" without dimension reference
- `MIXED_TERMINOLOGY` — same concept referred to by different terms in same or related documents

---

## Ownership

Engineering reviews all runtime output strings for prohibited terminology. QA audits all canonical artifacts produced by WQ-138–143 against §3.1 detection rules before WQ-143 cross-ticket coherence validation begins. Product Steward rejects any handoff packet using prohibited terminology in `task_goal` or `constraints` fields.
