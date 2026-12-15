# L2 Cognitive/Ontological Layer — Semantic Binding Gate

**WQ ticket:** WQ-UNI-3063 (P2)
**Stage:** architect_design
**Contract Version:** 1.0.0
**Created:** 2026-04-27
**IP Owner:** Kojie / InnerLight OS (not Niti Logic)

---

## Preamble

OBEXGATE knows what state is (L1) and what should be allowed (L3/EVF), but has no layer that validates what state means. Semantic drift between state representation and policy interpretation goes undetected. In multi-agent chains, different agents may interpret the same L1 state differently before it reaches EVF, producing divergent admissibility decisions.

This design defines a **semantic binding gate** that validates the unambiguous interpretation of state representation **before** L3 policy (EVF) applies to it. It runs after L1 substrate integrity is confirmed and before field-ID mapping resolves field labels.

The L2 gate is Kojie's IP. It is a semantic pre-condition for Niti Logic's EVF framework, not a modification of it.

---

## Section A — Dependency Assessment: WQ-UNI-3063 on 3062

### A.1 Dependency Nature

L2 (semantic binding) depends on L1 (substrate integrity) because: **semantics of a corrupt substrate are undefined**. If the data is not what it claims to be (L1 failure), determining what it means (L2) is meaningless.

The dependency is a **pipeline ordering constraint**, not a design blocker. The L2 design does not require L1 implementation feedback because:

1. L1's contract signature (SubstrateIntegrityRequest -> SubstrateIntegrityResult with integrity_token) is defined as part of this design pass
2. L2 only needs the presence of an integrity_token (proof that L1 passed), not L1's internals
3. L1 and L2 have separate module boundaries with a simple sequential contract

### A.2 Verdict: Both Can Be Designed Simultaneously

**Yes.** The two tickets share an architectural session in this design pass. L1 defines the upstream contract; L2 defines the downstream one. They share no internal state and have separate module ownership.

Implementation order must be: L1 first, then L2 (because L2's test fixtures depend on L1's integrity_token flow).

---

## Section B — Pipeline Position

### B.1 Where L2 Slots In

```
Upstream Data Source
      |
      v
+------------------+
| L1 SUBSTRATE     |  (WQ-UNI-3062)
| INTEGRITY GATE   |
+------------------+
      | PASS (integrity_token)
      v
+------------------+
| L2 SEMANTIC      |  <-- THIS DESIGN
| BINDING GATE     |
+------------------+
      | PASS (semantic_token)
      v
+------------------+
| FIELD-ID MAPPING |  (WQ-UNI-3032/3034)
+------------------+
      |
      v
+------------------+
| EVF INTAKE       |  (Niti Logic)
+------------------+
      |
      v
+------------------+
| PRISM / OBEXGATE |
+------------------+
```

### B.2 Pre-Gate vs Post-Gate Decision

The L2 gate is a **pre-gate** to EVF intake, not a post-gate check. Rationale:

1. **Semantics must be bound before policy applies**: EVF evaluates field values against policy rules. If the meaning of those values is ambiguous, the EVF evaluation is unreliable regardless of EVF's internal correctness.
2. **Field-ID mapping needs semantic clarity**: The field-ID mapper (WQ-UNI-3032/3034) translates between Amelie's DOCX identifiers and internal field_ids. If the source values have ambiguous semantics, the mapping produces unreliable results.
3. **Multi-agent handoff integrity**: In Hood step 26 multi-agent chains, Agent A produces state that Agent B reads before submitting to EVF. L2 ensures Agent B's interpretation matches Agent A's intent before EVF is invoked.

---

## Section C — Validation Checks

### C.1 Semantic Type Verification (ST)

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| ST-001 | field_semantic_type | Every field has a declared semantic type (not just a schema type) that constrains interpretation | BLOCK |
| ST-002 | value_type_conformance | The field value's actual type matches its declared semantic type | BLOCK |
| ST-003 | enumeration_bounds | The field value falls within the legal enumeration or range for its semantic type | FLAG if unusual; BLOCK if out-of-range |
| ST-004 | unit_dimension_match | Numeric fields have declared units; the value's implied units match (e.g., metres vs feet) | BLOCK |

### C.2 Cross-Field Consistency (CF)

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| CF-001 | intra_domain_consistency | Fields within the same EVF domain do not contradict each other | FLAG |
| CF-002 | cross_domain_dependency | If Domain A's field value implies a constraint on Domain B's field, check consistency | FLAG |
| CF-003 | temporal_sequence_logic | If fields represent time-series data, the sequence makes logical sense | BLOCK if impossible; FLAG if unusual |

