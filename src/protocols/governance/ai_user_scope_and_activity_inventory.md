# AI User Scope and Activity Inventory
# WQ-UNI-3378 — AI User Scope and Activity Inventory

Authority: context/governance/
Status: Canonical design record — sibling to evf_human_accountability_schema.md (WQ-UNI-3377) and evf_prism_pipeline_contract.md (WQ-UNI-338)
fm_id: FM-047
Lane: architecture_to_engineering
Section 4.5 variant: Lane B doc-deliverable
Created: 2026-05-13
Depends on: WQ-UNI-3377 (closed)

References (read before extending — do not duplicate concepts defined there):
- context/governance/evf_human_accountability_schema.md     (WQ-UNI-3377 — Information Provider / Accountable Decision Maker bindings for governed systems)
- context/governance/role_identity_authority.md             (WQ-UNI-179 — canonical role resolver against knowledge/wiki/raw/role_descriptions.md)
- context/governance/role_to_human_escalation_contract.md   (WQ-UNI-197 — decision class enum, severity vocabulary, UNRESOLVABLE_OPERATOR_ROLE precedent)
- context/governance/authority_legitimacy_contract.md       (WQ-165 — authority_basis enum, provenance chain, AuthorityLegitimacyPacket)
- context/governance/agent_definition_schema.md             (agent identity, archetype registry — Tool entity boundary)
- context/governance/witness_pattern.md                     (Witness tetrad: Deed → Witness → Testimony → Arbiter; Rule 4 naming)
- context/governance/evf_prism_pipeline_contract.md         (WQ-UNI-338 — EVF/PRISM pipeline; this contract does NOT attach to EVFSubmission)

---

## Governing Rule

> **The AI user scope and activity inventory captures *who uses which AI tool to
> perform which workflow at which risk classification*, organized
> workflow-first and tool-second. Each Activity record is a frozen observation
> of one User executing one Workflow with one or more Tools at one moment in
> time, carrying an immutable witness observation snapshot of the User's
> calibration state and authority basis at that moment. IAM/SSO identifiers
> are present where available and explicitly null with a typed reason where
> absent — never a silent default. Risk classification per Workflow is
> mandatory and sealed to a four-value enum. Unknown IAM binding, unclassified
> workflow, and unresolvable workflow owner are explicit risk signals that
> fail closed at inventory-completeness. Boundary preservation: this contract
> defines AI usage activity inventory; it does NOT define authority/capability
> registry (WQ-UNI-3379), reviewer calibration currency (WQ-UNI-3375),
> guardrails knowledge (WQ-UNI-3380), failure coverage doctrine (WQ-UNI-3372),
> decision class enum (WQ-UNI-197), authority_basis enum (WQ-165), or
> Provider / Decision Maker bindings on governed systems (WQ-UNI-3377).**

---

## 1. Purpose

`evf_human_accountability_schema.md` (WQ-UNI-3377) defines the human
accountability layer for *governed systems* — Information Provider and
Accountable Decision Maker bindings against EVF evidence items and
decision classes. That contract is silent on a separate inventory plane:
*humans using AI tools to perform workflows*, regardless of whether those
workflows are themselves subject to EVF governance.

This contract opens that plane. It defines:

1. The **Workflow** entity — the unit of organized AI usage; each workflow
   bundles one or more tools under a named owner with a mandatory risk
   classification.
2. The **Tool** entity — the AI surface used inside a workflow; may be an
   OBEXGATE-registered agent (referenced via `agent_definition_schema.md`)
   or a non-agent surface (LLM API, third-party SaaS feature).
3. The **User** entity — the named human performing the workflow; carries
   the IAM/SSO identifier where available and an explicit unresolved-reason
   enum where not.
4. The **Activity** record — the frozen observation that User U performed
   Workflow W using Tool set T at moment M, with an embedded witness
   observation snapshot.
5. The **Risk Classification** enum — sealed four-value taxonomy.
6. The **Query Interface Contract** — the minimum query surface inventory
   must expose, independent of storage shape.
