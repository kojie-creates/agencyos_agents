# EVF Human Role and Accountability Mapping
# WQ-UNI-3377 — EVF v2 Human Accountability Layer

Authority: context/governance/
Status: Canonical design record — sibling to evf_prism_pipeline_contract.md
fm_id: FM-046
Lane: architecture_to_engineering
Section 4.5 variant: Lane B doc-deliverable
Created: 2026-05-13

References (read before extending — do not duplicate concepts defined there):
- context/governance/role_identity_authority.md         (WQ-UNI-179 — role identity resolution)
- context/governance/role_to_human_escalation_contract.md (WQ-UNI-197 — decision class enum, escalation, operator-role binding)
- context/governance/authority_legitimacy_contract.md   (WQ-165 — authority_basis enum, provenance chain, AuthorityLegitimacyPacket)
- context/governance/witness_pattern.md                  (Witness tetrad: Deed → Witness → Testimony → Arbiter)
- context/governance/agent_definition_schema.md          (agent identity vs human identity boundary)
- context/governance/evf_prism_pipeline_contract.md      (WQ-UNI-338 — EVFSubmission + EVFDiagnosticSummary schemas)

---

## Governing Rule

> **EVF inventory captures both *what systems are governed* AND *which named human
> is structurally accountable for each material evidence item and each decision
> class attached to those systems*. Information Provider and Accountable Decision
> Maker are distinct entities. Unknown or unassigned accountability is an
> explicit risk signal, never a silent default. Same-person Provider and Decision
> Maker is permitted only with explicit authorization, never as implicit collapse.
> Witness Deed records carry `actor` and `authority_basis` wherever a human
> accountability decision is material. Boundary preservation: this contract
> defines accountability inventory; it does NOT define escalation transport
> (WQ-UNI-197), legitimacy adjudication (WQ-165), or AI usage activity
> inventory (WQ-UNI-3378), authority registries (WQ-UNI-3379), reviewer
> calibration (WQ-UNI-3375), or guardrails knowledge (WQ-UNI-3380).**

---

## 1. Purpose

`evf_prism_pipeline_contract.md` defines EVFSubmission as a 74-field v2 Niti
Logic instrument over systems-under-governance. That contract is silent on the
human accountability layer: for each material evidence item and each decision
class entry attached to a system, *which named human supplied the information*
and *which named human owns the decision*.

This contract closes that gap. It defines:

1. The **Information Provider** entity.
2. The **Accountable Decision Maker** entity.
3. The **binding rules** that attach Provider and Decision Maker to EVF
   evidence items and decision classes.
4. The **unknown/unassigned accountability risk signal**.
5. The **same-person authorization rule** for Provider == Decision Maker.
6. The **Witness Deed extension** that records `actor` and `authority_basis`
   where human accountability is material.

This contract does NOT redefine role identity (WQ-UNI-179 owns the canonical
role resolver), authority legitimacy (WQ-165 owns provenance chain and
revocation), or the decision-class enum (WQ-UNI-197 §2.1 owns `approve |
override | risk-accept | release`). It references those upstream contracts.

---

## 2. Concepts Inherited (do not redefine)

| Concept | Origin | Use in this contract |
|---|---|---|
| Role identity resolution | `role_identity_authority.md` §3 | `role_name` fields in Provider / Decision Maker resolve against `knowledge/wiki/raw/role_descriptions.md` via the shared resolver. No parallel resolver. |
| Decision class enum | `role_to_human_escalation_contract.md` §2.1 | `decision_class ∈ {"approve", "override", "risk-accept", "release"}`. No new values added here. |
| `authority_basis` enum | `authority_legitimacy_contract.md` §2.1 | `authority_basis ∈ {"granted", "delegated", "inherited", "assumed"}`. `assumed` always fails closed. |
| Witness tetrad | `witness_pattern.md` | Canonical terms (Deed / Witness / Testimony / Arbiter). Rule 4 (naming) binding. |
| EVFSubmission shape | `evf_prism_pipeline_contract.md` §A.2 | Provider/Decision-Maker fields attach to `EVFSubmission.data` entries flagged as material. |
| EVFDiagnosticSummary | `evf_prism_pipeline_contract.md` §A.4 | Per-domain DomainDiagnostic carries accountability binding when the domain's evidence is material. |
| Provenance chain integrity | `authority_legitimacy_contract.md` §2.3 | Cited for Decision Maker authority validity. Not re-evaluated here. |

