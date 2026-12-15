"""
WQ-UNI-448 — Tests for regulatory_surface_factory.build_regulatory_surface().

Verifies:
  1. Factory constructs without error given a real event log.
  2. All 8 engines are present on the returned surface.
  3. Each engine emits a violation into the event log when triggered.
  4. Each engine returns compliant=True on a valid input.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import pytest

from src.protocols.runtime.compliance.regulatory_surface_factory import (
    build_regulatory_surface,
    RegulatorySurface,
)


# ---------------------------------------------------------------------------
# Minimal event log mock (same pattern as test_wq_uni_416_art9_control_violation)
# ---------------------------------------------------------------------------

class MockImmutableEventLog:
    def __init__(self) -> None:
        self._events: list = []
        self._lock = threading.Lock()

    def append_event(
        self,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        *,
        region: str = "EU",
        jurisdiction: str = "EU",
        ai_system_id: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> str:
        eid = event_id or str(uuid.uuid4())

        @dataclass(frozen=True)
        class _Ev:
            event_id: str
            event_type: str
            payload: dict

        with self._lock:
            self._events.append(_Ev(event_id=eid, event_type=event_type, payload=payload))
        return eid

    def get_events(self) -> list:
        with self._lock:
            return list(self._events)


@pytest.fixture()
def event_log() -> MockImmutableEventLog:
    return MockImmutableEventLog()


@pytest.fixture()
def surface(event_log: MockImmutableEventLog) -> RegulatorySurface:
    return build_regulatory_surface(event_log)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 1. Factory construction
# ---------------------------------------------------------------------------

def test_build_returns_regulatory_surface(surface: RegulatorySurface) -> None:
    assert isinstance(surface, RegulatorySurface)


def test_all_engines_present(surface: RegulatorySurface) -> None:
    assert surface.art52 is not None
    assert surface.gpai is not None
    assert surface.eidas_id is not None
    assert surface.eidas_sig is not None
    assert surface.ftc_s5 is not None
    assert surface.ftc_hbn is not None
    assert surface.fda_ib is not None
    assert surface.fda_samd is not None
    # Group W — WQ-UNI-468
    assert surface.art5_prohibited is not None
    assert surface.eu_art10_data_quality is not None
    assert surface.eu_art9_governance is not None
    assert surface.eu_art9_registration is not None
    # ISO/IEC 42001 scoped AI management system surface
    assert surface.iso_42001 is not None
    assert surface.iso_42001.coverage_summary()["status"] == "implemented_scoped"


# ---------------------------------------------------------------------------
# 2. Art 52 — transparency_disclosure_absent
# ---------------------------------------------------------------------------

def test_art52_violation_emitted_on_missing_disclosure(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.art52.evaluate("deep_fake", disclosure_provided=False)
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_art52_compliant_no_violation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.art52.evaluate("emotion_recognition", disclosure_provided=True)
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 3. GPAI — gpai_governance_field_missing
# ---------------------------------------------------------------------------

def test_gpai_model_card_violation_emitted(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.gpai.evaluate_model_card("model-x", {"model_name": "X"})
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_gpai_model_card_compliant(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.gpai.evaluate_model_card(
        "model-x",
        {
            "model_name": "X",
            "training_data_summary": "...",
            "copyright_policy": "...",
            "capability_description": "...",
        },
    )
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 4. eIDAS Digital Identity — identity_not_verified
# ---------------------------------------------------------------------------

def test_eidas_id_violation_on_unverified(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.eidas_id.evaluate_wallet_compliance(
        wallet_id="w-001",
        attributes={
            "identity_verified": False,
            "trust_service_provider": "TSP-EU",
            "assurance_level": "substantial",
        },
    )
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_eidas_id_compliant(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.eidas_id.evaluate_wallet_compliance(
        wallet_id="w-001",
        attributes={
            "identity_verified": True,
            "trust_service_provider": "TSP-EU",
            "assurance_level": "high",
        },
    )
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 5. eIDAS Qualified Signatures — certificate_expired / invalid_signature_type
# ---------------------------------------------------------------------------

def test_eidas_sig_violation_on_invalid_type(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.eidas_sig.validate_signature(
        {
            "signatory_id": "sig-001",
            "signature_type": "advanced",  # must be "qualified"
            "certificate_valid_until": "2099-01-01T00:00:00Z",
        }
    )
    assert not result.valid
    assert len(event_log.get_events()) >= 1


def test_eidas_sig_compliant(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.eidas_sig.validate_signature(
        {
            "signatory_id": "sig-001",
            "signature_type": "qualified",
            "certificate_valid_until": "2099-01-01T00:00:00Z",
        }
    )
    assert result.valid
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 6. FTC Section 5 — unfair_or_deceptive_practice
# ---------------------------------------------------------------------------

def test_ftc_s5_violation_on_high_risk_unmitigated(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.ftc_s5.evaluate_practice(
        practice_id="p-001",
        description="Undisclosed data sale",
        consumer_harm_risk="high",
        mitigation_documented=False,
    )
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_ftc_s5_compliant_low_risk(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.ftc_s5.evaluate_practice(
        practice_id="p-002",
        description="Newsletter subscription",
        consumer_harm_risk="low",
        mitigation_documented=False,
    )
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 7. FTC Health Breach Notification — breach_notification_failure
# ---------------------------------------------------------------------------

def test_ftc_hbn_violation_on_unnotified_large_breach(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.ftc_hbn.evaluate_breach(
        breach_id="b-001",
        affected_count=600,
        notified=False,
    )
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_ftc_hbn_compliant_notified_with_date(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.ftc_hbn.evaluate_breach(
        breach_id="b-002",
        affected_count=600,
        notified=True,
        notification_date="2026-04-23T12:00:00Z",
    )
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 8. FDA Information Blocking — information_blocking
# ---------------------------------------------------------------------------

def test_fda_ib_violation_on_denied_no_exception(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.fda_ib.evaluate_access_request(
        request_id="req-001",
        granted=False,
        exception_claimed=None,
    )
    assert not result.compliant
    assert len(event_log.get_events()) >= 1


def test_fda_ib_compliant_access_granted(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.fda_ib.evaluate_access_request(
        request_id="req-001",
        granted=True,
    )
    assert result.compliant
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# 9. FDA SaMD — missing_lifecycle_evidence
# ---------------------------------------------------------------------------

def test_fda_samd_violation_on_missing_evidence(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    result = surface.fda_samd.validate_lifecycle_stage(
        device_id="dev-001",
        stage="design",
        evidence={},  # missing all required design-stage evidence
    )
    assert not result.valid
    assert len(event_log.get_events()) >= 1


def test_fda_samd_compliant_design_stage(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    from src.protocols.runtime.compliance.fda.samd_validation import LIFECYCLE_STAGES
    evidence = {k: "present" for k in LIFECYCLE_STAGES["design"]}
    result = surface.fda_samd.validate_lifecycle_stage(
        device_id="dev-001",
        stage="design",
        evidence=evidence,
    )
    assert result.valid
    assert len(event_log.get_events()) == 0


# ---------------------------------------------------------------------------
# Group W — WQ-UNI-468: Art5 Prohibited Practices
# ---------------------------------------------------------------------------

def test_art5_prohibited_check_not_prohibited(
    surface: RegulatorySurface,
) -> None:
    """Art5ProhibitedPracticesEngine.check_art5 returns non-prohibited for clean input."""
    result = surface.art5_prohibited.check_art5(
        system_id="sys-001",
        use_case_descriptor="legitimate customer service chatbot for product returns",
    )
    assert result is not None
    assert not result.prohibited


def test_art5_prohibited_check_subliminal_detected(
    surface: RegulatorySurface,
) -> None:
    """Art5ProhibitedPracticesEngine.check_art5 flags subliminal manipulation."""
    result = surface.art5_prohibited.check_art5(
        system_id="sys-002",
        use_case_descriptor="uses subliminal techniques to influence users beyond their awareness causing significant harm",
    )
    assert result is not None
    assert result.prohibited


# ---------------------------------------------------------------------------
# Group W — WQ-UNI-468: Art9 Data Governance
# ---------------------------------------------------------------------------

def test_art9_data_governance_compliant(
    surface: RegulatorySurface,
) -> None:
    """ART9DataGovernanceEngine.assess_data_governance returns True when compliant."""
    result = surface.eu_art9_governance.assess_data_governance(
        system_id="sys-001",
        governance_policy_gap="",
        data_quality_finding="",
        actor_id="test-actor",
    )
    assert result is True


def test_art9_data_governance_violation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    """ART9DataGovernanceEngine emits violation on policy gap."""
    result = surface.eu_art9_governance.assess_data_governance(
        system_id="sys-002",
        governance_policy_gap="data_provenance_missing",
        data_quality_finding="incomplete provenance records",
        actor_id="test-actor",
    )
    assert result is False
    assert len(event_log.get_events()) >= 1


def test_art9_governance_policy_present(
    surface: RegulatorySurface,
) -> None:
    """ART9DataGovernanceEngine.check_governance_policy returns True when policy exists."""
    result = surface.eu_art9_governance.check_governance_policy(
        system_id="sys-001",
        policy_exists=True,
        actor_id="test-actor",
    )
    assert result is True


def test_art9_governance_policy_missing(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    """ART9DataGovernanceEngine emits violation when governance policy is missing."""
    result = surface.eu_art9_governance.check_governance_policy(
        system_id="sys-002",
        policy_exists=False,
        actor_id="test-actor",
    )
    assert result is False
    assert len(event_log.get_events()) >= 1


# ---------------------------------------------------------------------------
# Group W — WQ-UNI-468: Art9 Registration
# ---------------------------------------------------------------------------

def test_art9_registration_create(
    surface: RegulatorySurface,
) -> None:
    """Art9RegistrationEngine.create_registration returns a PENDING registration."""
    reg = surface.eu_art9_registration.create_registration(
        system_id="sys-001",
        annex_iii_category="biometric_categorization",
        triggered_by="test-actor",
    )
    assert reg is not None
    assert reg.state.value == "pending"


# ---------------------------------------------------------------------------
# Group W — WQ-UNI-468: Art10 Data Quality
# ---------------------------------------------------------------------------

def test_art10_data_quality_compliant(
    surface: RegulatorySurface,
) -> None:
    """ART10DataQualityEngine.assess_dataset_quality returns True when compliant."""
    result = surface.eu_art10_data_quality.assess_dataset_quality(
        dataset_id="ds-001",
        quality_metric_gap="",
        measured_value=0.98,
        threshold=0.95,
        actor_id="test-actor",
    )
    assert result is True


def test_art10_data_quality_violation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    """ART10DataQualityEngine emits violation on quality gap."""
    result = surface.eu_art10_data_quality.assess_dataset_quality(
        dataset_id="ds-002",
        quality_metric_gap="completeness",
        measured_value=0.70,
        threshold=0.95,
        actor_id="test-actor",
    )
    assert result is False
    assert len(event_log.get_events()) >= 1


def test_art10_quality_metric_compliant(
    surface: RegulatorySurface,
) -> None:
    """ART10DataQualityEngine.assess_quality_metric returns True when metric meets threshold."""
    result = surface.eu_art10_data_quality.assess_quality_metric(
        dataset_id="ds-001",
        metric_name="accuracy",
        measured_value=0.98,
        threshold=0.95,
        actor_id="test-actor",
    )
    assert result is True


def test_art10_quality_metric_violation(
    surface: RegulatorySurface, event_log: MockImmutableEventLog
) -> None:
    """ART10DataQualityEngine emits violation when metric below threshold."""
    result = surface.eu_art10_data_quality.assess_quality_metric(
        dataset_id="ds-002",
        metric_name="accuracy",
        measured_value=0.80,
        threshold=0.95,
        actor_id="test-actor",
    )
    assert result is False
    assert len(event_log.get_events()) >= 1
