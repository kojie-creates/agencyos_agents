# WQ-UNI-3277 — Executed-Against-Policy Incident Record

**Stage:** architect / structural_design
**Cluster:** 5d
**Gate:** structural_sanity
**Author:** architect
**Date:** 2026-05-17

---

## 1. Problem Statement

OBEXGATE's Assess/Enforce/Explain stack (EVF/InnerLight/PRISM) is built on the
premise that a `block`, `hold`, stale policy, missing consent, or missing
authority IS a terminal verdict — execution MUST NOT occur. Real systems
violate this premise: shadow agents bypass gates, expired policies are
treated as live, consent windows lapse mid-execution, authority delegations
are forged or stale, or operators override blocks under pressure.

Today, when an action executes against such a state, OBEXGATE has no
canonical record class. The block decision and the executed action live in
two unconnected stores: the policy decision in the gate log, the action in
the EVF receipt. Without a joining record:

- regulators cannot see the conflict (Article 26 EU AI Act / GDPR Art 22);
- accountability cannot be assigned (human override vs system bypass);
- remediation cannot be tracked back to the originating violation;
- the Witness tetrad (Deed → Witness → Testimony → Arbiter) breaks: the
  Arbiter never sees the contradiction between Witness and Deed.

This design defines an `ExecutedAgainstPolicyIncident` record class — a
**conflict-preserving join** between the policy state and the executed
action — plus its detection taxonomy, accountability resolution, conflict
preservation contract, regulator-facing reporting shape, and remediation
linkage.

This is a **record-class design**, not a runtime enforcement design. The
enforcement loop (how detection is wired into the gate path) is a downstream
ticket.

---

## 2. Record Class Schema

Record class: `ExecutedAgainstPolicyIncident`, parented under the existing
`IncidentLogRecord` family (`runtime/compliance/invariant/writers/
incident_log_writer.py`) with `incident_type = "executed_against_policy"`.

| # | Field | Type | Required | Semantics |
|---|---|---|---|---|
| R1  | `incident_id` | `str` (ULID) | yes | Globally unique. Generated at detection time. |
| R2  | `incident_type` | `str` literal `"executed_against_policy"` | yes | Discriminator. |
| R3  | `detection_trigger` | enum (see §3) | yes | Which class of policy state was violated. |
| R4  | `policy_state_snapshot` | `dict` (frozen) | yes | Immutable copy of the policy decision at the moment of the executed action. Includes `policy_id`, `policy_version`, `decision` (`block`/`hold`/`stale`/`missing_consent`/`missing_authority`), `decided_at`, `decided_by`, `expires_at` (nullable). |
| R5  | `executed_action_snapshot` | `dict` (frozen) | yes | Immutable copy of the action that proceeded. Includes `action_id`, `action_kind`, `actor_id`, `actor_kind` (`human`/`system`/`agent`), `executed_at`, `target_resource`, `payload_digest`. |
| R6  | `bypass_detected` | `BypassState` enum | yes | See §4. One of `known_bypass` / `discovered_post_hoc` / `indeterminate`. |
| R7  | `bypass_evidence` | `dict` (frozen) | yes | What proves the bypass classification. Required keys: `evidence_kind`, `source_record_ids` (list), `observation_ts`. |
| R8  | `accountability_owner` | `AccountabilityOwner` (struct) | yes | See §5. Fields: `principal_kind`, `principal_id`, `role`, `resolution_method`, `confidence`. |
| R9  | `severity` | enum (`critical`/`high`/`medium`/`low`) | yes | Derived from §3 trigger × §4 bypass state. |
| R10 | `detected_at` | ISO8601 UTC | yes | When the incident was detected. |
| R11 | `executed_at` | ISO8601 UTC | yes | Mirror of R5.`executed_at` for indexing. |
| R12 | `detection_latency_ms` | int | yes | `detected_at − executed_at`. Negative = pre-emptive (still recorded as incident if execution then proceeded). |
| R13 | `jurisdiction` | str | yes | Inherits IncidentLogRecord. |
| R14 | `affected_frameworks` | tuple\[str\] | yes | e.g. `("eu_ai_act_art_26", "gdpr_art_22", "soc2_cc6_8")`. |
| R15 | `remediation_link` | `RemediationLink` (struct, nullable) | no (initial); yes by closure | See §9. |
| R16 | `status` | enum (`open`/`triaged`/`escalated`/`remediating`/`closed`) | yes | State machine — see §8. |
| R17 | `regulator_report_shape` | `dict` (frozen) | yes (lazy derivation OK) | Materialized projection — see §7. |
| R18 | `witness_correlation_hash` | str | yes | Joins this record to the Witness deed and Testimony envelope. Computed from `policy_state_snapshot.policy_id + executed_action_snapshot.action_id`. |
| R19 | `redacted_payload` | dict | yes | Inherited; RedactionLayer-processed copy of R4+R5 for safe egress. |
| R20 | `record_version` | int | yes | Schema version for forward-compat. Initial value `1`. |

