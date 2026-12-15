# WQ-UNI-214 — LGPD DPO/Encarregado Contact Surface
## Structural Design: DPO declaration, public contact publication contract, and LGPD-event routing to DPO role

Authority: context/governance/
Depends on:
  context/governance/role_to_human_escalation_contract.md (WQ-UNI-197 — escalation contract, binding registry)
  context/governance/role_identity_authority.md (WQ-UNI-179 — role resolution via role_descriptions.md)
  context/governance/lgpd_article_18_rights_workflow_contract.md (WQ-UNI-212 — Art-18 event types)
  context/governance/consequence_ownership_contract.md (WQ-UNI-176 — consequence_owner stamps)
  context/governance/surface_registry_enforcement.md (WQ-159 — surface registry governance)
  context/governance/system_design_invariants.md (Invariants 1–5)
Coordinates with:
  WQ-UNI-192 (governed registry entry authorization — DPO record is a registry entry)
  WQ-UNI-197 §10 (reserves DPO routing as additive layering)
  WQ-BRA-004 (breach notification — ANPD evidence package)
Date: 2026-04-16

---

## Governing Rule

> **OBEXGATE maintains a governed DPO registry entry per LGPD Art. 41 and
> asserts the public-contact publication bound to it. OBEXGATE routes LGPD
> event classes (Art-18 rights requests, breach notifications, RIPD authority,
> ANPD inquiries) to the registered DPO via the WQ-UNI-197 escalation
> surface. DPO-unreachable is a Tier-1 LGPD violation and is audited as
> such. OBEXGATE does NOT publish the contact itself — the customer publishes;
> OBEXGATE asserts the bound record.**

> **Hard lines — OBEXGATE never crosses these:**
> - OBEXGATE never publishes a DPO contact publicly — publication is the customer's obligation.
> - OBEXGATE never receives or processes DPO communications directly — it routes triggers to the DPO role.
> - OBEXGATE never substitutes the DPO record for a legal opinion — the record is factual, not advisory.
> - OBEXGATE never silently drops a DPO-routed event — DPO-unreachable is a construction failure.

---

## Purpose

LGPD Art. 41 requires every controller to designate an Encarregado (DPO equivalent)
with published contact details. This contract defines:

1. The **DPO registry entry schema** (Art. 41 compliance: name, contact, scope).
2. The **public contact publication contract** — customer publishes; OBEXGATE asserts the bound record.
3. **Routing rules** — which event types route to the DPO role via WQ-UNI-197.
4. **DPO-as-role integration** with WQ-UNI-179 (role layer) and WQ-UNI-197 (escalation surface).
5. The **Engineering handoff packet** for the implementation.

This contract layers ADDITIVELY over WQ-UNI-197. It does not modify the
EscalationTriggerEvent schema, the binding file shape, or the two-signal
separation. DPO routing uses the same `event_class` derivation with a
DPO-specific suffix, and adds LGPD-unique fields to the causal_context.

---

## 1. DPO Registry Entry Schema — `DpoRecord`

### 1.1 Placement decision

`DpoRecord` is defined **inline in this contract** for the same rationale as
`EscalationTriggerEvent` in WQ-UNI-197 §1.1: it is operationally coupled to
this contract's validation and failure modes. If a second consumer emerges,
a future ticket may lift it to `context/schemas/`.

### 1.2 Schema definition

```
DpoRecord (frozen dataclass; constructed from registry entry; immutable)

  dpo_id               str                    # unique per DPO designation; UUID4 string
  full_name            str                    # Art. 41 required: name of Encarregado
  contact_email        str                    # Art. 41 required: direct contact address
  contact_phone        str | None             # optional; Art. 41 does not require phone
  scope                str                    # Art. 41 required: processing activities scope description
  designation_date     str (ISO8601, UTC)     # when the DPO was designated
  designation_basis    str                    # legal basis for designation (e.g. "LGPD Art. 41")
  controller_name      str                    # Art. 41 required: name of the controller
  controller_jurisdiction str                 # jurisdiction of the controller (e.g. "Brazil", "BR")
  registry_entry_ref   str                    # reference to the governed registry entry (WQ-UNI-192)
  asserted_public_url  str | None             # URL where customer publishes DPO contact publicly
  asserted_publication_date str | None        # when the customer declared publication
  last_verified_at     str (ISO8601, UTC)     # last OBEXGATE verification timestamp
  trace_id             str                    # runtime trace identifier at registration
```

