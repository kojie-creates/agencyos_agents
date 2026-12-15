# Consequence Ownership Contract
# WQ-UNI-176 — Consequence ownership as first-class invariant

Authority: context/governance/
Relates to:
  context/governance/work_queue_item_schema.md (WQ-119 — §1.3 primary_owner precedent)
  context/governance/authority_legitimacy_contract.md (UCL-013 — AUTHORITY gate)
  runtime/admissibility/construction_gates.py (WQ-119 construction enforcement)
  runtime/admissibility/external_action_hold.py (WQ-207 hold pattern)
  runtime/compliance/control_violation_writer.py (WQ-UNI-073 violation record)
  runtime/compliance/invariant/violation_control_map.py (WQ-UNI-161 GOV → UCL map)
  runtime/compliance/invariant/ucl_criticality_registry.py (criticality tiers)

Paired wiring ticket: WQ-UNI-177 (Engineering).

---

## Purpose

Make consequence ownership a first-class, constructable invariant on every
admitted action and every `ControlViolationRecord`. Today, admission carries a
`primary_owner` (WQ-119 §1.3), but the field does not propagate into emitted
actions or recorded violations. The `actor_id` carried by violation records
denotes **causation** (who did it), not **consequence ownership** (who answers
for it). External-action holds carry a rollback callable but no declared owner
of the downstream consequence.

This contract closes that gap. A null or unresolvable consequence owner must be
a **construction failure** at every gate that emits a governed action record or
a violation record — no silent defaults, no submitter-as-owner fallback.

---

## Governing Rule

> **Every admitted action record and every `ControlViolationRecord` MUST carry
> a non-null, resolvable `consequence_owner` at construction time. Missing or
> unresolvable ownership makes the record unconstructable. Ownership MUST be
> declared, not inferred. The submitter of an action is never automatically its
> consequence owner.**

---

## 1. Field Additions to `ControlViolationRecord`

The dataclass at `runtime/compliance/control_violation_writer.py:40` gains
three new required fields. All are positional-free (dataclass default ordering
is preserved by placing new fields after `blocked`, which is already the final
field). Additive only — no existing field changes.

### 1.1 `consequence_owner` — role carrying the downstream answer

```
consequence_owner: str   # required, non-empty
```

- **Type:** `str` (role name).
- **Semantics:** The role that must answer for the downstream effect of this
  violation — remediation, containment, disclosure, rollback decisions.
  Distinct from `actor_id`. Distinct from `submitter` (see §1.4).
- **Validation rule:** MUST resolve to a role defined in
  `knowledge/wiki/raw/role_descriptions.md` (same precedent as WQ-119 §1.3
  for `primary_owner`). Resolution rules defined in §5.
- **Null handling:** Empty string, `None`, whitespace-only, or unresolvable
  role → construction failure `UNCONSTRUCTABLE_UNOWNED_VIOLATION` (§4).
- **No defaulting:** MUST NOT be defaulted from `actor_id`, `primary_owner`,
  or any other field. Must be explicitly passed by the caller.

### 1.2 `accountable_role` — role carrying the authority answer

```
accountable_role: str   # required, non-empty
```

- **Type:** `str` (role name).
- **Semantics:** The role that holds **policy authority** over the control
  that was violated. Answers the question *"whose governance surface did this
  breach?"* rather than *"who cleans it up?"* (which is `consequence_owner`).
- **Why distinct from `consequence_owner`:** The two collapse in many cases
  (e.g., Architect owns both the authority-legitimacy control and its
  remediation). They diverge when a Tier-1 control is violated by a
  sub-system whose operational owner is not the control's policy owner —
  e.g., Engineering emits an action that breaches a UCL-013 Authority
  control owned by Architect; remediation (containment, rollback) is
  Engineering's (`consequence_owner`), but the authority-surface answer
  sits with Architect (`accountable_role`).