### C.3 Multi-Agent Semantic Register (MR)

This is the most architecturally significant check. It validates that when multiple agents handle the same state, their interpretations converge.

| Check ID | Name | What It Validates | Failure Mode |
|----------|------|-------------------|--------------|
| MR-001 | semantic_register_entry | Each agent that touched this state recorded its interpretation in the semantic register | BLOCK |
| MR-002 | interpretation_convergence | All agents' recorded interpretations of the same field agree | BLOCK on divergence |
| MR-003 | handoff_integrity | At each agent handoff point, the receiving agent's interpretation matches the sending agent's | BLOCK |
| MR-004 | null_interpretation_safety | If any agent recorded "unknown"/"unable to interpret" for a field, downstream must not proceed without explicit override | BLOCK |

### C.4 Semantic Register Data Structure

```python
@dataclass(frozen=True)
class SemanticRegisterEntry:
    """An agent's recorded interpretation of a field's meaning."""
    agent_id: str
    field_id: str
    interpreted_value: Any           # What the agent believes this value means
    semantic_type: str               # Declared semantic type (e.g., "patient_id", "risk_score")
    confidence: Literal["high", "medium", "low"]
    interpretation_timestamp: str    # ISO8601 UTC
    provenance_ref: str | None       # What input produced this interpretation

@dataclass(frozen=True)
class SemanticRegister:
    """Collective record of all agents' interpretations of a state snapshot."""
    snapshot_id: str                 # Links to the L1 substrate snapshot
    entries: tuple[SemanticRegisterEntry, ...]
    conflicts: tuple[SemanticConflict, ...]  # Detected by MR-002
```

---

## Section D — Integration with Witness Tetrad / Multi-Agent Handoffs (Hood Step 26)

### D.1 Witness Tetrad Mapping

| Witness Primitive | L2 Expression |
|-------------------|---------------|
| Deed | Agent produces an interpretation of state (semantic binding act) |
| Witness | Semantic register entry — the agent attests to its interpretation |
| Testimony | The semantic register itself — a collective record of all interpretations |
| Arbiter | L2 gate examines convergence; divergent interpretations are rejected |

### D.2 Hood Step 26 (Multi-Agent Handoff)

Hood step 26 describes multi-agent handoff where governance must survive agent boundaries. The L2 semantic register is the mechanism:

1. Agent A reads L1 substrate and records its interpretation in the semantic register (MR-001)
2. Agent A hands off to Agent B
3. Agent B reads the same L1 substrate and records its interpretation (MR-001)
4. L2 gate checks convergence (MR-002): does A's interpretation match B's?
5. If divergent: BLOCK — escalation notifies both agents
6. If convergent: PASS — semantic_token issued, flow continues to field-ID mapping and EVF

### D.3 Multi-Agent Scale Impact

At single-agent scale (MVP), L2 is lower-severity because one agent cannot diverge from itself. At multi-agent scale, L2 becomes critical because silent semantic divergence is architecturally invisible without the register.

The semantic register is the structural mechanism that makes semantic divergence **visible** rather than **silent**. This is consistent with the Witness tetrad's core principle: the author of a claim cannot be its final verifier.

---

## Section E — Module Boundary

### E.1 Placement Decision: Standalone Module

**Standalone.** The L2 gate lives in `runtime/semantic/` (which already exists with `validator.py` and `rejection_log.py`), extended with new files.

Rationale:
- Semantic binding is conceptually distinct from substrate integrity (L1) and policy evaluation (L3/EVF)
- A standalone module can be independently versioned, tested, and composed into the pipeline
- The existing `SemanticValidator` in `runtime/semantic/validator.py` provides structural validation; L2 adds semantic type and interpretation validation

### E.2 New and Modified Files