All fields are REQUIRED except `contact_phone`, `asserted_public_url`, and
`asserted_publication_date`. Null/empty on any required field (except the
three optional ones) is a construction failure. `contact_email` is validated
as a syntactically valid email format at construction — not at delivery.

### 1.3 Art. 41 field requirements

| Art. 41 Requirement | DpoRecord Field |
|---|---|
| Name of Encarregado | `full_name` |
| Contact address | `contact_email` (+ `contact_phone` optional) |
| Scope of processing activities | `scope` |
| Controller identification | `controller_name`, `controller_jurisdiction` |

### 1.4 Registry location

```
config/customer_bindings/dpo_record.yaml
```

- File-based YAML, customer-owned content. Same location discipline as
  `operator_role_bindings.yaml` (WQ-UNI-197 §2.2).
- Loaded at module import by the DPO registry module. Process restart
  required to pick up changes.
- Absence of the file → construction failure at module import. Fail-closed
  per system_design_invariants.md Invariant 3.
- WQ-UNI-192 (governed registry entry authorization) governs the mutation
  audibility of this file — every change to `dpo_record.yaml` emits a
  `dpo_record_mutated` event to ImmutableEventLog.

---

## 2. Public Contact Publication Contract

### 2.1 Boundary definition

| What OBEXGATE does | What CUSTOMER does |
|---|---|
| Stores `asserted_public_url` from the DpoRecord | Publishes DPO contact details at a publicly accessible URL |
| Verifies the URL is reachable and returns content (outbound HTTP GET) | Maintains the published page with accurate Art. 41 details |
| Records `asserted_publication_date` from customer attestation | Attests the publication date at registration |
| Records verification results to ImmutableEventLog | Updates OBEXGATE when the published contact changes |

**OBEXGATE asserts the bound record — it does not publish it.**

### 2.2 Verification contract

At DPO registration and on a configurable periodic interval (default: 30 days),
OBEXGATE performs:

```
1. HTTP GET to asserted_public_url (with a 10-second timeout).
2. If HTTP 200: record verification_success event.
3. If HTTP non-200 or timeout: record verification_failed event with
   the HTTP status or timeout reason.
4. OBEXGATE does NOT cache the page content — it only verifies reachability.
```

Verification does NOT check content accuracy — that is the customer's
attestation obligation. OBEXGATE verifies the URL is alive.

### 2.3 Publication assertion events

```
event_type:  "dpo_public_contact_verified"
payload:
  dpo_id:               <str>
  asserted_public_url:   <str>
  verified_at:           <ISO8601 UTC>
  http_status:          int | None           # None if unreachable
  response_time_ms:     int | None
```

```
event_type:  "dpo_public_contact_verification_failed"
payload:
  dpo_id:               <str>
  asserted_public_url:   <str>
  failed_at:             <ISO8601 UTC>
  failure_reason:       str                   # "http_error" | "timeout" | "dns_failure"
  http_status:          int | None
  detail:               str                   # e.g. "HTTP 404 from upstream server"
```

A `verification_failed` event is a governance observation, not an enforcement
trigger. The customer's obligation to maintain publication is not discharged
by OBEXGATE missing a check.

### 2.4 What OBEXGATE stores vs. what the customer stores

| Data | Owner | Location |
|---|---|---|
| Full DpoRecord | CUSTOMER (content); OBEXGATE (storage + verification) | `config/customer_bindings/dpo_record.yaml` |
| The asserted_public_url URL | CUSTOMER | Same yaml |
| The published page content | CUSTOMER | External — OBEXGATE does not store it |
| Verification result | OBEXGATE | ImmutableEventLog |
| Publication date attestation | CUSTOMER | Same yaml |

