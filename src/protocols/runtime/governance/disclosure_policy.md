# Disclosure Policy

**Work queue authority:** WQ-388
**Upstream constraints:** `context/governance/authority_legitimacy_contract.md` (WQ-165)
**Downstream dependents:** incident response procedures, escalation routing, external communications
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines the conditions, audience, content constraints, timing, and responsible roles for
disclosing information about governance incidents. This policy governs what may be communicated,
to whom, under what circumstances, and with what restrictions — regardless of the communication
channel used.

This policy does not reveal authority-granting details. No disclosure under this policy may
expose the structure or content of the `AuthorityLegitimacyContract`, the provenance chain,
the legitimacy evaluation function, or any other internal authority mechanism described in
`authority_legitimacy_contract.md`.

---

## Disclosure Triggering Conditions

Disclosure is triggered when an incident is classified with a severity tier per
`runtime/governance/incident_severity_schema.md` (WQ-388).

| Severity | Trigger |
|---|---|
| P0 — CRITICAL | Disclosure is mandatory upon incident creation. No discretion permitted. |
| P1 — HIGH | Disclosure is mandatory within 2 hours of incident creation. |
| P2 — MEDIUM | Disclosure is mandatory within 1 business day of incident creation. |
| P3 — LOW | Disclosure is discretionary. Required only if the incident has external impact or regulatory implication. |

An actor who becomes aware of an incident and intentionally delays required disclosure
beyond the triggering window is in violation of this policy.

---

## Disclosure Audience

Three audiences are defined. Each audience receives a tier-appropriate subset of available
information.

### Audience 1 — Internal Operations (IO)

**Definition:** The primary and secondary on-call responders assigned to the incident,
plus any additional responders explicitly summoned during escalation.

**Access level:** Full operational detail — subject to content constraints in Section 5.

**What they receive:**
- Full incident description including affected governance function
- All available diagnostic and log evidence
- All phase transition events (containment entry/exit, investigation entry/exit, remediation entry/exit)
- All SLA deadline timestamps and current status against each deadline
- Names and actor IDs of all responders who engage
- Any override requests filed in connection with the incident

**When they receive it:** Upon incident creation (P0/P1); within triggering window (P2/P3)

---

### Audience 2 — Governance Board (GB)

**Definition:** The standing governance board as identified in the on-call registry
(`runtime/oncalls/schema.py` — `escalation_notify` field for the applicable `SLATarget`).

**Access level:** Executive summary — subject to content constraints in Section 5.

**What they receive:**
- Incident severity tier and classification reason (without revealing internal structure)
- Time of incident creation, current phase, and estimated time to resolution
- Which SLA deadlines are at risk and by how much
- Escalation level currently active
- Any P0-equivalent or regulatory data classification implications (without revealing authority details)

**What they do NOT receive:**
- Any detail about the internal structure of authority legitimacy evaluation
- Any element of the provenance chain
- Any detail about admissibility evaluation outcomes for specific actors
- Any information that would enable reconstruction of an authority grant or revocation event

**When they receive it:** Per escalation path in `runtime/governance/incident_severity_schema.md`

---

### Audience 3 — External Parties (EP)

**Definition:** Any party outside the organization — including but not limited to: regulators,
external auditors, third-party vendors, and public communications teams.

**Access level:** Minimal factual — subject to content constraints in Section 5.

**What they receive:**
- A factual description of the incident category (e.g., "data governance event", "system availability incident")
- Severity tier (if required by regulatory obligation)
- Resolution status and time
- Remediation steps taken or committed (without revealing internal structure)
- No reference to internal governance mechanisms, authority structures, or evaluation outcomes

**What they do NOT receive (absolute prohibitions):**
- Any reference to authority legitimacy evaluation, the `AuthorityLegitimacyContract`, or provenance chains
- Any reference to admissibility evaluation outcomes
- Any reference to override requests or override grants
- Any reference to specific actors, roles, or teams involved in the governance response
- Any technical detail about internal system architecture or evaluation logic
- Any information that could be used to infer or reconstruct the authority structure

**When they receive it:** Only upon explicit authorization from governance board and legal counsel.

---

## Disclosure Initiation Role

| Severity | Initiation role | Timing |
|---|---|---|
| P0 | Primary on-call (or secondary if primary unreachable) | Immediately upon incident creation |
| P1 | Primary on-call | Within 2 hours of incident creation |
| P2 | Primary on-call | Within 1 business day of incident creation |
| P3 | Primary on-call (discretionary) | At next business day check-in or as needed |

The primary on-call who creates the incident record is the default disclosure initiator.
If that actor is unavailable, the role transfers to the secondary on-call, then to the
escalation-level on-call. The transfer must be recorded in the incident timeline.

For Audience 3 (External Parties), disclosure may only be initiated by a member of the
governance board who has been explicitly authorized by legal counsel. No other role may
authorize external disclosure.

