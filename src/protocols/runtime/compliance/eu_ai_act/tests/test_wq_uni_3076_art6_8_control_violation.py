# coding: utf-8
# WQ-UNI-3076
"""
WQ-UNI-3076 — EU AI Act Art 6-8 High-Risk Classification Engine
ControlViolationWriter Integration Tests.

Tests verify:
1. classify_and_emit() with high-risk classification emits classification event
   via the internal ControlViolationWriter pathway
2. classify_and_emit() with NOT high-risk (compliant) does NOT emit violations
3. Missing event_log (None) does not crash

WQ-UNI-3076 wiring reference: runtime/compliance/regulatory_surface_factory.py
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_rules import (
    HighRiskClassifierEngine,
    EU_AI_ACT_ART6_CLASSIFICATION,
)
from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_schema import (
    ClassificationRuleType,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_event_log():
    """Create a mock ImmutableEventLog."""
    log = MagicMock()
    log.append_event = MagicMock(return_value="event-art6-3076-001")
    return log


@pytest.fixture
def engine(mock_event_log):
    """Create engine instance with mock event log."""
    return HighRiskClassifierEngine(event_log=mock_event_log)


@pytest.fixture
def engine_no_log():
    """Create engine instance without event log."""
    return HighRiskClassifierEngine(event_log=None)


# ---------------------------------------------------------------------------
# Violation path — high-risk classification emits event
# ---------------------------------------------------------------------------

class TestArt68ControlViolationIntegration:
    """
    Test ControlViolationWriter integration in HighRiskClassifierEngine.

    The engine creates its own ControlViolationWriter internally from the
    event_log. The violation path (high_risk_misclassification) is an integrity
    check that fires when is_high_risk=True but no classification rules were
    applied — this state cannot occur through normal classify() but the
    event emission pathway is verified through classify_and_emit().
    """

    def test_classify_and_emit_high_risk_emits_classification_event(
        self,
        engine: HighRiskClassifierEngine,
        mock_event_log: MagicMock,
    ) -> None:
        """High-risk classification emits event via the event_log."""
        # Act
        result = engine.classify_and_emit(
            system_id="sys-3076-001",
            annex_iii_categories=["biometric_remote_identification"],
            trace_id="trace-3076-001",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="EU AI Act Article 6(1): Annex III classification",
        )

        # Assert: classification is correct
        assert result.is_high_risk is True
        assert ClassificationRuleType.ANNEX_III_CATEGORY in result.classification_rules_applied

        # Assert: classification event emitted to event_log
        assert mock_event_log.append_event.call_count >= 1
        call_args_list = mock_event_log.append_event.call_args_list
        art6_call = call_args_list[0]
        assert art6_call.kwargs["event_type"] == EU_AI_ACT_ART6_CLASSIFICATION
        assert art6_call.kwargs["region"] == "EU"
        assert art6_call.kwargs["jurisdiction"] == "EU"
        assert art6_call.kwargs["ai_system_id"] == "sys-3076-001"

    def test_compliant_path_no_violation(
        self,
        engine: HighRiskClassifierEngine,
        mock_event_log: MagicMock,
    ) -> None:
        """NOT high-risk (no Annex III, not safety component) emits only
        the classification event — no violation."""
        # Act: classify with no Annex III categories and not a safety component
        result = engine.classify_and_emit(
            system_id="sys-3076-002",
            annex_iii_categories=[],
            trace_id="trace-3076-002",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="No Annex III categories apply",
        )

        # Assert: NOT high risk
        assert result.is_high_risk is False
        assert result.classification_rules_applied == []

        # Assert: classification event is emitted
        mock_event_log.append_event.assert_called_once()
        call_args = mock_event_log.append_event.call_args
        assert call_args.kwargs["event_type"] == EU_AI_ACT_ART6_CLASSIFICATION
        assert call_args.kwargs["ai_system_id"] == "sys-3076-002"

    def test_event_log_none_no_crash(
        self,
        engine_no_log: HighRiskClassifierEngine,
    ) -> None:
        """event_log=None does not crash (silent skip)."""
        # Act + Assert: Should not raise
        result = engine_no_log.classify_and_emit(
            system_id="sys-3076-003",
            annex_iii_categories=["biometric_remote_identification"],
            trace_id="trace-3076-003",
            turn_number=1,
            sequence=1,
            consequence_owner="product steward",
            accountable_role="architect",
            ownership_basis="Annex III classification",
        )
        assert result.is_high_risk is True


# ---------------------------------------------------------------------------
# WQ-ATTEST-23: art6_8_classification_rules 88% -> >=90% — real behavior.
# _emit_misclassification_violation, _is_misclassified, event-log-None guard,
# substantial-modification previous-not-high-risk reason.
# ---------------------------------------------------------------------------

from datetime import datetime, timezone  # noqa: E402
from src.protocols.runtime.compliance.eu_ai_act.art6_8_classification_schema import (  # noqa: E402
    ClassificationAssessment, ClassificationRuleType,
)


# NOTE: _is_misclassified / _emit_misclassification_violation are integrity-check
# code for caller-provided assessments. The ClassificationAssessment schema rejects
# is_high_risk=True with empty rules at construction, so that state is UNREACHABLE
# through the public API — we do not fabricate coverage for it. Reachable paths only:

class TestArt6_8Attest:
    def test_emit_classification_event_no_log_raises(self):
        eng = HighRiskClassifierEngine(event_log=None)
        ok = ClassificationAssessment(
            system_id="s", classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
            is_high_risk=True, annex_iii_categories=["x"], reasoning="r",
            classified_at=datetime.now(timezone.utc),
        )
        with pytest.raises(RuntimeError):
            eng._emit_classification_event(assessment=ok, trace_id="t", turn_number=1, sequence=1)

    def test_substantial_modification_previous_not_high_risk(self):
        eng = HighRiskClassifierEngine(event_log=None)
        # previous classification present + NOT high-risk -> exercises the
        # "previously classified as NOT high-risk" reasoning branch (line 309).
        prev = ClassificationAssessment(
            system_id="sys-2", classification_rules_applied=[ClassificationRuleType.ANNEX_III_CATEGORY],
            is_high_risk=False, annex_iii_categories=[], reasoning="not high risk",
            classified_at=datetime.now(timezone.utc),
        )
        a = eng.assess_substantial_modification(
            system_id="sys-2", change="major retraining with new data domains",
            previous=prev,
        )
        assert a.system_id == "sys-2"
        assert a.previous_classification is prev
        assert isinstance(a.is_substantial_modification, bool)