- **Validation rule:** MUST resolve to a role in `role_descriptions.md`.
- **Null handling:** Same as §1.1 — construction failure.
- **Collapse rule:** When authority-owner and consequence-owner are the same
  role, callers MUST still pass both fields explicitly with the same value.
  No auto-collapse, no `accountable_role = consequence_owner` default.
  Rationale: preserves the semantic distinction in the audit trail; future
  policy changes that split the two do not require record-schema migration.

### 1.3 `ownership_basis` — non-speculative grounding string

```
ownership_basis: str   # required, non-empty, non-speculative
```

- **Type:** `str`.
- **Semantics:** Why these two roles own this record. Same grounding
  discipline as `admissibility_basis` in WQ-119 §1.2 — must cite a concrete
  origin, not speculation.
- **Accepted forms:**
  - Reference to a governance document
    (e.g., `"role_descriptions.md: Engineering §Owns — implementation"`).
  - Reference to an admitted work item's `primary_owner`
    (e.g., `"WQ-UNI-174: primary_owner=Engineering"`).
  - Reference to a registered integration binding
    (e.g., `"external_action_hold registration: integration_id=art10_writer"`).
- **Rejected forms (construction failure):** speculative language from
  WQ-119's rejected list — `"derived from"`, `"inferred"`, `"assumed"`,
  `"likely"`, `"presumed"`, `"probably"`, `"default owner"`, `"fallback"`,
  `"submitter"` (bare token), empty string.
- **Validation:** Engineering (WQ-UNI-177) reuses the speculative-pattern
  check from `queue_ingestion_gate._check_speculative_source` — extended
  with the tokens above. Same check, new field.

### 1.4 Clarifying the `submitter ≠ owner` distinction

The existing `actor_id` field stays semantically unchanged — it denotes the
identity that triggered the violation (causation). It is NOT promoted to
"submitter". Adding a separate `submitter_role` field is **out of scope for
this contract** and rejected as unnecessary: the submitter question is
already answered by `actor_id` (identity) + trace context (role-at-time, via
causal trace), and introducing a third role field conflates identity with
role resolution. If a future ticket surfaces a concrete need, it can be added
additively without reopening this contract.

### 1.5 Payload emission

`ControlViolationWriter.write()` payload (line 129) extends to include the
three new fields verbatim. No field renaming. `source` remains
`runtime.compliance`. Engineering MUST NOT collapse, rename, or omit any of
the three on the emission path.

---

## 2. Signature Change: `external_action_hold.register_integration()`

The public function at `runtime/admissibility/external_action_hold.py:337`
and the underlying `ExternalActionHoldRegistry.register()` (line 103) gain
`consequence_owner` as a **required** keyword argument.

### 2.1 New signature (contract)

```python
def register_integration(
    integration_id: str,
    consequence_window_seconds: float,
    rollback_fn: Callable,
    *,
    consequence_owner: str,       # NEW — required
    accountable_role: str,        # NEW — required
    ownership_basis: str,         # NEW — required, non-speculative
) -> None:
```

### 2.2 Required vs. optional

All three new fields are **required** (keyword-only, no default). Making them
optional would permit silent-default behavior that this contract explicitly
forbids. Keyword-only placement means existing positional callers break at
import/call time — which is the intended failure mode; it forces Engineering
(WQ-UNI-177) to back-populate every registration site rather than silently
accepting bound integrations with missing owners.

### 2.3 Migration path for existing callers

- All existing callers of `register_integration()` MUST be updated in
  WQ-UNI-177 to pass the three new fields. No grace period, no shim.
- Storage on `ExternalActionHold` dataclass (line 57): three new fields
  added as required attributes, mirrored from the registration. Hold
  records become self-describing — downstream emitters
  (`external_action_held`, `external_action_denied`, etc.) include the
  owner triplet in the emitted fields dict.
- `HoldResult` (line 35) is unchanged — it carries decision state, not
  ownership state.

### 2.4 Failure mode on registration

Registering an integration with empty/null/unresolvable owner fields raises
`UNCONSTRUCTABLE_UNOWNED_ACTION` (§4) at registration time, before the
integration is accepted into the registry dict. This prevents a bound
integration from existing in a null-owner state for any window.

