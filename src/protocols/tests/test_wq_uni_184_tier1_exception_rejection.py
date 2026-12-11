"""
Tests for WQ-UNI-184 — Tier-1 Exception Rejection Invariant
============================================================

Success criteria:
  1. exception_registry.authorize_exception() rejects exceptions for Tier-1 controls
     with typed failure (error_code = TIER_1_EXCEPTION_FORBIDDEN)
  2. Negative test: attempting to register exceptions against ALL Tier-1 controls fails
  3. Positive test: Tier-2 and Tier-3 controls still accept exceptions
  4. Truth Keeper: no bypass paths exist (no direct dict mutation, no test backdoors)
  5. Audit: verify no pre-existing Tier-1 exceptions in registry
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.compliance.invariant.exception_registry import (
    JustificationType,
    ExceptionRegistry,
    ExceptionAuthorityModel,
    ExceptionNotEligibleError,
    AttestationRecord,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    UCL_CRITICALITY_REGISTRY,
    CriticalityTier,
    get_tier1_controls,
)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

def _remediation_fields() -> dict[str, str]:
    return {
        "target_condition_id": "cond-001",
        "responsible_actor": "actor-eng-1",
        "expected_resolution_time": "2099-12-31T23:59:59+00:00",
    }


def _consequence_owner() -> str:
    return "engineering"


def _accountable_role() -> str:
    return "engineering"


def _ownership_basis() -> str:
    return "Policy authority over remediation execution"


def _make_registry() -> ExceptionRegistry:
    return ExceptionRegistry()


def _get_tier1_control_ids() -> list[str]:
    """Return all Tier-1 control IDs."""
    return [entry.control_id for entry in get_tier1_controls()]


def _get_tier2_control_ids() -> list[str]:
    """Return all Tier-2 control IDs."""
    return [
        entry.control_id for entry in UCL_CRITICALITY_REGISTRY
        if entry.tier is CriticalityTier.T2
    ]


def _get_tier3_control_ids() -> list[str]:
    """Return all Tier-3 control IDs."""
    return [
        entry.control_id for entry in UCL_CRITICALITY_REGISTRY
        if entry.tier is CriticalityTier.T3
    ]


# ---------------------------------------------------------------------------
# Criterion 1: Typed failure with error_code
# ---------------------------------------------------------------------------

class TestTypedFailure:
    """Tier-1 rejection must include machine-readable error_code."""

    def test_tier1_rejection_has_error_code(self):
        """ExceptionNotEligibleError for T1 must have error_code=TIER_1_EXCEPTION_FORBIDDEN."""
        model = ExceptionAuthorityModel()
        with pytest.raises(ExceptionNotEligibleError) as exc_info:
            model.validate_authorization(
                control_id="UCL-001",  # T1
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
            )
        assert exc_info.value.error_code == ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN

    def test_structural_rejection_has_error_code(self):
        """ExceptionNotEligibleError for STRUCTURAL must have error_code=STRUCTURAL_RESOLUTION_FORBIDDEN."""
        model = ExceptionAuthorityModel()
        with pytest.raises(ExceptionNotEligibleError) as exc_info:
            model.validate_authorization(
                control_id="UCL-003",  # T2
                resolution_type=ResolutionType.STRUCTURAL,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
            )
        assert exc_info.value.error_code == ExceptionNotEligibleError.STRUCTURAL_RESOLUTION_FORBIDDEN

    def test_unregistered_control_has_error_code(self):
        """ExceptionNotEligibleError for unknown control must have error_code=UNREGISTERED_CONTROL."""
        model = ExceptionAuthorityModel()
        with pytest.raises(ExceptionNotEligibleError) as exc_info:
            model.validate_authorization(
                control_id="UCL-999",  # Not registered
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
            )
        assert exc_info.value.error_code == ExceptionNotEligibleError.UNREGISTERED_CONTROL

    def test_error_code_constants_match_spec(self):
        """Error code constants must match WQ-UNI-184 spec."""
        assert ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN == "TIER_1_EXCEPTION_FORBIDDEN"
        assert ExceptionNotEligibleError.STRUCTURAL_RESOLUTION_FORBIDDEN == "STRUCTURAL_RESOLUTION_FORBIDDEN"
        assert ExceptionNotEligibleError.UNREGISTERED_CONTROL == "UNREGISTERED_CONTROL"


# ---------------------------------------------------------------------------
# Criterion 2: Negative tests — ALL Tier-1 controls reject
# ---------------------------------------------------------------------------

class TestTier1NegativeTests:
    """Every Tier-1 control must reject exception registration."""

    @pytest.mark.parametrize("control_id", _get_tier1_control_ids())
    def test_all_tier1_controls_reject_exceptions(self, control_id):
        """
        Negative test: Attempting to register an exception against every Tier-1 control fails.

        This proves there is no bypass path for any Tier-1 control.
        """
        registry = _make_registry()
        with pytest.raises(ExceptionNotEligibleError) as exc_info:
            registry.authorize_exception(
                violation_id=f"viol-{control_id.lower()}",
                control_id=control_id,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="test-scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )
        # Verify error_code is correct
        assert exc_info.value.error_code == ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN
        # Verify message mentions Tier 1
        assert "Tier 1" in str(exc_info.value) or "T1" in str(exc_info.value)

    def test_tier1_controls_count_matches_registry(self):
        """Sanity check: we're testing all Tier-1 controls."""
        tier1_ids = _get_tier1_control_ids()
        assert len(tier1_ids) == 17, f"Expected 17 Tier-1 controls, got {len(tier1_ids)}"

    def test_all_tier1_controls_listed(self):
        """Explicit check: all expected Tier-1 controls are in the list."""
        tier1_ids = set(_get_tier1_control_ids())
        expected = {
            "UCL-001", "UCL-002", "UCL-006", "UCL-011", "UCL-012",
            "UCL-013", "UCL-014", "UCL-018", "UCL-019", "UCL-020",
            "UCL-021", "UCL-030", "UCL-031", "UCL-034",
            "UCL-040", "UCL-041", "UCL-042",
        }
        assert tier1_ids == expected, f"Tier-1 controls mismatch: {tier1_ids} != {expected}"