---

## 3. Information Provider Entity (AC1 — Information Provider)

### 3.1 Definition

The **Information Provider** is the named human who supplied a specific
material EVF answer or evidence item to the inventory. The Information Provider
is the source-of-truth for *the answer's substantive content*, not its
admissibility, not its decision authority, not its enforcement.

### 3.2 Schema

```
InformationProvider (frozen; bound at evidence-item submission time; immutable)

  provider_id          str        # unique identifier of the human; opaque to OBEXGATE
  role_name            str        # OBEXGATE-side role from role_descriptions.md (resolved per WQ-UNI-179)
  org_unit             str        # customer-defined organizational unit string; non-empty; not validated against role_descriptions.md
  supplied_at          str        # ISO8601 UTC; moment evidence item was submitted
  evidence_item_ref    str        # identifier of the EVF evidence item this Provider supplied
  attestation_basis    str        # non-speculative grounding (document section, system query, direct observation); rejects speculative-language pattern per WQ-UNI-176 §1.3
```

All fields REQUIRED. No nullable fields. No defaulted fields. Construction
failure discipline matches `consequence_ownership_contract.md` §1.1–§1.3
(null / empty / unresolvable / speculative → construction failure).

### 3.3 Provider is NOT

- The decision authority over the evidence item. That is the Accountable
  Decision Maker (§4).
- A reviewer or approver. Those are 3379 territory.
- The actor for a Witness Deed unless explicitly bound as such per §8.
- An AI agent. Agent identity is `agent_definition_schema.md` territory;
  Information Provider is a human-only entity. AI-assisted submissions still
  require a named human Provider.

### 3.4 Cardinality

One Information Provider per evidence item. If multiple humans contribute to
a single evidence item, the submission MUST be decomposed into multiple
evidence items, each with its own Provider. Composite or "team" Providers are
not permitted — they erode named accountability.

---

## 4. Accountable Decision Maker Entity (AC1 — Accountable Decision Maker)

### 4.1 Definition

The **Accountable Decision Maker** is the named human who owns a specific
decision class instance attached to a system or evidence item. Decision class
is one of `approve | override | risk-accept | release` per
`role_to_human_escalation_contract.md` §2.1.

### 4.2 Schema

```
AccountableDecisionMaker (frozen; bound at decision-class registration time; immutable)

  decision_maker_id     str        # unique identifier of the human; opaque to OBEXGATE
  role_name             str        # OBEXGATE-side role from role_descriptions.md (resolved per WQ-UNI-179)
  decision_class        str        # one of "approve" | "override" | "risk-accept" | "release"
  system_id             str        # identifier of the EVF system the decision attaches to
  evidence_item_ref     str | None # specific evidence item if the decision is item-scoped; None if system-scoped
  authority_basis       str        # one of "granted" | "delegated" | "inherited" (WQ-165 §2.1); "assumed" rejected per §4.5
  authority_basis_ref   str        # reference to the basis artifact (charter section, delegation record, role grant); non-speculative grounding
  bound_at              str        # ISO8601 UTC; moment binding was recorded
```

All fields REQUIRED except `evidence_item_ref` (typed `str | None`; explicit
None permitted only when the decision is system-scoped). Construction failure
discipline as §3.2.

### 4.3 Decision Class Scope

Decision class enum is sealed at the WQ-UNI-197 §2.1 values. This contract
does NOT add new decision classes. New decision classes require an additive
amendment to `role_to_human_escalation_contract.md`, not to this contract.