7. The **Risk Signals** — `UNKNOWN_IAM_BINDING`, `UNCLASSIFIED_WORKFLOW`,
   `UNRESOLVABLE_WORKFLOW_OWNER` — fail-closed at inventory-completeness.

This contract does NOT redefine role identity (WQ-UNI-179), authority basis
(WQ-165), decision class (WQ-UNI-197), Provider / Decision Maker entities
(WQ-UNI-3377), agent identity (`agent_definition_schema.md`), or the Witness
tetrad (`witness_pattern.md`). It references those upstream contracts.

This contract is **orthogonal** to EVF assessment. An Activity may occur
inside a workflow that has no corresponding EVF assessment; an EVF-assessed
system may be touched by many workflows across many users. The two planes
intersect only through optional cross-references in §5.5 and §11.

---

## 2. Concepts Inherited (do not redefine)

| Concept | Origin | Use in this contract |
|---|---|---|
| Role identity resolution | `role_identity_authority.md` §3 | `role_name` and `owner_role_name` fields resolve against `knowledge/wiki/raw/role_descriptions.md` via the shared resolver. No parallel resolver. |
| `authority_basis` enum | `authority_legitimacy_contract.md` §2.1 | `authority_basis ∈ {"granted", "delegated", "inherited", "assumed"}`. `assumed` always fails closed; rejected at observation-snapshot construction. |
| Witness tetrad | `witness_pattern.md` | Canonical terms (Deed / Witness / Testimony / Arbiter). Rule 4 (naming) binding. Each Activity record is a Deed; the witness observation snapshot is Testimony; an Arbiter examines it under §6.5. |
| Decision class enum | `role_to_human_escalation_contract.md` §2.1 | Referenced when an Activity's Workflow corresponds to a decision class on a governed system; never re-enumerated here. |
| Signal naming convention | `role_to_human_escalation_contract.md` §4.1 (`UNRESOLVABLE_OPERATOR_ROLE` precedent) | This contract's signals follow the same UPPER_SNAKE_CASE module-constant pattern. |
| Information Provider / Accountable Decision Maker | `evf_human_accountability_schema.md` §3, §4 | A User in this contract MAY also be a Provider or Decision Maker on a governed system; if so, the binding is recorded in 3377, not here. Cross-reference only. |
| Agent identity | `agent_definition_schema.md` §1–§4 | A Tool whose `tool_kind = "registered_agent"` references an agent by `name` from the agent registry. Agent archetypes (Weaver, Sovereign, etc.) are NOT User attributes. |
| EVFSubmission shape | `evf_prism_pipeline_contract.md` §A.2 | Activity records do NOT attach to EVFSubmission. A Workflow may declare an optional EVF system_id cross-reference; the EVF pipeline is not modified. |

---

## 3. Workflow Entity (AC2 — workflow-first composition; AC4 — mandatory risk classification)

### 3.1 Definition

A **Workflow** is a named, owned unit of AI usage. It bundles one or more
Tools under a single accountable owner and carries a mandatory risk
classification. The Workflow is the *primary* inventory key; Tools are
children of Workflows, never standalone primary inventory entries.

### 3.2 Schema

```
Workflow (frozen at registration; mutation produces a new record via supersession)

  workflow_id            str        # unique identifier; opaque to OBEXGATE
  name                   str        # human-readable workflow name; non-empty
  owner_role_name        str        # OBEXGATE-side role from role_descriptions.md (resolved per WQ-UNI-179)
  owner_user_id          str        # user_id of the named human owning this workflow; resolves into the User entity (§5)
  risk_classification    str        # one of "restricted" | "elevated" | "standard" | "informational" (§7)
  tool_refs              tuple[str, ...]  # ordered, non-empty tuple of tool_id values (§4); at least one Tool required
  evf_system_refs        tuple[str, ...] | None  # optional cross-reference to EVF system_id values (§5.5); None permitted
  registered_at          str        # ISO8601 UTC; moment of registration
  status                 str        # one of "active" | "suspended" | "retired"
```

All fields REQUIRED except `evf_system_refs` (typed as `tuple[str, ...] | None`;
explicit `None` permitted when the workflow has no EVF cross-reference;
empty tuple `()` is NOT a valid substitute for `None` — paired-null discipline).