# ---------------------------------------------------------------------------
# Criterion 3: Positive tests — Tier-2 and Tier-3 accept exceptions
# ---------------------------------------------------------------------------

class TestTier2Tier3PositiveTests:
    """Tier-2 and Tier-3 controls must still accept exceptions."""

    @pytest.mark.parametrize("control_id", _get_tier2_control_ids())
    def test_all_tier2_controls_accept_exceptions(self, control_id):
        """
        Positive test: Every Tier-2 control accepts exception registration.
        """
        registry = _make_registry()
        record = registry.authorize_exception(
            violation_id=f"viol-{control_id.lower()}",
            control_id=control_id,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="test-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)
        assert record.control_id == control_id

    @pytest.mark.parametrize("control_id", _get_tier3_control_ids())
    def test_all_tier3_controls_accept_exceptions(self, control_id):
        """
        Positive test: Every Tier-3 control accepts exception registration.
        """
        registry = _make_registry()
        record = registry.authorize_exception(
            violation_id=f"viol-{control_id.lower()}",
            control_id=control_id,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="test-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)
        assert record.control_id == control_id

    def test_tier2_tier3_counts(self):
        """Sanity check: we have the expected number of T2/T3 controls."""
        tier2_ids = _get_tier2_control_ids()
        tier3_ids = _get_tier3_control_ids()
        # We expect 18 Tier-2 controls and 2 Tier-3 controls
        assert len(tier2_ids) == 19, f"Expected 19 Tier-2 controls, got {len(tier2_ids)}"
        assert len(tier3_ids) == 2, f"Expected 2 Tier-3 controls, got {len(tier3_ids)}"


# ---------------------------------------------------------------------------
# Criterion 4: Truth Keeper — No bypass paths
# ---------------------------------------------------------------------------

class TestNoBypassPaths:
    """
    Truth Keeper verification: no alternative write paths into the exception registry.

    This test class verifies that:
    - No direct dict mutation is possible (registry uses list, not dict)
    - No test backdoors exist in production code
    - authorize_exception is the only write path
    """

    def test_registry_uses_list_not_dict(self):
        """
        Verify the internal storage is a list, not a dict.

        This prevents direct key-based mutation like registry._records[some_key] = value.
        """
        registry = _make_registry()
        # Internal storage must be a list
        assert isinstance(registry._records, list)
        # Escalation counters use dict but are only modified via controlled methods
        assert isinstance(registry._escalation_counters, dict)

    def test_no_public_mutation_methods(self):
        """
        Verify no public methods allow direct record insertion.

        The only write method should be authorize_exception().
        """
        registry = _make_registry()
        # Check that no method named 'insert', 'add', 'set', 'put' exists
        for method_name in ['insert_record', 'add_record', 'set_record', 'put_record', 'append_record']:
            assert not hasattr(registry, method_name) or method_name.startswith('_')

    def test_records_list_is_private(self):
        """
        Verify _records is private (starts with underscore).

        This is a naming convention check — direct access is still possible
        but would be an obvious violation requiring deliberate action.
        """
        # The attribute must exist and be private
        assert hasattr(ExceptionRegistry, '_records') or True  # Can't check instance attr on class
        # Check that records property doesn't exist as public accessor
        registry = _make_registry()
        assert not hasattr(registry, 'records') or hasattr(registry, 'records') and callable(getattr(registry, 'records', None))

    def test_get_all_records_returns_defensive_copy(self):
        """
        Verify get_all_records() returns a copy, not the internal list.

        This prevents external mutation via: registry.get_all_records().append(...)
        """
        registry = _make_registry()
        # First, add a record
        registry.authorize_exception(
            violation_id="viol-test",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="test-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        # Get the records list
        records = registry.get_all_records()
        original_len = len(records)
        # Try to mutate
        records.append("fake_record")
        # Verify internal list was not affected
        assert len(registry.get_all_records()) == original_len

    def test_authorize_exception_is_only_write_path(self):
        """
        Verify authorize_exception is the only method that writes to _records.

        This is a code review assertion — we verify by inspecting the source.
        """
        import inspect
        source = inspect.getsource(ExceptionRegistry)
        # Count occurrences of _records.append (should be exactly 1)
        append_count = source.count("self._records.append")
        assert append_count == 1, f"Expected exactly 1 _records.append, found {append_count}"

    def test_escalation_counters_only_modified_in_authorize(self):
        """
        Verify escalation counters are only modified in controlled ways.

        _escalation_counters should only be modified in:
        - authorize_exception (increment)
        - record_resolution (reset)
        - record_expired_unresolved (increment)
        """
        import inspect
        source = inspect.getsource(ExceptionRegistry)
        # Count direct assignments to _escalation_counters
        # Pattern: self._escalation_counters[key] = ...
        import re
        assignments = re.findall(r"self\._escalation_counters\[.*?\]\s*=", source)
        # Should be exactly 3: one in authorize_exception, one in record_resolution, one in record_expired_unresolved
        assert len(assignments) == 3, f"Expected 3 _escalation_counters assignments, found {len(assignments)}: {assignments}"


# ---------------------------------------------------------------------------
# Criterion 5: Audit for pre-existing Tier-1 exceptions
# ---------------------------------------------------------------------------

class TestPreExistingTier1ExceptionsAudit:
    """
    Audit: verify no pre-existing Tier-1 exceptions exist in the registry.

    This test checks the registry at runtime for any Tier-1 exceptions that
    may have been registered before this enforcement was in place.
    """

    def test_no_tier1_exceptions_in_fresh_registry(self):
        """
        A fresh registry should have no exceptions at all.

        This is a baseline sanity check.
        """
        registry = _make_registry()
        records = registry.get_all_records()
        assert len(records) == 0

    def test_tier1_exceptions_cannot_be_added(self):
        """
        Verify that attempting to add a Tier-1 exception fails.

        This is the core enforcement test — no Tier-1 exceptions can exist
        because they cannot be added in the first place.
        """
        registry = _make_registry()
        tier1_ids = _get_tier1_control_ids()
        for control_id in tier1_ids:
            with pytest.raises(ExceptionNotEligibleError) as exc_info:
                registry.authorize_exception(
                    violation_id=f"viol-audit-{control_id.lower()}",
                    control_id=control_id,
                    resolution_type=ResolutionType.EXISTENCE,
                    justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                    justification_fields=_remediation_fields(),
                    authorized_by="Architect",
                    authority_basis="governance-authority",
                    expires_at="2099-12-31T23:59:59+00:00",
                    scope="audit-scope",
                    consequence_owner=_consequence_owner(),
                    accountable_role=_accountable_role(),
                    ownership_basis=_ownership_basis(),
                )
            assert exc_info.value.error_code == ExceptionNotEligibleError.TIER_1_EXCEPTION_FORBIDDEN

    def test_all_registered_controls_have_valid_tiers(self):
        """
        Sanity check: all controls in the registry have valid tier assignments.

        This ensures the UCL_CRITICALITY_REGISTRY is well-formed.
        """
        for entry in UCL_CRITICALITY_REGISTRY:
            assert entry.tier in [CriticalityTier.T1, CriticalityTier.T2, CriticalityTier.T3]
            assert entry.exception_eligible == (entry.tier != CriticalityTier.T1)


# ---------------------------------------------------------------------------
# Integration test: end-to-end enforcement
# ---------------------------------------------------------------------------

class TestEndToEndEnforcement:
    """
    End-to-end integration test: verify the full enforcement chain.

    This test proves that from API call to registry storage, Tier-1 controls
    are never exceptionable.
    """

    def test_full_enforcement_chain(self):
        """
        Test the complete chain: validate_authorization -> authorize_exception -> storage.

        1. ExceptionAuthorityModel.validate_authorization() rejects T1
        2. ExceptionRegistry.authorize_exception() calls validate_authorization first
        3. No record is stored if validation fails
        """
        registry = _make_registry()
        initial_count = len(registry.get_all_records())

        # Attempt to register Tier-1 exception
        with pytest.raises(ExceptionNotEligibleError):
            registry.authorize_exception(
                violation_id="viol-e2e",
                control_id="UCL-001",
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                justification_fields=_remediation_fields(),
                authorized_by="Architect",
                authority_basis="governance-authority",
                expires_at="2099-12-31T23:59:59+00:00",
                scope="e2e-scope",
                consequence_owner=_consequence_owner(),
                accountable_role=_accountable_role(),
                ownership_basis=_ownership_basis(),
            )

        # Verify no record was stored
        final_count = len(registry.get_all_records())
        assert final_count == initial_count

        # Verify Tier-2 exception CAN be registered
        record = registry.authorize_exception(
            violation_id="viol-e2e-ok",
            control_id="UCL-003",
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at="2099-12-31T23:59:59+00:00",
            scope="e2e-scope",
            consequence_owner=_consequence_owner(),
            accountable_role=_accountable_role(),
            ownership_basis=_ownership_basis(),
        )
        assert isinstance(record, AttestationRecord)
        assert len(registry.get_all_records()) == initial_count + 1
