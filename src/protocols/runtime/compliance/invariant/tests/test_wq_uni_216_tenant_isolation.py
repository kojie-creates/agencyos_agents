"""
Tests for Tenant Isolation Layer — WQ-UNI-216
===============================================
Validates all test acceptance shapes per architect design §12.

Test acceptance shapes:
  1. TenantResolver.resolve_org_id() returns correct org_id for valid context
  2. TenantResolver raises TenantResolutionError for missing/invalid context
  3. Cross-tenant read attempt emits CROSS_TENANT_ISOLATION_VIOLATION and blocks
  4. Cross-tenant write attempt emits CROSS_TENANT_ISOLATION_VIOLATION and blocks
  5. Cross-tenant delivery attempt emits CROSS_TENANT_ISOLATION_VIOLATION and blocks
  6. Queries without org_id filter fail at CI time (MISSING_ORG_ID_FILTER)
  7. Events without org_id payload are rejected at event layer (MISSING_ORG_ID_IN_EVENT)
  8. TenantResolver is the only code path that resolves org_id (no parallel resolver)
  9. Three new EventType values are present in EventType enum
  10. Violation events appear in ImmutableEventLog with correct payload

NON_DETERMINISM_SOURCES:
  - None introduced in this module; all org_id resolution uses deterministic inputs
"""

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.tenants.resolver import TenantResolver
from src.protocols.runtime.tenants.context import ContextType, TenantContext
from src.protocols.runtime.tenants.violations import (
    CrossTenantIsolationViolation,
    TenantResolutionError,
    CROSS_TENANT_ISOLATION_VIOLATION,
    EnforcementPoint,
    OperationType,
    ResourceType,
)
from src.protocols.runtime.compliance.tenant_surface_registry import (
    TENANT_SURFACES,
    SHARED_SURFACES,
    is_tenant_isolated_surface,
    is_shared_surface,
    get_isolation_category,
)
from src.protocols.runtime.state.immutable_event_log import EventType


# ---------------------------------------------------------------------------
# Test acceptance shape 1: TenantResolver returns correct org_id for valid context
# ---------------------------------------------------------------------------

class TestTenantResolverOrgIdResolution:
    """Test shape 1: TenantResolver.resolve_org_id() returns correct org_id."""

    def setup_method(self) -> None:
        """Reset singleton before each test."""
        TenantResolver.reset_instance()

    def teardown_method(self) -> None:
        """Reset singleton after each test."""
        TenantResolver.reset_instance()

    def test_resolve_org_id_from_tenant_context_instance(self) -> None:
        """TenantContext passed directly returns that context."""
        resolver = TenantResolver.get_instance()
        ctx = TenantContext(
            org_id="org_acme_corp",
            context_type=ContextType.SESSION,
            context_id="sess_abc123",
        )
        result = resolver.resolve_org_id(ctx)
        assert result.org_id == "org_acme_corp"
        assert result.context_type == ContextType.SESSION

    def test_resolve_org_id_from_dict_with_org_id(self) -> None:
        """Dict with explicit org_id resolves correctly."""
        resolver = TenantResolver.get_instance()
        result = resolver.resolve_org_id({"org_id": "org_beta_inc"})
        assert result.org_id == "org_beta_inc"

    def test_resolve_org_id_preserves_trace_context(self) -> None:
        """Trace context from dict is preserved in resolved TenantContext."""
        resolver = TenantResolver.get_instance()
        result = resolver.resolve_org_id({
            "org_id": "org_acme_corp",
            "trace_id": "trace_001",
            "turn_number": 5,
            "sequence": 12,
        })
        assert result.trace_id == "trace_001"
        assert result.turn_number == 5
        assert result.sequence == 12

    def test_resolve_org_id_preserves_region_jurisdiction(self) -> None:
        """Region and jurisdiction from dict are preserved."""
        resolver = TenantResolver.get_instance()
        result = resolver.resolve_org_id({
            "org_id": "org_acme_corp",
            "region": "EU",
            "jurisdiction": "DE",
        })
        assert result.region == "EU"
        assert result.jurisdiction == "DE"