Construction failure discipline matches `consequence_ownership_contract.md`
§1.1–§1.3 (null / empty / unresolvable / speculative → construction failure).

### 3.3 Workflow-First Discipline

A Tool MUST NOT appear in the inventory without being referenced by at least
one Workflow. The `tool_refs` field is non-empty by construction. Standalone
Tool registration is prohibited — it erodes the workflow-first composition
rule.

### 3.4 Owner Cardinality

One owner per Workflow at any given moment. Multiple owners are not
permitted — they erode named accountability. Co-ownership is expressed by
registering parallel Workflows with separate owners, not by collapsing one
Workflow under multiple owners.

### 3.5 Supersession

A Workflow is frozen at registration. Changes (new tool, owner change,
risk reclassification) produce a *new* Workflow record with a fresh
`workflow_id` and a supersession reference. Activity records continue to
reference whichever `workflow_id` was current at the time of observation.

---

## 4. Tool Entity

### 4.1 Definition

A **Tool** is the AI surface used inside a Workflow. The Tool entity
distinguishes OBEXGATE-registered agents from non-agent AI surfaces
(LLM APIs, third-party SaaS features). Tools are children of Workflows.

### 4.2 Schema

```
Tool (frozen at registration; mutation produces a new record via supersession)

  tool_id                str        # unique identifier; opaque to OBEXGATE
  name                   str        # human-readable tool name; non-empty
  tool_kind              str        # one of "registered_agent" | "llm_api" | "saas_feature" | "other"
  agent_name             str | None # agent name from agent_definition_schema.md §1.1; REQUIRED when tool_kind = "registered_agent"; MUST be None otherwise (paired-null discipline)
  provider               str        # vendor / provider string; non-empty; e.g. "Anthropic", "OpenAI", "internal", "Google Workspace"
  surface                str        # human-readable surface description; non-empty; e.g. "claude-opus-4-7 via SDK", "ChatGPT web", "Gemini in Sheets"
  registered_at          str        # ISO8601 UTC
  status                 str        # one of "active" | "deprecated" | "retired"
```

All fields REQUIRED except the paired `agent_name` field:

- `tool_kind = "registered_agent"` → `agent_name` MUST be a non-empty
  string resolving to an entry in the Agent Registry
  (`agent_definition_schema.md` §2.2 or §3.2).
- `tool_kind ∈ {"llm_api", "saas_feature", "other"}` → `agent_name` MUST
  be `None`. Populating `agent_name` for a non-agent tool is a construction
  failure.

### 4.3 Tool is NOT

- The User of the workflow. Tools do not act independently of a User in this
  inventory plane. AI agents that perform autonomous actions are still
  attributed to a named human User who initiated, scheduled, or owns the
  workflow.
- An EVF-governed system. EVF system_id values appear on the *Workflow*
  via `evf_system_refs`, not on the Tool. A Tool may be used inside many
  Workflows, some governed and some not.
- A User-side identity. Tool identity is opaque to the User entity (§5);
  the User does not "become" the Tool when invoking it.

### 4.4 Cardinality

A Tool may be referenced by many Workflows. A Workflow's `tool_refs`
references one or more Tools. There is no constraint preventing a single
Tool from being the only Tool of multiple Workflows under different owners
— that is the correct shape when the same surface (e.g. `claude-opus-4-7`)
is used by different teams for different workflows.

---

## 5. User Entity (AC3 — IAM/SSO present where available, null where absent, no silent default)

### 5.1 Definition

A **User** is the named human who performs Workflows and is observed in
Activity records. The User entity is OBEXGATE-side inventory; it does NOT
duplicate customer-side IAM/SSO records — it carries a *reference* to
them where available, and an *explicit unresolved reason* where not.

### 5.2 Schema

