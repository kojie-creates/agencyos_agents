"""
Tests for WQ-UNI-192 — Governance Plane Authorization
=====================================================

Validates:
  - UNAUTHORIZED_GOVERNANCE_MUTATION constant is defined
  - UCL-021 is registered in the UCL criticality registry (T1, not exceptionable)
  - GOV-R012 is registered in the violation control map
  - governance_plane_authorization_gate() passes for authorized mutations
  - governance_plane_authorization_gate() raises UnauthorizedGovernanceMutationError
    for unauthorized mutations
  - SoD-EXC-01: same actor cannot register and approve an exception
    (test_authorize_exception_sequential_same_actor_permitted: SoD-EXC-01 not enforced
    on authorize_exception by design — WQ-UNI-160)
  - SoD-CTRL-01: same actor cannot register and retier a UCL control
  - SoD-MAP-01: same actor cannot register and revoke a violation control map entry
  - SoD-ROLE-01: same actor cannot register and revoke a role description
  - Bootstrap actor (__BOOTSTRAP__) is authorized (logged but not exempt from audit)
  - ExceptionRegistry.authorize_exception() enforces governance authorization
"""

import pytest

from src.protocols.runtime.admissibility.construction_gates import UNAUTHORIZED_GOVERNANCE_MUTATION
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    GovernanceMutationType,
    UnauthorizedGovernanceMutationError,
    governance_plane_authorization_gate,
)
from src.protocols.runtime.compliance.invariant.exception_registry import (
    ExceptionRegistry,
    ExceptionAuthorizationError,
)
from src.protocols.runtime.compliance.invariant.ucl_criticality_registry import (
    get_tier,
    is_exception_eligible,
    CriticalityTier,
)
from src.protocols.runtime.compliance.invariant.violation_control_map import (
    get_mapping,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BOOTSTRAP_ACTOR = "__BOOTSTRAP__"


# ---------------------------------------------------------------------------
# Success criteria tests
# ---------------------------------------------------------------------------

class TestSuccessCriteria:
    """Validate all 5 success criteria from WQ-UNI-192."""

    def test_authorization_matrix_specified(self):
        """Criterion 1: Authorization matrix specified in enforcement_gate.py."""
        from src.protocols.runtime.compliance.invariant import enforcement_gate
        assert hasattr(enforcement_gate, "_AUTHORIZATION_MATRIX")
        matrix = enforcement_gate._AUTHORIZATION_MATRIX
        # Check all 8 registries are present
        assert "ucl_criticality_registry" in matrix
        assert "violation_control_map" in matrix
        assert "exception_registry" in matrix
        assert "role_descriptions" in matrix
        assert "work_queue_item_schema" in matrix
        assert "capability_invariants" in matrix
        assert "must_log_surface_registry" in matrix
        assert "work_queue_governance" in matrix

    def test_separation_of_duties_rules_specified(self):
        """Criterion 2: SoD rules specified (SoD-EXC-01, SoD-CTRL-01, SoD-MAP-01, SoD-ROLE-01)."""
        from src.protocols.runtime.compliance.invariant import enforcement_gate
        assert hasattr(enforcement_gate, "_SOD_RULES")
        sod = enforcement_gate._SOD_RULES
        # SoD-EXC-01
        assert ("exception_registry", GovernanceMutationType.REGISTER, GovernanceMutationType.APPROVE) in sod
        # SoD-CTRL-01
        assert ("ucl_criticality_registry", GovernanceMutationType.REGISTER, GovernanceMutationType.RETIER) in sod
        # SoD-MAP-01
        assert ("violation_control_map", GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE) in sod
        # SoD-ROLE-01
        assert ("role_descriptions", GovernanceMutationType.REGISTER, GovernanceMutationType.REVOKE) in sod

    def test_signed_audit_entry_specification(self):
        """Criterion 3: Audit entry schema defined in governance_authorization_contract.md."""
        # This is a documentation requirement — verified by code review of the contract
        from pathlib import Path
        contract_path = Path(__file__).resolve().parents[4] / "context" / "governance" / "governance_authorization_contract.md"
        assert contract_path.exists(), f"Contract not found at {contract_path}"
        content = contract_path.read_text()
        assert "GOVERNANCE_MUTATION" in content
        assert "actor" in content
        assert "registry" in content
        assert "mutation_type" in content
        assert "authority_basis" in content

    def test_typed_failure_defined(self):
        """Criterion 4: UNAUTHORIZED_GOVERNANCE_MUTATION typed failure is defined."""
        assert UNAUTHORIZED_GOVERNANCE_MUTATION == "UNAUTHORIZED_GOVERNANCE_MUTATION"
        # Should be usable as a failure type constant
        err = UnauthorizedGovernanceMutationError(
            "test",
            actor="Engineering",
            registry="exception_registry",
            mutation_type="REGISTER",
            required_role="Architect",
            authority_basis="test",
            detail="",
        )
        assert err.actor == "Engineering"
        assert err.registry == "exception_registry"
        assert err.mutation_type == "REGISTER"
        assert err.required_role == "Architect"

    def test_engineering_handoff_packet_exists(self):
        """Criterion 5: Engineering handoff packet exists."""
        from pathlib import Path
        # WQ-TEST-01: the packet was relocated to handoff_packets/archive/ during
        # a dir reorganization; the artifact still exists, only the path drifted.
        handoff_path = (
            Path(__file__).resolve().parents[4]
            / "team" / "handoff_packets" / "archive"
            / "2026-04-16_wq_uni_192_engineering_handoff.json"
        )
        assert handoff_path.exists(), f"Handoff packet not found at {handoff_path}"


# ---------------------------------------------------------------------------
# UCL-021 / GOV-R012 registration
# ---------------------------------------------------------------------------

class TestUCL021Registration:
    """Validate UCL-021 is properly registered."""

    def test_ucl_021_is_tier1(self):
        tier = get_tier("UCL-021")
        assert tier is CriticalityTier.T1

    def test_ucl_021_not_exception_eligible(self):
        eligible = is_exception_eligible("UCL-021")
        assert eligible is False

    def test_gov_r012_registered(self):
        entry = get_mapping("GOV-R012")
        assert entry.control_id == "UCL-021"


# ---------------------------------------------------------------------------
# Authorization matrix enforcement
# ---------------------------------------------------------------------------

class TestAuthorizationMatrixEnforcement:

    def test_architect_can_register_ucl_criticality_registry(self):
        # Should not raise
        governance_plane_authorization_gate(
            actor="Architect",
            registry="ucl_criticality_registry",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="role_descriptions.md: Architect",
        )

    def test_engineering_cannot_register_ucl_criticality_registry(self):
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Engineering",
                registry="ucl_criticality_registry",
                mutation_type=GovernanceMutationType.REGISTER,
                authority_basis="role_descriptions.md: Engineering",
            )
        assert exc_info.value.registry == "ucl_criticality_registry"
        assert exc_info.value.mutation_type == "REGISTER"

    def test_engineering_can_register_exception(self):
        # Should not raise
        governance_plane_authorization_gate(
            actor="Engineering",
            registry="exception_registry",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="role_descriptions.md: Engineering",
        )

    def test_architect_can_approve_exception(self):
        # Should not raise
        governance_plane_authorization_gate(
            actor="Architect",
            registry="exception_registry",
            mutation_type=GovernanceMutationType.APPROVE,
            authority_basis="role_descriptions.md: Architect",
        )

    def test_engineering_cannot_approve_exception(self):
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Engineering",
                registry="exception_registry",
                mutation_type=GovernanceMutationType.APPROVE,
                authority_basis="role_descriptions.md: Engineering",
            )
        assert exc_info.value.registry == "exception_registry"
        assert exc_info.value.mutation_type == "APPROVE"

    def test_product_steward_can_register_governance_work_queue(self):
        # Should not raise
        governance_plane_authorization_gate(
            actor="Product Steward",
            registry="work_queue_governance",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="role_descriptions.md: Product Steward",
        )

    def test_architect_can_approve_governance_work_queue(self):
        # Should not raise
        governance_plane_authorization_gate(
            actor="Architect",
            registry="work_queue_governance",
            mutation_type=GovernanceMutationType.APPROVE,
            authority_basis="role_descriptions.md: Architect",
        )

    def test_unknown_registry_raises(self):
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="nonexistent_registry",
                mutation_type=GovernanceMutationType.REGISTER,
                authority_basis="test",
            )
        assert exc_info.value.detail == "Registry 'nonexistent_registry' not found in authorization matrix"

    def test_mutation_type_not_permitted_raises(self):
        # REVOKE is not permitted for work_queue_item_schema
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="work_queue_item_schema",
                mutation_type=GovernanceMutationType.REVOKE,
                authority_basis="test",
            )
        assert "not permitted" in exc_info.value.detail

    def test_bootstrap_actor_is_authorized(self):
        # Bootstrap actor is authorized (but must still pass through audit)
        governance_plane_authorization_gate(
            actor=BOOTSTRAP_ACTOR,
            registry="ucl_criticality_registry",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="bootstrap:initial_population",
        )


