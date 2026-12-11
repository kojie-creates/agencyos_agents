"""Tests for the ISO 42001 umbrella engine.

Updated for WQ-UNI-3527 (Clause 6 modules) and WQ-UNI-3528 (Clause 7 modules).
Engine reads from requirement matrix as single source of truth for all coverage claims.
"""

from __future__ import annotations

from src.protocols.runtime.compliance.iso_42001 import ISO42001Engine
from src.protocols.runtime.compliance.iso_42001.ai_objectives import AIObjectivesEngine
from src.protocols.runtime.compliance.iso_42001.change_planning import ChangePlanningEngine
from src.protocols.runtime.compliance.iso_42001.communication import CommunicationEngine
from src.protocols.runtime.compliance.iso_42001.documented_info import DocumentInfoEngine
from src.protocols.runtime.compliance.iso_42001.impact_assessment import ImpactAssessmentEngine
from src.protocols.runtime.compliance.iso_42001.internal_audit import InternalAuditEngine
from src.protocols.runtime.compliance.iso_42001.lifecycle_documentation import (
    LifecycleDocumentationEngine,
)
from src.protocols.runtime.compliance.iso_42001.management_review import ManagementReviewEngine
from src.protocols.runtime.compliance.iso_42001.monitoring import MonitoringEngine
from src.protocols.runtime.compliance.iso_42001.operational_controls import OperationalControlsEngine
from src.protocols.runtime.compliance.iso_42001.personnel_competence import (
    PersonnelCompetenceEngine,
)
from src.protocols.runtime.compliance.iso_42001.requirement_matrix import ApplicabilityRegister
from src.protocols.runtime.compliance.iso_42001.resources import ResourcesEngine
from src.protocols.runtime.compliance.iso_42001.risk_assessment import RiskAssessmentEngine


def test_engine_exposes_all_subengines() -> None:
    engine = ISO42001Engine()

    assert isinstance(engine.risk_assessment, RiskAssessmentEngine)
    assert isinstance(engine.personnel_competence, PersonnelCompetenceEngine)
    assert isinstance(engine.lifecycle_documentation, LifecycleDocumentationEngine)
    # WQ-UNI-3527 new subengines
    assert isinstance(engine.ai_objectives, AIObjectivesEngine)
    assert isinstance(engine.change_planning, ChangePlanningEngine)
    assert isinstance(engine.impact_assessment, ImpactAssessmentEngine)
    # WQ-UNI-3528 new subengines
    assert isinstance(engine.resources, ResourcesEngine)
    assert isinstance(engine.communication, CommunicationEngine)
    assert isinstance(engine.documented_info, DocumentInfoEngine)
    # WQ-UNI-3529 new subengines
    assert isinstance(engine.operational_controls, OperationalControlsEngine)
    # WQ-UNI-3530 new subengines
    assert isinstance(engine.monitoring, MonitoringEngine)
    assert isinstance(engine.internal_audit, InternalAuditEngine)
    assert isinstance(engine.management_review, ManagementReviewEngine)


def test_engine_reports_honest_coverage_from_matrix() -> None:
    """REQ-3524-006: engine.coverage_summary() reads from matrix as single source."""
    engine = ISO42001Engine()

    summary = engine.coverage_summary()

    assert summary["framework_id"] == "ISO_42001"
    assert summary["framework_name"] == "ISO/IEC 42001:2023"
    assert summary["status"] == "scoped_matrix"
    # Updated: +7 DOC, +3 PARTIAL (net), -11 GAP, +1 N/A (A.9.7)
    assert summary["matrix_total_entries"] == 64
    assert summary["implemented"] == 4
    assert summary["partial"] == 22
    assert summary["documented"] == 26
    assert summary["gap"] == 5
    assert summary["not_applicable"] == 7
    assert summary["coverage_pct"] == 91.2  # (4+26+0+22)/(64-7)*100 = 52/57*100
    assert summary["certification_ready"] is False
    assert summary["not_claimed"] == "full-standard certification coverage"
    assert "5 gap entries" in str(summary["certification_rationale"])


def test_engine_accepts_injected_control_writer() -> None:
    writer = object()

    engine = ISO42001Engine(control_writer=writer)  # type: ignore[arg-type]

    assert engine.risk_assessment._control_writer is writer
    assert engine.personnel_competence._control_writer is writer
    assert engine.lifecycle_documentation._control_writer is writer


def test_engine_accepts_injected_register() -> None:
    """REQ-3524-008: engine accepts custom register for testing."""
    custom = ApplicabilityRegister()
    engine = ISO42001Engine(requirement_register=custom)

    summary = engine.coverage_summary()
    assert summary["matrix_total_entries"] == 64
