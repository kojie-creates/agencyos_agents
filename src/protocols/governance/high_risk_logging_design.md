# WQ-UNI-077 — AI High-Risk Logging & Oversight Engine: Architectural Design

**Status:** Architectural Design Record  
**Date:** 2026-04-14  
**Primary Owner:** Architect  
**Signal:** product_feature

---

## Purpose

Ensure continuous logging and oversight for all high-risk AI system operations per EU AI Act requirements. The High-Risk Logging Engine provides deterministic, append-only logging of all high-risk AI decisions with full traceability and human oversight capture.

---

## Design Principles

1. **Comprehensive Logging:** All high-risk AI decisions must be logged — no implicit or missing logs.
2. **Deterministic Replay:** Same inputs always produce same log outputs for audit verification.
3. **Failure on Missing:** Missing log entries result in failure state — execution cannot proceed.
4. **API-Level Coverage:** All API interactions involving high-risk decisions are captured.
5. **Oversight Integration:** Human oversight interactions are explicitly recorded with temporal validity.
6. **Schema Contract Compliance:** Logging conforms to defined schema contracts — no downstream dependency on incomplete logs.

---

## Section 1 — High-Risk Decision Schema

### 1.1 RiskLevel Enum (Closed Taxonomy)

```python
class RiskLevel(str, Enum):
    UNCLASSIFIED = "unclassified"     # Risk not yet evaluated
    MINIMAL = "minimal"               # Minimal risk per EU AI Act
    LIMITED = "limited"               # Limited risk per EU AI Act
    HIGH = "high"                     # High risk per EU AI Act Annex III
    UNACCEPTABLE = "unacceptable"     # Prohibited practices
```

### 1.2 HighRiskDecisionRecord Dataclass

```python
@dataclass(frozen=True)
class HighRiskDecisionRecord:
    """Immutable record of a high-risk AI decision."""
    record_id: str
    system_id: str                    # AI system making decision
    decision_id: str                  # Unique decision identifier
    risk_level: RiskLevel             # Classified risk level
    decision_type: str                # Type of decision (e.g., "credit_scoring", "hiring")
    input_data_hash: str              # SHA256 of input data
    output_data_hash: str             # SHA256 of output/decision
    timestamp: str                    # ISO8601 UTC
    api_endpoint: str                 # API endpoint that triggered decision
    user_id: Optional[str]            # User who initiated request
    supervisor_id: Optional[str]      # Human supervisor (if oversight applied)
    oversight_applied: bool           # Whether human oversight was applied
    log_completeness: str             # "complete" | "incomplete" | "validated"
```

### 1.3 OversightInteractionRecord Dataclass

```python
@dataclass(frozen=True)
class OversightInteractionRecord:
    """Record of human oversight interaction with high-risk decision."""
    interaction_id: str
    decision_record_id: str           # References HighRiskDecisionRecord
    supervisor_id: str                # Human supervisor identifier
    interaction_type: str             # "pre_approval", "post_review", "intervention"
    decision_outcome: str             # "approved", "rejected", "modified", "no_action"
    rationale: str                    # Human-provided rationale
    timestamp: str                    # ISO8601 UTC
    review_duration_seconds: int      # Time spent reviewing
```

### 1.4 LoggingComplianceReport Dataclass

```python
@dataclass(frozen=True)
class LoggingComplianceReport:
    """EU AI Act compliance report for high-risk logging."""
    report_id: str
    generated_at: str                 # ISO8601 timestamp
    reporting_period_start: str       # ISO8601 timestamp
    reporting_period_end: str         # ISO8601 timestamp
    total_decisions: int              # Total high-risk decisions
    logged_decisions: int             # Decisions with complete logs
    missing_logs: int                 # Decisions with incomplete logs
    oversight_interactions: int       # Human oversight interactions
    compliance_rate: float            # logged_decisions / total_decisions
    decision_details: List[HighRiskDecisionRecord]
```

---

## Section 2 — Logging Requirements (EU AI Act)

### 2.1 Article 12 Compliance: Record-Keeping

Per EU AI Act Article 12, high-risk AI systems must maintain logs that enable:
- Traceability of system operation
- Monitoring of system behavior
- Detection of anomalies
- Post-market surveillance

### 2.2 Mandatory Log Fields

Every high-risk decision log must contain:
| Field | Purpose | EU AI Act Reference |
|-------|---------|---------------------|
| `record_id` | Unique identifier | Annex VIII, Section 2 |
| `system_id` | System identification | Annex VIII, Section 1 |
| `decision_id` | Decision traceability | Annex VIII, Section 2 |
| `risk_level` | Risk classification | Article 6 |
| `input_data_hash` | Input traceability | Annex VIII, Section 3 |
| `output_data_hash` | Output traceability | Annex VIII, Section 3 |
| `timestamp` | Temporal validity | Annex VIII, Section 2 |
| `api_endpoint` | Operation context | Annex VIII, Section 2 |
| `oversight_applied` | Human oversight flag | Article 14 |

### 2.3 Log Retention Requirements

- Minimum retention: 10 years (Article 23)
- Immutable after creation (append-only)
- Tamper-evident (hash verification)

---

## Section 3 — API-Level Trace Integration

### 3.1 Decision Trace Capture

All API endpoints that trigger high-risk decisions must:
1. Generate unique `decision_id` per request
2. Compute input/output data hashes
3. Record API endpoint and method
4. Capture user context (user_id, session)
5. Log before response is returned

### 3.2 Trace Completeness Validation

```
REQUEST_RECEIVED
    ↓
RISK_LEVEL_EVALUATED
    ↓
HIGH_RISK_DETECTED → LOG_ENTRY_CREATED
    ↓                      ↓
LOG_COMPLETENESS_CHECK ← HASH_COMPUTED
    ↓
LOG_VALID → PROCEED
    ↓
LOG_INCOMPLETE → FAIL (execution blocked)
```