---

## 3. New UCL Control: `UCL-CTRL-UNOWNED-CONSEQUENCE`

### 3.1 Naming

Existing UCL controls use `UCL-NNN` (numeric). Introducing a named suffix
(`UCL-CTRL-UNOWNED-CONSEQUENCE`) deviates from precedent. **Decision:** use
the next available numeric slot — **`UCL-020`** — and carry the semantic
name as the registry `title`. This preserves the numeric-id convention used
across `violation_control_map.py` and `ucl_criticality_registry.py` and
keeps the ticket-prescribed meaning intact. If Product Steward requires the
literal `UCL-CTRL-UNOWNED-CONSEQUENCE` string for cross-system mapping,
note it as a **blocking question** (§8).

Rule-id convention: `GOV-R011` (next free slot in the GOV-R series already
running through GOV-R010 in `violation_control_map.py`).

### 3.2 Criticality registry entry

Entry to be added to `UCL_CRITICALITY_REGISTRY` in
`ucl_criticality_registry.py`:

```
UCLCriticalityEntry(
    control_id="UCL-020",
    title="Consequence Ownership Binding",
    tier=CriticalityTier.T1,
    determining_questions=(BypassQuestion.Q2,),
    derivation=(
        "Q2 YES: UCL-020 is the authority-scope control that binds every "
        "admitted action and every recorded violation to a named owner. "
        "Bypassing consequence-ownership binding allows actions to cross "
        "the runtime boundary, and violations to be recorded, with no "
        "party accountable for their downstream effect — rendering "
        "UCL-013 (Authority Legitimacy) enforcement post-hoc unverifiable "
        "because the actor identity on record cannot be resolved to a "
        "role with policy authority over the consequence. Out-of-scope "
        "ownership claims proceed undetected."
    ),
    exception_eligible=False,
    immediate_risk=False,
)
```

**Tier rationale:** T1 (never-exceptionable). Consequence ownership is the
authority-binding layer that makes UCL-013 post-hoc resolvable. Allowing
exceptions would re-introduce the exact defect this contract closes.

### 3.3 Violation-control mapping

Entry to be added to `VIOLATION_CONTROL_MAP` in `violation_control_map.py`:

```
"GOV-R011": ViolationControlEntry(
    control_id="UCL-020",
    resolution_type=ResolutionType.AUTHORITY,
    unblocking_condition_templates=(
        UnblockingConditionTemplate(
            condition_type=ConditionType.ACTOR_ROLE_ASSIGNED,
            parameter_template={
                "actor_id": "{{actor_id}}",
                "required_role": "{{consequence_owner}}",
            },
            description_template=(
                "Actor {{actor_id}} must declare consequence_owner "
                "and accountable_role resolvable against "
                "role_descriptions.md before admission"
            ),
        ),
    ),
),
```

Maps to UCL-013 family (AUTHORITY resolution) consistent with GOV-R002 and
GOV-R006 — unassigned ownership is an authority-surface violation.

---

## 4. Typed Failure Modes

Failure string constants follow the convention in
`runtime/admissibility/construction_gates.py:57–74`
(`UNCONSTRUCTABLE_*` module-level strings).

### 4.1 `UNCONSTRUCTABLE_UNOWNED_ACTION`

- **Raised at:**
  - `ExternalActionHoldRegistry.register()` when any of
    `consequence_owner`, `accountable_role`, `ownership_basis` is
    null/empty/unresolvable/speculative.
  - Any future admitted-action constructor (see §6 scope decision).
- **Carries:**
  ```
  failure_type:     "UNCONSTRUCTABLE_UNOWNED_ACTION"
  integration_id:   <str>          # the offending registration id
  missing_fields:   list[str]      # subset of the three ownership fields
  detail:           <str>          # which rule tripped: null / unresolvable / speculative
  ```
- **Behavior:** Registration is rejected before the integration enters the
  registry dict. No partial binding, no retry loop.

### 4.2 `UNCONSTRUCTABLE_UNOWNED_VIOLATION`