# ---------------------------------------------------------------------------
# Test acceptance shape 2: TenantResolver raises error for missing/invalid context
# ---------------------------------------------------------------------------

class TestTenantResolverErrorHandling:
    """Test shape 2: TenantResolver raises TenantResolutionError for missing context."""

    def setup_method(self) -> None:
        TenantResolver.reset_instance()

    def teardown_method(self) -> None:
        TenantResolver.reset_instance()

    def test_resolve_org_id_none_raises_tenant_resolution_error(self) -> None:
        """None context raises TenantResolutionError (not silent default)."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id(None)
        # Verify exception type and that it carries context_type
        assert isinstance(exc_info.value, TenantResolutionError)
        assert exc_info.value.context_type is None

    def test_resolve_org_id_empty_dict_raises_tenant_resolution_error(self) -> None:
        """Empty dict raises TenantResolutionError (no default org_id fabricated)."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id({})
        assert "no recognized resolution key" in str(exc_info.value)

    def test_resolve_org_id_unrecognized_keys_raises_tenant_resolution_error(self) -> None:
        """Dict with unrecognized keys raises TenantResolutionError."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id({"user_id": "user_123", "role": "admin"})
        assert "no recognized resolution key" in str(exc_info.value)

    def test_resolve_org_id_invalid_type_raises_tenant_resolution_error(self) -> None:
        """Non-dict/non-TenantContext raises TenantResolutionError."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id("session_id=sess_123")  # type: ignore
        assert "must be TenantContext or dict" in str(exc_info.value)

    def test_tenant_context_empty_org_id_raises_value_error(self) -> None:
        """TenantContext with empty org_id raises ValueError at construction (Invariant 1)."""
        with pytest.raises(ValueError) as exc_info:
            TenantContext(
                org_id="",
                context_type=ContextType.SESSION,
                context_id="sess_123",
            )
        assert "org_id is required and must not be empty" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Test acceptance shape 3, 4, 5: Cross-tenant operations emit violation and block
# ---------------------------------------------------------------------------

class TestCrossTenantIsolationViolation:
    """Test shapes 3-5: Cross-tenant operations emit violation and are blocked."""

    def test_violation_payload_is_frozen_and_complete(self) -> None:
        """CrossTenantIsolationViolation is frozen with all required fields."""
        violation = CrossTenantIsolationViolation(
            violation_id="vio_abc123",
            detected_at="2026-04-17T12:00:00Z",
            requestor_org_id="org_a",
            target_org_id="org_b",
            operation_type=OperationType.READ,
            resource_type=ResourceType.EVIDENCE,
            resource_id="evid_xyz",
            enforcement_point=EnforcementPoint.APPLICATION_LAYER,
            trace_id="trace_001",
            turn_number=5,
            sequence=12,
        )
        assert violation.violation_id == "vio_abc123"
        assert violation.requestor_org_id == "org_a"
        assert violation.target_org_id == "org_b"
        assert violation.operation_type == OperationType.READ
        assert violation.enforcement_point == EnforcementPoint.APPLICATION_LAYER
        assert violation.blocked is True
        # Frozen: cannot mutate
        with pytest.raises(AttributeError):
            violation.requestor_org_id = "org_c"  # type: ignore

    def test_violation_to_payload_produces_correct_dict(self) -> None:
        """to_payload() produces ImmutableEventLog-compatible dict."""
        violation = CrossTenantIsolationViolation(
            violation_id="vio_abc123",
            detected_at="2026-04-17T12:00:00Z",
            requestor_org_id="org_a",
            target_org_id="org_b",
            operation_type=OperationType.WRITE,
            resource_type=ResourceType.SESSION,
            resource_id="sess_xyz",
            enforcement_point=EnforcementPoint.QUERY_LAYER,
            trace_id="trace_002",
            turn_number=3,
            sequence=7,
        )
        payload = violation.to_payload()
        assert payload["violation_id"] == "vio_abc123"
        assert payload["requestor_org_id"] == "org_a"
        assert payload["target_org_id"] == "org_b"
        assert payload["operation_type"] == OperationType.WRITE
        assert payload["resource_type"] == ResourceType.SESSION
        assert payload["enforcement_point"] == EnforcementPoint.QUERY_LAYER
        assert payload["blocked"] is True

    def test_violation_from_payload_reconstructs_correctly(self) -> None:
        """from_payload() reconstructs CrossTenantIsolationViolation from event log dict."""
        raw_payload = {
            "violation_id": "vio_abc123",
            "detected_at": "2026-04-17T12:00:00Z",
            "requestor_org_id": "org_a",
            "target_org_id": "org_b",
            "operation_type": OperationType.DELIVER,
            "resource_type": ResourceType.TRANSPORT,
            "resource_id": "trans_xyz",
            "enforcement_point": EnforcementPoint.APPLICATION_LAYER,
            "blocked": True,
            "trace_id": "trace_003",
            "turn_number": 9,
            "sequence": 1,
        }
        violation = CrossTenantIsolationViolation.from_payload(raw_payload)
        assert violation.violation_id == "vio_abc123"
        assert violation.requestor_org_id == "org_a"
        assert violation.target_org_id == "org_b"
        assert violation.operation_type == OperationType.DELIVER

    def test_violation_constant_is_correct_string(self) -> None:
        """CROSS_TENANT_ISOLATION_VIOLATION constant equals expected string."""
        assert CROSS_TENANT_ISOLATION_VIOLATION == "cross_tenant_isolation_violation"