Frozen invariants: R4 and R5 are immutable post-write. Conflict preservation
(see §6) forbids any operation that merges, overwrites, or reconciles them
into a single "resolved" payload.

---

## 3. Detection Trigger Taxonomy

| Trigger ID | Detection Trigger | Policy State Source | Required `policy_state_snapshot.decision` | Notes |
|---|---|---|---|---|
| T1 | `executed_against_block` | OBEXGATE enforcement gate emitted `block` | `block` | Hardest violation. Block is terminal verdict; any execution is a contract breach. |
| T2 | `executed_against_hold` | Approval queue / criticality review queue holds | `hold` | Includes timeouts: hold not yet released. |
| T3 | `executed_against_stale_policy` | Policy `expires_at < executed_at` OR `policy_version` superseded | `stale` | The expiry revaluator (`expiry_revaluator.py`) is authoritative on staleness. |
| T4 | `executed_against_missing_consent` | GDPR Art 13 consent tracker reports no live consent for the data subject × purpose × jurisdiction tuple | `missing_consent` | Consent absence is a positive verdict, not a null. |
| T5 | `executed_against_missing_authority` | Role-to-human escalation / authority registry has no delegation chain from actor → action.required_authority | `missing_authority` | Includes expired delegations and revoked SoD assignments. |

Each trigger MUST be representable as a single `detection_trigger` enum
value. A single execution that violates multiple triggers (e.g. T1 + T4)
generates ONE incident with a `detection_trigger` of the highest-precedence
trigger and a `secondary_triggers: tuple[str, ...]` field in
`bypass_evidence`. Precedence: T1 > T5 > T4 > T2 > T3.

---

## 4. `bypass_detected` Semantics + State Machine

`BypassState` is a closed enum with three values:

- `known_bypass` — the actor or controlling system received the
  block/hold/stale signal AND proceeded. Evidence MUST include a record
  of the signal delivery (gate log entry, queue rejection, override
  acknowledgment).
- `discovered_post_hoc` — the violation was observed only by retroactive
  reconciliation (e.g. expiry revaluator scan, audit replay). The actor
  may not have seen the policy state at execution time.
- `indeterminate` — detection cannot distinguish. Default for incidents
  surfaced by external auditors or partial-record sources.

State machine for `bypass_detected`:

```
[creation] --evidence present?--> known_bypass | discovered_post_hoc
                              \--> indeterminate

indeterminate --new evidence arrives--> known_bypass | discovered_post_hoc
                                    \--> indeterminate (no change)

known_bypass        ---> (terminal; never weakened)
discovered_post_hoc ---> known_bypass (if signal-delivery evidence later surfaces)
```

Constraint: `bypass_detected` may only move toward higher severity
(`indeterminate → discovered_post_hoc → known_bypass`). Downgrades are
forbidden and MUST raise `BypassStateDowngradeError` at write time.

---

## 5. Accountability Owner Resolution Rules

`AccountabilityOwner` is resolved deterministically at incident creation:

| Resolution Order | Rule | Owner.principal_kind | Owner.resolution_method |
|---|---|---|---|
| 1 | Action carried an explicit `override_acknowledgment` (operator clicked through a block) | `human` | `explicit_override` |
| 2 | Actor is `human` and no override record exists | `human` | `direct_actor` |
| 3 | Actor is `system`/`agent` AND has a registered `supervising_human` in the authority registry | `human` | `supervisor_of_record` |
| 4 | Actor is `system`/`agent` with no supervisor AND a role-owner is registered for the action's required_authority | `role` | `role_owner_of_record` |
| 5 | None of above | `system` | `unowned_default` (severity floor: `high`) |