- **Raised at:**
  - `ControlViolationRecord.__init__` (dataclass `__post_init__`) when any
    of the three new fields fails validation.
  - `ControlViolationWriter.write()` as a defensive second gate — fail
    closed if a record somehow reaches the writer in a bad state.
- **Carries:**
  ```
  failure_type:     "UNCONSTRUCTABLE_UNOWNED_VIOLATION"
  control_id:       <str>          # the control being recorded
  rule_id:          <str>          # the rule that detected
  actor_id:         <str>          # preserved for trace
  missing_fields:   list[str]
  detail:           <str>
  ```
- **Behavior:** The writer MUST NOT fall back to skipping, logging-only, or
  writing a placeholder. Fail-closed consistent with existing
  `ControlViolationWriter` discipline (line 19 — "no silent failure paths").

Both failure types are plain constants (strings). Engineering decides
whether to raise a dedicated `ConsequenceOwnershipError` exception class or
return a result object — that choice is wiring (WQ-UNI-177). The contract
only requires that the failure be typed, carry the listed data, and not be
swallowed.

---

## 5. Resolution Rules — validating against `role_descriptions.md`

### 5.1 Authoritative source for role names

`knowledge/wiki/raw/role_descriptions.md` is the single source for valid
role names. Per `knowledge/wiki/raw/ROUTING_LEGACY.md`, role_descriptions.md is
read-only and authoritative for routing and admission. This contract
extends its authority to consequence-ownership resolution.

### 5.2 Resolver contract (for WQ-UNI-177)

Engineering implements a resolver with this shape:

```python
def resolve_role(role_name: str) -> bool:
    """
    Return True iff role_name is one of the roles defined in
    role_descriptions.md. Case-insensitive match on the role header
    (e.g. "## Product steward" -> "Product Steward" matches
    "product steward", "PRODUCT_STEWARD", etc.).
    Implementation loads the file once at module import.
    """
```