```
User (frozen at registration; mutation produces a new record via supersession)

  user_id                  str        # unique identifier; opaque to OBEXGATE; stable across SSO/IAM changes
  role_name                str        # OBEXGATE-side role from role_descriptions.md (resolved per WQ-UNI-179)
  iam_sso_identifier       str | None # IAM or SSO identifier where available; None where absent
  iam_unresolved_reason    str | None # one of §5.3 enum values; REQUIRED when iam_sso_identifier is None; MUST be None when iam_sso_identifier is non-empty (paired-null discipline)
  team                     str        # customer-defined team string; non-empty
  department               str        # customer-defined department string; non-empty
  org_unit                 str        # customer-defined organizational unit string; non-empty
  registered_at            str        # ISO8601 UTC
  status                   str        # one of "active" | "suspended" | "offboarded"
```

All fields REQUIRED except the paired `iam_sso_identifier` /
`iam_unresolved_reason` fields (paired-null discipline; see §5.3).

### 5.3 `iam_unresolved_reason` enum

Sealed values:

```
"no_iam_integration"        # the deployment has no IAM/SSO provider configured
"user_predates_integration" # the User existed before IAM/SSO was integrated; backfill pending
"external_collaborator"     # the human is a named external collaborator without a customer IAM record
"explicit_pseudonym"        # the User is recorded under an explicit pseudonym with customer authorization
```

Additive-amendment-only: new values require an architect-phase amendment
to this contract and a paired update to engineering.

### 5.4 Paired-Null Discipline

Exactly one of `iam_sso_identifier` and `iam_unresolved_reason` is
non-`None` at any moment. Both `None` is a construction failure. Both
non-`None` is a construction failure. This is the AC3 invariant: presence
where available, explicit null where absent, *never* a silent default.

### 5.5 Cross-Reference to 3377 Bindings

A User may simultaneously be:

- An Information Provider on an EVF evidence item (3377 §3)
- An Accountable Decision Maker on a governed system (3377 §4)

If so, those bindings are recorded in **3377**, not here. The User entity
in this contract carries only the inventory-plane identity. The cross-link
is established by `user_id` equality across the two contracts; no
denormalized copy of the binding lives in this contract.

### 5.6 User is NOT

- An AI agent. Agent identity is `agent_definition_schema.md` territory.
- An IAM/SSO record. Customer IAM/SSO is referenced by string identifier
  only; OBEXGATE does not store the IAM/SSO record itself.
- A consequence owner. Consequence ownership is `consequence_ownership_contract.md`
  territory; if the same human plays both roles, the binding lives there.

---

## 6. Activity Record + Witness Observation Snapshot (AC5 — Witness records capture calibration and authority state at observation time)

### 6.1 Definition

An **Activity** record is a frozen, append-only observation that User U
performed Workflow W using Tools T at moment M. Each Activity carries an
embedded **Witness Observation Snapshot** capturing the User's calibration
state and authority basis at the moment of observation.

### 6.2 Schema

```
Activity (frozen at construction; append-only; immutable)

  activity_id                   str        # unique identifier; opaque to OBEXGATE
  workflow_ref                  str        # workflow_id of the Workflow performed (§3)
  user_ref                      str        # user_id of the User performing the workflow (§5)
  executed_tool_refs            tuple[str, ...]  # ordered, non-empty tuple of tool_id values actually used in this observation; subset of Workflow.tool_refs at observation time
  observed_at                   str        # ISO8601 UTC; moment of observation
  witness_observation_snapshot  WitnessObservationSnapshot  # frozen; see §6.3
```

All fields REQUIRED. Construction failure discipline as §3.2.

`executed_tool_refs` MUST be a non-empty subset of the Workflow's
`tool_refs` at `observed_at` time. A Workflow that lists `tool_refs =
(T1, T2, T3)` may produce an Activity with `executed_tool_refs = (T1, T3)`
when only those two Tools were actually invoked during the observed
session. An Activity referencing a Tool not in the Workflow's
`tool_refs` is a construction failure.

### 6.3 Witness Observation Snapshot

```
WitnessObservationSnapshot (frozen at construction; immutable)

  calibration_state_hash     str        # stable hash of the opaque calibration blob (per Kojie decision 2; until WQ-UNI-3375 defines internal shape)
  calibration_state_blob     bytes      # opaque calibration state; internal shape defined by future WQ-UNI-3375
  authority_basis            str        # one of "granted" | "delegated" | "inherited" (WQ-165 §2.1); "assumed" rejected per §6.4
  observed_at                str        # ISO8601 UTC; matches Activity.observed_at
```

