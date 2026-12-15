# Admitted-Output Boundary Contract
# WQ-097 — Define admitted-output boundary contract

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/agents/verifier_agent.py (OutputContract, VerifierVerdict)

---

## Purpose

Prevent downstream misuse of admitted outputs by making guarantees and
non-guarantees explicit. All outputs are labeled. No implicit guarantees
beyond the boundary.

---

## 1. Output Metadata Schema

Every admitted output carries the following metadata:

```
AdmittedOutputMetadata:
  output_id:          string        # stable identifier: "{command_name}:{turn_number}"
  command_name:       string        # command that produced the output
  admitted_at:        ISO8601       # timestamp_t of the admissibility pass
  admissible:         true          # literal constant — always true for admitted outputs
  verifier_status:    string        # VerifierVerdict.status at time of admission
  contract_version:   string        # OutputContract version used for verification
  guarantees:         string[]      # explicit list — see Section 2
  non_guarantees:     string[]      # explicit list — see Section 3
```

Outputs not carrying this metadata must be treated as unadmitted and must not
be consumed by downstream systems as if they carry admitted-output guarantees.

---

## 2. Guarantees Provided by Admitted Outputs

Admitted outputs carry exactly these guarantees — no more:

```
guarantees:
  - "output_passed_admissibility_gate"
      The output was evaluated by AdmissibilityGate and passed pre-routing
      and commit-boundary checks at the time of admission.

  - "output_passed_verifier_contract"
      The output satisfied the OutputContract in effect at admission time:
      required_prefix, allowed_statuses, required_order, required_fields,
      and schema_sections were all satisfied.

  - "output_produced_in_admissible_context"
      The output was produced during a turn where command_mode_active was
      correctly set, dispatch_cleared was consumed, and attestation was valid.

  - "output_is_point_in_time"
      The output reflects system state at admitted_at. It does not guarantee
      continued accuracy after admitted_at.
```

---

## 3. Guarantees Explicitly Not Provided

```
non_guarantees:
  - "factual_correctness"
      Admissibility does not verify that output content is factually correct.
      The gate verifies structural and contextual integrity, not truth of claims.

  - "continued_validity"
      An admitted output may become stale. Admission is a point-in-time verdict.

  - "downstream_safety"
      Admission does not guarantee the output is safe to use in all downstream
      contexts. Consumers must apply their own domain-level validation.

  - "completeness"
      The output may satisfy the contract without being complete in the domain
      sense. Contract satisfaction ≠ domain completeness.

  - "cross-session_consistency"
      An admitted output from one session is not guaranteed consistent with
      admitted outputs from other sessions.
```

---

## 4. Downstream Consumption Rules

```
consumption_rules:
  1. Consumers must check admissible=true on AdmittedOutputMetadata before
     treating output as admitted.

  2. Consumers must not infer guarantees beyond those listed in Section 2.

  3. Consumers must not use admitted outputs as authority for claims beyond
     their output_id scope.

  4. Consumers must treat outputs without AdmittedOutputMetadata as unadmitted.

  5. Consumers requiring factual correctness must apply independent verification —
     admission does not substitute for domain-level truth validation.

  6. Stale outputs (admitted_at significantly before consumption time) must be
     re-evaluated by the consumer for continued relevance.
```

---

## Misuse Detection

A downstream misuse scenario is detectable when a consumer:
- Claims a guarantee not in Section 2
- Treats an unadmitted output as admitted
- Uses an output beyond its output_id scope
- Relies on factual correctness without independent verification

---

## Constraints

- No implicit guarantees beyond Section 2.
- All outputs must carry AdmittedOutputMetadata to be treated as admitted.
- Non-guarantees are structural — they cannot be waived by configuration.
- If violated → downstream over-trust of admitted outputs.

---

## Authority

This document is the canonical definition for WQ-097.
Engineering must attach AdmittedOutputMetadata to all admitted outputs.
QA must validate: metadata present on all admitted outputs, non-guarantees
not violated by downstream consumers in test scenarios.