---

## 3. Routing Rules — LGPD Event Classes That Route to DPO

### 3.1 DPO-routable event classes

The following OBEXGATE event types generate escalation triggers routed to the
DPO role. Each maps to an `event_class` derived per WQ-UNI-197 §1.3 with a
`:dpo` suffix:

| OBEXGATE Event | event_class format | Routed to DPO via | Rationale |
|---|---|---|---|
| Article 18 rights request intake (any right_id) | `LGPD-ART18:{right_id}:dpo` | WQ-UNI-197 escalation | Art. 41 — DPO is contact for all LGPD data subject rights |
| Breach notification required | `LGPD-BREACH:{severity}:dpo` | WQ-UNI-197 escalation | Art. 48 — DPO must be notified of incidents; ANPD notification also routes here |
| RIPD authority inquiry | `LGPD-RIPD:{severity}:dpo` | WQ-UNI-197 escalation | RIPD = Regulatory Impact Assessment; DPO is authority contact |
| ANPD inquiry or regulatory contact | `LGPD-ANPD:{severity}:dpo` | WQ-UNI-197 escalation | ANPD may contact controller via DPO |
| DPO verification failed (Tier-1) | `LGPD-DPO-REACH:{severity}:dpo` | WQ-UNI-197 escalation | DPO unreachable = LGPD violation; always critical/high |

### 3.2 event_class derivation for DPO routing

```
event_class := f"LGPD-{source}:{severity}:dpo"
```

- Lowercase, colon-separated.
- Example: `"LGPD-ART18:ART18_ACCESS:dpo"`, `"LGPD-BREACH:critical:dpo"`.
- The `:dpo` suffix is the DPO routing marker — it signals that this trigger
  must be delivered to the DPO role, not just any operator role.
- The DPO binding in `operator_role_bindings.yaml` uses this full event_class.

### 3.3 DPO binding registration (customer-side)

In `config/customer_bindings/operator_role_bindings.yaml`, the customer
registers:

```yaml
operator_role_bindings:
  - event_class:    "LGPD-ART18:ART18_ACCESS:dpo"
    operator_role:  "Encarregado"
    basis:           "LGPD Art. 41 — Encarregado designation"
  - event_class:    "LGPD-BREACH:critical:dpo"
    operator_role:  "Encarregado"
    basis:           "LGPD Art. 48 — Breach notification obligation"
  - event_class:    "LGPD-BREACH:high:dpo"
    operator_role:  "Encarregado"
    basis:           "LGPD Art. 48 — Breach notification obligation"
  - event_class:    "LGPD-RIPD:high:dpo"
    operator_role:  "Encarregado"
    basis:           "RIPD regulatory contact requirement"
  - event_class:    "LGPD-ANPD:high:dpo"
    operator_role:  "Encarregado"
    basis:           "ANPD inquiry channel designation"
  - event_class:    "LGPD-DPO-REACH:critical:dpo"
    operator_role:  "Encarregado"
    basis:           "LGPD compliance — DPO must be reachable"
```

- `operator_role: "Encarregado"` must be present in `role_descriptions.md`
  (WQ-UNI-179). This is the only case in WQ-UNI-214 where OBEXGATE validates
  the customer-supplied operator_role against role_descriptions.md (unlike
  WQ-UNI-197 §2.1 where validation is not performed).
- Rationale: DPO is a legally defined role; the name "Encarregado" is not
  arbitrary — it must map to the LGPD-specific role in the role registry.

### 3.4 DPO-as-role integration with WQ-UNI-179

The role `Encarregado` (or its locale-specific equivalent) must be declared in
`knowledge/wiki/raw/role_descriptions.md` with at minimum:

```
role: Encarregado
aka: DPO (LGPD Art. 41)
scope: LGPD compliance — data subject rights, breach notification,
       ANPD inquiries, RIPD authority, regulatory liaison
jurisdiction: Brazil
```

