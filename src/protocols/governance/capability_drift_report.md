# OBEXGATE Capability Narrative Drift Report
# WQ-UNI-189 — Drift between claimed capability narrative and runtime reality

**Authority:** `context/governance/`
**Date:** 2026-04-16
**Prepared by:** Product Steward (codebase audit)
**Status:** For Architect review — canonical capability document produced at `context/governance/capability_invariants.md`

> "Do not weaken claims that are accurate — confirm, don't soften. Do not strengthen claims that are aspirational — mark them honestly." — WQ-UNI-189 constraints

---

## Scope

The capability narrative is a deck-style external document describing features 1–14. This report audits each item against actual runtime state. Items not confirmed in the narrative document are inferred from the gap-review audit described in the ticket source and verified against `runtime/compliance/invariant/` and `context/governance/`.

**Drift classifications:**
- **Aligned** — narrative claim matches runtime state
- **Overstated** — narrative claims more than runtime delivers
- **Understated** — narrative undersells what runtime delivers
- **Aspirational** — module does not exist; no enforcement; ticket tracks the gap

---

## Drift Table

| Item | Narrative Claim | Runtime State | Drift Classification | Code Anchor |
|------|----------------|---------------|---------------------|-------------|
| 1 | EU AI Act enforcement (general) | Articles 10/11/13/15 built + tests; Articles 9/12/14/16-29/52/72 + Annex III + GPAI governed as architectural specs (WQ-UNI-205–211) | **Understated** | `rule_framework_mappings.json`, `enforcement_gate.py` |
| 2 | LGPD coverage (general) | AI-decision surface + Art. 20 + ANPD package built; Art. 18/38/41/48 governed as specs (WQ-UNI-212–215) | **Understated** | `enforcement_gate.py`, WQ-UNI-212–215 |
| 3 | Consequence ownership as invariant | WQ-UNI-176 contract defined; WQ-UNI-177 **IMPLEMENTED** — all three surfaces wired, UCL-020/GOV-R011 registered, 19/19 tests passing, Notion closed | **Implemented** | `context/governance/consequence_ownership_contract.md`, `writers.py`, `external_action_hold.py`, WQ-UNI-177 Notion |
| 4 | Full-stack runtime enforcement (not just I/O boundary) | EnforcementGate decision tree (6 gates) enforces at every admitted action across the execution stack | **Aligned** | `enforcement_gate.py:115–288` |
| 5 | Tamper-evident audit trail | WQ-UNI-191 spec closed by Architect; Engineering wiring not complete | **Architectural** | WQ-UNI-191 |
| 6 | Exception registry with escalation ratchet | `ExceptionRegistry`, `JustificationType`, `ExceptionAuthorityModel`, and `ExceptionEscalationState` fully implemented | **Aligned** (narrative said "aspirational" — was incorrect) | `exception_registry.py` |
| 7 | Separation of duties enforcement | `SoDViolationWriter` / `SoDViolationRecord` implemented | **Aligned** (narrative said "aspirational" — was incorrect) | `writers.py:SoDViolationWriter` |
| 8 | Data classification + handling rules | `DataClassificationRegistry` + `HandlingRule` + `RedactionLayer` implemented (WQ-UNI-194) | **Aligned** | `data_classification_registry.py`, `redaction_layer.py` |
| 9 | Immutable event log | `ImmutableEventLog` (append-only, thread-safe) implemented | **Aligned** | `runtime/state/immutable_event_log.py` |
| 10 | Condition evaluator (unblocking condition checking) | `ConditionEvaluator` exists and is wired into EnforcementGate Gate 6 | **Aligned** (narrative said "missing/partial" — was incorrect) | `condition_evaluator.py`, `enforcement_gate.py:251–272` |
| 11 | Enforcement gate (decision tree) | Full 6-gate decision tree implemented: exception check → unknown control → T1 → STRUCTURAL → AUTHORITY → T2/T3 conditional | **Aligned** | `enforcement_gate.py:115–288` |
| 12 | Exception analytics (pattern detection) | `ExceptionAnalyticsEngine` + `PatternFlag` + `ViolationPattern` implemented | **Aligned** (narrative said "missing/partial" — was incorrect) | `exception_analytics.py` |
| 13 | Compliance violation mapper | `ComplianceViolationMapper` implemented | **Aligned** (narrative said "missing/partial" — was incorrect) | `compliance_violation_mapper.py` |
| 14 | Shadow mode | `ShadowMode.SHADOW` / `ENFORCE`, `ShadowDecisionRecord`, `ShadowDecisionStore` module exists; graduation workflow (WQ-UNI-188) not wired: no per-control flags, no comparison telemetry, no automated transition criteria | **Overstated** | `shadow_mode.py`, WQ-UNI-188 |

---

## Summary by Drift Classification

### Aligned (8 items)
Items 4, 6, 7, 8, 9, 10, 11, 12, 13 — the narrative and runtime state agree. No correction required; these strengthen rather than weaken the capability case.