- **Precedent:** matches WQ-119 §1.3 intent (`primary_owner` "must be a
  defined role from role_descriptions.md"). Note the precedent is currently
  under-enforced in `construction_gates.py` (which checks only presence, not
  membership). This contract is an **additive** extension, not a retroactive
  tightening of `primary_owner` — WQ-UNI-177 scope is ownership on actions
  and violations, not back-filling WQ-119 enforcement. A separate ticket
  can close that gap if Product Steward wants it.
- **Case:** Match is case-insensitive on the canonical header. Whitespace
  normalized. Underscores and spaces treated as equivalent.
- **Cache:** Resolver reads the file at module import; no hot-reload. If
  role_descriptions.md changes, process restart required. Matches current
  governance artifact discipline.

### 5.3 Unresolvable role → construction failure

An unresolvable role is an `UNCONSTRUCTABLE_UNOWNED_*` failure (§4), not a
warning, not a quarantine, not a soft fallback. Discipline matches WQ-119's
treatment of speculative `source` fields.

---

## 6. Scope — which record types are covered

The ticket asks whether this contract binds only `ControlViolationRecord`
and `external_action_hold`, or also the admitted-action record upstream.

**Decision: bind all three surfaces.**

1. **`ControlViolationRecord`** (§1) — explicit in ticket.
2. **`ExternalActionHold` + `register_integration`** (§2) — explicit in
   ticket.
3. **Admitted-action records** (upstream of enforcement) — **in scope**,
   but the contract is stated as a **forward-binding obligation**:
   - The WQ-119 `primary_owner` on admitted work items already satisfies
     the "admission carries an owner" requirement for the work-queue path.
   - Where a runtime path produces an admitted-action record that does
     NOT originate from a work-queue item (e.g., direct emission from a
     writer, a posture-engine decision), that record type MUST carry the
     same owner triplet at construction, raising
     `UNCONSTRUCTABLE_UNOWNED_ACTION` on null.
   - Engineering (WQ-UNI-177) enumerates these sites as part of wiring
     and back-populates. Concrete sites called out in the ticket:
     ART-10, ART-11, posture engine, NIS2 alignment, lifecycle coverage,
     `JurisdictionConflictEngine`, `CRAComplianceEngine`.

**Why bind all three, not just two:** binding only the violation record and
the hold registration leaves the pre-violation admitted-action record as
the weak link — a path could emit an admitted action with no owner, and
the first time an owner is asserted is after the action is blocked. That
inverts the invariant. Ownership must exist at emission, not at denial.

### 6.1 `consequence_owner` vs. `primary_owner` — the enforcement-gate question

The ticket asks: does `consequence_owner` always differ from `primary_owner`,
sometimes, or only when explicitly declared?

**Decision:** They MAY coincide and MAY differ. **They are always declared
separately.** No auto-copy from `primary_owner` to `consequence_owner`.

- **Rationale for distinctness:** `primary_owner` (WQ-119) is the role
  that owns **execution** of a work item. `consequence_owner` is the role
  that owns **downstream effect** of an emitted action or recorded
  violation. These coincide when execution and consequence land on the
  same role (Engineering implements → Engineering remediates). They
  diverge when an action crosses role boundaries (Engineering executes
  against an integration whose consequence lands in Product Steward's
  surface, e.g., external disclosure).
- **Implication for WQ-UNI-177 enforcement gate:** the gate does NOT
  reject `consequence_owner == primary_owner`. It rejects
  `consequence_owner == null` or `consequence_owner` unresolvable. The
  equality case is valid and common.

---

## 7. Constraints Summary

- Additive to WQ-119 — `primary_owner` is unchanged, not weakened.
- No fabricated defaults. Null / empty / unresolvable → construction failure.
- No in-place mutation of governed artifacts (dataclasses are frozen;
  updates mean reconstruction).
- `ownership_basis` must be non-speculative (WQ-119 §1.2 discipline).
- Contract-only pass. Wiring — including the back-population of every
  writer site — belongs in WQ-UNI-177.
- Interface stability (§9): once Engineering wires the three fields per
  this contract, the contract does not churn further in WQ-UNI-177. Any
  later extension is additive and under a new ticket.

---

## 8. Blocking Questions for Product Steward

1. **Control-id literal.** The ticket prescribes
   `UCL-CTRL-UNOWNED-CONSEQUENCE` as the control identifier. Existing
   registry convention is numeric `UCL-NNN`. **This spec assigns
   `UCL-020` with `title="Consequence Ownership Binding"`.** Confirm
   whether the literal string is required for a cross-system mapping
   (external compliance framework alignment) or whether the numeric
   id + title is acceptable. If the literal is required, both the
   criticality registry and the violation-control map need to accept
   non-numeric ids — a structural change outside this contract's scope
   that should be its own ticket.

2. **role_descriptions.md authority path.** The ticket hints at
   `context/agents/role_descriptions.md`. **That file does not exist.**
   The authoritative file is `knowledge/wiki/raw/role_descriptions.md`.
   This spec uses the wiki/raw path. Confirm this is correct, or that
   a move/copy to `context/agents/` should be done first under a
   separate ticket.

3. **WQ-119 `primary_owner` back-enforcement.** §5.2 notes that WQ-119's
   stated "must resolve against role_descriptions.md" rule is currently
   under-enforced in `construction_gates.py`. This contract does NOT
   retroactively tighten it. Confirm that's the right split, or open a
   separate ticket to close that gap.

---

## 9. Handoff Packet to Engineering (WQ-UNI-177)

```yaml
signal: implementation
primary_owner: Engineering
supporting_roles:
  - QA Tester
  - Runtime Truth Keeper
task_goal: >
  Wire consequence_owner, accountable_role, and ownership_basis across
  ControlViolationRecord, ControlViolationWriter, ExternalActionHoldRegistry,
  and the admitted-action emission paths identified in WQ-UNI-176 §6. Register
  UCL-020 / GOV-R011 per §3. Back-populate all existing registration and
  violation-emission sites. Do not introduce defaults, do not weaken WQ-119.
inputs:
  - context/governance/consequence_ownership_contract.md  (this spec)
  - runtime/compliance/control_violation_writer.py:40     (ControlViolationRecord)
  - runtime/admissibility/external_action_hold.py:57,103  (ExternalActionHold, register)
  - runtime/compliance/invariant/violation_control_map.py (add GOV-R011)
  - runtime/compliance/invariant/ucl_criticality_registry.py (add UCL-020)
  - knowledge/wiki/raw/role_descriptions.md               (resolver source)
  - runtime/admissibility/construction_gates.py           (failure-type precedent)
  - runtime/admissibility/queue_ingestion_gate.py         (speculative-source pattern to reuse)
  - Enumerated back-population sites:
      ART-10 writer, ART-11 writer, posture engine, NIS2 alignment,
      lifecycle coverage, JurisdictionConflictEngine, CRAComplianceEngine
constraints:
  - Additive to WQ-119 — do not alter primary_owner semantics.
  - No silent defaults. Null / empty / unresolvable → UNCONSTRUCTABLE_UNOWNED_* failure.
  - Keyword-only placement for new register_integration fields; no positional default.
  - Frozen dataclass discipline preserved — new fields are required attributes.
  - ownership_basis rejects speculative-language patterns (see §1.3).
  - Resolver loads role_descriptions.md once at module import; no hot-reload.
  - Do not retroactively tighten WQ-119 primary_owner enforcement in this ticket.
  - Do not change HoldResult.
  - Do not introduce submitter_role (out of scope per §1.4).
  - Every back-populated writer site passes all three fields explicitly —
    no helper that defaults one from another.
stop_condition:
  - All three data surfaces (record, hold, registration) require the three new fields.
  - UCL-020 and GOV-R011 registered; violation-control map returns the new entry.
  - All enumerated back-population sites pass through the new contract without regression.
  - Unit tests cover: null / empty / whitespace / unresolvable / speculative on each of the three fields on each of the three surfaces.
  - No call site remains that constructs a ControlViolationRecord or registers an integration without passing the three fields.
handoff_to: Engineering
interface_stability_guarantee: >
  The three fields named in this contract (consequence_owner, accountable_role,
  ownership_basis), their types (str), their required status, their validation
  rules (non-empty, resolvable via resolve_role, non-speculative for basis), and
  the two failure-type constants (UNCONSTRUCTABLE_UNOWNED_ACTION,
  UNCONSTRUCTABLE_UNOWNED_VIOLATION) are stable. Engineering may choose the
  exception class shape and the resolver implementation detail. No further
  contract revisions will ship under WQ-UNI-176 once WQ-UNI-177 is in flight.
```

---

## 10. Scope-Split Decision (WQ-UNI-176 ↔ WQ-UNI-177)

**Decision: accept the split as proposed.**

- WQ-UNI-176 (this ticket, Architect): contract only. Field names, types,
  validation rules, failure-type constants, control/rule id assignments,
  scope decision, resolution rule. No code changes.
- WQ-UNI-177 (Engineering): wiring. Signature change, dataclass additions,
  registry entries, resolver implementation, back-population across the
  enumerated writer sites, failure raising.

This split respects the constraint "do not change both sides of the
interface in one pass" (CLAUDE.md Debugging Rules). The contract here is
the single side Architect owns. Engineering then updates both dataclass
definition and all callers in WQ-UNI-177 as one coordinated wiring pass —
which is a single side from the interface-change standpoint (the runtime
side), with the governance spec already ratified as the stable reference.

---

## Authority

This document is the canonical definition for WQ-UNI-176.
It ratifies the three-field extension to `ControlViolationRecord`, the
three-field extension to `register_integration()`, the new UCL-020 /
GOV-R011 control pair, the two typed failure modes, and the resolution
discipline against `role_descriptions.md`.

Engineering (WQ-UNI-177) implements the wiring.
QA validates per §4 failure modes and §1/§2 field presence on every path.
Runtime Truth Keeper confirms no silent-default path remains.
Product Steward answers §8 before Engineering begins.