WQ-UNI-214's Engineering pass does NOT modify role_descriptions.md — that is
a WQ-UNI-179 maintenance action. If `Encarregado` is not in the registry at
the time of implementation, Engineering raises a `ROLE_NOT_DECLARED` error
and the system does not start.

### 3.5 Integration with WQ-UNI-197 escalation surface

WQ-UNI-214 routes DPO-bound events through the WQ-UNI-197 escalation surface
with no modifications to that contract. Specifically:

1. The emitting module constructs an `EscalationTriggerEvent` with
   `event_class` = `"LGPD-{source}:{severity}:dpo"` per §3.2.
2. The `resolved_operator_role` is resolved via WQ-UNI-197 §2.4 binding lookup.
3. The trigger is emitted via `emit_escalation_trigger()` from the
   role_to_human_escalation module.
4. SEND-PROOF and ACKNOWLEDGEMENT follow WQ-UNI-197 §3.

**No schema change to EscalationTriggerEvent.** The `:dpo` suffix in the
`event_class` is the routing signal. If a future DPO-specific field is needed,
WQ-UNI-214 files an additive amendment to WQ-UNI-197 §1.2.

### 3.6 DPO-unreachable: Tier-1 LGPD violation

When `emit_escalation_trigger()` raises `UnresolvableOperatorRoleError` for a
DPO-bound event_class, this is a **Tier-1 LGPD violation**:

```
event_type:  "dpo_unreachable_violation"
payload:
  dpo_id:               <str | None>          # None if no DPO registered
  event_class:          <str>
  violation_ref:        <str>
  control_id:           <str>
  severity:             <str>
  failure_type:         "UNRESOLVABLE_OPERATOR_ROLE"
  registered_classes:   list[str]
  detail:               <str>
  timestamp:            <ISO8601 UTC>
  logged_to_immutable:  bool                   # always True — audit required
```

- This event is emitted in addition to the `escalation_trigger_unresolvable`
  event from WQ-UNI-197 §4.4.
- The conjunction of both events proves: "OBEXGATE attempted escalation to
  the DPO and the binding was missing."
- `dpo_unreachable_violation` is classified as a Tier-1 event in the LGPD
  consequence taxonomy (WQ-UNI-176, consequence_owner: `Encarregado`).
- OBEXGATE does NOT remediate the missing binding — that is the customer's
  obligation upon receiving the violation event.

---

## 4. DpoRecord Causal Context in EscalationTriggerEvent

For DPO-routed events, the `causal_context` field of `EscalationTriggerEvent`
adds the following DPO-specific fields (additive; non-null for DPO events):

```
causal_context (DPO extension):
  dpo_id:               str                    # from DpoRecord.dpo_id
  dpo_contact_email:    str                    # from DpoRecord.contact_email
  dpo_scope:            str                    # from DpoRecord.scope
  dpo_asserted_url:     str | None             # from DpoRecord.asserted_public_url
  event_source:         str                    # e.g. "LGPD-ART18", "LGPD-BREACH"
  lgpd_right_id:        str | None             # right_id if Art-18 event; else None
  regulatory_body:      str | None             # "ANPD" | "RIPD" | None
```

This data is stamped at emission time from the loaded `DpoRecord`. If no
`DpoRecord` is loaded, these fields are absent from `causal_context` (the
`dpo_unreachable_violation` event fires instead).

---

## 5. Engineering Handoff Packet