### 4.4 Decision Maker is NOT

- The Information Provider for the same evidence item, unless §7 same-person
  authorization is satisfied.
- The escalation operator role. Operator role is customer-side
  (`role_to_human_escalation_contract.md` §2.1) and may be a different person
  in a different scheme. The Decision Maker is the OBEXGATE-side accountable
  human; the operator role is who receives the escalation trigger.
- An AI agent. Agent identity is out of scope.

### 4.5 `authority_basis = "assumed"` rejection

Per `authority_legitimacy_contract.md` §2.1, `authority_basis = "assumed"`
always fails closed to illegitimate. AccountableDecisionMaker construction
MUST reject `authority_basis = "assumed"` at construction time with a typed
failure, not at evaluation time. This is stricter than legitimacy adjudication
because inventory itself must not record an assumed-authority decision maker.

### 4.6 Cardinality

One Accountable Decision Maker per (system_id, decision_class, evidence_item_ref)
tuple at any given moment. Successive grants supersede prior grants per
`authority_legitimacy_contract.md` §7.3 — only the current non-superseded grant
is the active Decision Maker.

---

## 5. EVF Binding Rules (AC2 — EVF evidence-item and decision-class binding)

### 5.1 Materiality Predicate

An EVF evidence item is **material** if any of the following holds:

1. It contributes to a `DomainDiagnostic.risk_signal` value of
   `"indicator_present"` or `"partial_unclear"` per
   `evf_prism_pipeline_contract.md` §A.5.
2. It is referenced by a `DomainDiagnostic.evidence_refs` entry.
3. It contributes to any `EVFDiagnosticSummary.blockers` entry.
4. It is referenced by a `recommended_tier` upgrade or downgrade decision in
   the diagnostic summary.

Materiality is determined at EVF intake finalization time, not at submission
time. The materiality predicate is pure and replayable from the
EVFSubmissionResult + EVFDiagnosticSummary pair.

### 5.2 Provider Binding Requirement

Every material evidence item MUST have an InformationProvider bound. Non-material
evidence items MAY have a Provider bound but are not required to.

### 5.3 Decision Maker Binding Requirement

For every system represented in an EVFSubmission, an AccountableDecisionMaker
MUST be bound for each decision_class that the system's deployment may invoke.
At minimum:

- `release` — always required (the human who authorizes the system to be
  used in production for the assessed scope).
- `risk-accept` — required when `EVFDiagnosticSummary.recommended_tier ∈
  {"tier_2", "tier_3"}`.
- `override` — required when the system is configured to permit gate overrides
  (configuration outside this contract).
- `approve` — required for each material evidence item flagged
  `risk_signal = "indicator_present"`.

A system that lacks a required Decision Maker binding emits the §6 risk signal
at intake finalization.

### 5.4 Binding Persistence

Provider and Decision Maker bindings persist alongside the EVFSubmission and
EVFDiagnosticSummary records. Engineering ticket (downstream) selects the
storage mechanism within `runtime/evf/` — this contract does not specify
table shape. The binding records are append-only; supersession produces a new
record per `authority_legitimacy_contract.md` §7.3.

### 5.5 Inventory Completeness Rule

An EVF assessment is **inventory-complete** when:

1. Every material evidence item has an InformationProvider binding.
2. Every (system_id, required decision_class) pair has an
   AccountableDecisionMaker binding.
3. No binding carries `authority_basis = "assumed"`.
4. No binding carries an unresolvable `role_name` per WQ-UNI-179.

Inventory-completeness is a precondition for PRISM pipeline submission. An
EVFSubmission that is not inventory-complete fails the
`POST /api/pipeline/evf-to-prism/submit` precondition check.

---

## 6. Unknown / Unassigned Accountability Risk Signal (AC3)

### 6.1 Signal name