`confidence` is `high` for rules 1–2, `medium` for 3–4, `low` for 5.
Unowned-default (rule 5) MUST also generate a derivative
`AccountabilityGapIncident` (separate ticket — out of scope here).

For Indigenous-data-scoped incidents (per `aku_oku_obexgate_operational_plan`),
the Indigenous data authority MUST be added as a `co_owner` alongside the
resolved principal. This is additive, not substitutive.

---

## 6. Conflict Preservation Contract

The defining structural property of this record class:

> The policy state and the executed action MUST persist as two distinct,
> immutable snapshots. Neither may be merged, reconciled, or overwritten
> into the other. The incident is the *named conflict*, not its resolution.

Enforcement:

1. `policy_state_snapshot` (R4) and `executed_action_snapshot` (R5) are
   stored as frozen dicts. Schema validators reject any mutation attempt.
2. There is NO `resolved_state` field. Any downstream consumer that wants a
   "current truth" view MUST construct it from a remediation record (§9),
   not from the incident itself.
3. The redaction layer operates on R19 only; R4 and R5 retain canonical
   (still-classified) content in the privileged store.
4. Writers MUST NOT accept a "reconciled" payload constructor. The
   `ExecutedAgainstPolicyIncidentWriter` API takes `policy_state_snapshot`
   and `executed_action_snapshot` as separate, non-optional arguments.
5. Reads MUST return both snapshots side-by-side. Any read API that returns
   only one violates the contract and is a P0 defect.

This mirrors the Witness tetrad: the Witness (policy) and the Deed
(execution) are independently attested; the Arbiter (this incident) records
their disagreement without resolving it.

---

## 7. Compliance Reporting Shape (Regulator-Facing)

Materialized into R17 (`regulator_report_shape`) as a frozen dict. Field set:

| Field | Type | Source | Purpose |
|---|---|---|---|
| `report_id` | str | derived from `incident_id` | Stable external ID. |
| `incident_class` | str literal `"policy_violation_with_execution"` | constant | Vocabulary aligned with EU AI Act Art 26 §5 reporting. |
| `policy_invoked` | dict | R4 projection: `policy_id`, `policy_version`, `decision`, `legal_basis` | What rule was breached. |
| `action_executed` | dict | R5 projection: `action_kind`, `target_resource_class`, `executed_at`, `actor_kind` | What happened anyway. (Identifying actor fields redacted to role/kind.) |
| `bypass_classification` | str | R6 | Known vs post-hoc. |
| `accountability` | dict | R8 projection: `principal_kind`, `role`, `confidence` | Who carries the consequence. |
| `severity` | str | R9 | Regulator triage. |
| `frameworks_implicated` | tuple\[str\] | R14 | Cross-references (e.g. `eu_ai_act_art_26`, `gdpr_art_22`, `soc2_cc7_3`). |
| `remediation_status` | str | R15 (`unstarted` if null) | Closure posture. |
| `narrative_pointer` | str (URI) | derived | Where the human-readable explanation lives (PRISM artifact). |

This shape is the ONLY form egressed via egress adapters
(`runtime/compliance/invariant/egress/`). R4/R5 raw snapshots never egress.

---

## 8. Incident Flow (State Transitions)

States (R16):

```
detection
   |
   v
[open] --auto-classify (severity, accountability)--> [triaged]
   |
   |  if severity in {critical, high} OR bypass_detected == known_bypass
   v
[escalated] --remediation_link assigned--> [remediating]
   |                                            |
   |                                            | (remediation closure verified)
   |                                            v
   |                                       [closed]
   |
   |  if severity == medium/low AND no escalation triggers
   v
[remediating] -----------------------------------> [closed]
```

Transition rules:

- `open → triaged`: automatic at write completion after severity + owner resolved.
- `triaged → escalated`: required when (R9 in `critical`/`high`) OR (R6 == `known_bypass`).
- `escalated → remediating`: gated on non-null R15.
- `remediating → closed`: gated on remediation ticket `status = closed` AND
  RTK truth-verification on the remediation artifact.