```yaml
signal: implementation
ticket_ref: WQ-UNI-214-ENG
primary_owner: Engineering
supporting_roles:
  - QA Tester
  - Runtime Truth Keeper
feature_lock_status: exempt (LGPD compliance — regulatory obligation)

task_goal: >
  Implement the DPO/Encarregado contact surface as an additive module in
  runtime/compliance/lgpd/. Implement DpoRecord (frozen dataclass), the DPO
  registry loader, the public-URL verification hook, the DPO-routing emission
  helpers for LGPD event classes, and ImmutableEventLog emission for all new
  event types. Do NOT modify WQ-UNI-197 role_to_human_escalation.py — call
  emit_escalation_trigger() from the new module. Do NOT implement transport
  (WQ-UNI-201). Emit verification and violation events to the log only.

inputs:
  - context/governance/WQ-UNI-214_lgpd_dpo_contact.md  (this spec — canonical)
  - context/governance/role_to_human_escalation_contract.md  (WQ-UNI-197 — reuse emit_escalation_trigger)
  - context/governance/lgpd_article_18_rights_workflow_contract.md  (WQ-UNI-212 — right_ids for Art-18)
  - context/governance/role_identity_authority.md  (WQ-UNI-179 — Encarregado must be in role_descriptions.md)
  - context/governance/consequence_ownership_contract.md  (WQ-UNI-176 — Tier-1 classification)
  - context/governance/system_design_invariants.md  (Invariants 1–5)
  - runtime/compliance/invariant/role_to_human_escalation.py  (WQ-UNI-197 — read-only import)
  - runtime/state/immutable_event_log.py  (append_event API + EventType enum — extend additively)
  - runtime/compliance/lgpd/article_18_workflow.py  (WQ-UNI-212 — right_ids enum; read-only)

files_to_create:
  - runtime/compliance/lgpd/__init__.py  (package marker; re-export from article_18_workflow if present)
  - runtime/compliance/lgpd/dpo_contact.py
      contents:
        - DpoRecord (frozen dataclass, per §1.2)
        - _load_dpo_record() -> DpoRecord | None  (file loader; None if absent; fail-closed on malformed yaml)
        - _validate_email_format(email: str) -> bool  (syntactic check; no DNS lookup)
        - _verify_public_url(url: str, timeout_s: int = 10) -> VerificationResult
        - verify_dpo_public_contact(dpo_record: DpoRecord) -> VerificationResult
        - _derive_dpo_event_class(source: str, severity: str) -> str  (per §3.2)
        - emit_dpo_escalation_trigger(
              source: str,
              severity: str,
              violation_ref: str,
              control_id: str,
              causal_context: dict,
              enforcement_decision_id: str,
              trace_id: str,
              turn_number: int,
              event_log: ImmutableEventLog,
              right_id: str | None = None,
              regulatory_body: str | None = None,
            ) -> EscalationTriggerEvent
          Calls emit_escalation_trigger() from role_to_human_escalation.py.
          Augments causal_context with DPO extension per §4.
        - record_dpo_unreachable_violation(...) -> None  (emits dpo_unreachable_violation event)
  - config/customer_bindings/dpo_record.yaml  (template/empty shell; real content is customer-supplied)

files_to_modify_additively:
  - runtime/state/immutable_event_log.py — extend EventType enum:
      dpo_public_contact_verified = "dpo_public_contact_verified"
      dpo_public_contact_verification_failed = "dpo_public_contact_verification_failed"
      dpo_unreachable_violation = "dpo_unreachable_violation"
    Update EventType.category() to classify these under "compliance" category.
    Do NOT touch any existing enum values.
  - runtime/compliance/lgpd/__init__.py — if article_18_workflow.py exists (WQ-UNI-212), re-export its types alongside dpo_contact types.

files_NOT_to_modify:
  - runtime/compliance/invariant/role_to_human_escalation.py  (WQ-UNI-197; do not change)
  - runtime/compliance/invariant/enforcement_gate.py  (do not change)
  - runtime/compliance/lgpd/article_18_workflow.py  (WQ-UNI-212; do not change if it exists)
  - knowledge/wiki/raw/role_descriptions.md  (WQ-UNI-179 territory; read-only)

typed_failures:
  - name:             DpoRecordConstructionError
    base_class:       ValueError
    raised_when:       required field null/empty at DpoRecord construction
    attributes:       [field_name, detail]
    module_path:      runtime/compliance/lgpd/dpo_contact.py

  - name:             DpoUnreachableError
    base_class:       RuntimeError
    raised_when:      UnresolvableOperatorRoleError for a DPO-bound event_class
    attributes:       [event_class, violation_ref, control_id, severity, registered_classes, detail]
    module_path:      runtime/compliance/lgpd/dpo_contact.py
    note:             This is a wrapper around UnresolvableOperatorRoleError that adds DPO context
                       and fires the dpo_unreachable_violation event. emit_escalation_trigger still
                       raises UnresolvableOperatorRoleError per WQ-UNI-197 §4.3.

  - name:             RoleNotDeclaredError
    base_class:       RuntimeError
    raised_when:      "Encarregado" operator_role is not in role_descriptions.md at module import
    attributes:       [role_name, canonical_path]
    module_path:      runtime/compliance/lgpd/dpo_contact.py

constraints_hard:
  - MUST NOT modify role_to_human_escalation.py — call emit_escalation_trigger() as-is.
  - MUST NOT validate operator_role against role_descriptions.md for non-DPO bindings (WQ-UNI-197 §2.1).
    MUST validate "Encarregado" specifically because DPO is a legally defined role.
  - MUST NOT make HTTP POST or send data to asserted_public_url — GET verification only.
  - MUST NOT store page content from asserted_public_url — reachability check only.
  - MUST NOT cache verification results between intervals — fresh check each time.
  - MUST emit dpo_unreachable_violation in addition to escalation_trigger_unresolvable when DPO binding missing.
  - MUST NOT default, wildcard-match, or fallback on missing DPO binding — fail per §3.6.
  - MUST NOT emit DPO-routed events without a loaded DpoRecord (fail-closed on absent record).
  - MUST record verification_failed as a governance observation, not an enforcement trigger.
  - MUST use the existing role_resolver from runtime/admissibility/role_resolver.py for Encarregado validation.
  - MUST apply frozen-dataclass discipline to DpoRecord (same as EscalationTriggerEvent).

constraints_soft (prefer but not blocking):
  - Prefer yaml.safe_load for dpo_record.yaml parsing; reject yaml.load outright.
  - Prefer pure functions for _derive_dpo_event_class and _validate_email_format for testability.
  - Prefer httpx or requests for URL verification (with explicit timeout; no hanging).
  - Prefer configurable verification interval (default 30 days) rather than hard-coded.

test_acceptance_shape:
  test_file: tests/test_wq_uni_214_lgpd_dpo_contact.py
  policy: real-log; use a tmpdir-scoped ImmutableEventLog; real yaml files in tmpdir;
          real httpx or requests mock for URL verification tests.

  required_tests:
    dpo_record_construction:
      - DpoRecord construction with complete required field set succeeds and is frozen.
      - DpoRecord construction rejects null/empty on required fields (full_name, contact_email, scope, etc.).
      - DpoRecord.contact_email syntactic format validation rejects invalid formats.
      - DpoRecord with optional fields None succeeds.
      - DpoRecord.trace_id is set from runtime trace context at construction.

    dpo_registry_loader:
      - Valid dpo_record.yaml with all required fields loads successfully.
      - Missing yaml file at module import → DpoRecordConstructionError (fail-closed).
      - Malformed yaml → DpoRecordConstructionError.
      - "Encarregado" absent from role_descriptions.md → RoleNotDeclaredError at module import.

    event_class_derivation:
      - _derive_dpo_event_class("ART18", "critical") == "LGPD-ART18:critical:dpo".
      - _derive_dpo_event_class("BREACH", "high") == "LGPD-BREACH:high:dpo".
      - _derive_dpo_event_class("ANPD", "critical") == "LGPD-ANPD:critical:dpo".
      - event_class format matches WQ-UNI-197 §1.3 derivation rule (lowercase, colon-separated).

    dpo_escalation_happy_path:
      - Given a registered DpoRecord and a registered DPO event_class binding,
        emit_dpo_escalation_trigger() returns an EscalationTriggerEvent with
        resolved_operator_role = "Encarregado".
      - causal_context includes DPO extension fields (§4) correctly stamped.
      - ImmutableEventLog receives escalation_trigger_sent event.

    dpo_unreachable:
      - Given a registered DpoRecord but an unregistered DPO event_class,
        emit_dpo_escalation_trigger() raises DpoUnreachableError (wrapper around
        UnresolvableOperatorRoleError).
      - ImmutableEventLog receives BOTH escalation_trigger_unresolvable (WQ-UNI-197 §4.4)
        AND dpo_unreachable_violation (§3.6) events.
      - Both events share the same event_id linkage via violation_ref.

    dpo_not_registered:
      - Given no dpo_record.yaml, any DPO-routed event emission raises
        DpoRecordConstructionError before emit_escalation_trigger is called.
      - ImmutableEventLog receives dpo_unreachable_violation with dpo_id = None.

    public_url_verification:
      - verify_dpo_public_contact() with reachable URL returns VerificationResult
        with status="success", http_status=200.
      - verify_dpo_public_contact() with unreachable URL returns VerificationResult
        with status="failed", failure_reason="http_error" or "timeout".
      - ImmutableEventLog receives dpo_public_contact_verified or
        dpo_public_contact_verification_failed accordingly.

    role_layer_integration:
      - "Encarregado" is validated against role_descriptions.md at module import.
      - A customer-provided non-DPO operator_role (e.g. "DataGovernanceLead")
        in a non-DPO binding is NOT validated against role_descriptions.md
        (WQ-UNI-197 §2.1 discipline; asserted by a negative test).

    audit_trail_completeness:
      - Every DPO-related event type (§2.3, §3.6) produces exactly one
        ImmutableEventLog entry.
      - No silent paths — every emission path produces an auditable event.

  coverage_target: 100% line + branch for dpo_contact.py.
  deterministic_replay: all tests MUST use injected now_fn and trace_id_fn.
  No existing test has regressed.

stop_condition:
  - dpo_contact.py exists and exports: DpoRecord, DpoRecordConstructionError,
    DpoUnreachableError, RoleNotDeclaredError, emit_dpo_escalation_trigger,
    verify_dpo_public_contact.
  - dpo_record.yaml exists as a valid empty-or-template file.
  - immutable_event_log.py EventType enum has three new values; category()
    classifies them under "compliance".
  - All required_tests above pass on real log.
  - 100% line + branch coverage on dpo_contact.py.
  - No file outside the additive set in files_to_create / files_to_modify_additively
    has been touched.
  - WQ-UNI-197 emit_escalation_trigger() is called, not re-implemented.

handoff_to: QA Tester (per lifecycle: Engineering → QA → Runtime Truth Keeper → Product Steward)

interface_stability_guarantee: >
  The DpoRecord field set, the three ImmutableEventLog event types for DPO,
  the event_class derivation rule with :dpo suffix, the causal_context DPO
  extension, the public-URL verification semantics (GET-only, no content
  storage), and the binding file shape are stable. Engineering may choose
  internal helper details and the verification HTTP client implementation.
  No further WQ-UNI-214 contract revisions will ship once the Engineering
  pass is in flight.

---

## 6. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-197 (`role_to_human_escalation_contract.md`) | Emits EscalationTriggerEvent via emit_escalation_trigger(); DPO routing is additive layering with :dpo suffix; no schema change. |
| WQ-UNI-179 (`role_identity_authority.md`) | "Encarregado" operator_role validated against role_descriptions.md at import; role resolution via shared resolver. |
| WQ-UNI-212 (`lgpd_article_18_rights_workflow_contract.md`) | Art-18 right_ids used as event_class segment; article_18_workflow.py consumed read-only for right_id enum. |
| WQ-UNI-176 (`consequence_ownership_contract.md`) | dpo_unreachable_violation carries Tier-1 classification; consequence_owner = "Encarregado". |
| WQ-UNI-192 (governed registry entry) | DpoRecord is a governed registry entry; WQ-UNI-192 mutation-audit applies. |
| WQ-BRA-004 (`anpd_package_schema.py`) | Breach notification routes to DPO; evidence pack assembly coordinates with DPO record. |
| WQ-UNI-201 (escalation transport — placeholder) | Will specify transport for escalation_trigger_sent; must consume EscalationTriggerEvent as-is. |

---

## 7. Relationship to System-Wide Design Invariants

| Invariant | How this contract conforms |
|---|---|
| 1 (Null Is a Construction Failure) | DpoRecord requires all required fields; missing record → DpoRecordConstructionError at import. |
| 2 (No Silent Defaults) | No default DPO binding; absent dpo_record.yaml → fail-closed at import. |
| 3 (Detection Failure Is Fail-Closed) | Missing DPO binding → UnresolvableOperatorRoleError → dpo_unreachable_violation; DPO-unreachable is never silently logged. |
| 4 (Every Mutation Is Audited) | All three new event types (§2.3, §3.6) emit to ImmutableEventLog; dpo_record.yaml mutation governed by WQ-UNI-192. |
| 5 (No Parallel Resolution Logic) | Reuses emit_escalation_trigger() from role_to_human_escalation.py; no parallel escalation path. |

---

## 8. What This Document Does NOT Do

- Does NOT modify WQ-UNI-197 — additive layering only.
- Does NOT define transport (WQ-UNI-201) — events are emitted to ImmutableEventLog only.
- Does NOT implement the ANPD breach notification submission mechanism (WQ-BRA-004).
- Does NOT modify role_descriptions.md — "Encarregado" declaration is a separate WQ-UNI-179 action.
- Does NOT implement a periodic verification scheduler — the verification hook is
  designed to be called by an external scheduler; the scheduler itself is out of scope.
- Does NOT handle DPO contact changes mid-process — a new DPO designation requires
  a new dpo_record.yaml and process restart.

---

## 9. Authority

This document is the canonical definition for WQ-UNI-214.

Architect owns the field list, the event_class derivation with :dpo suffix,
the public-URL verification contract, the routing rules, the DPO-unreachable
violation semantics, and the additive layering discipline over WQ-UNI-197.

Engineering implements §5. May choose internal helper details. May not alter
interface surfaces listed in §5's `interface_stability_guarantee`.

QA Tester validates per §5's test_acceptance_shape.

Runtime Truth Keeper verifies no silent-default path, no re-implementation of
emit_escalation_trigger(), and no modification of WQ-UNI-197.

Product Steward closes on lifecycle completion.

---

## 10. Blocking Questions for Product Steward

1. **Role declaration for "Encarregado".** WQ-UNI-214 requires "Encarregado"
   to be in role_descriptions.md (WQ-UNI-179) before the module can start.
   This is a cross-ticket dependency that must be resolved before or alongside
   the Engineering pass. Recommend: file a WQ-UNI-179 maintenance request
   to add "Encarregado" to role_descriptions.md.

2. **Periodic verification scheduler.** §2.2 describes a verification hook
   that should run on a configurable interval. The scheduler itself is not
   in scope for WQ-UNI-214 — recommend a separate follow-up ticket for the
   verification scheduler.

3. **WQ-UNI-192 mutation-audit integration.** The dpo_record.yaml is a
   governed registry entry per WQ-UNI-192. Confirm that WQ-UNI-192's
   ImmutableEventLog mutation audit applies to this file — if not, WQ-UNI-214
   may need to emit `dpo_record_mutated` as a separate event type. Recommend:
   coordinate with WQ-UNI-192 owner to confirm.

Non-blocking follow-ups flagged for later tickets:

1. **DPO contact change mid-process.** If the DPO contact changes after a
   process is running, the new contact does not take effect until restart.
   A future ticket could add an API-level reload mechanism.

2. **Multi-jurisdiction DPO.** LGPD requires one DPO per controller; if a
   customer has multiple controllers with separate DPOs, the dpo_record.yaml
   supports multiple entries via a `dpo_entries: []` list. Engineering
   implementor should design the list-of-records shape from the start.

---

*WQ-UNI-214 — Architectural Design — 2026-04-16*