All fields REQUIRED. The hash is computed deterministically over the blob;
re-hashing the same blob MUST produce the same hash byte-for-byte. This
preserves replayability when WQ-UNI-3375 later defines the internal shape.

### 6.4 `authority_basis = "assumed"` Rejection

Per `authority_legitimacy_contract.md` §2.1, `authority_basis = "assumed"`
always fails closed to illegitimate. `WitnessObservationSnapshot`
construction MUST reject `authority_basis = "assumed"` at construction
time with a typed failure. This mirrors the discipline in 3377 §4.5 and
is stricter than legitimacy adjudication because the inventory itself
must not record an assumed-authority observation.

### 6.5 Arbiter Binding (Witness Rule 3)

The Activity record is a Deed (the User performed the Workflow). The
Witness Observation Snapshot is Testimony (frozen evidence of state at
that moment). An Arbiter primitive examines Activity records under Witness
Rule 3 (structural separation): the User who is the Deed-doer MUST NOT
be the Arbiter of their own Activity. Arbiter implementation is downstream
Engineering scope; this contract specifies the structural requirement.

### 6.6 Append-Only Discipline

Activity records are append-only. Correction of a faulty Activity is
expressed by appending a new Activity that references the prior
`activity_id` via a supersession field defined in the Engineering ticket
(downstream). No in-place edit of an Activity record is permitted.

### 6.7 Forward Compatibility With WQ-UNI-3375

When WQ-UNI-3375 (reviewer calibration) ratifies its calibration-state
schema, this contract receives an additive amendment that:

1. Replaces `calibration_state_blob: bytes` with the typed structure
   defined by 3375.
2. Preserves `calibration_state_hash` as the stable identifier (the hash
   computation over the typed structure is defined by 3375).
3. Provides a migration path for existing snapshots — old `bytes`-shaped
   blobs continue to be readable; new snapshots use the typed structure.

Until 3375 ratifies, the opaque-blob form is canonical.

---

## 7. Risk Classification Enum (AC4 — mandatory, sealed)

### 7.1 Sealed values

Per Kojie decision 1 (recorded in Packet 008), the `risk_classification`
enum is inline-sealed:

```
"restricted"     # AI usage with material risk to safety, legal compliance, or external rights; tightest governance
"elevated"       # AI usage with material business impact but no external-rights risk; elevated governance
"standard"       # routine AI usage within established guardrails; standard governance
"informational"  # exploratory, ideation, or research-only AI usage; minimal governance
```

### 7.2 Mandatory

Every Workflow MUST carry a `risk_classification` value drawn from §7.1.
`None`, empty string, or any value outside §7.1 is a construction failure.

### 7.3 Additive-Amendment-Only

New values require an architect-phase amendment to this contract. Inline
extension by engineering, configuration, or customer policy is prohibited.
Existing values MUST NOT be renamed or removed.

### 7.4 Rationale for Inline Seal vs External Rubric

The inline seal keeps 3378 self-contained and avoids creating a dependency
on an unwritten taxonomy doc. The four values map cleanly onto common
governance tiers and are explicitly intended to be coarse — finer-grained
classification (per-jurisdiction, per-domain) lives in downstream rubric
tickets that *map into* this enum, not next to it.

---

## 8. Query Interface Contract (AC1 — queryable by user, team, department, workflow, risk classification)

### 8.1 Required Query Axes

Inventory MUST be queryable by all five of the following axes,
independently and in combination:

1. `user_id` — return all Activity records for a specific User.
2. `team` — return all Activity records for Users in a specific team.
3. `department` — return all Activity records for Users in a specific
   department.
4. `workflow_id` — return all Activity records for a specific Workflow.
5. `risk_classification` — return all Activity records whose referenced
   Workflow carries a given risk classification.

### 8.2 Query Result Minimum Shape

Each query returns an ordered collection of Activity records (§6.2) joined
with their referenced Workflow (§3.2), User (§5.2), and Tool (§4.2)
entities. The minimum result-row shape is:

