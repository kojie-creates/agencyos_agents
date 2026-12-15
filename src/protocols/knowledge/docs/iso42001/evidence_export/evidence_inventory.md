# ISO 42001 Evidence Inventory

Generated: 2026-05-22
Tickets: WQ-UNI-3533

## Code Modules (Runtime)

| Path | Type | Clauses Supported | Verification |
|------|------|-------------------|--------------|
| `runtime/compliance/iso_42001/engine.py` | Umbrella engine | 4.4, All | `python -c "from runtime.compliance.iso_42001 import ISO42001Engine; e = ISO42001Engine(); print(e.coverage_summary())"` |
| `runtime/compliance/iso_42001/requirement_matrix.py` | Truth register | All | `python -c "from runtime.compliance.iso_42001.requirement_matrix import register; print(register.certification_readiness())"` |
| `runtime/compliance/iso_42001/risk_assessment.py` | Engine | 6.1, 8.2, 8.3, A.8.2 | `pytest runtime/compliance/iso_42001/ --no-cov -q -k risk` |
| `runtime/compliance/iso_42001/ai_objectives.py` | Engine | 6.2, A.5.1, A.5.2 | `python -c "from runtime.compliance.iso_42001.ai_objectives import AIObjectivesEngine"` |
| `runtime/compliance/iso_42001/change_planning.py` | Engine | 6.3, A.9.4 | `python -c "from runtime.compliance.iso_42001.change_planning import ChangePlanningEngine"` |
| `runtime/compliance/iso_42001/resources.py` | Engine | 7.1, A.6.6, A.7.1 | `python -c "from runtime.compliance.iso_42001.resources import ResourcesEngine"` |
| `runtime/compliance/iso_42001/personnel_competence.py` | Engine | 7.2, 7.3, A.6.2, A.6.3, A.7.2 | `pytest runtime/compliance/iso_42001/ --no-cov -q -k competence` |
| `runtime/compliance/iso_42001/communication.py` | Engine | 7.4, A.5.4, A.6.4 | `python -c "from runtime.compliance.iso_42001.communication import CommunicationEngine"` |
| `runtime/compliance/iso_42001/documented_info.py` | Engine | 7.5, A.6.5 | `python -c "from runtime.compliance.iso_42001.documented_info import DocumentInfoEngine"` |
| `runtime/compliance/iso_42001/operational_controls.py` | Engine | 8.1, A.9.1, A.9.5, A.9.6 | `python -c "from runtime.compliance.iso_42001.operational_controls import OperationalControlsEngine"` |
| `runtime/compliance/iso_42001/impact_assessment.py` | Engine | 8.4, A.8.1 | `python -c "from runtime.compliance.iso_42001.impact_assessment import ImpactAssessmentEngine"` |
| `runtime/compliance/iso_42001/monitoring.py` | Engine | 9.1, A.9.2 | `python -c "from runtime.compliance.iso_42001.monitoring import MonitoringEngine"` |
| `runtime/compliance/iso_42001/internal_audit.py` | Engine | 9.2 | `python -c "from runtime.compliance.iso_42001.internal_audit import InternalAuditEngine"` |
| `runtime/compliance/iso_42001/management_review.py` | Engine | 9.3 | `python -c "from runtime.compliance.iso_42001.management_review import ManagementReviewEngine"` |
| `runtime/compliance/iso_42001/improvement.py` | Engine | 10.1, 10.2 | `python -c "from runtime.compliance.iso_42001.improvement import ImprovementEngine"` |
| `runtime/compliance/iso_42001/lifecycle_documentation.py` | Engine | A.8.4 | `python -c "from runtime.compliance.iso_42001.lifecycle_documentation import LifecycleDocumentationEngine"` |
| `runtime/compliance/iso_42001/promotion_gate.py` | Gate | All (cross-cutting) | `python -c "from runtime.compliance.iso_42001.promotion_gate import PromotionGate; print(PromotionGate().run_and_report())"` |
| `runtime/compliance/aku_oku/` | Protocol enforcement | A.7.5, A.8.8 | `pytest runtime/compliance/aku_oku/ --no-cov -q` |
| `runtime/prism/` | Explainability | A.8.6 | File existence verified |
| `runtime/compliance/security_training/` | Security | A.8.7 | File existence verified |

## Documentation Artifacts

| Path | Type | Clauses Supported |
|------|------|-------------------|
| `knowledge/docs/iso42001/clause_4_context_of_organization.md` | Clause doc | 4.1, 4.2, 4.3, 4.4 |
| `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` | Clause doc | 5.1, 5.2, 5.3, A.5.1, A.5.2, A.6.1 |
| `knowledge/docs/iso42001/clause_6_planning.md` | Clause doc | 6.1, 6.2, 6.3 |
| `knowledge/docs/iso42001/clause_7_support.md` | Clause doc | 7.1, 7.2, 7.3, 7.4, 7.5 |
| `knowledge/docs/iso42001/clause_8_operation.md` | Clause doc | 8.1, 8.2, 8.3, 8.4 |
| `knowledge/docs/iso42001/clause_9_performance_evaluation.md` | Clause doc | 9.1, 9.2, 9.3 |
| `knowledge/docs/iso42001/clause_10_improvement.md` | Clause doc | 10.1, 10.2 |
| `knowledge/docs/iso42001/annex_a_control_mapping.md` | Mapping doc | All Annex A |
| `knowledge/docs/iso42001/evidence_export/README.md` | Audit guide | Cross-cutting |
| `knowledge/docs/iso42001/evidence_export/gap_register.md` | Gap register | Cross-cutting |
| `knowledge/docs/iso42001/evidence_export/evidence_inventory.md` | This file | Cross-cutting |
| `knowledge/docs/iso42001/evidence_export/requirement_to_artifact_map.md` | Cross-reference | All |

## Governance Artifacts

| Path | Type | Clauses Supported |
|------|------|-------------------|
| `context/agents/execution_flow.md` | Process doc | 5.3, A.6.1, A.9.4 |
| `context/governance/` | Governance rules | 4.1, 4.2, 5.1 |
| `context/artifacts/iso42001/` | ISO artifacts | 6.1, 8.2 |

## Test Evidence

| Path | Type | Verification |
|------|------|--------------|
| `runtime/compliance/iso_42001/test_requirement_matrix.py` | Unit tests | `pytest` -- 16 tests |
| `runtime/compliance/iso_42001/test_iso42001_engine.py` | Unit tests | `pytest` -- 9 tests |
| `runtime/compliance/iso_42001/test_promotion_gate.py` | Unit tests | `pytest` -- 17 tests |
| `runtime/compliance/iso_42001/test_improvement.py` | Unit tests | `pytest` -- 19 tests |
| `runtime/compliance/iso_42001/test_wq_uni_104_lifecycle_documentation.py` | Unit tests | `pytest` -- multiple tests |

**Total test suite: 84 tests, all passing as of 2026-05-22.**

## Configuration and Infrastructure

| Path | Type | Clauses Supported |
|------|------|-------------------|
| `requirements.lock` | Dependencies | A.7.6 |
| `requirements-win.lock` | Dependencies (Windows) | A.7.6 |
| `dashboard/` | Deployed governance UI | A.7.3, A.7.4 |
