# coding: utf-8
"""
Tests for runtime/compliance/uk/pra_module.py -- WQ-UNI-225.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.uk.pra_module import (
    update_model_inventory,
    record_model_validation,
    get_model_inventory_entry,
    get_model_validations,
    check_validation_expiry,
    PRAModelInventoryIncomplete,
    PRAModelValidationExpired,
    _emit_pra_inventory_event,
    _emit_pra_validation_event,
    _emit_pra_violation,
    configure_pra_control_writer,
    evaluate_model,
)


class TestPRAModelInventory:
    """Tests for PRA SS1/23 model inventory."""

    def test_update_model_inventory_valid(self):
        """Valid inventory update returns PRAModelInventoryEntry."""
        record = update_model_inventory(
            model_id="model-001",
            model_name="Credit Risk Model v2",
            model_version="2.0.0",
            model_purpose="credit_risk",
            pra_risk_tier="high",
            validation_status="validated",
            validation_ref="val-001",
            monitoring_schedule="quarterly",
            owner_role="ModelRiskOfficer",
            cross_border_scope=("GB", "UK"),
            updated_by="ModelOwner",
        )

        assert record.model_id == "model-001"
        assert record.model_name == "Credit Risk Model v2"
        assert record.model_version == "2.0.0"
        assert record.model_purpose == "credit_risk"
        assert record.pra_risk_tier == "high"
        assert record.validation_status == "validated"
        assert record.monitoring_schedule == "quarterly"

    def test_update_model_inventory_invalid_purpose(self):
        """Invalid model_purpose raises PRAModelInventoryIncomplete."""
        with pytest.raises(PRAModelInventoryIncomplete):
            update_model_inventory(
                model_id="model-002",
                model_name="Invalid Model",
                model_version="1.0.0",
                model_purpose="invalid_purpose",
                pra_risk_tier="high",
                validation_status="validated",
                validation_ref="val-002",
                monitoring_schedule="quarterly",
                owner_role="ModelRiskOfficer",
                cross_border_scope=("GB",),
                updated_by="ModelOwner",
            )

    def test_update_model_inventory_invalid_tier(self):
        """Invalid pra_risk_tier raises PRAModelInventoryIncomplete."""
        with pytest.raises(PRAModelInventoryIncomplete):
            update_model_inventory(
                model_id="model-003",
                model_name="Invalid Tier Model",
                model_version="1.0.0",
                model_purpose="credit_risk",
                pra_risk_tier="invalid_tier",
                validation_status="validated",
                validation_ref="val-003",
                monitoring_schedule="quarterly",
                owner_role="ModelRiskOfficer",
                cross_border_scope=("GB",),
                updated_by="ModelOwner",
            )

    def test_update_model_inventory_invalid_status(self):
        """Invalid validation_status raises PRAModelInventoryIncomplete."""
        with pytest.raises(PRAModelInventoryIncomplete):
            update_model_inventory(
                model_id="model-004",
                model_name="Invalid Status Model",
                model_version="1.0.0",
                model_purpose="credit_risk",
                pra_risk_tier="high",
                validation_status="invalid_status",
                validation_ref="val-004",
                monitoring_schedule="quarterly",
                owner_role="ModelRiskOfficer",
                cross_border_scope=("GB",),
                updated_by="ModelOwner",
            )

    def test_update_model_inventory_invalid_schedule(self):
        """Invalid monitoring_schedule raises PRAModelInventoryIncomplete."""
        with pytest.raises(PRAModelInventoryIncomplete):
            update_model_inventory(
                model_id="model-005",
                model_name="Invalid Schedule Model",
                model_version="1.0.0",
                model_purpose="credit_risk",
                pra_risk_tier="high",
                validation_status="validated",
                validation_ref="val-005",
                monitoring_schedule="invalid_schedule",
                owner_role="ModelRiskOfficer",
                cross_border_scope=("GB",),
                updated_by="ModelOwner",
            )


class TestPRAModelValidation:
    """Tests for PRA SS1/23 model validation."""

    def test_record_model_validation_valid(self):
        """Valid validation record returns PRAModelValidationRecord."""
        record = record_model_validation(
            model_id="model-001",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.95,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="ValidatorRole",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        )

        assert record.validation_id.startswith("pra_val_")
        assert record.model_id == "model-001"
        assert record.validation_type == "initial"
        assert record.methodology_review is True
        assert record.data_quality_assessment is True
        assert record.output_accuracy_score == 0.95
        assert record.ongoing_suitability is True

    def test_record_model_validation_invalid_type(self):
        """Invalid validation_type raises PRAModelValidationExpired."""
        with pytest.raises(PRAModelValidationExpired):
            record_model_validation(
                model_id="model-006",
                validation_type="invalid_type",
                methodology_review=True,
                data_quality_assessment=True,
                output_accuracy_score=0.90,
                ongoing_suitability=True,
                material_concerns=(),
                validated_by="ValidatorRole",
                next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            )

    def test_record_model_validation_invalid_accuracy(self):
        """Invalid output_accuracy_score raises PRAModelValidationExpired."""
        with pytest.raises(PRAModelValidationExpired):
            record_model_validation(
                model_id="model-007",
                validation_type="periodic",
                methodology_review=True,
                data_quality_assessment=True,
                output_accuracy_score=1.5,
                ongoing_suitability=True,
                material_concerns=(),
                validated_by="ValidatorRole",
                next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            )

    def test_record_model_validation_negative_accuracy(self):
        """Negative output_accuracy_score raises PRAModelValidationExpired."""
        with pytest.raises(PRAModelValidationExpired):
            record_model_validation(
                model_id="model-008",
                validation_type="periodic",
                methodology_review=True,
                data_quality_assessment=True,
                output_accuracy_score=-0.1,
                ongoing_suitability=True,
                material_concerns=(),
                validated_by="ValidatorRole",
                next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
            )

    def test_record_model_validation_with_concerns(self):
        """Validation with material concerns is recorded correctly."""
        record = record_model_validation(
            model_id="model-009",
            validation_type="triggered",
            methodology_review=True,
            data_quality_assessment=False,
            output_accuracy_score=0.75,
            ongoing_suitability=True,
            material_concerns=("data_quality_issue", "model_drift_detected"),
            validated_by="ValidatorRole",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        )

        assert len(record.material_concerns) == 2
        assert "data_quality_issue" in record.material_concerns
        assert "model_drift_detected" in record.material_concerns


class TestPRAQueryOperations:
    """Tests for PRA query operations."""

    def test_get_model_inventory_entry_not_found(self):
        """Returns None for model not in inventory."""
        result = get_model_inventory_entry("nonexistent-model")
        assert result is None

    def test_get_model_inventory_entry_found(self):
        """Returns inventory entry when found."""
        update_model_inventory(
            model_id="model-inv-001",
            model_name="Test Model",
            model_version="1.0.0",
            model_purpose="market_risk",
            pra_risk_tier="medium",
            validation_status="validated",
            validation_ref="val-inv-001",
            monitoring_schedule="monthly",
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )

        result = get_model_inventory_entry("model-inv-001")
        assert result is not None
        assert result.model_id == "model-inv-001"

    def test_get_model_validations_empty(self):
        """Returns empty list for model with no validations."""
        result = get_model_validations("nonexistent-model-val")
        assert result == []

    def test_get_model_validations_returns_list(self):
        """Returns list of validations for model."""
        record_model_validation(
            model_id="model-val-001",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.90,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="Validator",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        )

        result = get_model_validations("model-val-001")
        assert len(result) == 1
        assert result[0].model_id == "model-val-001"


class TestPRAValidationExpiry:
    """Tests for PRA validation expiry check."""

    def test_check_validation_expiry_no_validations(self):
        """Returns True when no validations exist."""
        result = check_validation_expiry("model-no-val")
        assert result is True

    def test_check_validation_expiry_not_expired(self):
        """Returns False when validation is not expired."""
        record_model_validation(
            model_id="model-exp-001",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.90,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="Validator",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        )

        result = check_validation_expiry("model-exp-001")
        assert result is False

    def test_check_validation_expiry_expired(self):
        """Returns True when validation is expired."""
        record_model_validation(
            model_id="model-exp-002",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.90,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="Validator",
            next_validation_due=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        )

        result = check_validation_expiry("model-exp-002")
        assert result is True


class TestPRAModelPurposes:
    """Tests for all valid model purposes."""

    @pytest.mark.parametrize("purpose", [
        "credit_risk",
        "market_risk",
        "operational_risk",
        "other",
    ])
    def test_valid_model_purposes(self, purpose):
        """All valid model purposes are accepted."""
        record = update_model_inventory(
            model_id=f"model-purpose-{purpose}",
            model_name=f"Model with purpose {purpose}",
            model_version="1.0.0",
            model_purpose=purpose,
            pra_risk_tier="low",
            validation_status="pending",
            validation_ref="val-purpose",
            monitoring_schedule="ad_hoc",
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )
        assert record.model_purpose == purpose


class TestPRARiskTiers:
    """Tests for all valid PRA risk tiers."""

    @pytest.mark.parametrize("tier", ["low", "medium", "high", "critical"])
    def test_valid_risk_tiers(self, tier):
        """All valid risk tiers are accepted."""
        record = update_model_inventory(
            model_id=f"model-tier-{tier}",
            model_name=f"Model with tier {tier}",
            model_version="1.0.0",
            model_purpose="other",
            pra_risk_tier=tier,
            validation_status="pending",
            validation_ref="val-tier",
            monitoring_schedule="ad_hoc",
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )
        assert record.pra_risk_tier == tier


class TestPRAValidationStatuses:
    """Tests for all valid validation statuses."""

    @pytest.mark.parametrize("status", [
        "pending",
        "validated",
        "expired",
        "challenged",
    ])
    def test_valid_validation_statuses(self, status):
        """All valid validation statuses are accepted."""
        record = update_model_inventory(
            model_id=f"model-status-{status}",
            model_name=f"Model with status {status}",
            model_version="1.0.0",
            model_purpose="other",
            pra_risk_tier="low",
            validation_status=status,
            validation_ref="val-status",
            monitoring_schedule="ad_hoc",
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )
        assert record.validation_status == status


class TestPRAMonitoringSchedules:
    """Tests for all valid monitoring schedules."""

    @pytest.mark.parametrize("schedule", ["quarterly", "monthly", "ad_hoc"])
    def test_valid_monitoring_schedules(self, schedule):
        """All valid monitoring schedules are accepted."""
        record = update_model_inventory(
            model_id=f"model-schedule-{schedule}",
            model_name=f"Model with schedule {schedule}",
            model_version="1.0.0",
            model_purpose="other",
            pra_risk_tier="low",
            validation_status="validated",
            validation_ref="val-schedule",
            monitoring_schedule=schedule,
            owner_role="ModelOwner",
            cross_border_scope=("UK",),
            updated_by="Updater",
        )
        assert record.monitoring_schedule == schedule


class TestPRAValidationTypes:
    """Tests for all valid validation types."""

    @pytest.mark.parametrize("vtype", ["initial", "periodic", "triggered", "challenged"])
    def test_valid_validation_types(self, vtype):
        """All valid validation types are accepted."""
        record = record_model_validation(
            model_id=f"model-vtype-{vtype}",
            validation_type=vtype,
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.85,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="Validator",
            next_validation_due=(datetime.now(timezone.utc) + timedelta(days=90)).isoformat(),
        )
        assert record.validation_type == vtype


class TestPRAEventEmission:
    """Tests for ImmutableEventLog event emission."""

    def test_emit_inventory_event_success(self):
        """_emit_pra_inventory_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import PRAModelInventoryEntry

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-pra-inv-001"

        record = PRAModelInventoryEntry(
            model_id="model-emit-inv",
            model_name="Test Model",
            model_version="1.0.0",
            model_purpose="credit_risk",
            pra_risk_tier="high",
            validation_status="validated",
            validation_ref="val-emit-001",
            monitoring_schedule="quarterly",
            last_monitored_at="2026-04-19T00:00:00Z",
            owner_role="ModelOwner",
            cross_border_scope=("GB",),
        )

        with patch("runtime.compliance.uk.pra_module._get_event_log", return_value=mock_log):
            result = _emit_pra_inventory_event(
                record=record,
                trace_id="trace-pra-001",
                turn_number=5,
                sequence=50,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-pra-inv-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_pra_model_inventory_updated"
        assert call_kwargs["payload"]["model_id"] == "model-emit-inv"
        assert call_kwargs["region"] == "UK"

    def test_emit_inventory_event_no_log_returns_empty(self):
        """_emit_pra_inventory_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import PRAModelInventoryEntry

        record = PRAModelInventoryEntry(
            model_id="model-no-log-inv",
            model_name="Test Model No Log",
            model_version="1.0.0",
            model_purpose="operational_risk",
            pra_risk_tier="medium",
            validation_status="pending",
            validation_ref="val-no-log",
            monitoring_schedule="monthly",
            last_monitored_at="2026-04-19T00:00:00Z",
            owner_role="ModelOwner",
            cross_border_scope=("GB",),
        )

        with patch("runtime.compliance.uk.pra_module._get_event_log", return_value=None):
            result = _emit_pra_inventory_event(
                record=record,
                trace_id="trace-pra-002",
                turn_number=6,
                sequence=60,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""

    def test_emit_validation_event_success(self):
        """_emit_pra_validation_event emits event when log is available."""
        from src.protocols.runtime.compliance.uk.schema import PRAModelValidationRecord

        mock_log = MagicMock()
        mock_log.append_event.return_value = "event-pra-val-001"

        record = PRAModelValidationRecord(
            validation_id="val-emit-001",
            model_id="model-emit-val",
            validation_type="initial",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.91,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="ValidatorOfficer",
            validated_at="2026-04-19T00:00:00Z",
            next_validation_due="2026-07-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.pra_module._get_event_log", return_value=mock_log):
            result = _emit_pra_validation_event(
                record=record,
                trace_id="trace-pra-003",
                turn_number=7,
                sequence=70,
                region="UK",
                jurisdiction="UK",
            )

        assert result == "event-pra-val-001"
        call_kwargs = mock_log.append_event.call_args.kwargs
        assert call_kwargs["event_type"] == "uk_pra_model_validation_recorded"
        assert call_kwargs["payload"]["validation_id"] == "val-emit-001"

    def test_emit_validation_event_no_log_returns_empty(self):
        """_emit_pra_validation_event returns empty string when no log."""
        from src.protocols.runtime.compliance.uk.schema import PRAModelValidationRecord

        record = PRAModelValidationRecord(
            validation_id="val-no-log-002",
            model_id="model-no-log-val",
            validation_type="periodic",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.88,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="ValidatorOfficer",
            validated_at="2026-04-19T00:00:00Z",
            next_validation_due="2026-07-19T00:00:00Z",
        )

        with patch("runtime.compliance.uk.pra_module._get_event_log", return_value=None):
            result = _emit_pra_validation_event(
                record=record,
                trace_id="trace-pra-004",
                turn_number=8,
                sequence=80,
                region="UK",
                jurisdiction="UK",
            )

        assert result == ""


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter wiring tests
# ---------------------------------------------------------------------------

class TestPRAControlViolationWriterWiring:
    """WQ-UNI-430: Tests for control_violation_writer wiring."""

    def test_emit_violation_no_writer(self):
        """_emit_pra_violation is no-op when no writer configured."""
        _emit_pra_violation(
            model_id="test-model-pra",
            violation_type="uk_pra_violation",
            detected_at="2026-04-22T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_pra_violation writes violation record when writer configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-pra-001"

        import runtime.compliance.uk.pra_module as mod
        with patch.object(mod, "_pra_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_pra_violation(
                    model_id="test-model-pra-cv",
                    violation_type="uk_pra_violation",
                    detected_at="2026-04-22T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "uk_pra_violation"
        assert record.actor_id == "test-model-pra-cv"
        assert record.rule_id == "uk-pra-model-risk-gap"

    def test_configure_control_writer(self):
        """configure_pra_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_pra_control_writer(mock_writer)
        import runtime.compliance.uk.pra_module as mod
        assert mod._pra_control_writer is mock_writer

    def test_evaluate_returns_false_on_missing_inventory(self):
        """evaluate_model() returns False when model is not in PRA inventory."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-pra-eval-001"

        import runtime.compliance.uk.pra_module as mod
        with patch.object(mod, "_pra_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = evaluate_model(model_id="test-model-no-inventory")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "uk_pra_violation"

    def test_evaluate_returns_true_when_compliant(self):
        """evaluate_model() returns True when model is in inventory and validation is current."""
        mock_writer = MagicMock()

        # Pre-condition: model in inventory with current validation
        update_model_inventory(
            model_id="test-model-compliant",
            model_name="Compliant Model",
            model_version="1.0.0",
            model_purpose="credit_risk",
            pra_risk_tier="medium",
            validation_status="validated",
            validation_ref="val-ref-001",
            monitoring_schedule="quarterly",
            owner_role="ModelRiskOfficer",
            cross_border_scope=("UK",),
            updated_by="ModelRiskOfficer",
        )
        record_model_validation(
            model_id="test-model-compliant",
            validation_type="periodic",
            methodology_review=True,
            data_quality_assessment=True,
            output_accuracy_score=0.88,
            ongoing_suitability=True,
            material_concerns=(),
            validated_by="ValidatorOfficer",
            next_validation_due="2030-01-01T00:00:00Z",
        )

        result = evaluate_model(model_id="test-model-compliant")

        assert result is True
        mock_writer.write.assert_not_called()