```
QueryResultRow (frozen)

  activity                     Activity           # §6.2
  workflow                     Workflow           # §3.2
  user                         User               # §5.2
  executed_tools               tuple[Tool, ...]   # joined Tool records for executed_tool_refs
```

Engineering selects storage and join mechanism; this contract specifies
only the query *surface* and the minimum result shape.

### 8.3 Time-Range Refinement

All five query axes MUST support optional time-range refinement
(`observed_at_start`, `observed_at_end`). Time-range bounds are inclusive
of start and exclusive of end. Absent bounds default to "all time" — but
this default is explicit at the query API surface, not silent at the
storage layer.

### 8.4 Result Ordering

Default result order is by `Activity.observed_at` descending (most recent
first). Stable ordering across runs is required when `observed_at` values
collide — Engineering selects the tiebreaker (e.g. `activity_id` lexical
ascending) and documents it in the implementation ticket.

### 8.5 No Silent Defaults

The query interface MUST NOT silently default any field to a "wildcard"
or "everything". An unfiltered query is an explicit request for "all
records" and is named as such; it is not the implicit result of leaving
filters blank in code.

---

## 9. Risk Signals

### 9.1 Signal Constants

```
UNKNOWN_IAM_BINDING       = "UNKNOWN_IAM_BINDING"
UNCLASSIFIED_WORKFLOW     = "UNCLASSIFIED_WORKFLOW"
UNRESOLVABLE_WORKFLOW_OWNER = "UNRESOLVABLE_WORKFLOW_OWNER"
```

Module-level string constants; naming follows `UNRESOLVABLE_OPERATOR_ROLE`
precedent (`role_to_human_escalation_contract.md` §4.1) and
`UNASSIGNED_ACCOUNTABILITY` precedent (`evf_human_accountability_schema.md`
§6.1).

### 9.2 Emission Point

All three signals are emitted at **inventory-completeness check** time,
which runs:

1. At User registration finalization (UNKNOWN_IAM_BINDING).
2. At Workflow registration finalization (UNCLASSIFIED_WORKFLOW,
   UNRESOLVABLE_WORKFLOW_OWNER).
3. At Activity construction time, as a defensive re-check (any signal can
   re-fire if a referenced record was retroactively marked deficient).

Signals are NOT emitted at field-by-field input time; the
inventory-completeness check is the gate.

### 9.3 Payload Shapes

```
UnknownIamBindingRecord (frozen; emitted at inventory-completeness)

  signal                "UNKNOWN_IAM_BINDING"
  user_id               str
  iam_unresolved_reason str | None   # populated if the record has one; None if reason itself is missing
  reason                str          # one of: "no_binding" | "reason_missing" | "reason_unresolvable"
  emitted_at            str          # ISO8601 UTC

UnclassifiedWorkflowRecord (frozen; emitted at inventory-completeness)

  signal                "UNCLASSIFIED_WORKFLOW"
  workflow_id           str
  reason                str          # one of: "missing" | "invalid_value" | "superseded_without_replacement"
  emitted_at            str          # ISO8601 UTC

UnresolvableWorkflowOwnerRecord (frozen; emitted at inventory-completeness)

  signal                "UNRESOLVABLE_WORKFLOW_OWNER"
  workflow_id           str
  owner_role_name       str | None   # populated if present but unresolvable
  owner_user_id         str | None   # populated if present but unresolvable
  reason                str          # one of: "role_unresolved" | "user_unresolved" | "role_and_user_both_unresolved" | "owner_offboarded"
  emitted_at            str          # ISO8601 UTC
```

### 9.4 Severity and Fatality

All three signals are **fail-closed at inventory-completeness**.

- The affected record's `inventory_complete` flag is `False`.
- Any downstream consumer (Activity construction, query result join) MUST
  reject records whose `inventory_complete` flag is `False`.
- A signal record is appended to the ImmutableEventLog with event_type
  drawn from §9.5 (additive; engineering ticket extends the EventType
  enum).