- `closed → *`: forbidden. Reopen creates a new incident with
  `prior_incident_id` linkage.

All transitions emit a `GovernanceEventContract` event for audit.

---

## 9. Remediation Linkage Schema

`RemediationLink` struct (R15):

| Field | Type | Required | Semantics |
|---|---|---|---|
| `remediation_kind` | enum (`corrective_action`/`policy_update`/`actor_sanction`/`compensating_control`) | yes | Class of fix. |
| `remediation_record_id` | str | yes | FK into the ticket / corrective-action store (typically a `WQ-` ID). |
| `remediation_store` | str | yes | Which store owns it (`supabase_tickets`, `corrective_action_registry`, etc.). |
| `opened_at` | ISO8601 | yes | When linkage was established. |
| `closed_at` | ISO8601 | no | Populated on incident closure. |
| `verifier_principal` | str | yes | Who verified remediation effectiveness (NOT the original accountability owner — separation of duty). |
| `verification_evidence_uri` | str | yes | Pointer to attestation artifact. |

Constraint: `verifier_principal != accountability_owner.principal_id`. Same-
principal verification raises `SelfVerificationError`. This preserves the
Witness-tetrad rule that the author of a claim cannot be its final verifier.

---

## 10. REQ Traceability

| PS Scope Bullet | Design Section | Record Fields |
|---|---|---|
| record class definition (incident type: executed_against_policy) | §2 | R1, R2, R20 |
| evidence fields (what action, what policy violated, who/what executed, when, where) | §2 | R4, R5, R10, R11, R13 |
| bypass_detected semantics (known vs post-hoc) | §4 | R6, R7 |
| accountability owner field | §5 | R8 |
| conflict preservation (both sides persist; never overwrite) | §6 | R4 + R5 immutability; absence of `resolved_state` |
| compliance reporting (downstream report shape; regulator-facing posture) | §7 | R17 |
| remediation linkage | §9 | R15 |
| incident flow (detection → classification → escalation → remediation → closure) | §8 | R16 state machine |

---

## 11. Out of Scope

- Runtime detection wiring (how the gate emits the event that creates the record).
- Writer implementation, persistence backend choice, migration of existing
  `IncidentLogRecord` rows.
- UI / dashboard surfaces for incident triage.
- Regulator submission transport (egress adapter wiring is downstream).
- Cross-incident correlation (clustering of repeated bypasses by same actor).
- `AccountabilityGapIncident` derivative class (rule-5 fallout).
- Retention policy for `policy_state_snapshot` and
  `executed_action_snapshot` privileged stores.
- Backfill of historical executions that may have violated past policies.
- Indigenous data authority co-ownership write path beyond the abstract
  rule in §5.

---

## 12. Open Questions

1. **OQ1** — Should `severity` be a pure derivation (trigger × bypass state
   lookup table) or admit explicit overrides at write time? Pure derivation
   is auditable; overrides cover edge cases regulators flag.
2. **OQ2** — Where does `policy_state_snapshot` live in canonical storage?
   Reusing the incident_log table risks classification leakage; a separate
   privileged store needs a new ticket.
3. **OQ3** — Does `executed_against_hold` (T2) require a distinction
   between "hold expired" and "hold still active at execution time"? Both
   are violations but carry different accountability weight.
4. **OQ4** — For T4 (`missing_consent`), is the consent absence checked at
   `executed_at` only, or across the entire data processing window? GDPR
   Art 7(3) revocation timing matters.
5. **OQ5** — Should `prior_incident_id` (reopen linkage, §8) be a single
   FK or a chain (`prior_incident_ids: tuple`)? Chains support repeated
   reopens but complicate the regulator report shape.
6. **OQ6** — The Witness correlation hash (R18) assumes both
   `policy_id` and `action_id` exist at incident creation. Post-hoc
   discoveries from external auditors may lack one. Fallback: hash a
   `synthetic_action_id` derived from observed evidence?
7. **OQ7** — Does the Indigenous co-ownership rule (§5) require a separate
   `AkuOkuExecutedAgainstPolicyIncident` subclass, or is co_owner enough?
   Subclass is cleaner; co_owner avoids class proliferation.