---

## Disclosure Content Constraints

### Authority Legitimacy Contract — Absolute Non-Disclosure

The following elements of `authority_legitimacy_contract.md` must never appear in any
external or internal disclosure communication under any circumstances:

1. The existence or structure of the `AuthorityLegitimacyContract`
2. The five evaluation questions defined in Section 1.1 of `authority_legitimacy_contract.md`
3. The `provenance_chain` field or any element thereof
4. The `context_scope` binding model
5. The `continuity_rule` definitions
6. Any `AuthorityLegitimacyResult` outcome (`legitimate`, `illegitimate`, `degraded`, `revoked`, `superseded`, `unresolved`)
7. The ordering constraint that legitimacy evaluation precedes admissibility evaluation
8. Any denial record or denial identifier from the authority legitimacy layer
9. Any detail about the handoff continuity model between actors

**Rationale:** The authority legitimacy contract defines how actors obtain and transfer
governance authority. Disclosing any element of this mechanism would allow an external
party to infer the structure of governance authority grants, enabling spoofing or
unauthorized authority assumption.

### Incident Classification — Disclosure of Severity Only

When describing what caused the incident, disclosure may state:
- The affected governance function (e.g., "evidence ingestion pipeline", "override approval workflow")
- The nature of the failure (e.g., "unavailable", "returning incorrect results", "timeout")
- The severity tier classification

Disclosure may NOT state:
- That an authority evaluation failure caused or contributed to the incident
- That a specific actor's authority was found to be `revoked` or `superseded`
- That a provenance chain was broken
- Any technical detail that would allow inference about the authority structure

### Work Queue References

Disclosure must not reference internal work queue identifiers (WQ-XXX format) in any
external communication. Internal communications may use work queue identifiers when
necessary for operational coordination, but only among actors with operational need-to-know.

---

## Timing Requirements

| Phase | Disclosure requirement |
|---|---|
| Incident creation | Primary on-call creates incident record and initiates IO disclosure immediately (P0/P1) or within triggering window (P2/P3) |
| Containment phase | All containment actions and findings are disclosed to IO audience in real time |
| Investigation phase entry | Governance board notified per escalation path in `incident_severity_schema.md` |
| Resolution / remediation complete | All audiences notified with final status. P0: within 1 hour of resolution. P1/P2/P3: at next business day |
| Post-mortem | Post-mortem findings disclosed to GB. External disclosure only if authorized by GB + legal |

### Disclosure Frequency

For P0 and P1 incidents, the initiator must provide a status update to IO at least every
2 hours (P0) or every 4 hours (P1) until the incident reaches the remediation phase.

---

## Source Grounding

- **This document:** WQ-388
- **Severity tiers:** `runtime/governance/incident_severity_schema.md` (WQ-388)
- **Authority legitimacy constraints:** `context/governance/authority_legitimacy_contract.md` (WQ-165)
- **On-call schema:** `runtime/oncalls/schema.py` (WQ-379)
- **Incident phases:** `runtime/procedures/incident_response_phases.md` (WQ-388)

---

## QA-Verifiable Success Criteria

| # | Criterion | Verification method |
|---|---|---|
| 1 | File exists at `runtime/governance/disclosure_policy.md` | `test -f runtime/governance/disclosure_policy.md` must return 0 |
| 2 | Triggering conditions are defined for all four severity tiers | Count severity rows in triggering table — must be 4 |
| 3 | Three audiences (IO, GB, EP) are defined with distinct access levels | Count audience sections — must be exactly 3 |
| 4 | Audience 3 (EP) has at least 2 absolute content prohibitions listed | Count explicit "do NOT receive" items in EP section — must be ≥ 2 |
| 5 | No reference to `AuthorityLegitimacyContract` appears in the disclosure audience sections | Grep for `AuthorityLegitimacyContract\|provenance_chain\|legitimacy_evaluate` in this file — must return zero matches |
| 6 | No reference to specific legitimacy outcomes appears in disclosure audience sections | Grep for `legitimate\|illegitimate\|degraded\|revoked\|superseded\|unresolved` (as outcome terms) in audience sections — must return zero matches |
| 7 | Disclosure initiation role is defined for each severity tier | Count initiation role rows — must be 4 (P0, P1, P2, P3) |
| 8 | External party (EP) disclosure requires governance board + legal authorization | Grep for "governance board.*legal\|legal.*governance board" in EP section — must have at least one match |
| 9 | Authority legitimacy contract non-disclosure list has at least 9 enumerated items | Count numbered items in Section 5 (Authority Legitimacy Contract — Absolute Non-Disclosure) — must be ≥ 9 |
| 10 | QA success criteria section exists and contains at least 10 testable rows | Count rows in QA table — must be ≥ 10 |