# ---------------------------------------------------------------------------
# Separation of duties
# ---------------------------------------------------------------------------

class TestSeparationOfDuties:

    def test_sod_exc_01_rejects_same_actor_register_and_approve(self):
        """SoD-EXC-01: same actor cannot register AND approve an exception.

        The actor must be authorized for APPROVE (e.g. Architect), but SoD-EXC-01
        additionally prevents the same actor who registered from also approving.
        """
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="exception_registry",
                mutation_type=GovernanceMutationType.APPROVE,
                authority_basis="test",
                prior_mutation_actor="Architect",
            )
        # The error message should contain "SoD-EXC-01"
        assert "SoD-EXC-01" in str(exc_info.value)

    def test_sod_exc_01_passes_different_actors(self):
        # Different actors for register and approve should pass
        governance_plane_authorization_gate(
            actor="Architect",
            registry="exception_registry",
            mutation_type=GovernanceMutationType.APPROVE,
            authority_basis="role_descriptions.md: Architect",
            prior_mutation_actor="Engineering",
        )

    def test_sod_ctrl_01_rejects_same_actor_register_and_retier(self):
        # SoD-CTRL-01: same actor cannot register AND retier a UCL control
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="ucl_criticality_registry",
                mutation_type=GovernanceMutationType.RETIER,
                authority_basis="test",
                prior_mutation_actor="Architect",
            )
        assert "SoD-CTRL-01" in str(exc_info.value)

    def test_sod_map_01_rejects_same_actor_register_and_revoke(self):
        # SoD-MAP-01: same actor cannot register AND revoke a violation control map entry
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="violation_control_map",
                mutation_type=GovernanceMutationType.REVOKE,
                authority_basis="test",
                prior_mutation_actor="Architect",
            )
        assert "SoD-MAP-01" in str(exc_info.value)

    def test_sod_role_01_rejects_same_actor_register_and_revoke_on_role_descriptions(self):
        # SoD-ROLE-01: same actor cannot register AND revoke a role description
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            governance_plane_authorization_gate(
                actor="Architect",
                registry="role_descriptions",
                mutation_type=GovernanceMutationType.REVOKE,
                authority_basis="test",
                prior_mutation_actor="Architect",
            )
        assert "SoD-ROLE-01" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Case insensitivity