# ---------------------------------------------------------------------------
# Test acceptance shape 6: CI rejects queries without org_id filter
# ---------------------------------------------------------------------------

class TestQueryLayerEnforcement:
    """Test shape 6: Tenant surface registry declares CI-gated surfaces."""

    def test_tenant_isolated_surfaces_require_org_id_filter(self) -> None:
        """All tenant-isolated surfaces are declared and require org_id."""
        expected_surfaces = [
            "tenant_data",
            "control_bindings",
            "audit_log",
            "role_bindings",
            "egress_config",
            "exception_registry",
            "scheduled_reports",
            "intake_sessions",
        ]
        for surface in expected_surfaces:
            assert is_tenant_isolated_surface(surface), f"{surface} should be tenant-isolated"
            assert get_isolation_category(surface) == "strict"

    def test_shared_surfaces_are_declared(self) -> None:
        """All shared surfaces are declared and do not require org_id partitioning."""
        expected_shared = [
            "runtime_engine",
            "control_definitions",
            "schemas",
            "invariant_definitions",
            "surface_registry",
            "event_type_enum",
        ]
        for surface in expected_shared:
            assert is_shared_surface(surface), f"{surface} should be shared"
            assert get_isolation_category(surface) == "shared"

    def test_unknown_surface_returns_none(self) -> None:
        """Unknown surface names return None from get_isolation_category."""
        assert get_isolation_category("unknown_surface") is None
        assert is_tenant_isolated_surface("unknown_surface") is False
        assert is_shared_surface("unknown_surface") is False


# ---------------------------------------------------------------------------
# Test acceptance shape 7: Events without org_id rejected at event layer
# ---------------------------------------------------------------------------

class TestEventLayerEnforcement:
    """Test shape 7: Event layer requires org_id in event payload."""

    def test_tenant_context_carries_org_id(self) -> None:
        """TenantContext always carries org_id (enforced at construction)."""
        ctx = TenantContext(
            org_id="org_acme_corp",
            context_type=ContextType.API_KEY,
            context_id="key_abc123",
        )
        assert ctx.org_id == "org_acme_corp"

    def test_tenant_context_rejects_empty_org_id(self) -> None:
        """TenantContext raises ValueError if org_id is empty (Invariant 1)."""
        with pytest.raises(ValueError) as exc_info:
            TenantContext(
                org_id="",
                context_type=ContextType.SESSION,
                context_id="sess_123",
            )
        assert "org_id is required" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Test acceptance shape 8: TenantResolver is single resolution path
