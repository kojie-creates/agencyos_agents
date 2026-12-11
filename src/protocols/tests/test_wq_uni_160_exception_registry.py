"""
Tests for WQ-UNI-160 — INVARIANT Exception Registry

Covers:
  - All 3 justification types authorize successfully with correct fields
  - Missing required fields raise JustificationFieldError
  - T1 control raises ExceptionNotEligibleError
  - STRUCTURAL resolution_type raises ExceptionNotEligibleError
  - AUTHORITY resolution_type self-authorization raises ExceptionAuthorizationError
  - EMERGENCY_OPERATIONAL self-authorization raises ExceptionAuthorizationError
  - Expired exception not returned by get_active_exception
  - Active (non-expired) exception returned correctly
  - Escalation: 3 consecutive exceptions → ELEVATED state
  - Escalation: 5 consecutive exceptions → EXHAUSTED state
  - record_resolution resets escalation counter
  - EXHAUSTED state raises ExceptionExhaustedError on further authorization attempt
  - Determinism: same inputs (excluding timestamps) produce equivalent records
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.invariant.exception_registry import (
    JustificationType,
    ExceptionEscalationState,
    AttestationRecord,
    ExceptionAuthorityModel,
    ExceptionRegistry,
    ExceptionNotEligibleError,
    ExceptionAuthorizationError,
    ExceptionExhaustedError,
    JustificationFieldError,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

def make_registry() -> ExceptionRegistry:
    return ExceptionRegistry()


def _remediation_fields() -> dict[str, str]:
    return {
        "target_condition_id": "cond-001",
        "responsible_actor": "actor-eng-1",
        "expected_resolution_time": "2026-05-01T00:00:00+00:00",
    }


def _migration_fields() -> dict[str, str]:
    return {
        "migration_wq_id": "WQ-UNI-999",
        "window_start": "2026-04-15T08:00:00+00:00",
        "window_end": "2026-04-15T10:00:00+00:00",
    }


def _emergency_fields(secondary: str = "actor-security-2") -> dict[str, str]:
    return {
        "incident_id": "INC-2026-001",
        "operational_impact": "Production service degraded",
        "secondary_approver_id": secondary,
    }


def _consequence_owner() -> str:
    return "engineering"


def _accountable_role() -> str:
    return "engineering"


def _ownership_basis() -> str:
    return "Policy authority over remediation execution"


def _authorize_remediation(
    registry: ExceptionRegistry,
    violation_id: str = "viol-001",
    control_id: str = "UCL-003",
    authorized_by: str = "Architect",
    expires_at: str = "2099-12-31T23:59:59+00:00",
) -> AttestationRecord:
    return registry.authorize_exception(
        violation_id=violation_id,
        control_id=control_id,
        resolution_type=ResolutionType.EXISTENCE,
        justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
        justification_fields=_remediation_fields(),
        authorized_by=authorized_by,
        authority_basis="governance-authority",
        expires_at=expires_at,
        scope="test-scope",
        consequence_owner=_consequence_owner(),
        accountable_role=_accountable_role(),
        ownership_basis=_ownership_basis(),
    )


# ---------------------------------------------------------------------------
# Justification type coverage
# ---------------------------------------------------------------------------

class TestJustificationTypeCoverage:
    """All 3 justification types must authorize successfully with correct fields."""

    def test_remediation_in_progress_authorizes(self):
        registry = make_registry()
        record = _authorize_remediation(registry)
        assert isinstance(record, AttestationRecord)
        assert record.justification_type is JustificationType.REMEDIATION_IN_PROGRESS
        assert record.violation_id == "viol-001"
        assert record.control_id == "UCL-003"

    def test_approved_migration_window_authorizes(self):
        registry = make_registry()
        record = registry.authorize_exception(
            violation_id="viol-002",
            control_id="UCL-004",
            resolution_type=ResolutionType.VALIDITY,
            justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
            justification_fields=_migration_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="migration-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)
        assert record.justification_type is JustificationType.APPROVED_MIGRATION_WINDOW

    def test_emergency_operational_authorizes(self):
        registry = make_registry()
        record = registry.authorize_exception(
            violation_id="viol-003",
            control_id="UCL-005",
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.EMERGENCY_OPERATIONAL,
            justification_fields=_emergency_fields(secondary="actor-security-2"),
            authorized_by="Architect",
            authority_basis="emergency-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="emergency-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)
        assert record.justification_type is JustificationType.EMERGENCY_OPERATIONAL


# ---------------------------------------------------------------------------
# Field validation
# ---------------------------------------------------------------------------

class TestJustificationFieldValidation:
    """Missing required fields raise JustificationFieldError."""

    def test_remediation_missing_target_condition_id(self):
        registry = make_registry()
        fields = _remediation_fields()
        del fields["target_condition_id"]
        with pytest.raises(JustificationFieldError):
            registry.authorize_exception(
                violation_id="viol-001",
                control_id="UCL-003",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=fields,
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="test-scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_remediation_missing_all_fields(self):
        registry = make_registry()
        with pytest.raises(JustificationFieldError):
            registry.authorize_exception(
                violation_id="viol-001",
                control_id="UCL-003",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields={},
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="test-scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_migration_missing_window_end(self):
        registry = make_registry()
        fields = _migration_fields()
        del fields["window_end"]
        with pytest.raises(JustificationFieldError):
            registry.authorize_exception(
                violation_id="viol-002",
                control_id="UCL-004",
                resolution_type=ResolutionType.VALIDITY,
                justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
                justification_fields=fields,
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_emergency_missing_secondary_approver_id(self):
        registry = make_registry()
        fields = _emergency_fields()
        del fields["secondary_approver_id"]
        with pytest.raises(JustificationFieldError):
            registry.authorize_exception(
                violation_id="viol-003",
                control_id="UCL-005",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.EMERGENCY_OPERATIONAL,
                justification_fields=fields,
                authorized_by="Architect",
                authority_basis="emergency-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )


# ---------------------------------------------------------------------------
# Non-exceptionable hard constraints
# ---------------------------------------------------------------------------

class TestNonExceptionableConstraints:
    """T1 and STRUCTURAL must always raise, regardless of justification."""

    def test_t1_control_raises_not_eligible(self):
        registry = make_registry()
        with pytest.raises(ExceptionNotEligibleError):
            registry.authorize_exception(
                violation_id="viol-t1",
                control_id="UCL-001",  # T1 — Content Integrity Hashing
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_t1_control_ucl_014_raises(self):
        registry = make_registry()
        with pytest.raises(ExceptionNotEligibleError):
            registry.authorize_exception(
                violation_id="viol-t1-014",
                control_id="UCL-014",  # T1 — Immutable Audit Event Log
                resolution_type=ResolutionType.VALIDITY,
                justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
                justification_fields=_migration_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_structural_resolution_raises_not_eligible(self):
        registry = make_registry()
        with pytest.raises(ExceptionNotEligibleError):
            registry.authorize_exception(
                violation_id="viol-structural",
                control_id="UCL-003",  # T2 — but STRUCTURAL is blocked
                resolution_type=ResolutionType.STRUCTURAL,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_structural_on_t2_control_raises(self):
        """STRUCTURAL is blocked even for T2 controls — resolution type wins."""
        registry = make_registry()
        with pytest.raises(ExceptionNotEligibleError):
            registry.authorize_exception(
                violation_id="viol-t2-structural",
                control_id="UCL-015",  # T2 — Non-Repudiation Binding
                resolution_type=ResolutionType.STRUCTURAL,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )


# ---------------------------------------------------------------------------
# Self-authorization constraints
# ---------------------------------------------------------------------------

class TestSelfAuthorizationConstraints:
    """AUTHORITY and EMERGENCY_OPERATIONAL cannot be self-authorized."""

    def test_authority_resolution_self_authorization_raises(self):
        registry = make_registry()
        # AUTHORITY resolution requires secondary_approver_id != authorized_by
        # Use REMEDIATION_IN_PROGRESS but add secondary_approver_id = same actor
        fields = {**_remediation_fields(), "secondary_approver_id": "Architect"}
        # Replace to ensure secondary == authorized_by
        fields["secondary_approver_id"] = "Architect"
        with pytest.raises(ExceptionAuthorizationError):
            registry.authorize_exception(
                violation_id="viol-authority",
                control_id="UCL-016",  # T2 — Separation of Duties
                resolution_type=ResolutionType.AUTHORITY,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=fields,
                authorized_by="Architect",  # same as secondary
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_authority_resolution_missing_secondary_approver_raises(self):
        registry = make_registry()
        with pytest.raises(ExceptionAuthorizationError):
            registry.authorize_exception(
                violation_id="viol-authority-2",
                control_id="UCL-016",
                resolution_type=ResolutionType.AUTHORITY,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),  # no secondary_approver_id
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_authority_resolution_with_different_secondary_succeeds(self):
        registry = make_registry()
        fields = {**_remediation_fields(), "secondary_approver_id": "actor-security-2"}
        record = registry.authorize_exception(
            violation_id="viol-authority-ok",
            control_id="UCL-016",
            resolution_type=ResolutionType.AUTHORITY,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=fields,
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)

    def test_emergency_operational_self_authorization_raises(self):
        registry = make_registry()
        with pytest.raises(ExceptionAuthorizationError):
            registry.authorize_exception(
                violation_id="viol-emergency-self",
                control_id="UCL-005",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.EMERGENCY_OPERATIONAL,
                justification_fields=_emergency_fields(secondary="Architect"),
                authorized_by="Architect",  # same as secondary
                authority_basis="emergency-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

    def test_emergency_operational_different_secondary_succeeds(self):
        registry = make_registry()
        record = registry.authorize_exception(
            violation_id="viol-emergency-ok",
            control_id="UCL-005",
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.EMERGENCY_OPERATIONAL,
            justification_fields=_emergency_fields(secondary="actor-security-2"),
            authorized_by="Architect",
            authority_basis="emergency-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)


# ---------------------------------------------------------------------------
# Expiry checking
# ---------------------------------------------------------------------------

class TestExpiryChecking:
    """Expired exceptions not returned; active exceptions returned correctly."""

    def test_expired_exception_not_returned(self):
        registry = make_registry()
        _authorize_remediation(
            registry,
            violation_id="viol-expired",
            expires_at="2020-01-01T00:00:00+00:00",  # expired
        )
        result = registry.get_active_exception(
            violation_id="viol-expired",
            current_time="2026-04-15T12:00:00+00:00",
        )
        assert result is None

    def test_active_exception_returned(self):
        registry = make_registry()
        record = _authorize_remediation(
            registry,
            violation_id="viol-active",
            expires_at="2099-12-31T23:59:59+00:00",
        )
        result = registry.get_active_exception(
            violation_id="viol-active",
            current_time="2026-04-15T12:00:00+00:00",
        )
        assert result is not None
        assert result.exception_id == record.exception_id

    def test_no_exception_for_unknown_violation(self):
        registry = make_registry()
        result = registry.get_active_exception(
            violation_id="viol-nonexistent",
            current_time="2026-04-15T12:00:00+00:00",
        )
        assert result is None

    def test_most_recent_active_exception_returned(self):
        """When multiple records exist for a violation, most recent active one wins."""
        registry = make_registry()
        # First record — expired
        _authorize_remediation(
            registry,
            violation_id="viol-multi",
            expires_at="2020-01-01T00:00:00+00:00",
        )
        # Second record — active
        record2 = _authorize_remediation(
            registry,
            violation_id="viol-multi",
            expires_at="2099-12-31T23:59:59+00:00",
        )
        result = registry.get_active_exception(
            violation_id="viol-multi",
            current_time="2026-04-15T12:00:00+00:00",
        )
        assert result is not None
        assert result.exception_id == record2.exception_id

    def test_exception_exactly_at_expiry_not_returned(self):
        """Boundary: expires_at == current_time means expired (not strictly greater)."""
        registry = make_registry()
        _authorize_remediation(
            registry,
            violation_id="viol-boundary",
            expires_at="2026-04-15T12:00:00+00:00",
        )
        result = registry.get_active_exception(
            violation_id="viol-boundary",
            current_time="2026-04-15T12:00:00+00:00",
        )
        assert result is None


# ---------------------------------------------------------------------------
# Escalation ratchet
# ---------------------------------------------------------------------------

class TestEscalationRatchet:
    """Escalation state transitions and reset behavior."""

    def test_initial_state_is_nominal(self):
        registry = make_registry()
        state = registry.get_escalation_state("UCL-003", "viol-001")
        assert state is ExceptionEscalationState.NOMINAL

    def test_first_exception_stays_nominal(self):
        registry = make_registry()
        _authorize_remediation(registry, violation_id="viol-esc", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-esc")
        assert state is ExceptionEscalationState.NOMINAL

    def test_two_exceptions_stays_nominal(self):
        registry = make_registry()
        for _ in range(2):
            _authorize_remediation(registry, violation_id="viol-esc2", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-esc2")
        assert state is ExceptionEscalationState.NOMINAL

    def test_three_consecutive_exceptions_elevates(self):
        registry = make_registry()
        for _ in range(3):
            _authorize_remediation(registry, violation_id="viol-elev", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-elev")
        assert state is ExceptionEscalationState.ELEVATED

    def test_four_consecutive_exceptions_elevated(self):
        registry = make_registry()
        for _ in range(4):
            _authorize_remediation(registry, violation_id="viol-elev4", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-elev4")
        assert state is ExceptionEscalationState.ELEVATED

    def test_five_consecutive_exceptions_exhausted(self):
        registry = make_registry()
        for _ in range(5):
            _authorize_remediation(registry, violation_id="viol-exh", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-exh")
        assert state is ExceptionEscalationState.EXHAUSTED

    def test_exhausted_state_raises_on_further_authorization(self):
        registry = make_registry()
        for _ in range(5):
            _authorize_remediation(registry, violation_id="viol-exh2", control_id="UCL-003")
        with pytest.raises(ExceptionExhaustedError):
            _authorize_remediation(registry, violation_id="viol-exh2", control_id="UCL-003")

    def test_record_resolution_resets_counter(self):
        registry = make_registry()
        for _ in range(3):
            _authorize_remediation(registry, violation_id="viol-reset", control_id="UCL-003")
        assert registry.get_escalation_state("UCL-003", "viol-reset") is ExceptionEscalationState.ELEVATED
        registry.record_resolution(violation_id="viol-reset")
        assert registry.get_escalation_state("UCL-003", "viol-reset") is ExceptionEscalationState.NOMINAL

    def test_resolution_resets_allows_new_exceptions(self):
        registry = make_registry()
        for _ in range(5):
            _authorize_remediation(registry, violation_id="viol-reset2", control_id="UCL-003")
        registry.record_resolution(violation_id="viol-reset2")
        # Should succeed after reset
        record = _authorize_remediation(registry, violation_id="viol-reset2", control_id="UCL-003")
        assert isinstance(record, AttestationRecord)

    def test_escalation_counter_isolated_per_violation(self):
        """Escalation on viol-A must not affect viol-B."""
        registry = make_registry()
        for _ in range(5):
            _authorize_remediation(registry, violation_id="viol-a", control_id="UCL-003")
        # viol-b should still be NOMINAL
        state_b = registry.get_escalation_state("UCL-003", "viol-b")
        assert state_b is ExceptionEscalationState.NOMINAL

    def test_escalation_counter_isolated_per_control(self):
        """Escalation on UCL-003/viol-x must not affect UCL-004/viol-x."""
        registry = make_registry()
        for _ in range(5):
            _authorize_remediation(registry, violation_id="viol-x", control_id="UCL-003")
        state = registry.get_escalation_state("UCL-004", "viol-x")
        assert state is ExceptionEscalationState.NOMINAL


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    """Same inputs (excluding timestamps) produce equivalent records."""

    def test_equivalent_records_have_same_structural_fields(self):
        """Two records from identical non-timestamp inputs should match on all
        non-generated fields."""
        registry1 = make_registry()
        registry2 = make_registry()
        r1 = _authorize_remediation(registry1, violation_id="viol-det", control_id="UCL-003")
        r2 = _authorize_remediation(registry2, violation_id="viol-det", control_id="UCL-003")
        # Non-generated fields must match
        assert r1.violation_id == r2.violation_id
        assert r1.control_id == r2.control_id
        assert r1.justification_type == r2.justification_type
        assert r1.justification_fields == r2.justification_fields
        assert r1.authorized_by == r2.authorized_by
        assert r1.authority_basis == r2.authority_basis
        assert r1.expires_at == r2.expires_at
        assert r1.scope == r2.scope
        assert r1.re_evaluation_trigger == r2.re_evaluation_trigger

    def test_exception_id_is_unique_per_record(self):
        """Each record must have a unique CSPRNG-generated exception_id."""
        registry = make_registry()
        r1 = _authorize_remediation(registry, violation_id="viol-uid-1")
        r2 = _authorize_remediation(registry, violation_id="viol-uid-2")
        assert r1.exception_id != r2.exception_id

    def test_attestation_record_is_frozen(self):
        """AttestationRecord must be immutable — direct attribute assignment raises."""
        import dataclasses
        registry = make_registry()
        record = _authorize_remediation(registry)
        with pytest.raises((dataclasses.FrozenInstanceError, AttributeError, TypeError)):
            record.violation_id = "tampered"


# ---------------------------------------------------------------------------
# Authority model standalone
# ---------------------------------------------------------------------------

class TestExceptionAuthorityModel:
    """Direct ExceptionAuthorityModel validation tests."""

    def test_valid_t2_remediation_passes(self):
        model = ExceptionAuthorityModel()
        # Should not raise
        model.validate_authorization(
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
        )

    def test_t1_raises_not_eligible(self):
        model = ExceptionAuthorityModel()
        with pytest.raises(ExceptionNotEligibleError):
            model.validate_authorization(
                control_id="UCL-002",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
            )

    def test_unknown_control_raises_not_eligible(self):
        model = ExceptionAuthorityModel()
        with pytest.raises(ExceptionNotEligibleError):
            model.validate_authorization(
                control_id="UCL-999",  # not in registry
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
            )