# ---------------------------------------------------------------------------

class TestCaseInsensitivity:

    def test_actor_name_case_insensitive(self):
        # "engineering" should match "Engineering"
        governance_plane_authorization_gate(
            actor="engineering",
            registry="exception_registry",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="test",
        )

    def test_underscore_vs_space_normalized(self):
        # "product_steward" should match "Product Steward"
        governance_plane_authorization_gate(
            actor="product_steward",
            registry="work_queue_governance",
            mutation_type=GovernanceMutationType.REGISTER,
            authority_basis="test",
        )


# ---------------------------------------------------------------------------
# ExceptionRegistry integration
# ---------------------------------------------------------------------------

class TestExceptionRegistryGovernanceAuthorization:

    def test_authorize_exception_enforces_architect_approve_only(self):
        """authorize_exception() uses APPROVE mutation — only Architect is authorized.

        Engineering is not authorized for APPROVE on exception_registry per the
        authorization matrix. This test confirms the authorization gate enforces
        that only Architect may call authorize_exception.
        """
        from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType
        from src.protocols.runtime.compliance.invariant.exception_registry import (
            JustificationType,
        )
        from datetime import datetime, timezone, timedelta

        registry = ExceptionRegistry()
        control_id = "UCL-003"  # T2, exception-eligible
        expires = (datetime.now(tz=timezone.utc) + timedelta(days=1)).isoformat()

        # Engineering cannot call authorize_exception — not authorized for APPROVE
        with pytest.raises(UnauthorizedGovernanceMutationError) as exc_info:
            registry.authorize_exception(
                violation_id="test-violation-no-auth",
                control_id=control_id,
                resolution_type=ResolutionType.EXISTENCE,
                justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
                justification_fields={
                    "migration_wq_id": "WQ-TEST-AUTH-001",
                    "window_start": datetime.now(tz=timezone.utc).isoformat(),
                    "window_end": expires,
                },
                authorized_by="Engineering",
                authority_basis="role_descriptions.md: Engineering",
                expires_at=expires,
                scope="test",
                consequence_owner="Engineering",
                accountable_role="Engineering",
                ownership_basis="WQ-TEST-AUTH-001",
            )
        assert "not authorized" in str(exc_info.value)
        assert "APPROVE" in str(exc_info.value)

    def test_authorize_exception_sequential_same_actor_permitted(self):
        """Two sequential authorize_exception() calls by the same Architect actor succeed.

        SoD-EXC-01 is not enforced on this path by design (WQ-UNI-160).
        authorize_exception() is both REGISTER and APPROVE in one atomic call —
        there is no separate prior step to establish a prior_mutation_actor, so
        prior_mutation_actor=None is correct by design (exception_registry.py lines 453–470).
        Self-authorization protection for AUTHORITY/EMERGENCY types is delegated to
        validate_authorization() and is covered by separate tests.
        """
        from src.protocols.runtime.compliance.invariant.enforcement_gate import ResolutionType
        from src.protocols.runtime.compliance.invariant.exception_registry import (
            ExceptionEscalationState,
            JustificationType,
        )
        from datetime import datetime, timezone, timedelta

        registry = ExceptionRegistry()
        violation_id = "test-violation-001"
        control_id = "UCL-003"

        expires = (datetime.now(tz=timezone.utc) + timedelta(days=1)).isoformat()

        # First authorization by Architect — authorized (APPROVE), prior_mutation_actor=None
        registry.authorize_exception(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
            justification_fields={
                "migration_wq_id": "WQ-TEST-SOD-001",
                "window_start": datetime.now(tz=timezone.utc).isoformat(),
                "window_end": expires,
            },
            authorized_by="Architect",
            authority_basis="role_descriptions.md: Architect — first exception",
            expires_at=expires,
            scope="test",
            consequence_owner="Architect",
            accountable_role="Architect",
            ownership_basis="WQ-TEST-SOD-001",
        )

        # Second: authorize again as the same actor (Architect) — must succeed
        registry.authorize_exception(
            violation_id=violation_id,
            control_id=control_id,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.APPROVED_MIGRATION_WINDOW,
            justification_fields={
                "migration_wq_id": "WQ-TEST-SOD-002",
                "window_start": datetime.now(tz=timezone.utc).isoformat(),
                "window_end": expires,
            },
            authorized_by="Architect",
            authority_basis="role_descriptions.md: Architect",
            expires_at=expires,
            scope="test",
            consequence_owner="Architect",
            accountable_role="Architect",
            ownership_basis="WQ-TEST-SOD-002",
        )

        assert registry.get_escalation_state(control_id, violation_id) == ExceptionEscalationState.NOMINAL