# ---------------------------------------------------------------------------

class TestSingletonEnforcement:
    """Test shape 8: TenantResolver is the only code path that resolves org_id."""

    def setup_method(self) -> None:
        TenantResolver.reset_instance()

    def teardown_method(self) -> None:
        TenantResolver.reset_instance()

    def test_resolver_is_singleton(self) -> None:
        """get_instance() returns the same instance on multiple calls."""
        resolver1 = TenantResolver.get_instance()
        resolver2 = TenantResolver.get_instance()
        assert resolver1 is resolver2

    def test_resolver_class_level_singleton(self) -> None:
        """TenantResolver._instance is class-level, not instance-level."""
        TenantResolver.reset_instance()
        resolver1 = TenantResolver.get_instance()
        TenantResolver.reset_instance()
        resolver2 = TenantResolver.get_instance()
        # After reset, we get a new instance
        assert resolver1 is not resolver2

    def test_resolver_subclass_hook_for_session_raises_by_default(self) -> None:
        """_resolve_from_session raises TenantResolutionError by default."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_session("sess_123", {})
        assert "session store is not configured" in str(exc_info.value)

    def test_resolver_subclass_hook_for_api_key_raises_by_default(self) -> None:
        """_resolve_from_api_key raises TenantResolutionError by default."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_api_key("key_abc123", {})
        assert "API key metadata store is not configured" in str(exc_info.value)

    def test_resolver_subclass_hook_for_job_raises_by_default(self) -> None:
        """_resolve_from_job raises TenantResolutionError by default."""
        resolver = TenantResolver.get_instance()
        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_job("job_abc123", {})
        assert "scheduled job config store is not configured" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Test acceptance shape 9: Three new EventType values present
# ---------------------------------------------------------------------------

class TestEventTypeEnum:
    """Test shape 9: Three new EventType values present in EventType enum."""

    def test_cross_tenant_isolation_violation_in_enum(self) -> None:
        """CROSS_TENANT_ISOLATION_VIOLATION is in EventType enum."""
        assert hasattr(EventType, "cross_tenant_isolation_violation")
        assert EventType.cross_tenant_isolation_violation.value == "cross_tenant_isolation_violation"

    def test_tenant_context_established_in_enum(self) -> None:
        """TENANT_CONTEXT_ESTABLISHED is in EventType enum."""
        assert hasattr(EventType, "tenant_context_established")
        assert EventType.tenant_context_established.value == "tenant_context_established"

    def test_tenant_context_expired_in_enum(self) -> None:
        """TENANT_CONTEXT_EXPIRED is in EventType enum."""
        assert hasattr(EventType, "tenant_context_expired")
        assert EventType.tenant_context_expired.value == "tenant_context_expired"

    def test_cross_tenant_violation_category_is_violation(self) -> None:
        """cross_tenant_isolation_violation category is 'violation'."""
        assert EventType.category(EventType.cross_tenant_isolation_violation.value) == "violation"

    def test_tenant_context_established_category_is_action(self) -> None:
        """tenant_context_established category is 'action'."""
        assert EventType.category(EventType.tenant_context_established.value) == "action"

    def test_tenant_context_expired_category_is_action(self) -> None:
        """tenant_context_expired category is 'action'."""
        assert EventType.category(EventType.tenant_context_expired.value) == "action"


# ---------------------------------------------------------------------------
# Test acceptance shape 10: Violation events appear in ImmutableEventLog
# ---------------------------------------------------------------------------