All changes live in `runtime/semantic/` (Kojie's IP — no changes to `runtime/evf/`):

| File | Change | Responsibility |
|------|--------|----------------|
| `runtime/semantic/semantic_register.py` | NEW | `SemanticRegister`, `SemanticRegisterEntry`, `SemanticConflict` data structures + in-memory store |
| `runtime/semantic/binding.py` | NEW | `SemanticBindingGate` orchestrator — runs all 12 checks, produces verdict |
| `runtime/semantic/types.py` | NEW | `SemanticType`, `SemanticTypeRegistry` — defines the semantic type vocabulary |
| `runtime/semantic/consistency.py` | NEW | Cross-field consistency checks (CF-001 through CF-003) |
| `runtime/semantic/validator.py` | EXTEND | Add semantic-type-aware validation path (calls ST-001 through ST-004) |
| `runtime/semantic/__init__.py` | EXTEND | Re-export new public types |

No changes to `runtime/evf/` (Niti Logic IP boundary).

### E.3 `runtime/semantic/binding.py` — Orchestrator Contract

```python
class SemanticBindingGate:
    """
    L2 Semantic Binding Gate — validates that state representation has
    unambiguous interpretation before L3 policy (EVF) applies.
    """

    def __init__(
        self,
        semantic_type_registry: SemanticTypeRegistry,
        consistency_checker: CrossFieldConsistencyChecker,
        semantic_register_store: SemanticRegisterStore,
        rejection_log: SemanticRejectionLog,
    ) -> None: ...

    def evaluate(
        self,
        substrate_result: SubstrateIntegrityResult,
        payload: dict[str, Any],
        semantic_register: SemanticRegister | None,
    ) -> SemanticBindingResult:
        """
        Run all L2 checks in order: ST -> CF -> MR.
        Requires L1 integrity_token to be valid (proof that L1 passed).

        Returns verdict + binding_token if PASS/FLAG.
        """
        ...

@dataclass(frozen=True)
class SemanticBindingResult:
    verdict: GateVerdict
    stage_results: tuple[StageResult, ...]
    blocked_at: str | None
    evaluated_at: str
    manifest_hash: str
    binding_token: str | None        # Required by field-ID mapper
    semantic_register: SemanticRegister | None  # Updated register with L2 findings
```

---

## Section F — Failure Escalation

### F.1 BLOCK Escalation

1. `SemanticBindingResult` persisted to a `semantic_rejections` table (Supabase)
2. Field-ID mapping does not proceed — semantic_token is None
3. A `SemanticRejection` event is emitted with full detail:
   - Which check(s) failed
   - Which agents' interpretations diverged (if MR checks)
   - The fields involved
   - The conflicting interpretations
4. Escalation notification to operator surface
5. In multi-agent case: notification to both agents that their interpretations diverged

### F.2 FLAG Escalation

1. Semantic flag attached to the session metadata
2. Field-ID mapping and EVF proceed, but the flag is visible in audit trail
3. Flagged fields are highlighted in the EVF intake UI
4. Dashboard surfaces semantic warnings alongside substrate warnings

### F.3 Supabase Persistence

```sql
create table if not exists semantic_rejections (
  rejection_id      text primary key,
  manifest_hash     text not null,
  snapshot_id       text not null,        -- Links to L1 substrate snapshot
  verdict           text not null,
  blocked_at        text,
  stage_results     jsonb not null,
  evaluated_at      timestamptz not null,
  semantic_register jsonb,                -- Full register at time of rejection
  created_at        timestamptz default now()
);

create table if not exists semantic_register (
  entry_id          text primary key,
  snapshot_id       text not null,
  agent_id          text not null,
  field_id          text not null,
  interpreted_value jsonb not null,
  semantic_type     text not null,
  confidence        text not null,
  interpretation_timestamp timestamptz not null,
  provenance_ref    text,
  created_at        timestamptz default now()
);

create index if not exists semantic_register_snapshot_idx
  on semantic_register (snapshot_id);
create index if not exists semantic_register_agent_idx
  on semantic_register (snapshot_id, agent_id);
```

---

## Section G — Semantic Type Registry

### G.1 Purpose

The `SemanticTypeRegistry` declares what semantic types exist and what constraints they impose. This is the vocabulary that all agents must use when recording interpretations.

### G.2 MVP Semantic Types (Initial)

```python
@dataclass(frozen=True)
class SemanticType:
    name: str
    description: str
    value_type: type                    # Expected Python type (str, int, float, bool)
    enumeration: tuple[str, ...] | None  # Legal values if bounded
    unit: str | None                    # For numeric types: "years", "currency_USD", etc.
    validation_rule: str | None         # Regex or expression reference

# MVP types (extensible via registry):
SEMANTIC_TYPES = {
    "patient_id":         SemanticType("patient_id", "Unique patient identifier", str, None, None, r"^[A-Z0-9]{6,12}$"),
    "risk_score":         SemanticType("risk_score", "Numerical risk assessment", float, None, "0.0-1.0", None),
    "system_identifier":  SemanticType("system_identifier", "System or agent ID", str, None, None, r"^[a-z0-9_-]{3,32}$"),
    "governance_status":  SemanticType("governance_status", "Status in governance lifecycle", str, ("draft", "in_progress", "validated", "submitted", "evaluated"), None, None),
    "timestamp_iso8601":  SemanticType("timestamp_iso8601", "ISO8601 UTC timestamp", str, None, None, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$"),
    "evidence_class":     SemanticType("evidence_class", "Class of evidence artefact", str, ("direct", "derived", "attested", "inferred"), None, None),
    "confidence_level":   SemanticType("confidence_level", "Interpretation confidence", str, ("high", "medium", "low"), None, None),
}
```

---

## Section H — Open Questions for Amelie (Niti Logic)

1. **Semantic register API**: Does Niti's EVF intake API need to read from the semantic register, or is it solely a Kojie-side pre-gate concern? If EVF should read semantic metadata, what format?

2. **Semantic type alignment**: Are there semantic types already implicit in the EVF field schema that should be formally declared? The 74 EVF fields (v2) each carry implicit semantics — should those be declared as `SemanticType` entries?

3. **Multi-agent handoff protocol**: Does Niti's architecture account for multi-agent handoffs (Hood step 26)? Is there existing infrastructure for agent identity/interpretation tracking that L2 should integrate with?

4. **Field-ID mapping semantic context**: Should the field-ID mapper (WQ-UNI-3032/3034) consume semantic register data to resolve ambiguous DOCX label mappings? If the DOCX has a field labelled "Risk Score" without units, should the semantic register disambiguate?

5. **Confidence threshold**: What confidence level should the L2 gate require for MVP vs. production? (Proposal: BLOCK on `low` confidence for all checks in production; only BLOCK on `low` for MR checks in MVP.)

---

## Section I — Ownership and Constraints

| Concern | Owner | Constraint |
|---------|-------|------------|
| L2 semantic binding gate | Kojie | `runtime/semantic/binding.py` — no EVF internals access |
| Semantic type registry | Kojie | `runtime/semantic/types.py` — additive; extensible via registration |
| Semantic register | Kojie | `runtime/semantic/semantic_register.py` — in-memory MVP; Supabase persistence for production |
| Cross-field consistency | Kojie | `runtime/semantic/consistency.py` — domain-specific rules; extensible |
| L1 integrity token consumption | Kojie | L2 requires L1's `integrity_token` as input; no L1 internals |
| EVF intake entry contract | Niti Logic | Unchanged — L2 is a pre-gate, not an EVF modification |
| Multi-agent agent identity | Shared | Kojie provides semantic register; agents (any provider) write to it |
| Supabase persistence tables | Kojie | New tables in separate migration from L1 |

---

## Section J — Design Pass Verdict

### J.1 Simultaneous Design Feasibility

| Criterion | Assessment |
|-----------|------------|
| L1 contract defined? | Yes — `SubstrateIntegrityRequest -> SubstrateIntegrityResult` |
| L2 depends on L1 internals? | No — only on `integrity_token` existence |
| Shared module boundaries? | No — `runtime/substrate/` vs `runtime/semantic/` |
| Sequential pipeline ordering? | Yes — L1 then L2, enforced at boot sequence |
| Implementation ordering required? | L1 must be implemented first (L2 test fixtures depend on L1 flow) |

**Verdict**: Both tickets designed simultaneously in this pass. Implementation must order: WQ-UNI-3062 first, then WQ-UNI-3063.

### J.2 Combined Pipeline Signature

```
L1 SubstrateIntegrityGate.evaluate(manifest, payload)
  -> SubstrateIntegrityResult(verdict, integrity_token)
  -> IF PASS/FLAG AND integrity_token present:
       L2 SemanticBindingGate.evaluate(integrity_token, payload, register)
         -> SemanticBindingResult(verdict, binding_token)
         -> IF PASS/FLAG AND binding_token present:
              FieldIDMapper.map(integrity_token, binding_token, payload)
                -> MappedPayload
                  -> EVFIntakeEngine.begin_intake(mapped_payload)
```

---

## Attestation

```
wq_id: WQ-UNI-3063
phase: architect_design
contract_version: 1.0.0
attested_by: architect-harness
attested_at: 2026-04-27
design_contract_path: knowledge/wiki/design/l2_cognitive_ontological_layer.md
sections_completed: [
  dependency_assessment, pipeline_position, validation_checks,
  witness_tetrad_integration, module_boundary, failure_escalation,
  semantic_type_registry, open_questions, ownership, design_pass_verdict
]
ip_boundary: Kojie — runtime/semantic/ (pre-EVF, pre-Niti)
design_simultaneous_with: WQ-UNI-3062 (L1)
implementation_order: WQ-UNI-3062 before WQ-UNI-3063
ready_for_approval_gate: true
```