```
UNASSIGNED_ACCOUNTABILITY = "UNASSIGNED_ACCOUNTABILITY"
```

Module-level string constant; naming follows `UNRESOLVABLE_OPERATOR_ROLE`
precedent (`role_to_human_escalation_contract.md` §4.1).

### 6.2 Emission point

The signal is emitted at EVF intake finalization, when materiality is
determined per §5.1 and the §5.5 inventory-completeness check runs.

It is NOT emitted at evidence-item submission time. Providers and Decision
Makers may be bound after the corresponding evidence item is supplied; the
inventory-completeness check is the gate.

### 6.3 Payload shape

```
UnassignedAccountabilityRecord (frozen; emitted at intake finalization)

  signal               "UNASSIGNED_ACCOUNTABILITY"
  assessment_id        str          # from EVFDiagnosticSummary
  submission_id        str          # from EVFSubmission
  missing_bindings     tuple[MissingBinding, ...]   # non-empty
  emitted_at           str          # ISO8601 UTC

MissingBinding
  kind                 "information_provider" | "accountable_decision_maker"
  evidence_item_ref    str | None   # populated for provider; populated for item-scoped decisions
  system_id            str | None   # populated for system-scoped decisions
  decision_class       str | None   # populated for decision-maker kind
  reason               str          # one of: "no_binding" | "role_unresolved" | "authority_basis_assumed" | "superseded_without_replacement"
```

### 6.4 Severity and fatality

`UNASSIGNED_ACCOUNTABILITY` is **fail-closed at inventory-completeness**.

- The EVFSubmission's `inventory_complete` flag is `False`.
- PRISM pipeline submission is rejected with
  `ERR_INVENTORY_NOT_COMPLETE` (new error code; additive to
  `evf_prism_pipeline_contract.md` §C.4).
- The signal record is appended to the ImmutableEventLog with event_type
  `unassigned_accountability` (additive; engineering ticket extends the
  EventType enum).
- Severity classification is `"high"` (matches `role_to_human_escalation_contract.md`
  §1.5 severity vocabulary).

### 6.5 No silent path

There is no path where a material evidence item or a required decision class
proceeds to PRISM evaluation without either (a) a valid binding or (b) an
`UNASSIGNED_ACCOUNTABILITY` record emitted. Silent omission is a governance
violation.

---

## 7. Same-Person Authorization Rule (AC4)

### 7.1 Default

When `InformationProvider.provider_id == AccountableDecisionMaker.decision_maker_id`
for the same evidence_item_ref, the same-person condition is detected.

By default, same-person Provider == Decision Maker is **rejected**, not
permitted as implicit collapse. The inventory-completeness check fails with
a typed `SamePersonAccountabilityError` unless §7.2 authorization is present.

### 7.2 Explicit authorization field

To permit same-person, the binding MUST carry:

```
same_person_authorization
  authorized              bool         # MUST be True; False or absent → reject
  authorizer_role_name    str          # OBEXGATE-side role authorizing the collapse; resolved per WQ-UNI-179
  authorizer_basis        str          # non-speculative grounding (charter, policy, delegation record)
  authorized_at           str          # ISO8601 UTC
  scope                   str          # one of: "this_evidence_item" | "this_decision_class_for_system" | "explicit_enumeration"
```

All fields REQUIRED when the authorization is present. The block is
**absent-by-default**; presence is the explicit signal.

### 7.3 Authorizer ≠ authorized

`authorizer_role_name` MUST NOT resolve to the same human as
`provider_id`. A person cannot self-authorize their own collapse of Provider
and Decision Maker — that would re-introduce the failure mode the rule
exists to prevent. This is a Witness Rule 3 (structural separation)
expression for the same-person authorization decision.

### 7.4 Audit trail

Same-person authorizations emit a record to the ImmutableEventLog with
event_type `same_person_accountability_authorized`. The record carries the
full `same_person_authorization` block plus `evidence_item_ref` and
`assessment_id`.

### 7.5 Revocation