### 3.3 Integration with Causal Trace

Logging events integrate with `runtime/diagnostics/causal_trace.py`:
- `HIGH_RISK_DECISION_LOGGED` — decision record created
- `OVERSIGHT_INTERACTION_LOGGED` — human oversight captured
- `LOG_COMPLETENESS_VALIDATED` — log validation completed

---

## Section 4 — Oversight Capture Mechanism

### 4.1 Oversight Integration Points

Integrates with WQ-UNI-062 (Supervisory System Layer):
- `SupervisorAssignment` → links supervisor to high-risk system
- `InterventionRecord` → captured as `OversightInteractionRecord`
- `SupervisoryHandoffPacket` → triggers oversight logging

### 4.2 Oversight Workflow

```
HIGH_RISK_DECISION_CREATED
    ↓
OVERSIGHT_REQUIRED? (per SupervisorAssignment)
    ↓
YES → SUPERVISOR_NOTIFIED
    ↓
SUPERVISOR_REVIEWS → DECISION_MADE
    ↓
OVERSIGHT_INTERACTION_LOGGED
    ↓
EXECUTION_PROCEEDS
```

### 4.3 Review Duration Tracking

- `review_duration_seconds` tracked for compliance analysis
- Alerts for excessively long/short reviews (potential rubber-stamping)
- Integrates with WQ-315 (Human Decision Quality Monitor)

---

## Section 5 — Validation & Replay Mechanism

### 5.1 Deterministic Replay

Replay validation verifies:
- Same `input_data_hash` → same `output_data_hash`
- Log entry exists for every high-risk decision
- Oversight interactions match supervisor assignments

### 5.2 Completeness Validation

```python
def validate_log_completeness(record: HighRiskDecisionRecord) -> bool:
    required_fields = [
        "record_id", "system_id", "decision_id",
        "risk_level", "input_data_hash", "output_data_hash",
        "timestamp", "api_endpoint"
    ]
    return all(getattr(record, f) is not None for f in required_fields)
```

### 5.3 Hash Verification

```python
def verify_decision_hash(input_data: Dict, output_data: Dict, 
                         recorded_input_hash: str, recorded_output_hash: str) -> bool:
    computed_input = sha256(json.dumps(input_data, sort_keys=True))
    computed_output = sha256(json.dumps(output_data, sort_keys=True))
    return computed_input == recorded_input_hash and computed_output == recorded_output_hash
```

---

## Section 6 — Files to Implement

### Schema Layer
- `runtime/governance/high_risk_logging_schema.py`
  - `RiskLevel` enum (5 levels)
  - `HighRiskDecisionRecord` dataclass
  - `OversightInteractionRecord` dataclass
  - `LoggingComplianceReport` dataclass
  - `RISK_LEVELS` frozenset

### Store Layer
- `runtime/governance/high_risk_logging_store.py`
  - `HighRiskDecisionStore` (append-only, indexed by system_id, decision_id, risk_level)
  - `OversightInteractionStore` (append-only, indexed by decision_record_id, supervisor_id)
  - `LoggingComplianceStore` (append-only reports)

### Engine Layer
- `runtime/governance/high_risk_logging_engine.py`
  - `HighRiskLoggingEngine`
    - `log_decision()` — create decision record
    - `log_oversight_interaction()` — capture oversight
    - `validate_log_completeness()` — verify required fields
    - `verify_decision_hash()` — replay validation
    - `generate_compliance_report()` — EU AI Act report
    - `get_decisions_by_system()` — query by system
    - `get_missing_logs()` — identify gaps

### Test Layer
- `runtime/governance/test_wq_uni_077_high_risk_logging.py`
  - Schema tests (enums, dataclasses)
  - Store tests (append, query, indexing)
  - Engine tests (logging, validation, replay)
  - Integration tests (full workflow with oversight)

### Causal Trace Integration
- `runtime/diagnostics/causal_trace.py`
  - Add `HIGH_RISK_DECISION_LOGGED = "high_risk_decision_logged"`
  - Add `OVERSIGHT_INTERACTION_LOGGED = "oversight_interaction_logged"`
  - Add `LOG_COMPLETENESS_VALIDATED = "log_completeness_validated"`

---

## Section 7 — Success Criteria Validation

| Criterion | Validation Method |
|-----------|-------------------|
| All high-risk decisions logged | HighRiskDecisionStore query + count |
| Human oversight captured | OversightInteractionRecord for each supervised decision |
| API-level trace coverage | api_endpoint field populated for all records |
| Deterministic replay | Hash verification passes |
| Missing logs fail | validate_log_completeness() returns false → execution blocked |

---

## Section 8 — Authority Alignment

**Upstream Dependencies:**
- WQ-UNI-062 (Supervisory System Layer) — oversight integration
- WQ-UNI-048 (AI System Classification) — risk classification input
- WQ-315 (Human Decision Quality) — oversight quality monitoring

**Downstream Consumers:**
- EU AI Act compliance reporting
- Post-market surveillance systems
- Audit/forensics systems
- Incident response

---

## Handoff To: Engineering

**Task Goal:** Implement high-risk logging engine per this design record.

**Constraints:**
- Closed taxonomy for `RiskLevel` (5 levels only)
- Append-only stores with thread-safe operations
- Deterministic replay via hash verification
- Causal trace integration required
- 30+ tests covering schema, stores, engine, integration

**Stop Condition:**
- All files implemented
- Tests passing (100%)
- Causal trace events registered
- Pattern consistency with WQ-UNI-045/048/049/062
