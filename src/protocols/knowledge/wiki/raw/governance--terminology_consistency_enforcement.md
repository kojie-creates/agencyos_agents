# Terminology Consistency Enforcement
# WQ-142 — Ensure system terminology does not overstate guarantees beyond implemented capabilities

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/white_paper_claim_audit.md (WQ-135)
  canonical/governance/governance_completeness_definition.md (WQ-136)
  canonical/schemas/runtime_terminology.md
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
Date: 2026-04-05

---

## Governing Rule

> **System guarantees must match actual implementation semantics. Terminology that implies
> stronger guarantees than are implemented communicates incorrect assurance levels to
> consumers of the system's outputs. Using the word "proof" without a formal proof system,
> or "complete" without full closure evidence, is a terminology violation — not a stylistic
> choice. Incorrect terminology has governance consequences.**

---

## 1. Terminology Audit Scope

### 1.1 Surfaces to Audit

Terminology must be consistent across all of the following surfaces:

| Surface | Location |
|---|---|
| Governance documentation | `canonical/governance/*.md` |
| Schema definitions | `canonical/schemas/*.md` |
| Runtime output strings | `runtime/**/*.py` (log messages, event names, output text) |
| Proof emission artifacts | `runtime/admissibility/proof_emitter.py` |
| White paper | `project-wiki/wiki/concepts/innerlight-os-whitepaper.md` |
| Handoff packets | Any role handoff schema output |
| Work queue entries | `innerlight_v_next/work_queue.md` |
| Canonical artifacts produced by prior WQ tickets | All `canonical/` outputs |

### 1.2 Terminology Under Enforcement

The following terms require enforcement action as defined in §2.

| Term | Enforcement Rule |
|---|---|
| `proof` (as a claim of formal verification) | Must not appear unless a formal proof system is implemented. See §2.1. |
| `complete` / `full` / `complete enforcement` | Must be scoped to the specific dimension closed. See §2.2. |
| `guaranteed` / `guarantee` | Must name the specific invariant and its scope. See §2.3. |
| `replayable admissibility` | Preferred term. Use instead of "proof" for admissibility evidence. See §2.4. |
| `verification` | Acceptable for procedural checks. Must not imply formal proof. See §2.5. |
| `certif*` (certified, certification) | Must not appear in governance-critical contexts without defining the certifying authority. |

---

## 2. Enforcement Rules by Term

### 2.1 "Proof"

**Prohibited use:** Using "proof" to describe admissibility evaluation results, portable
admissibility artifacts, or system guarantees unless a formal proof system (e.g., a
theorem prover, formal verification framework, or mechanically checked logic) is implemented
and referenced.

**Current implementation status:** InnerLight does not implement a formal proof system as
of 2026-04-05. The `proof_emitter.py` produces structured admissibility evidence records —
these are evidence artifacts, not formal mathematical proofs.

**Required terminology:** Use `admissibility_proof` as a field name in the schema (WQ-132)
because this is the canonical schema name and changing it would break implementation.
However, in documentation, white paper text, and human-readable outputs, do not describe
the `admissibility_proof` as "proof" in the formal mathematical sense.

**Permitted uses of "proof":**
- As a schema field name: `admissibility_proof` (inherited from WQ-132 — do not rename)
- In the phrase "proof_integrity" and "proof_hash" (schema field names — do not rename)
- When explicitly qualified: "admissibility evidence record (referred to as proof in the schema)"

**Prohibited uses of "proof":**
- "The system provides cryptographic proof of admissibility"
- "This proof guarantees the state is valid"
- "Proof of correctness"
- Any claim that implies mathematical or logical completeness

**Required replacement language:**
- "admissibility evidence record" in documentation
- "replayable admissibility record" for the purpose of replay verification
- "structured admissibility evaluation result" for technical descriptions

### 2.2 "Complete" / "Full" / "Complete Enforcement"

**Prohibited use:** Claiming "complete enforcement," "full governance," or "complete
admissibility coverage" without specifying which governance dimensions are closed and
providing evidence for each.

**Current status per WQ-136:** Governance dimensions 1–4 are closed with passing tests.
Dimensions 5 (external grounding enforcement) and 6 (cross-system composability) are
defined architecturally but not fully implemented as of WQ-138–WQ-143.

**Required scoping:** Any use of "complete" must be scoped to the specific dimension:
- ✓ "Complete enforcement at the internal execution boundary (Dimension 1)"
- ✓ "Upstream formation completeness verified (Dimension 2)"
- ✗ "Complete enforcement of the admissibility constraint" (unscoped — prohibited)
- ✗ "Full control over what states are allowed to exist" (unscoped — prohibited unless all dimensions are closed)

### 2.3 "Guaranteed" / "Guarantee"

**Prohibited use:** Using "guaranteed" without naming:
1. The specific invariant being guaranteed
2. The scope boundary within which the guarantee holds
3. The evidence (tests, audit) that confirms the guarantee

**Required format for guarantee claims:**
> "The [invariant name] is guaranteed within [scope boundary] as evidenced by [evidence reference]."