Same-person authorization is subject to revocation/supersession per
`authority_legitimacy_contract.md` §7. A revoked authorization causes the
next inventory-completeness check to fail with `SamePersonAccountabilityError`
unless a replacement authorization or a distinct Decision Maker is bound.

---

## 8. Witness Deed Extension (AC5)

### 8.1 Scope

Where a Witness Deed records a human accountability decision — specifically
when the Deed corresponds to a `release | approve | override | risk-accept`
action attributed to a named human — the Deed MUST carry two additional
fields. This is an *additive extension* to the Witness tetrad, not a
modification of `witness_pattern.md`.

### 8.2 Extension fields

```
Deed (extended; additive to canonical tetrad in witness_pattern.md)

  ... (existing canonical Deed fields — unchanged)
  actor                str          # decision_maker_id of the Accountable Decision Maker; required when human accountability is material
  authority_basis      str          # one of "granted" | "delegated" | "inherited" (per WQ-165 §2.1); "assumed" rejected per §4.5
```

### 8.3 Materiality predicate for Witness extension

A Deed is **human-accountability-material** if any of:

1. The Deed records an action of decision_class ∈ `{approve, override,
   risk-accept, release}`.
2. The Deed records a state transition that requires Decision Maker binding
   per §5.3.
3. The Deed is consumed by an Arbiter check that examines accountability
   (per `witness_pattern.md` Rule 3 — structural separation).

When the predicate holds, `actor` and `authority_basis` are REQUIRED. When
the predicate does not hold, the fields MUST NOT be populated (absent, not
empty) to avoid implying accountability where none is asserted.

### 8.4 Arbiter binding

The Arbiter primitive verifying these Deeds checks:

1. `actor` resolves to a recorded AccountableDecisionMaker for the relevant
   (system_id, decision_class, evidence_item_ref) tuple at Deed emission time.
2. `authority_basis` matches the bound Decision Maker's `authority_basis` at
   that moment.
3. No `actor` value is `"assumed"`-basis.
4. Per `witness_pattern.md` Rule 3, the Arbiter is structurally separate from
   the `actor` — the actor cannot be the Arbiter of their own Deed.

### 8.5 Frozen-dataclass discipline

The Deed remains frozen at construction per `witness_pattern.md`. The extension
fields are constructed in the same Deed construction call; no post-construction
mutation.

### 8.6 No tetrad rule weakening

This extension does not weaken Witness Rules 1–4. The canonical four-rule
governance from `witness_pattern.md` continues to apply. The extension only
adds the two named fields and the materiality predicate that gates them.

---

## 9. Out-of-Scope (Non-Scope Fence)

This contract explicitly does NOT define:

| Concern | Owner ticket | Reason for exclusion |
|---|---|---|
| AI usage activity inventory (who uses AI, what they do with it) | **WQ-UNI-3378** | Separate ticket; orthogonal to human accountability for governed systems. |
| Approval/override authority registry (who CAN approve/override) | **WQ-UNI-3379** | Capability registry, distinct from accountability binding. Decision Maker entity here records who DID/DOES; 3379 records who CAN. |
| Reviewer calibration / competence currency | **WQ-UNI-3375** | Tracks whether the bound Decision Maker remains substantively competent; this contract only requires that a binding exist. |
| Guardrails knowledge tracking | **WQ-UNI-3380** | Knowledge/training state of users and reviewers. |
| Failure coverage doctrine / closure map | **WQ-UNI-3372** | Doctrine layer maps tickets to structural questions; this is one such ticket but does not author the doctrine. |
| Escalation transport (HOW triggers leave OBEXGATE) | WQ-UNI-201 | Transport mechanism. |
| DPO-specific routing | WQ-UNI-214 | DPO-specific event_class convention. |
| Operator-role binding registry | WQ-UNI-197 | Customer-side; separate from OBEXGATE-side Decision Maker. |
| Runtime data model implementation under `runtime/evf/` | Engineering ticket (downstream) | This contract specifies structure; implementation chooses storage shape. |
| Test scaffolds under `tests/failure_modes/` | QA ticket (downstream) | Validation is QA scope. |

