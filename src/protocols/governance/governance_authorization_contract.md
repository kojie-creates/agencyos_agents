# Governance Authorization Contract
# WQ-UNI-192 — Authorization on the governance plane (RBAC + separation of duties on registry mutations)

Authority: context/governance/
Relates to:
  context/governance/role_identity_authority.md (WQ-UNI-179 — canonical role resolution)
  context/governance/consequence_ownership_contract.md (WQ-UNI-176 — ownership fields)
  context/governance/audit_completeness_invariant.md (WQ-UNI-185 — must-log surface)
  context/governance/capability_invariants.md (WQ-UNI-192 tracking)
  runtime/compliance/invariant/enforcement_gate.py (construction-time enforcement)
  runtime/compliance/invariant/ucl_criticality_registry.py (UCL registry)
  runtime/compliance/invariant/violation_control_map.py (violation control map)
  runtime/compliance/control_violation_writer.py (governance-plane writes)
  runtime/admissibility/construction_gates.py (typed failures)
  runtime/state/immutable_event_log.py (WQ-UNI-191 — signed audit entries)

Paired wiring ticket: WQ-UNI-193 (Engineering).

---

## Purpose

Declare the access model for the governance plane: which roles may mutate which
governance registries, what separation-of-duties constraints apply, what audit
signal is required for each mutation, and what typed failure is raised on
unauthorized attempts.

The governance plane comprises all registries, schemas, and governance artifacts
that define the runtime's invariant surface. Mutations to these artifacts can
bypass or invalidate every downstream enforcement. This contract ensures that
mutations are authorized, auditable, and construction-time-checked.

---

## Governing Rule

> **Every governance-plane mutation MUST be authorized at construction time
> against the authorization matrix in section 3. Unauthorized mutation
> attempts MUST raise UNAUTHORIZED_GOVERNANCE_MUTATION. No bootstrap exemption
> applies — the bootstrapping path itself is subject to this contract and emits
> audit entries. No role may grant itself elevated authority.**

---

## 1. Scope — Registries and Artifacts Under This Contract

The following registries and governance artifacts are governed by this contract:

| Registry / Artifact | File | Mutations Covered |
|---|---|---|
| UCL criticality registry | `runtime/compliance/invariant/ucl_criticality_registry.py` | Add / reclassify / tier-change entry |
| Violation control map | `runtime/compliance/invariant/violation_control_map.py` | Add / remap rule → control |
| Exception registry | `runtime/compliance/invariant/exception_registry.py` | Register exception, approve exception |
| Role descriptions | `knowledge/wiki/raw/role_descriptions.md` | Any write (read-only by CLAUDE.md) |
| Work queue item schema | `context/governance/work_queue_item_schema.md` | Schema amendment |
| Capability invariants | `context/governance/capability_invariants.md` | Invariant addition / modification |
| Must-log surface registry | `context/governance/audit_completeness_invariant.md` | Surface registry mutation |
| Work queue (governance path) | `team/work_queue.json` | Ticket status mutation on governance tickets |

---

## 2. Mutation Types

Five mutation types are defined:

| Mutation Type | Code Identifier | Description |
|---|---|---|
| REGISTER | `MUTATE_REGISTER` | Create a new entry in a governed registry |
| APPROVE | `MUTATE_APPROVE` | Grant active status to a pending entry (e.g., exception approval) |
| REVISE | `MUTATE_REVISE` | Modify an existing entry's parameters without changing tier/criticality |
| RETIER | `MUTATE_RETIER` | Change an entry's tier or criticality classification |
| REVOKE | `MUTATE_REVOKE` | Remove or deactivate an entry |

---

## 3. Authorization Matrix

Each cell specifies the role(s) authorized for that (registry, mutation) pair.

| Registry | REGISTER | APPROVE | REVISE | RETIER | REVOKE |
|---|---|---|---|---|---|
| UCL criticality registry | Architect | Architect | Architect | Architect only | Architect only |
| Violation control map | Architect | Architect | Architect | Architect only | Architect only |
| Exception registry | Engineering | Architect | Architect | Architect only | Architect only |
| role_descriptions.md | Architect | — | Architect | — | Architect only |
| Work queue item schema | Architect | — | Architect | — | — |
| Capability invariants | Architect | — | Architect | Architect only | Architect only |
| Must-log surface registry | Architect | Architect | Architect | Architect only | Architect only |
| Work queue (governance path) | Product Steward | Architect | Product Steward | Product Steward | Architect |

**Self-authorization prohibition:** No role may appear in its own grant path for elevated authority. For example, the role that registers an exception cannot approve that same exception — this is the primary separation-of-duties constraint (§4).

**Bootstrap path:** The bootstrapping sequence that creates initial registry entries is itself subject to this contract. The bootstrap actor is logged as `__BOOTSTRAP__` with authority basis `bootstrap:initial_population`. No bootstrap entry bypasses the authorization check.

---

## 4. Separation of Duties Rules

### 4.1 Exception register vs. exception approve