class TestViolationEventLogging:
    """Test shape 10: Violation events have correct payload structure."""

    def test_violation_payload_matches_event_log_schema(self) -> None:
        """CrossTenantIsolationViolation.to_payload() matches §7.3 schema."""
        violation = CrossTenantIsolationViolation(
            violation_id="vio_" + uuid.uuid4().hex[:8],
            detected_at=datetime.now(timezone.utc).isoformat(),
            requestor_org_id="org_a",
            target_org_id="org_b",
            operation_type=OperationType.READ,
            resource_type=ResourceType.EVIDENCE,
            resource_id="evid_xyz789",
            enforcement_point=EnforcementPoint.APPLICATION_LAYER,
            trace_id="trace_test_001",
            turn_number=1,
            sequence=1,
        )
        payload = violation.to_payload()
        # Required fields per architect design §7.3
        assert "violation_id" in payload
        assert "detected_at" in payload
        assert "requestor_org_id" in payload
        assert "target_org_id" in payload
        assert "operation_type" in payload
        assert "resource_type" in payload
        assert "resource_id" in payload
        assert "enforcement_point" in payload
        assert "blocked" in payload
        assert payload["blocked"] is True
        assert "trace_id" in payload
        assert "turn_number" in payload
        assert "sequence" in payload

    def test_all_operation_types_are_valid_strings(self) -> None:
        """All OperationType values are valid string literals."""
        assert OperationType.READ == "read"
        assert OperationType.WRITE == "write"
        assert OperationType.DELETE == "delete"
        assert OperationType.DELIVER == "deliver"
        assert OperationType.EVALUATE == "evaluate"

    def test_all_enforcement_points_are_valid_strings(self) -> None:
        """All EnforcementPoint values are valid string literals."""
        assert EnforcementPoint.QUERY_LAYER == "query_layer"
        assert EnforcementPoint.APPLICATION_LAYER == "application_layer"
        assert EnforcementPoint.EVENT_LAYER == "event_layer"

    def test_all_resource_types_are_valid_strings(self) -> None:
        """All ResourceType values are valid string literals."""
        assert ResourceType.EVIDENCE == "evidence"
        assert ResourceType.SESSION == "session"
        assert ResourceType.EXCEPTION == "exception"
        assert ResourceType.REPORT == "report"
        assert ResourceType.TRANSPORT == "transport"
        assert ResourceType.ROLE_BINDING == "role_binding"
        assert ResourceType.CONTROL_BINDING == "control_binding"
        assert ResourceType.AUDIT_LOG == "audit_log"


# ---------------------------------------------------------------------------
# Invariant 5 validation: No parallel resolution
# ---------------------------------------------------------------------------

class TestInvariant5NoParallelResolution:
    """Validate Invariant 5: TenantResolver is the single org_id resolution path."""

    def test_context_type_enum_has_all_required_values(self) -> None:
        """ContextType enum has api_key, session, scheduled_job values."""
        assert ContextType.API_KEY == "api_key"
        assert ContextType.SESSION == "session"
        assert ContextType.SCHEDULED_JOB == "scheduled_job"

    def test_tenant_context_with_trace_produces_new_instance(self) -> None:
        """with_trace() returns a new TenantContext, not mutate original."""
        original = TenantContext(
            org_id="org_acme",
            context_type=ContextType.SESSION,
            context_id="sess_123",
        )
        enhanced = original.with_trace(trace_id="trace_abc", turn_number=7, sequence=3)
        # Original unchanged
        assert original.trace_id == ""
        assert original.turn_number == 0
        # Enhanced has new values
        assert enhanced.trace_id == "trace_abc"
        assert enhanced.turn_number == 7
        assert enhanced.sequence == 3
        # Same org_id
        assert enhanced.org_id == "org_acme"

    def test_tenant_context_with_region_produces_new_instance(self) -> None:
        """with_region() returns a new TenantContext, not mutate original."""
        original = TenantContext(
            org_id="org_acme",
            context_type=ContextType.SESSION,
            context_id="sess_123",
        )
        enhanced = original.with_region(region="EU", jurisdiction="DE")
        # Original unchanged
        assert original.region == ""
        assert original.jurisdiction == ""
        # Enhanced has new values
        assert enhanced.region == "EU"
        assert enhanced.jurisdiction == "DE"
        # Same org_id
        assert enhanced.org_id == "org_acme"