- Severity classification is `"high"` for `UNRESOLVABLE_WORKFLOW_OWNER`
  and `UNCLASSIFIED_WORKFLOW` (workflow integrity loss);
  `"medium"` for `UNKNOWN_IAM_BINDING` (inventory degradation without
  immediate downstream blast radius). Vocabulary matches
  `role_to_human_escalation_contract.md` §1.5.

### 9.5 ImmutableEventLog Event Types

Additive to the EventType enum (downstream Engineering ticket):

```
"unknown_iam_binding"
"unclassified_workflow"
"unresolvable_workflow_owner"
```

### 9.6 No Silent Path

There is no path where a User, Workflow, or Activity proceeds to query
exposure without either (a) a valid binding/classification/owner or (b)
the appropriate signal record emitted. Silent omission is a governance
violation.

---

## 10. Out-of-Scope (Non-Scope Fence)

This contract explicitly does NOT define:

| Concern | Owner ticket | Reason for exclusion |
|---|---|---|
| Approval / override authority registry (who CAN do a workflow class) | **WQ-UNI-3379** | Capability registry, distinct from observation-plane inventory. 3378 records who DID perform a workflow; 3379 records who is authorized to perform classes of decisions. |
| Reviewer calibration currency / competence freshness | **WQ-UNI-3375** | 3378 snapshots calibration *state* at observation time (opaque blob); 3375 owns whether that calibration is still current and defines the internal shape. |
| Guardrails knowledge / training state | **WQ-UNI-3380** | Knowledge/training state of Users (e.g. has user X completed AI-usage training). |
| Failure coverage doctrine / closure map | **WQ-UNI-3372** | Doctrine layer maps tickets to structural questions. |
| Decision class enum | WQ-UNI-197 | `approve | override | risk-accept | release` is sealed there. |
| `authority_basis` enum | WQ-165 | `granted | delegated | inherited | assumed` is sealed there. |
| Provider / Decision Maker bindings on governed systems | **WQ-UNI-3377** | Already canonical. A User in this contract may also be a Provider or Decision Maker; the binding lives in 3377. |
| Escalation transport | WQ-UNI-201 | Transport mechanism for any signal emission is layered over this contract. |
| DPO-specific routing | WQ-UNI-214 | DPO-specific event_class convention. |
| Operator-role binding registry | WQ-UNI-197 | Customer-side operator roles. |
| Agent identity schema | `agent_definition_schema.md` | Agent definitions and archetype registry. 3378 references the registry; it does not define agent shape. |
| Runtime storage shape under `runtime/` | Engineering ticket (downstream) | This contract specifies entity structure and query surface; implementation chooses storage. |
| Test scaffolds under `tests/` | QA ticket (downstream) | Validation is QA scope. |
| EVFSubmission attachment | WQ-UNI-338 / 3377 | Activity records do NOT attach to EVFSubmission. The optional `Workflow.evf_system_refs` cross-reference is the only intersection. |

The fence is binding: future tickets MUST NOT silently extend this contract
into the fenced territories. Each fenced ticket is its own additive
contract.

---

## 11. Acceptance Criteria → Section Map

The five WQ-UNI-3378 acceptance criteria map to sections as follows:

| AC | Statement | Section |
|---|---|---|
| AC1 | AI use inventory is queryable by user, team, department, workflow, and risk classification. | §8 (Query Interface Contract). Five required axes §8.1; result shape §8.2; time-range refinement §8.3; no silent defaults §8.5. |
| AC2 | Workflow-first, tool-second; each workflow entry references one or more tools. | §3 (Workflow entity). Workflow-first discipline §3.3; `tool_refs` non-empty by construction §3.2; Tool cardinality §4.4. |
| AC3 | IAM or SSO identifiers present where available, null where absent; no silent default. | §5 (User entity). Paired `iam_sso_identifier` / `iam_unresolved_reason` §5.2; sealed reason enum §5.3; paired-null discipline §5.4. UNKNOWN_IAM_BINDING signal §9.1, §9.3. |
| AC4 | Usage risk classification per workflow is mandatory, not optional. | §7 (Risk Classification Enum). Sealed values §7.1; mandatory §7.2; additive-amendment-only §7.3. UNCLASSIFIED_WORKFLOW signal §9.1, §9.3. |
| AC5 | Witness records capture calibration and authority state at observation time. | §6 (Activity record + Witness Observation Snapshot). Snapshot schema §6.3; `authority_basis = "assumed"` rejection §6.4; Arbiter binding §6.5; forward compatibility with 3375 §6.7. |