> **SoD-EXC-01:** The role that calls REGISTER on an exception_registry entry
> MUST NOT be the same role that calls APPROVE on that same entry.

Rationale: Allowing the same actor to self-approve exceptions on Tier-2 controls invalidates the exception review process entirely.

### 4.2 Control author vs. tier setter

> **SoD-CTRL-01:** The role that authored a UCL control entry
> (REGISTER) MUST NOT be the same role that changes its tier (RETIER).

Rationale: A self-reclassifying control could move from T1 (never-exceptionable) to T2 (exceptionable) without independent review.

### 4.3 Violation control map author vs. map revoker

> **SoD-MAP-01:** The role that adds a GOV-R rule to the violation_control_map
> (REGISTER) MUST NOT be the same role that removes it (REVOKE).

Rationale: Independent oversight of the rule-to-control mapping surface.

### 4.4 Role description author vs. role description revoker

> **SoD-ROLE-01:** The role that adds a role entry to role_descriptions.md
> (REGISTER) MUST NOT be the same role that removes it (REVOKE).

Rationale: Prevents a role from creating and immediately removing a role identity to obscure an action.

### 4.5 Work queue governance path

> **SoD-WQ-01:** Product Steward may REGISTER and REVISE governance tickets.
> Architect may APPROVE and REVOKE governance tickets. Product Steward and
> Architect may not be the same actor on the REVOKE of a ticket they created.

---

## 5. Typed Failure: UNAUTHORIZED_GOVERNANCE_MUTATION

### 5.1 Failure constant

```
UNAUTHORIZED_GOVERNANCE_MUTATION = "UNAUTHORIZED_GOVERNANCE_MUTATION"
```

Added to `runtime/admissibility/construction_gates.py` alongside existing
`UNCONSTRUCTABLE_*` constants.

### 5.2 Raised at

- Every construction-time authorization gate before a governed registry mutation proceeds.
- `enforcement_gate.py` — primary enforcement point for runtime-initiated governance mutations.
- `construction_gates.py` — for work-queue-initiated governance mutations.

### 5.3 Carried data

```
failure_type:    "UNAUTHORIZED_GOVERNANCE_MUTATION"
actor:           <str>          # role name attempting the mutation
registry:        <str>          # target registry name
mutation_type:   <str>          # MUTATE_REGISTER | MUTATE_APPROVE | MUTATE_REVISE | MUTATE_RETIER | MUTATE_REVOKE
required_role:   <str>          # role authorized for this (registry, mutation) pair
authority_basis: <str>          # the claim of authority used (must be non-speculative)
detail:          <str>          # which SoD rule was violated, if applicable
```

### 5.4 Behavior

- The mutation is rejected before it proceeds.
- The failure is emitted to the audit log (per §6) with the full carried data.
- No partial mutation, no retry loop, no silent fallback.

---

## 6. Audit Entry Requirements

### 6.1 Every governance-plane write emits a signed audit entry

Per WQ-UNI-191, every governance-plane mutation that passes the authorization
gate MUST emit a signed audit entry to the ImmutableEventLog containing:

- `event_type`: `"GOVERNANCE_MUTATION"`
- `actor`: the role performing the mutation
- `registry`: target registry
- `mutation_type`: REGISTER | APPROVE | REVISE | RETIER | REVOKE
- `entry_identifier`: identifier of the specific entry being mutated
- `prior_state`: state before mutation (omitted for REGISTER)
- `new_state`: state after mutation (omitted for REVOKE)
- `authority_basis`: non-speculative citation of why this actor is authorized
  (e.g., "role_descriptions.md: Architect — UCL criticality registry maintenance")
- `signature`: HMAC-SHA256 over the payload, keyed per WQ-UNI-191

### 6.2 Bootstrap entries

Bootstrap mutations emit `actor: "__BOOTSTRAP__"` with
`authority_basis: "bootstrap:initial_population"`. Bootstrap entries do not
bypass the audit requirement — they are logged and signed like any other entry.

### 6.3 Rejected-mutation audit entries

Unauthorized mutation attempts (those that raise
`UNAUTHORIZED_GOVERNANCE_MUTATION`) are also logged — the audit log records
both successful mutations and blocked attempts. This is the "who watches the
watchers" signal.

---

## 7. Coordination with WQ-UNI-179 and WQ-UNI-180

- Role resolution for authorization checks uses the shared resolver defined in
  WQ-UNI-179 §4 — `knowledge/wiki/raw/role_descriptions.md` as sole authority.
  No parallel resolver may be implemented.
- The role membership enforcement in WQ-UNI-180 provides the construction-time
  `primary_owner` resolution check; this contract extends that same resolver
  to governance-plane authorization checks.

---

## 8. UCL Control Assignment

### 8.1 New control

**Control id:** `UCL-021`
**Title:** Governance Plane Authorization
**Tier:** T1 (never-exceptionable)
**Rule id:** `GOV-R012` (next free slot)

### 8.2 Criticality registry entry

