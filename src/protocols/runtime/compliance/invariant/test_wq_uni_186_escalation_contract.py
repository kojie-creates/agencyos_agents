"""
WQ-UNI-186 — Escalation Contract Tests.

Tests verify:
1. Clustering detector identifies T2 cluster (>= 5 exceptions in 30 days)
2. Clustering detector identifies T3 cluster (>= 10 exceptions in 30 days)
3. TierReevaluationRecommendation is created with correct decision_type
4. Tier-1 downgrade is rejected (immutable)
5. Human decision (approve/reject) is recorded and audited
6. No automatic tier changes possible

WQ-UNI-186 design reference: team/handoffs/WQ-UNI-186_architect_design.md
"""

from __future__ import annotations

import uuid
import yaml
import pytest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone

from src.protocols.runtime.compliance.invariant.escalation_contract import (
    ClusteringDetector,
    TierReevaluationEngine,
    TierReevaluationRecommendation,
    EscalationConfig,
    CLUSTER_WINDOW_DAYS,
    T2_CLUSTER_THRESHOLD,
    T3_CLUSTER_THRESHOLD,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.clustering_detector import (
    ClusteringDetectionResult,
)
from src.protocols.runtime.compliance.invariant.escalation_contract.reevaluation_engine import (
    ReevaluationDecisionType,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    _is_speculative,
    _validate_binding_entry,
    load_operator_role_bindings,
    emit_escalation_trigger,
    EscalationTriggerEvent,
    UnresolvableOperatorRoleError,
    BindingRegistryError,
    derive_event_class,
    map_severity,
    resolve_operator_role,
    UNRESOLVABLE_OPERATOR_ROLE,
)


class TestEscalationConfig:
    """Test escalation configuration thresholds."""

    def test_default_values(self):
        """Default configuration values match design spec."""
        config = EscalationConfig()
        assert config.cluster_window_days == 30
        assert config.t2_threshold == 5
        assert config.t3_threshold == 10

    def test_get_threshold_t2(self):
        """get_threshold returns 5 for T2."""
        config = EscalationConfig()
        assert config.get_threshold("T2") == 5

    def test_get_threshold_t3(self):
        """get_threshold returns 10 for T3."""
        config = EscalationConfig()
        assert config.get_threshold("T3") == 10

    def test_get_threshold_invalid(self):
        """get_threshold raises ValueError for unknown tier."""
        config = EscalationConfig()
        with pytest.raises(ValueError) as exc_info:
            config.get_threshold("T1")
        assert "Unknown tier" in str(exc_info.value)


class TestClusteringDetector:
    """Test clustering detection logic."""

    def test_detect_clusters_from_events_t2_cluster(self):
        """T2 exceptions >= 5 in 30 days triggers cluster detection."""
        # Arrange
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        # 5 T2 exceptions for the same control
        events = [
            {"control_id": "UCL-003", "subscriber_id": "sub-001", "detected_at": "2026-04-01"}
            for _ in range(5)
        ]

        def get_tier(control_id: str) -> ViolationTier:
            return ViolationTier.T2

        # Act
        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        # Assert
        assert len(results) == 1
        result = results[0]
        assert result.control_id == "UCL-003"
        assert result.subscriber_id == "sub-001"
        assert result.tier == ViolationTier.T2
        assert result.exception_count == 5
        assert result.threshold == 5
        assert result.clustered is True

    def test_detect_clusters_from_events_t3_cluster(self):
        """T3 exceptions >= 10 in 30 days triggers cluster detection."""
        # Arrange
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        # 10 T3 exceptions
        events = [
            {"control_id": "UCL-009", "subscriber_id": "sub-002", "detected_at": "2026-04-01"}
            for _ in range(10)
        ]

        def get_tier(control_id: str) -> ViolationTier:
            return ViolationTier.T3

        # Act
        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        # Assert
        assert len(results) == 1
        result = results[0]
        assert result.control_id == "UCL-009"
        assert result.tier == ViolationTier.T3
        assert result.exception_count == 10
        assert result.threshold == 10
        assert result.clustered is True

    def test_detect_clusters_below_threshold_no_cluster(self):
        """Exceptions below threshold do NOT trigger clustering."""
        # Arrange
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        # Only 3 T2 exceptions (threshold is 5)
        events = [
            {"control_id": "UCL-003", "subscriber_id": "sub-001", "detected_at": "2026-04-01"}
            for _ in range(3)
        ]

        def get_tier(control_id: str) -> ViolationTier:
            return ViolationTier.T2

        # Act
        results = detector.detect_clusters_from_events(
            events=events,
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=get_tier,
        )

        # Assert
        assert len(results) == 0  # No cluster detected

    def test_detect_clusters_empty_events(self):
        """Empty event list returns no clusters."""
        # Arrange
        detector = ClusteringDetector()
        window_start = "2026-03-18"
        window_end = "2026-04-17"

        # Act
        results = detector.detect_clusters_from_events(
            events=[],
            window_start=window_start,
            window_end=window_end,
            get_tier_fn=lambda cid: ViolationTier.T3,
        )

        # Assert
        assert len(results) == 0


class TestTierReevaluationEngine:
    """Test tier re-evaluation recommendation logic."""

    def test_t2_cluster_recommends_upgrade(self):
        """T2 control with cluster >= threshold recommends UPGRADE_TIER."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-003",
            subscriber_id="sub-001",
            tier=ViolationTier.T2,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )

        # Act
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Assert
        assert recommendation.decision_type == ReevaluationDecisionType.UPGRADE_TIER
        assert recommendation.recommended_tier == ViolationTier.T1
        assert recommendation.authority_required == ("Architect", "Product Steward")
        assert recommendation.decision == "pending"
        assert "UPGRADE_TIER" in recommendation.justification

    def test_t1_control_confirms_tier(self):
        """Tier-1 control is never downgraded — recommends CONFIRM_TIER."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-001",
            subscriber_id="sub-001",
            tier=ViolationTier.T1,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )

        # Act
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Assert
        assert recommendation.decision_type == ReevaluationDecisionType.CONFIRM_TIER
        assert recommendation.recommended_tier == ViolationTier.T1
        assert recommendation.authority_required == ("Architect",)

    def test_t3_high_count_recommends_lower(self):
        """T3 control with very high count (>= 1.5x threshold) suggests LOWER review."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-009",
            subscriber_id="sub-001",
            tier=ViolationTier.T3,
            exception_count=20,  # 2x threshold of 10
            threshold=10,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )

        # Act
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Assert
        assert recommendation.decision_type == ReevaluationDecisionType.LOWER_TIER
        assert recommendation.authority_required == ("Architect", "Product Steward")

    def test_record_decision_approved(self):
        """Human approval is recorded correctly."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-003",
            subscriber_id="sub-001",
            tier=ViolationTier.T2,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Act
        updated = engine.record_decision(
            recommendation=recommendation,
            decision="approved",
            decided_by="Architect",
        )

        # Assert
        assert updated.decision == "approved"
        assert updated.decided_by == "Architect"
        assert updated.decided_at is not None
        assert updated.recommendation_id == recommendation.recommendation_id

    def test_record_decision_rejected(self):
        """Human rejection is recorded correctly."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-003",
            subscriber_id="sub-001",
            tier=ViolationTier.T2,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Act
        updated = engine.record_decision(
            recommendation=recommendation,
            decision="rejected",
            decided_by="Product Steward",
        )

        # Assert
        assert updated.decision == "rejected"
        assert updated.decided_by == "Product Steward"

    def test_t1_downgrade_construction_rejected(self):
        """Constructing a Tier-1 downgrade recommendation raises ValueError."""
        # Arrange: Create a ClusteringDetectionResult for T1 control
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-001",
            subscriber_id="sub-001",
            tier=ViolationTier.T1,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )

        # Act + Assert: Direct construction of T1 downgrade recommendation fails
        # Note: TierReevaluationRecommendation is frozen, so __post_init__ fires
        # during construction and rejects T1 + LOWER_TIER combination.
        with pytest.raises(ValueError) as exc_info:
            TierReevaluationRecommendation(
                recommendation_id=str(uuid.uuid4()),
                control_id="UCL-001",
                subscriber_id="sub-001",
                current_tier=ViolationTier.T1,
                recommended_tier=ViolationTier.T2,  # Would be a downgrade
                decision_type=ReevaluationDecisionType.LOWER_TIER,
                justification="Test downgrade justification",
                clustering_evidence=cluster_result,
                authority_required=("Architect", "Product Steward"),
                created_at=datetime.now(timezone.utc).isoformat(),
                decided_at=None,
                decision="pending",
                decided_by=None,
            )
        assert "Tier-1 controls may not be down-tiered" in str(exc_info.value)

    def test_no_automatic_tier_change(self):
        """verify_and_recommend never auto-changes tier — always pending."""
        # Arrange
        engine = TierReevaluationEngine()

        for tier in [ViolationTier.T1, ViolationTier.T2, ViolationTier.T3]:
            cluster_result = ClusteringDetectionResult(
                control_id="UCL-003",
                subscriber_id="sub-001",
                tier=tier,
                exception_count=20,  # High count
                threshold=5,
                clustered=True,
                window_start="2026-03-18",
                window_end="2026-04-17",
                detected_at=datetime.now(timezone.utc).isoformat(),
            )

            # Act
            recommendation = engine.evaluate_and_recommend(cluster_result)

            # Assert: All recommendations start as "pending"
            assert recommendation.decision == "pending"

    def test_invalid_decision_raises(self):
        """Invalid decision value raises ValueError."""
        # Arrange
        engine = TierReevaluationEngine()
        cluster_result = ClusteringDetectionResult(
            control_id="UCL-003",
            subscriber_id="sub-001",
            tier=ViolationTier.T2,
            exception_count=5,
            threshold=5,
            clustered=True,
            window_start="2026-03-18",
            window_end="2026-04-17",
            detected_at=datetime.now(timezone.utc).isoformat(),
        )
        recommendation = engine.evaluate_and_recommend(cluster_result)

        # Act + Assert
        with pytest.raises(ValueError) as exc_info:
            engine.record_decision(
                recommendation=recommendation,
                decision="maybe",  # Invalid
                decided_by="Architect",
            )
        assert "must be 'approved' or 'rejected'" in str(exc_info.value)


class TestIsSpeculative:
    """Test _is_speculative detection of speculative language."""

    def test_empty_string_is_speculative(self):
        assert _is_speculative("") is True

    def test_none_value_is_speculative(self):
        assert _is_speculative(None) is True  # type: ignore

    def test_derived_from_is_speculative(self):
        assert _is_speculative("derived from UCL-003") is True

    def test_inferred_is_speculative(self):
        assert _is_speculative("inferred owner") is True

    def test_assumed_is_speculative(self):
        assert _is_speculative("assumed responsibility") is True

    def test_likely_is_speculative(self):
        assert _is_speculative("likely the owner") is True

    def test_presumed_is_speculative(self):
        assert _is_speculative("presumed owner") is True

    def test_probable_is_not_speculative(self):
        # "probable" is NOT in the pattern list; "probably" is
        assert _is_speculative("probable owner") is False

    def test_default_owner_is_speculative(self):
        assert _is_speculative("default owner") is True

    def test_fallback_is_speculative(self):
        assert _is_speculative("fallback operator") is True

    def test_submitter_is_speculative(self):
        assert _is_speculative("submitter") is True

    def test_valid_role_is_not_speculative(self):
        assert _is_speculative("security-team") is False
        assert _is_speculative("LegalCompliance") is False


class TestDeriveEventClass:
    """Test derive_event_class pure derivation function."""

    def test_valid_derivation(self):
        assert derive_event_class("UCL-003", "critical") == "UCL-003:critical"
        assert derive_event_class("UCL-001", "high") == "UCL-001:high"
        assert derive_event_class("ART-9", "medium") == "ART-9:medium"

    def test_empty_control_id_raises(self):
        with pytest.raises(ValueError) as exc_info:
            derive_event_class("", "high")
        assert "control_id must be a non-empty string" in str(exc_info.value)

    def test_empty_severity_raises(self):
        with pytest.raises(ValueError) as exc_info:
            derive_event_class("UCL-003", "")
        assert "severity must be a non-empty string" in str(exc_info.value)

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError) as exc_info:
            derive_event_class("UCL-003", "urgent")
        assert "must be one of" in str(exc_info.value)


class TestMapSeverity:
    """Test map_severity pure tier/state mapping."""

    def test_t1_blocked_hard_maps_to_critical(self):
        assert map_severity("T1", "BLOCKED_HARD") == "critical"
        assert map_severity("t1", "blocked_hard") == "critical"

    def test_t2_blocked_with_path_maps_to_high(self):
        assert map_severity("T2", "BLOCKED_WITH_PATH") == "high"
        assert map_severity("t2", "blocked_with_path") == "high"

    def test_t2_blocked_exception_maps_to_high(self):
        assert map_severity("T2", "BLOCKED_EXCEPTION") == "high"
        assert map_severity("t2", "blocked_exception") == "high"

    def test_t3_blocked_with_path_maps_to_medium(self):
        assert map_severity("T3", "BLOCKED_WITH_PATH") == "medium"
        assert map_severity("t3", "blocked_with_path") == "medium"

    def test_invalid_tier_raises(self):
        with pytest.raises(ValueError) as exc_info:
            map_severity("T4", "BLOCKED_HARD")
        assert "No severity mapping" in str(exc_info.value)

    def test_invalid_enforcement_state_raises(self):
        with pytest.raises(ValueError) as exc_info:
            map_severity("T1", "ALLOWED")
        assert "No severity mapping" in str(exc_info.value)

    def test_non_string_tier_raises(self):
        with pytest.raises(ValueError) as exc_info:
            map_severity(None, "BLOCKED_HARD")  # type: ignore
        assert "tier must be a non-empty string" in str(exc_info.value)

    def test_non_string_enforcement_state_raises(self):
        with pytest.raises(ValueError) as exc_info:
            map_severity("T1", None)  # type: ignore
        assert "enforcement_state must be a non-empty string" in str(exc_info.value)


class TestResolveOperatorRole:
    """Test resolve_operator_role function."""

    def test_unregistered_event_class_raises(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={},
        ):
            with pytest.raises(UnresolvableOperatorRoleError) as exc_info:
                resolve_operator_role(
                    event_class="UNREGISTERED:EVENT",
                    violation_ref="v-999",
                    control_id="UCL-999",
                    severity="high",
                )
            assert exc_info.value.failure_type == UNRESOLVABLE_OPERATOR_ROLE

    def test_resolve_operator_role_success(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"UCL-003:critical": "security-team"},
        ):
            result = resolve_operator_role(
                event_class="UCL-003:critical",
                violation_ref="v-001",
                control_id="UCL-003",
                severity="critical",
            )
            assert result == "security-team"


class TestEscalationTriggerEvent:
    """Test EscalationTriggerEvent construction and validation."""

    def _valid_event_kwargs(self, **overrides):
        defaults = dict(
            event_id="test-event-001",
            emitted_at="2026-04-19T12:00:00Z",
            event_class="UCL-003:critical",
            violation_ref="v-001",
            control_id="UCL-003",
            severity="critical",
            consequence_owner="security-team",
            accountable_role="CISO",
            causal_context={"request_id": "test-001"},
            resolved_operator_role="security-team",
            enforcement_decision_id="ed-001",
            trace_id="trace-001",
            turn_number=1,
        )
        defaults.update(overrides)
        return defaults

    def test_valid_event_constructs(self):
        event = EscalationTriggerEvent(**self._valid_event_kwargs())
        assert event.event_id == "test-event-001"
        assert event.severity == "critical"
        assert event.control_id == "UCL-003"

    def test_empty_event_id_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(event_id=""))
        assert "event_id must be a non-empty string" in str(exc_info.value)

    def test_whitespace_event_id_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(event_id="   "))
        assert "event_id must be a non-empty string" in str(exc_info.value)

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(severity="urgent"))
        assert "severity must be one of" in str(exc_info.value)

    def test_causal_context_not_dict_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(causal_context="not-a-dict"))
        assert "causal_context must be dict" in str(exc_info.value)

    def test_negative_turn_number_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(turn_number=-1))
        assert "turn_number must be >= 0" in str(exc_info.value)

    def test_bool_turn_number_raises(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(turn_number=True))
        assert "turn_number must be int" in str(exc_info.value)

    def test_skip_derive_check_bypasses_event_class_validation(self):
        # event_class doesn't match derive_event_class when skip_derive_check is True
        event = EscalationTriggerEvent(
            **self._valid_event_kwargs(
                event_class="custom:class",
                skip_derive_check=True,
            )
        )
        assert event.event_class == "custom:class"

    def test_event_class_mismatch_raises_without_skip(self):
        with pytest.raises(ValueError) as exc_info:
            EscalationTriggerEvent(**self._valid_event_kwargs(event_class="wrong:class"))
        assert "does not match derive_event_class" in str(exc_info.value)


class TestUnresolvableOperatorRoleError:
    """Test UnresolvableOperatorRoleError typed failure."""

    def test_error_message_format(self):
        error = UnresolvableOperatorRoleError(
            event_class="UCL-003:critical",
            control_id="UCL-003",
            severity="critical",
            violation_ref="v-001",
            registered_classes=["legal-team", "security-team"],
        )
        assert "UCL-003:critical" in str(error)
        assert error.failure_type == UNRESOLVABLE_OPERATOR_ROLE
        assert error.event_class == "UCL-003:critical"

    def test_custom_detail_message(self):
        error = UnresolvableOperatorRoleError(
            event_class="UCL-003:critical",
            control_id="UCL-003",
            severity="critical",
            violation_ref="v-001",
            registered_classes=[],
            detail="custom binding error",
        )
        assert "custom binding error" in str(error)


# ---------------------------------------------------------------------------
# Fixture-based error branch tests for _validate_binding_entry and
# load_operator_role_bindings (WQ-UNI-242 bounce revision)
# ---------------------------------------------------------------------------


class TestValidateBindingEntryErrors:
    """Error branches in _validate_binding_entry via malformed YAML entries."""

    def test_entry_not_mapping_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry("not-a-mapping", index=0)
        assert "must be a mapping" in str(exc_info.value)

    def test_entry_missing_event_class_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"operator_role": "team", "basis": "owned"}, index=0)
        assert ".event_class must be a non-empty string" in str(exc_info.value)

    def test_entry_empty_event_class_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "  ", "operator_role": "team", "basis": "owned"}, index=0)
        assert ".event_class must be a non-empty string" in str(exc_info.value)

    def test_entry_missing_operator_role_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "UCL-003:critical", "basis": "owned"}, index=0)
        assert ".operator_role must be a non-empty" in str(exc_info.value)

    def test_entry_empty_operator_role_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "UCL-003:critical", "operator_role": "  ", "basis": "owned"}, index=0)
        assert ".operator_role must be a non-empty" in str(exc_info.value)

    def test_entry_missing_basis_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "UCL-003:critical", "operator_role": "team"}, index=0)
        assert ".basis must be a non-empty string" in str(exc_info.value)

    def test_entry_empty_basis_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "UCL-003:critical", "operator_role": "team", "basis": "  "}, index=0)
        assert ".basis must be a non-empty string" in str(exc_info.value)

    def test_entry_speculative_basis_raises(self):
        with pytest.raises(BindingRegistryError) as exc_info:
            _validate_binding_entry({"event_class": "UCL-003:critical", "operator_role": "team", "basis": "derived from UCL-001"}, index=0)
        assert "speculative language" in str(exc_info.value)


class TestLoadOperatorRoleBindingsErrors:
    """Error branches in load_operator_role_bindings via malformed YAML files."""

    def _write_yaml(self, tmp_path: Path, content: str) -> Path:
        p = tmp_path / "bindings.yaml"
        p.write_text(content, encoding="utf-8")
        return p

    def test_missing_file_raises(self, tmp_path: Path):
        fake = tmp_path / "nonexistent.yaml"
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(fake)
        assert "not found" in str(exc_info.value)

    def test_malformed_yaml_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "invalid: [unclosed")
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "Malformed yaml" in str(exc_info.value)

    def test_missing_schema_version_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "operator_role_bindings: []")
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "missing required top-level key 'schema_version'" in str(exc_info.value)

    def test_invalid_schema_version_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "schema_version: '99.99'\noperator_role_bindings: []")
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "unsupported schema_version" in str(exc_info.value)

    def test_missing_operator_role_bindings_key_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "schema_version: '1.0'")
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "missing required key 'operator_role_bindings'" in str(exc_info.value)

    def test_operator_role_bindings_not_list_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "schema_version: '1.0'\noperator_role_bindings: {key: value}")
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "must be a list" in str(exc_info.value)

    def test_data_not_mapping_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "schema_version: '1.0'\noperator_role_bindings: []")
        # Override yaml loading to return a non-mapping (simulates a file whose
        # top-level structure is a list rather than a dict).
        import runtime.compliance.invariant.role_to_human_escalation as rth
        original = rth.yaml.safe_load
        try:
            rth.yaml.safe_load = lambda fh: ["not", "a", "mapping"]
            with pytest.raises(BindingRegistryError) as exc_info:
                load_operator_role_bindings(p)
            assert "must contain a mapping" in str(exc_info.value)
        finally:
            rth.yaml.safe_load = original

    def test_data_is_none_returns_empty(self, tmp_path: Path):
        # yaml.safe_load("") returns None; verify empty file is treated as empty registry
        p = self._write_yaml(tmp_path, "")
        result = load_operator_role_bindings(p)
        assert result == {}

    def test_operator_role_bindings_empty_list_returns_empty_registry(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, "schema_version: '1.0'\noperator_role_bindings: []")
        result = load_operator_role_bindings(p)
        assert result == {}

    def test_duplicate_binding_keys_raises(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, (
            "schema_version: '1.0'\n"
            "operator_role_bindings:\n"
            "  - event_class: UCL-003:critical\n"
            "    operator_role: team-a\n"
            "    basis: owned\n"
            "  - event_class: UCL-003:critical\n"
            "    operator_role: team-b\n"
            "    basis: also-owned\n"
        ))
        with pytest.raises(BindingRegistryError) as exc_info:
            load_operator_role_bindings(p)
        assert "Duplicate event_class" in str(exc_info.value)

    def test_valid_single_entry_returns_binding(self, tmp_path: Path):
        p = self._write_yaml(tmp_path, (
            "schema_version: '1.0'\n"
            "operator_role_bindings:\n"
            "  - event_class: UCL-003:critical\n"
            "    operator_role: security-team\n"
            "    basis: CISO-designated owner\n"
        ))
        result = load_operator_role_bindings(p)
        assert result == {"UCL-003:critical": "security-team"}


# ---------------------------------------------------------------------------
# emit_escalation_trigger Option B tests (WQ-UNI-242 bounce revision)
# ---------------------------------------------------------------------------


class _StubEventLog:
    """Minimal protocol-compatible stub for ImmutableEventLog."""

    def __init__(self) -> None:
        self.appended: list = []

    def append_event(
        self,
        *,
        trace_id: str,
        turn_number: int,
        sequence: int,
        event_type: str,
        payload: dict,
        region: str,
        jurisdiction: str,
        ai_system_id: str,
        **kwargs,
    ) -> str:
        self.appended.append(
            dict(
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
                event_type=event_type,
                payload=payload,
                region=region,
                jurisdiction=jurisdiction,
                ai_system_id=ai_system_id,
                **kwargs,
            )
        )
        return "stub-event-id"


class TestEmitEscalationTrigger:
    """Option B tests for emit_escalation_trigger using _StubEventLog."""

    def test_emits_event_with_valid_binding(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"UCL-003:critical": "security-team"},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            return_value=True,
        ):
            stub = _StubEventLog()

            event = emit_escalation_trigger(
                violation_ref="v-001",
                control_id="UCL-003",
                severity="critical",
                consequence_owner="security-team",
                accountable_role="CISO",
                causal_context={"request_id": "test-001"},
                enforcement_decision_id="ed-001",
                trace_id="trace-001",
                turn_number=1,
                event_log=stub,
                sequence=0,
                region="US",
                jurisdiction="US",
                now_fn=lambda: "2026-04-19T12:00:00Z",
                event_id_fn=lambda: "test-event-id",
            )

            assert isinstance(event, EscalationTriggerEvent)
            assert event.event_id == "test-event-id"
            assert event.emitted_at == "2026-04-19T12:00:00Z"
            assert event.event_class == "UCL-003:critical"
            assert event.control_id == "UCL-003"
            assert event.severity == "critical"
            assert event.resolved_operator_role == "security-team"

            sent_events = [
                e for e in stub.appended if e["event_type"] == "escalation_trigger_sent"
            ]
            assert len(sent_events) == 1
            assert sent_events[0]["payload"]["event_id"] == "test-event-id"
            assert sent_events[0]["ai_system_id"] == "OBEXGATE"

    def test_emits_unresolvable_event_when_no_binding(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            return_value=True,
        ):
            stub = _StubEventLog()

            with pytest.raises(UnresolvableOperatorRoleError):
                emit_escalation_trigger(
                    violation_ref="v-001",
                    control_id="UCL-003",
                    severity="critical",
                    consequence_owner="security-team",
                    accountable_role="CISO",
                    causal_context={"request_id": "test-001"},
                    enforcement_decision_id="ed-001",
                    trace_id="trace-001",
                    turn_number=1,
                    event_log=stub,
                    sequence=0,
                    region="US",
                    jurisdiction="US",
                    now_fn=lambda: "2026-04-19T12:00:00Z",
                    event_id_fn=lambda: "test-event-id",
                )

            unresolvable_events = [
                e
                for e in stub.appended
                if e["event_type"] == "escalation_trigger_unresolvable"
            ]
            assert len(unresolvable_events) == 1
            assert unresolvable_events[0]["payload"]["failure_type"] == UNRESOLVABLE_OPERATOR_ROLE

    def test_skip_derive_check_true_when_event_class_override_provided(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"DPO:dpo-notice": "legal-team"},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            return_value=True,
        ):
            stub = _StubEventLog()

            event = emit_escalation_trigger(
                violation_ref="v-001",
                control_id="UCL-003",
                severity="critical",
                consequence_owner="security-team",
                accountable_role="CISO",
                causal_context={"request_id": "test-001"},
                enforcement_decision_id="ed-001",
                trace_id="trace-001",
                turn_number=1,
                event_log=stub,
                sequence=0,
                region="US",
                jurisdiction="US",
                now_fn=lambda: "2026-04-19T12:00:00Z",
                event_id_fn=lambda: "test-event-id",
                event_class="DPO:dpo-notice",
            )

            assert event.event_class == "DPO:dpo-notice"
            assert event.skip_derive_check is True

    def test_invalid_consequence_owner_raises(self):
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"UCL-003:critical": "security-team"},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            return_value=False,
        ):
            stub = _StubEventLog()
            with pytest.raises(ValueError) as exc_info:
                emit_escalation_trigger(
                    violation_ref="v-001",
                    control_id="UCL-003",
                    severity="critical",
                    consequence_owner="invalid-role",
                    accountable_role="CISO",
                    causal_context={"request_id": "test-001"},
                    enforcement_decision_id="ed-001",
                    trace_id="trace-001",
                    turn_number=1,
                    event_log=stub,
                    sequence=0,
                    region="US",
                    jurisdiction="US",
                    now_fn=lambda: "2026-04-19T12:00:00Z",
                    event_id_fn=lambda: "test-event-id",
                )
            assert "consequence_owner" in str(exc_info.value)

    def test_accountable_role_invalid_raises(self):
        # validate_role returns True for consequence_owner, False for accountable_role
        def role_checker(role: str) -> bool:
            return role != "invalid-accountable"

        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"UCL-003:critical": "security-team"},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            side_effect=role_checker,
        ):
            stub = _StubEventLog()
            with pytest.raises(ValueError) as exc_info:
                emit_escalation_trigger(
                    violation_ref="v-001",
                    control_id="UCL-003",
                    severity="critical",
                    consequence_owner="security-team",
                    accountable_role="invalid-accountable",
                    causal_context={"request_id": "test-001"},
                    enforcement_decision_id="ed-001",
                    trace_id="trace-001",
                    turn_number=1,
                    event_log=stub,
                    sequence=0,
                    region="US",
                    jurisdiction="US",
                    now_fn=lambda: "2026-04-19T12:00:00Z",
                    event_id_fn=lambda: "test-event-id",
                )
            assert "accountable_role" in str(exc_info.value)

    def test_default_now_and_event_id_used_when_not_provided(self):
        # When now_fn and event_id_fn are None, _default_now and _default_event_id are called
        with patch(
            "runtime.compliance.invariant.role_to_human_escalation._get_operator_role_bindings",
            return_value={"UCL-003:critical": "security-team"},
        ), patch(
            "runtime.compliance.invariant.role_to_human_escalation.validate_role",
            return_value=True,
        ):
            stub = _StubEventLog()
            event = emit_escalation_trigger(
                violation_ref="v-001",
                control_id="UCL-003",
                severity="critical",
                consequence_owner="security-team",
                accountable_role="CISO",
                causal_context={"request_id": "test-001"},
                enforcement_decision_id="ed-001",
                trace_id="trace-001",
                turn_number=1,
                event_log=stub,
                sequence=0,
                region="US",
                jurisdiction="US",
                # no now_fn — triggers _default_now call
                # no event_id_fn — triggers _default_event_id call
            )
            assert event.emitted_at is not None
            assert event.event_id is not None