Example:
> "Inadmissible state dispatch is guaranteed to be blocked at the execution boundary by
> the admissibility gate (Dimension 1, WQ-136), evidenced by construction gate tests in
> `runtime/admissibility/test_construction_gates.py`."

### 2.4 "Replayable Admissibility" (Preferred Term)

The preferred term for describing InnerLight's admissibility evidence capability is:

**"replayable admissibility"**

This term is accurate because:
- The admissibility evaluation result is recorded with sufficient structure to be re-evaluated
- An independent system can replay the evaluation using the portable proof (WQ-132)
- The evaluation is deterministic given the same inputs and governance version
- It does not claim formal mathematical proof, which is not implemented

Use "replayable admissibility" in:
- Documentation descriptions of what the system provides
- White paper language about system guarantees
- Any context where the capability of the admissibility system is being described to external consumers

### 2.5 "Verification"

Acceptable for describing procedural checks. Must not be used to imply formal proof of correctness.

- ✓ "The verification procedure (WQ-132 §3.1) checks six properties of the proof artifact"
- ✓ "External verification confirms the admissibility evidence is internally consistent"
- ✗ "Verification proves the system is correct"
- ✗ "Cryptographic verification of system behavior" (unless cryptographic hash verification is specifically meant)

---

## 3. Terminology Mismatch Detection

### 3.1 Detection Rules

A terminology mismatch is present when:

1. The word "proof" appears in a non-schema context implying formal mathematical proof
2. "Complete" / "full" / "complete enforcement" appears without dimension scoping
3. "Guaranteed" appears without an invariant name and scope boundary
4. Any term implies a stronger assurance level than the current implementation provides
5. Mixed terminology appears in the same document (e.g., "proof" in one paragraph,
   "replayable admissibility" in another, referring to the same concept)

### 3.2 Audit Finding Format

For each mismatch found, record:

```
terminology_finding:
  location:         string    # file path and line/section reference
  offending_term:   string    # the specific term or phrase
  violation_type:   string    # "proof_without_proof_system" | "unscoped_completeness" |
                              # "unscoped_guarantee" | "overstated_assurance" | "mixed_terminology"
  current_text:     string    # the current text containing the violation
  required_text:    string    # the corrected text
  severity:         string    # "blocking" (governance-critical) | "advisory" (non-critical surface)
```

### 3.3 Known Violations from WQ-135 Audit

The WQ-135 white paper audit identified the following pre-existing violations:

| Location | Violation | Required Correction |
|---|---|---|
| White paper — System Boundary section | "Full control / complete enforcement" without scope | Add: "scoped to internal execution boundary (Dimension 1–4); external enforcement pending" |
| White paper — Governance Extension section | "0 open tickets" — outdated | Replace with: "See work_queue.md for current status" |

These violations must be corrected in the white paper and must not recur in any canonical
artifact produced by WQ-138 through WQ-143.

---

## 4. Failure Modes

### 4.1 "Proof" Without Proof System

**Definition:** The word "proof" appears in documentation, runtime output, or an artifact
in a context that implies formal mathematical verification, when no formal proof system
is implemented.

**Failure mode:** `PROOF_WITHOUT_PROOF_SYSTEM`

**Effect:** System communicates incorrect assurance level. Consumers may rely on guarantees
that do not exist.

**Detection:** Text search for "proof" in non-schema contexts; review context for formal proof implication.

**Correction:** Replace with "admissibility evidence record" or "replayable admissibility
record" as appropriate.

### 4.2 Unscoped Completeness Claim

**Definition:** "Complete," "full," or "complete enforcement" appears without specifying
which governance dimension is closed and providing evidence.

**Failure mode:** `UNSCOPED_COMPLETENESS_CLAIM`

**Effect:** Implies total governance closure when only partial closure exists.

**Detection:** Text search for "complete" / "full" / "complete enforcement" without
adjacent dimension reference.

**Correction:** Add dimension scope and evidence reference.

### 4.3 Mixed Terminology

**Definition:** The same concept is referred to by different terms within the same document
or across related documents (e.g., "proof" in one place, "replayable admissibility" in another).

**Failure mode:** `MIXED_TERMINOLOGY`

**Effect:** Ambiguous interpretation of assurance level.

**Detection:** Review all canonical artifacts produced by WQ-138–142 for terminology consistency.

**Correction:** Standardize to "replayable admissibility" in documentation; retain schema
field names unchanged.

---

## 5. Success Criteria

- No use of "proof" implying formal verification in documentation or runtime outputs
- All "complete" / "full" claims scoped to specific governance dimensions with evidence
- "Replayable admissibility" used consistently in non-schema documentation
- All canonical artifacts produced by WQ-138–143 pass terminology audit
- White paper violations from WQ-135 corrected
- All failure modes (§4) are detectable and produce named findings

---

## Authority

This document is the canonical definition for WQ-142.
It does not introduce a formal proof system — scope is terminology correction only.
Engineering must review all runtime output strings for prohibited terminology.
QA must audit all canonical artifacts produced by WQ-138–143 against §3.1 detection rules
before WQ-143 cross-ticket coherence validation begins.
Product Steward must reject any handoff packet that uses prohibited terminology in its
task_goal or constraints fields.