```
UCLCriticalityEntry(
    control_id="UCL-021",
    title="Governance Plane Authorization",
    tier=CriticalityTier.T1,
    determining_questions=(BypassQuestion.Q2,),
    derivation=(
        "Q2 YES: Governance-plane bypass allows any actor to mutate UCL "
        "registry entries, violation control mappings, exception registry, "
        "and role_descriptions.md without authorization — invalidating "
        "every downstream invariant. No construction-time authorization "
        "check on governance mutations means the entire invariant surface "
        "is mutable by administrative act without consequence tracking."
    ),
    exception_eligible=False,
    immediate_risk=False,
)
```

### 8.3 Violation-control mapping

```
"GOV-R012": ViolationControlEntry(
    control_id="UCL-021",
    resolution_type=ResolutionType.AUTHORITY,
    unblocking_condition_templates=(
        UnblockingConditionTemplate(
            condition_type=ConditionType.ACTOR_ROLE_AUTHORIZED,
            parameter_template={
                "actor": "{{actor}}",
                "registry": "{{registry}}",
                "mutation_type": "{{mutation_type}}",
            },
            description_template=(
                "Actor {{actor}} must be authorized for {{mutation_type}} "
                "on {{registry}} per governance_authorization_contract.md"
            ),
        ),
    ),
),
```

---

## 9. Constraints Summary

- Authorization checks run at construction time — not via filesystem permissions.
- No bootstrap exemption — bootstrap path is logged with `__BOOTSTRAP__` actor.
- No role grants itself elevated authority — SoD rules are non-bypassable.
- Uses shared resolver from WQ-UNI-179 — no parallel logic.
- Audit entries are signed per WQ-UNI-191 — both successful and rejected mutations are logged.
- Contract-only pass. Wiring belongs in WQ-UNI-193.

---

## 10. Engineering Handoff Packet (WQ-UNI-193)

```yaml
signal: implementation
primary_owner: Engineering
supporting_roles:
  - QA Tester
  - Runtime Truth Keeper
task_goal: >
  Wire governance-plane RBAC authorization into enforcement_gate.py and
  construction_gates.py. Every governed registry mutation listed in section 1
  is checked against the authorization matrix in section 3 before proceeding.
  Unauthorized attempts raise UNAUTHORIZED_GOVERNANCE_MUTATION with full context.
  All mutations (authorized and rejected) emit signed audit entries to
  ImmutableEventLog per WQ-UNI-191. Register UCL-021 / GOV-R012.
inputs:
  - context/governance/governance_authorization_contract.md  (this spec)
  - context/governance/role_identity_authority.md             (WQ-UNI-179 — shared resolver)
  - runtime/compliance/invariant/enforcement_gate.py           (primary enforcement point)
  - runtime/admissibility/construction_gates.py               (typed failures + work-queue path)
  - runtime/compliance/invariant/ucl_criticality_registry.py  (add UCL-021)
  - runtime/compliance/invariant/violation_control_map.py     (add GOV-R012)
  - runtime/state/immutable_event_log.py                      (WQ-UNI-191 — signed audit entries)
  - knowledge/wiki/raw/role_descriptions.md                   (shared resolver source)
constraints:
  - Additive to WQ-UNI-179 resolver — use the same shared resolver, no parallel logic.
  - Authorization checks are construction-time only; filesystem permissions are not the enforcement surface.
  - No bootstrap exemption; bootstrap path logs as __BOOTSTRAP__ actor.
  - SoD rules (SoD-EXC-01, SoD-CTRL-01, SoD-MAP-01, SoD-ROLE-01, SoD-WQ-01) are non-bypassable.
  - All five mutation types (REGISTER, APPROVE, REVISE, RETIER, REVOKE) are covered.
  - Every governance mutation (success or rejection) emits a signed audit entry.
  - UNAUTHORIZED_GOVERNANCE_MUTATION carries: actor, registry, mutation_type, required_role, authority_basis, detail.
  - No role may appear in its own grant path for elevated authority.
  - Do not change WQ-119 or WQ-UNI-176 semantics.
  - Frozen dataclass discipline preserved.
stop_condition:
  - enforcement_gate.py and construction_gates.py check authorization for all governed mutations.
  - UNAUTHORIZED_GOVERNANCE_MUTATION raised with full context on unauthorized attempts.
  - All 5 SoD rules enforced at construction time.
  - UCL-021 and GOV-R012 registered.
  - Signed audit entries emitted for all governance mutations (success and rejection).
  - Unit tests cover: authorized mutation passes; unauthorized mutation raises; SoD violation raises; bootstrap actor logged correctly.
handoff_to: Engineering
interface_stability_guarantee: >
  UNAUTHORIZED_GOVERNANCE_MUTATION constant, the authorization matrix (section 3),
  the five SoD rules (section 4), the audit entry schema (section 6), and the
  UCL-021 / GOV-R012 identifiers are stable. Engineering may choose the
  enforcement implementation detail (enforcement function shape, decorator pattern,
  etc.) and the exception class shape.
```