The fence is binding: future tickets MUST NOT silently extend this contract
into the fenced territories. Each fenced ticket is its own additive contract.

---

## 10. Acceptance Criteria → Section Map

The five WQ-UNI-3377 acceptance criteria map to sections as follows:

| AC | Statement | Section |
|---|---|---|
| AC1 | Information Provider and Accountable Decision Maker are distinct entities in the schema. | §3 (Provider entity), §4 (Decision Maker entity). Distinctness enforced by §4.4 + §7. |
| AC2 | EVF intake captures Provider or Decision Maker per material evidence item and decision class. | §5 (binding rules). Materiality predicate §5.1; binding requirements §5.2, §5.3; inventory completeness §5.5. |
| AC3 | Unknown or unassigned accountability produces explicit risk signal. | §6 (UNASSIGNED_ACCOUNTABILITY signal). Payload §6.3; fail-closed §6.4; no silent path §6.5. |
| AC4 | Same-person provider and decision-maker requires explicit authorization, not implicit default. | §7 (same-person authorization). Default reject §7.1; authorization block §7.2; authorizer separation §7.3. |
| AC5 | Witness Deed records include `actor` and `authority_basis` where human accountability is material. | §8 (Witness Deed extension). Fields §8.2; materiality predicate §8.3; Arbiter binding §8.4. |

---

## 11. Authority

This document is the canonical definition for WQ-UNI-3377.

- Architect owns the Provider entity, Decision Maker entity, binding rules,
  risk signal shape, same-person authorization rule, and Witness Deed
  extension shape.
- Product Steward owns scope fencing against WQ-UNI-3378/3379/3375/3380/3372
  and gates Felix approval for any future amendments to this contract.
- Engineering implements the schema, binding storage, materiality predicate,
  inventory-completeness check, risk signal emission, same-person
  authorization enforcement, and Witness Deed extension construction — in a
  downstream Engineering ticket. No `runtime/evf/` code is specified here.
- QA Tester validates inventory-completeness, signal emission paths, and
  Witness Deed Arbiter checks — in a downstream QA ticket. No
  `tests/failure_modes/` tests are specified here.
- Runtime Truth Keeper confirms no silent-omission path, no parallel role
  resolver, no `assumed`-basis acceptance, no implicit same-person collapse.

Engineering wiring is **out of scope** for WQ-UNI-3377; this is a Lane B
doc-deliverable per §4.5 variant. Engineering, QA, and RTK lanes activate
through separate downstream tickets, not through 3377.

---

## 12. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-179 (`role_identity_authority.md`) | `role_name` in both Provider and Decision Maker resolves via shared resolver. |
| WQ-UNI-197 (`role_to_human_escalation_contract.md`) | Decision class enum and severity vocabulary inherited. |
| WQ-165 (`authority_legitimacy_contract.md`) | `authority_basis` enum and revocation/supersession semantics inherited. |
| Witness pattern (`witness_pattern.md`) | Deed extension is additive; tetrad rules preserved. |
| WQ-UNI-338 (`evf_prism_pipeline_contract.md`) | EVFSubmission + EVFDiagnosticSummary are the surface against which binding attaches. |
| `agent_definition_schema.md` | Tangential — Provider and Decision Maker are human entities; agent identity is a separate plane. |
| WQ-UNI-3378 | AI usage activity inventory; downstream ticket. |
| WQ-UNI-3379 | Approval/override authority registry; downstream ticket. |
| WQ-UNI-3375 | Reviewer calibration; downstream ticket. |
| WQ-UNI-3380 | Guardrails knowledge; downstream ticket. |
| WQ-UNI-3372 | Failure coverage doctrine; doctrine consumes this contract, this contract does not consume doctrine. |