---

## 12. Authority

This document is the canonical definition for WQ-UNI-3378.

- Architect owns the Workflow / Tool / User / Activity entities, the
  Witness Observation Snapshot shape, the risk classification enum, the
  query interface contract, and the risk signal shapes.
- Product Steward owns scope fencing against WQ-UNI-3379 / 3375 / 3380 /
  3372 / 197 / 165 / 3377 and gates Kojie approval for any future
  amendments to this contract.
- Engineering implements the entity construction, paired-null enforcement,
  inventory-completeness check, query interface, risk signal emission, and
  ImmutableEventLog event_type additions — in a downstream Engineering
  ticket. No `runtime/` code is specified here.
- QA Tester validates inventory-completeness, signal emission paths,
  query interface coverage, and Arbiter checks on Activity records — in
  a downstream QA ticket. No `tests/` tests are specified here.
- Runtime Truth Keeper confirms no silent-default path, no parallel role
  resolver, no `assumed`-basis acceptance, no paired-null violation, no
  standalone Tool registration outside a Workflow.

Engineering wiring is **out of scope** for WQ-UNI-3378; this is a Lane B
doc-deliverable per §4.5 variant. Engineering, QA, and RTK lanes activate
through separate downstream tickets, not through 3378.

---

## 13. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-3377 (`evf_human_accountability_schema.md`) | A User in 3378 MAY also be a Provider or Decision Maker in 3377; the binding lives in 3377. Cross-link via `user_id` equality. 3378 does not redefine 3377 entities. |
| WQ-UNI-179 (`role_identity_authority.md`) | `role_name` (User) and `owner_role_name` (Workflow) resolve via the shared resolver. |
| WQ-UNI-197 (`role_to_human_escalation_contract.md`) | Severity vocabulary inherited; signal-naming precedent (`UNRESOLVABLE_OPERATOR_ROLE`) followed. |
| WQ-165 (`authority_legitimacy_contract.md`) | `authority_basis` enum inherited; `assumed` rejected at snapshot construction. |
| Witness pattern (`witness_pattern.md`) | Activity = Deed; Witness Observation Snapshot = Testimony; Arbiter examines under Rule 3 structural separation. |
| `agent_definition_schema.md` | Tool entity `tool_kind = "registered_agent"` references an agent by `name` from §2.2 / §3.2 registries. |
| WQ-UNI-338 (`evf_prism_pipeline_contract.md`) | Tangential — `Workflow.evf_system_refs` is the only optional cross-reference; Activity records do NOT attach to EVFSubmission. |
| WQ-UNI-3379 | Authority / capability registry; downstream ticket. 3378 records who DID; 3379 records who CAN. |
| WQ-UNI-3375 | Reviewer calibration currency; downstream ticket. 3378 carries an opaque calibration snapshot until 3375 defines the internal shape (§6.7). |
| WQ-UNI-3380 | Guardrails knowledge / training state; downstream ticket. |
| WQ-UNI-3372 | Failure coverage doctrine; doctrine consumes this contract, this contract does not consume doctrine. |

---

## 14. Evidence Required to Unblock WQ-UNI-3379

WQ-UNI-3379 (authority / capability registry) waits on this contract.
3378 is "complete enough for 3379" when:

1. Activity record schema (§6.2) is final — 3379 needs a stable Activity
   shape to reason about which capability grant authorized the observed
   action.
2. User entity schema (§5.2) is final — 3379 needs a stable User
   reference to attach capability grants to.
3. Risk classification enum (§7.1) is sealed — 3379 capability grants
   attach per risk class.
4. The non-scope fence (§10) explicitly excludes the capability/authority
   registry and names WQ-UNI-3379 as owner.
5. This Architect doc passes coordinator review.

All five conditions are satisfied by this contract as written. WQ-UNI-3379
may open as a Product Steward scope gate once the closure path here is
clear.

End of contract.
