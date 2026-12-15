# Candidate Formation Admissibility Contract
# WQ-112 — Define admissibility rules for upstream state formation

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational)
  canonical/schemas/commit_bound_contract_v0_2.md
  canonical/schemas/authority_context_contract.md

---

## Purpose

Define the admissibility criteria and provenance requirements that govern candidate state formation before it reaches the execution boundary. Candidate states constructed from inadmissible inputs are themselves inadmissible — regardless of whether they satisfy execution boundary checks in isolation.

This document governs the formation layer. The execution boundary (commit_bound_contract_v0_2.md) governs the commit layer. Both are required. Neither replaces the other.

---

## Governing Rule

> **A candidate state may only be constructed from inputs that are admissible or explicitly marked non-authoritative.**

Any input used during candidate construction — memory, knowledge, derived artifacts, prior outputs — must satisfy this rule before formation proceeds. Formation from unclassified or implicitly trusted inputs is a violation.

---

## 1. Admissibility Criteria for Formation Inputs

All inputs to candidate construction must satisfy the following at the time of use:

### 1.1 Source Validity
- The input must originate from a known, identifiable source within the system.
- Source must be traceable to a canonical artifact or an explicitly admissible event.
- Anonymous, ambient, or origin-unknown inputs must be rejected.
- Failure mode: `anonymous_source` — input present with no traceable origin.

### 1.2 Provenance
- The input must carry explicit provenance: a field or structural label identifying what produced it, when, and under what admissibility conditions.
- Provenance must be set at write time by the producing layer — not inferred or reconstructed at read time.
- An input with missing or broken provenance must be treated as `non-authoritative` and may not be used as an authoritative formation input.
- Failure mode: `provenance_absent` — input used in formation without provenance field.

### 1.3 Freshness
- The input must not be stale with respect to the current canonical state.
- Staleness is determined by: whether the canonical state the input was produced against is still the current canonical state at formation time.
- An input that was valid against a prior canonical state but not the current one is inadmissible for formation.
- Failure mode: `stale_input` — input formed against a prior canonical state is used without re-validation.

### 1.4 Authority Classification
- The input must carry an explicit authority classification: `canonical`, `derived`, or `non-authoritative`.
- `canonical` — directly resolved from a canonical source artifact. May be used as a formation input.
- `derived` — produced from canonical sources but not itself canonical. May be used only if provenance chain is intact and unbroken.
- `non-authoritative` — explicitly marked as not authoritative. Must not be used as an authoritative formation input. May be present as context only.
- Unclassified inputs (no authority_class field) are prohibited from formation use.
- Failure mode: `unclassified_input` — input used in formation without authority_class field.

---

## 2. Provenance Requirements

Every input used in candidate construction must carry the following provenance fields:

```
formation_input_provenance:
  source_id:          string        # identifier of the producing artifact or turn
  authority_class:    string        # one of: "canonical", "derived", "non-authoritative"
  produced_at:        ISO8601       # timestamp of production
  canonical_state_at: string        # identifier of canonical state at time of production
  provenance_chain:   list[dict]    # ordered list of entries tracing to canonical root
                                    # each entry: { source_id: string, authority_class: string }
                                    # terminal entry authority_class must be "canonical" or "source"
                                    # (empty for canonical-class inputs; required for derived)
```

All fields required for `derived` class. For `canonical` class: `source_id`, `authority_class`, `produced_at` required; `provenance_chain` may be empty. For `non-authoritative`: all fields required to confirm explicit marking.

A formation input missing any required provenance field must be rejected before formation proceeds.

---

## 3. Representation of Unverified or Partial Inputs

Inputs that cannot be verified as admissible must be explicitly marked before use:

```
non_authoritative_marker:
  authority_class:    "non-authoritative"   # literal — not derived
  reason:             string                # why the input cannot be verified
  usage_constraint:   "context-only"        # may inform but must not determine formation
```

Rules:
- Non-authoritative marking must be set explicitly by the system layer that determines unverifiability — not inferred by the consuming layer.
- A non-authoritative input may be present during candidate construction as background context but must not determine any field of the candidate state.
- Any candidate field whose value was determined by a non-authoritative input is itself non-authoritative and must be labeled accordingly.
- Failure mode: `non-authoritative_field_promotion` — a candidate field determined by a non-authoritative input is presented as authoritative.

---

## 4. Rules Preventing Invalid Formation

The following formation paths are prohibited:

| Prohibited Path | Rule |
|---|---|
| Memory-based input without `admissible=true` at write time | Memory input must trace to an admitted turn (per `memory_separation_contract.md`) |
| Derived artifact without intact provenance chain | Provenance chain must be verifiable from input to canonical root |
| Input classified `non-authoritative` determining a candidate field | Non-authoritative inputs are context-only — never determinative |
| Input with `canonical_state_at` that does not match current canonical state | Stale inputs must be re-evaluated or rejected |
| Input with no `authority_class` field | Unclassified inputs are prohibited |
| Summary or wiki entry used as sole authority for a claim | Source resolution required — summaries may surface, not replace |

---

## 5. Failure Modes (Enumerated)

| Failure Mode | Description |
|---|---|
| `assumption_leakage` | An unverified assumption about system state enters candidate construction without being labeled or verified |
| `implicit_authority` | An input is treated as authoritative without satisfying authority classification or provenance requirements |
| `anonymous_source` | An input used in formation has no traceable origin |
| `provenance_absent` | An input used in formation has no provenance field |
| `stale_input` | An input formed against a prior canonical state is used without re-validation |
| `unclassified_input` | An input used in formation has no `authority_class` field |
| `non-authoritative_field_promotion` | A candidate field determined by a non-authoritative input is presented without the non-authoritative label |

---

## 6. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` | Foundational invariant. This document specifies the formation-layer enforcement mechanism required by §3.5 of that document. |
| `commit_bound_contract_v0_2.md` | Execution boundary. This document governs what enters formation. commit_bound_contract governs what exits it. Both required. |
| `authority_context_contract.md` | Binds authority to candidate proposals. This document extends: authority binding must also govern inputs to formation, not only the proposal itself. |
| `memory_separation_contract.md` | Defines canonical_memory admission filter. This document adds: retrieved memory used as formation input must have `admissible=true` at write time. |

---

## Constraints

- Do not allow implicit trust of derived or memory-based inputs.
- Do not allow unverified inputs to be treated as authoritative.
- Provenance must be set at write time — not reconstructed at read time.
- Non-authoritative marking is explicit and structural — never inferred.
- Failure modes must produce explicit rejection — not silent acceptance.
- If violated → invalid candidate states reach the execution boundary with hidden assumptions.

---

## Authority

This document is the canonical definition for WQ-112.
It governs candidate formation inputs upstream of `commit_bound_contract_v0_2.md`.
Engineering must implement provenance fields on all formation inputs.
QA must validate: unclassified inputs rejected, stale inputs rejected, non-authoritative inputs cannot determine candidate fields, provenance field present on all formation inputs.
