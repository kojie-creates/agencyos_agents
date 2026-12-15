# Incident pipeline — canonical-with-projections (2026-05-02)

**Ticket:** WQ-UNI-3154
**Status:** authoritative architecture decision

## Three-schema landscape

```
                 +------------------------------------------+
                 |  CANONICAL: V110 IncidentRecord          |
                 |  runtime/compliance/incident_response/   |
                 |    schema.py                             |
                 |    engine.py  (sole canonical writer)    |
                 +--------------------+---------------------+
                                      |
                  +-------------------+--------------------+
                  |                                        |
                  v                                        v
   +-------------------------------+      +-------------------------------+
   | PROJECTION (read-only)        |      | PROMOTION (one-way write)     |
   | runtime/incident/projection.  |      | ControlViolationRecord        |
   |   project_canonical_to_v275() |      |   -> canonical V110 via       |
   |                               |      |   canonical_incident_emit()   |
   | runtime/incident/schema.py    |      | runtime/compliance/           |
   |   V275 IncidentRecord         |      |   control_violation_writer.py |
   |   (lightweight legacy shape   |      |                               |
   |    for runtime/oncalls)       |      |                               |
   +-------------------------------+      +-------------------------------+
```

## Field equivalence — V110 (canonical) → V275 (projection)

| V275 field | V110 source | Mapping rule |
|---|---|---|
| incident_id | incident.incident_id | identity |
| rule_id | detection_inputs[0].control_id, else "ucl_unknown" | first-input fallback |
| decision_id | ucl_014_binding | identity (audit anchor) |
| severity | incident.severity | CRITICAL→critical, HIGH→high, MEDIUM→medium, LOW/INFORMATIONAL→low |
| escalation_action | derived from severity | critical→require_approval; high→block; medium/low→notify |
| detail | incident.description | identity |
| created_at | parse(incident.created_at) | ISO8601 → datetime |
| resolved_at | parse(incident.updated_at) iff current_phase==LESSONS_LEARNED, else None | phase-derived |
| resolution_note | "phase=lessons_learned" iff resolved, else None | derived |

## Field equivalence — ControlViolationRecord → V110 IncidentRecord (promotion)

| V110 field | source |
|---|---|
| incident_id | uuid4() |
| title | f"Control violation: {control_id}" |
| description | f"{violation_type} on {control_id} by {actor_id}" |
| category | CONTROL_VIOLATION |
| severity | HIGH if blocked else MEDIUM |
| current_phase | DETECTION |
| detected_at | violation.detected_at |
| created_at, updated_at | now() ISO8601 |
| detection_inputs | (DetectionInput(source=WQ_UNI_007_UCL, control_id=..., ...),) |
| evidence | () |
| assigned_responder | violation.accountable_role |
| escalation_level | 1 if blocked else 0 |
| sec_reg_sci_flag | False |
| ucl_014_binding | f"ucl_014:control_violation:{control_id}" |

## Write-path rules

1. **Canonical write authority:** only `runtime/compliance/incident_response/engine.py::IncidentResponseEngine.detect()` produces a canonical V110 IncidentRecord.
2. **V275 write path:** `runtime/incident/classifier.py::IncidentClassifier.classify()` is retained as a *projection-producer* for the `runtime/oncalls/` lightweight consumer surface. It MUST NOT be treated as canonical state.
3. **CV writer promotion:** `runtime/compliance/control_violation_writer.py::canonical_incident_emit()` MUST be called whenever a `ControlViolationRecord` is created in production code. It returns a canonical V110 IncidentRecord.
4. **Projection direction:** V110 → V275 only. V275 → V110 promotion is forbidden (information loss).

## Drift detection

- **Lint** (`tools/lint/incident_canonical_writer_lint.py`):
  - Rejects construction `IncidentRecord(...)` (V275 shape, identified by literal kwarg `escalation_action=`) outside `runtime/incident/classifier.py` and `runtime/incident/projection.py`.
  - Warns on `ControlViolationRecord(...)` construction in modules that do not also import `canonical_incident_emit` or the `IncidentResponseEngine`.
  - Warn-mode (exit 0) initial pass; promote to fail-mode after one ratchet cycle.
- **Round-trip invariant test:** `tests/test_wq_uni_3154_incident_projection.py` constructs a canonical V110 IncidentRecord, projects to V275, asserts every V275 field maps deterministically and is consumable by `runtime/oncalls/escalation.py::SLAViolationEscalator`.

## No-migration note

`runtime_state/` audited 2026-05-02: zero persisted V275 IncidentRecord files (no SQLite, JSON, or JSONL). Clean cut. No data migration required.
