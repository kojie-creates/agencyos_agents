---
version: "1.0"
ref: "policy:handover_certification_criteria/v1.0"
---

# Handover Certification Criteria — Gate 2

The following criteria must ALL be satisfied for handover certification to be granted.

## Mandatory Criteria

### production_signoff_received

Production team has formally signed off on the handover package.

**Evidence**: Production signoff record with `actor_id` and `signed_off_at` timestamp.

### field_acknowledgment_received

Field team has acknowledged receipt and readiness to assume responsibility.

**Evidence**: Field acknowledgment record with `actor_id` and `acknowledged_at` timestamp.

### environment_ready_confirmed

The target environment has been confirmed as ready for field work.

**Evidence**: Environment readiness check record with `confirmed_at` timestamp.

### rollback_plan_defined

A rollback plan has been defined and approved for the handover.

**Evidence**: Rollback plan reference in the handover package.

## Policy

- All criteria are **mandatory** — any single failure results in `handover_certified: false`.
- Certification is immutable once issued; issue a new certification to supersede.
- The certifier is the actor who provides the final signoff.