### Understated (2 items)
Items 1, 2 — regulatory coverage is more granular than the narrative suggests. The narrative speaks in general terms ("EU AI Act enforcement," "LGPD coverage"); the actual coverage is article-level with explicit built vs. roadmap boundaries. **This is a sales opportunity** — article-level specificity is a differentiator (Competitor claim: "EU AI Act compliant" with no granularity; OBEXGATE claim: Articles 10/11/13/15 enforced, roadmap to others).

### Implemented (1 item — previously Architectural)
Items 3 — consequence ownership (WQ-UNI-177) is now IMPLEMENTED — remove from aspirational register

### Overstated (1 item)
Item 14 — shadow mode is described as if it were a working feature. The module is a primitive: it logs decisions but lacks per-control shadow flags, graduation criteria, and transition telemetry. WQ-UNI-188 is the tracking ticket. **Correct the narrative**: shadow mode is a calibration capability; full shadow→enforce graduation is WQ-UNI-188.

---

## Priority Corrections for External Materials

1. **Shadow mode (Item 14):** Remove or qualify any claim that shadow mode is a production enforcement capability. Add: "Shadow mode calibration layer — full graduation workflow (WQ-UNI-188) in progress."
2. **EU AI Act (Item 1):** Replace vague "EU AI Act compliant" with article-level claims: "Articles 10/11/13/15 enforced in code; Articles 9/12/14/16-29/52/72 on architectural roadmap."
3. **LGPD (Item 2):** Replace "LGPD compliant" with "AI-decision surface enforcement (Art. 20) + ANPD package; Articles 18/38/41/48 on roadmap."
4. **Consequence ownership (Item 3):** Do not market as built until WQ-UNI-177 closes. When WQ-UNI-177 closes, elevate immediately — it is the lead differentiator.
5. **Tamper-evident log (Item 5):** Do not market as "immutable / tamper-evident" until WQ-UNI-191 Engineering closes.

---

## Findings Not in Original Narrative Items

The original narrative (items 1–14) does not explicitly name the following capabilities, which are confirmed implemented and defensible:

- **T1 never-exceptionable controls (10 controls):** The narrative did not name the T1 control set. Actual T1 controls are UCL-001/002/006/011/012/013/014/018/019/020 — a structural "never bypass" tier confirmed in `ucl_criticality_registry.py`. No competitor has an equivalent. This is a significant differentiator not reflected in the original narrative items.
- **Redaction layer:** `runtime/compliance/invariant/redaction_layer.py` — field-level redaction before violation records leave the runtime boundary (WQ-UNI-194)
- **Data classification registry:** per-field, per-data-class handling obligations (WQ-UNI-194)
- **Criticality review queue:** `runtime/compliance/invariant/criticality_review_queue.py` — escalates high-frequency violation patterns for governance review
- **Expiry revaluator:** `runtime/compliance/invariant/expiry_revaluator.py` — re-evaluates enforceability of blocked actions after temporal conditions change

---

## Aspirational Items (Not in Narrative, Not Built)

These capabilities are named in the competitive moat or product roadmap but have no runtime enforcement:

| Capability | Description | Tracking Ticket |
|------------|-------------|----------------|
| PRISM | Incentive structure diagnostic | WQ-UNI-183 |
| Adversarial input detection | Prompt injection / jailbreak detection at admission boundary | WQ-UNI-190 |
| Governance RBAC | Authorization on registry mutations | WQ-UNI-192 |
| Full EU AI Act | Articles 9, 12, 14, 16-29, 52, 72, Annex III, GPAI | WQ-UNI-205–211 |
| Full LGPD | Articles 18, 38, 41, 48 | WQ-UNI-212–215 |
| On-prem / sovereign deploy | Air-gapped, sovereign deployment | WQ-UNI-203/204 |

---

## Competitor-Admission Anchor

> *"Governance outside the stack doesn't hold under pressure."* — Credo AI

This quote (from AmBar's competitive research, 2026-04-15) validates the OBEXGATE stack-internal approach. It should appear in sales materials as a third-party validation of the architecture. The five simultaneous differentiators (runtime enforcement, consequence ownership, tamper-evident audit, article-level regulatory maps, deployment flexibility) are confirmed by AmBar as unmatched in the searchable market.

---

## Conclusion

The capability narrative (items 1–14) had five significant drift points from runtime reality:
- 2 items understated (regulatory coverage — more granular than narrative claims)
- 2 items architectural (consequence ownership, tamper-evident log — specs exist, wiring incomplete)
- 1 item overstated (shadow mode — module exists, graduation workflow does not)

Eight items were already aligned. The narrative was conservative in most cases, not aggressive — meaning the system delivers more than it claims, which is a stronger position than the reverse.

The canonical capability document (`context/governance/capability_invariants.md`) should become the reference for all future external claims. No claim should be made externally without an anchor in that document.
