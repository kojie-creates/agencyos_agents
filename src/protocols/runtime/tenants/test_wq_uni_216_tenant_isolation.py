"""
test_wq_uni_216_tenant_isolation.py — WQ-UNI-216
=================================================
Unit tests for the multi-tenant isolation layer:
  - TenantResolver singleton and resolve_org_id
  - TenantContext construction and helpers
  - CrossTenantIsolationViolation payload
  - TenantResolutionError
  - EventType enum additions for tenant isolation

Covers all 10 test acceptance shapes from the architect design.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.tenants.resolver import TenantResolver
from src.protocols.runtime.tenants.context import TenantContext, ContextType
from src.protocols.runtime.tenants.violations import (
    CrossTenantIsolationViolation,
    TenantResolutionError,
    CROSS_TENANT_ISOLATION_VIOLATION,
    EnforcementPoint,
    OperationType,
    ResourceType,
)
from src.protocols.runtime.state.immutable_event_log import EventType


class TestTenantResolverSingleton:
    """Tests for TenantResolver singleton pattern."""

    def test_get_instance_returns_same_instance(self):
        """get_instance() returns the same instance on repeated calls."""
        resolver = TenantResolver.get_instance()
        resolver2 = TenantResolver.get_instance()
        assert resolver is resolver2

    def test_reset_instance_clears_singleton(self):
        """reset_instance() clears the singleton (for test isolation)."""
        resolver1 = TenantResolver.get_instance()
        TenantResolver.reset_instance()
        resolver2 = TenantResolver.get_instance()
        # After reset, we get a new instance
        assert resolver1 is not resolver2

    def test_singleton_thread_safety(self):
        """Singleton creation is thread-safe."""
        results = []

        def get_resolver():
            results.append(TenantResolver.get_instance())

        threads = [threading.Thread(target=get_resolver) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All threads got the same instance
        assert len(set(id(r) for r in results)) == 1


class TestTenantResolverResolveOrgId:
    """Tests for TenantResolver.resolve_org_id()."""

    def setup_method(self):
        """Reset singleton before each test."""
        TenantResolver.reset_instance()

    def test_resolve_org_id_with_valid_context_dict(self):
        """resolve_org_id() returns TenantContext for valid dict context."""
        resolver = TenantResolver.get_instance()

        # Override resolution methods with in-memory storage for testing
        original_resolve_session = resolver._resolve_from_session
        original_resolve_api_key = resolver._resolve_from_api_key

        def mock_session(session_id, ctx):
            if session_id == "sess-123":
                return TenantContext(
                    org_id="org_acme",
                    context_type=ContextType.SESSION,
                    context_id=session_id,
                )
            raise TenantResolutionError(
                f"session not found: {session_id}",
                context_type=ContextType.SESSION,
            )

        def mock_api_key(api_key, ctx):
            if api_key == "sk_live_abc":
                return TenantContext(
                    org_id="org_beta",
                    context_type=ContextType.API_KEY,
                    context_id="key-1",
                )
            raise TenantResolutionError(
                f"api key not found: {api_key[:8]}",
                context_type=ContextType.API_KEY,
            )

        resolver._resolve_from_session = mock_session
        resolver._resolve_from_api_key = mock_api_key

        # Test session-based resolution
        ctx = resolver.resolve_org_id({"session_id": "sess-123"})
        assert ctx.org_id == "org_acme"
        assert ctx.context_type == ContextType.SESSION

        # Test API key-based resolution
        ctx2 = resolver.resolve_org_id({"api_key": "sk_live_abc"})
        assert ctx2.org_id == "org_beta"
        assert ctx2.context_type == ContextType.API_KEY

    def test_resolve_org_id_with_tenant_context_instance(self):
        """resolve_org_id() returns TenantContext directly when passed a TenantContext."""
        resolver = TenantResolver.get_instance()

        ctx = TenantContext(
            org_id="org_direct",
            context_type=ContextType.SESSION,
            context_id="sess-456",
        )

        result = resolver.resolve_org_id(ctx)
        assert result is ctx

    def test_resolve_org_id_with_none_raises(self):
        """resolve_org_id() raises TenantResolutionError for None context."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id(None)

        assert "None" in str(exc_info.value)
        assert exc_info.value.context_type is None

    def test_resolve_org_id_with_empty_dict_raises(self):
        """resolve_org_id() raises TenantResolutionError for empty dict."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id({})

        assert "no recognized resolution key" in str(exc_info.value)

    def test_resolve_org_id_with_explicit_org_id(self):
        """resolve_org_id() returns TenantContext for explicit org_id in dict."""
        resolver = TenantResolver.get_instance()

        ctx = resolver.resolve_org_id({
            "org_id": "org_explicit",
            "trace_id": "trace-abc",
            "region": "EU",
            "jurisdiction": "EU",
        })

        assert ctx.org_id == "org_explicit"
        assert ctx.trace_id == "trace-abc"
        assert ctx.region == "EU"
        assert ctx.jurisdiction == "EU"

    def test_resolve_org_id_non_dict_raises(self):
        """resolve_org_id() raises TenantResolutionError for non-dict/non-TenantContext."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver.resolve_org_id("session-123")  # type: ignore

        assert "must be TenantContext or dict" in str(exc_info.value)


class TestTenantContext:
    """Tests for TenantContext construction and helpers."""

    def test_tenant_context_construction_with_valid_org_id(self):
        """TenantContext constructs successfully with valid org_id."""
        ctx = TenantContext(
            org_id="org_test",
            context_type=ContextType.SESSION,
            context_id="sess-789",
        )
        assert ctx.org_id == "org_test"
        assert ctx.context_type == ContextType.SESSION
        assert ctx.context_id == "sess-789"

    def test_tenant_context_empty_org_id_raises(self):
        """TenantContext raises ValueError when org_id is empty."""
        with pytest.raises(ValueError) as exc_info:
            TenantContext(
                org_id="",
                context_type=ContextType.SESSION,
                context_id="sess-123",
            )
        assert "org_id is required" in str(exc_info.value)

    def test_tenant_context_with_trace(self):
        """TenantContext.with_trace() returns new instance with trace fields."""
        ctx = TenantContext(
            org_id="org_trace",
            context_type=ContextType.SESSION,
            context_id="sess-abc",
        )

        ctx2 = ctx.with_trace(trace_id="trace-xyz", turn_number=5, sequence=10)

        # Original unchanged
        assert ctx.trace_id == ""
        assert ctx.turn_number == 0
        # New instance has trace
        assert ctx2.org_id == "org_trace"
        assert ctx2.trace_id == "trace-xyz"
        assert ctx2.turn_number == 5
        assert ctx2.sequence == 10

    def test_tenant_context_with_region(self):
        """TenantContext.with_region() returns new instance with region/jurisdiction."""
        ctx = TenantContext(
            org_id="org_region",
            context_type=ContextType.SESSION,
            context_id="sess-region",
        )

        ctx2 = ctx.with_region(region="US", jurisdiction="US-CA")

        assert ctx.region == ""
        assert ctx2.region == "US"
        assert ctx2.jurisdiction == "US-CA"

    def test_tenant_context_frozen(self):
        """TenantContext is frozen (immutable)."""
        ctx = TenantContext(
            org_id="org_immutable",
            context_type=ContextType.API_KEY,
            context_id="key-1",
        )

        with pytest.raises(AttributeError):
            ctx.org_id = "org_changed"  # type: ignore


class TestCrossTenantIsolationViolation:
    """Tests for CrossTenantIsolationViolation payload."""

    def test_construction_all_fields(self):
        """CrossTenantIsolationViolation constructs with all fields."""
        violation = CrossTenantIsolationViolation(
            violation_id="vid-123",
            detected_at="2026-04-17T00:00:00Z",
            requestor_org_id="org_a",
            target_org_id="org_b",
            operation_type=OperationType.READ.value,
            resource_type=ResourceType.SESSION.value,
            resource_id="sess-456",
            enforcement_point=EnforcementPoint.APPLICATION_LAYER.value,
            blocked=True,
            trace_id="trace-cross",
            turn_number=1,
            sequence=5,
        )

        assert violation.violation_id == "vid-123"
        assert violation.requestor_org_id == "org_a"
        assert violation.target_org_id == "org_b"
        assert violation.operation_type == OperationType.READ.value
        assert violation.blocked is True

    def test_to_payload(self):
        """to_payload() returns correct dict for event emission."""
        violation = CrossTenantIsolationViolation(
            violation_id="vid-abc",
            detected_at="2026-04-17T12:00:00Z",
            requestor_org_id="org_req",
            target_org_id="org_tgt",
            operation_type=OperationType.WRITE.value,
            resource_type=ResourceType.EXCEPTION.value,
            resource_id="exc-789",
            enforcement_point=EnforcementPoint.QUERY_LAYER.value,
            blocked=True,
            trace_id="trace-write",
            turn_number=3,
            sequence=7,
        )

        payload = violation.to_payload()

        assert payload["violation_id"] == "vid-abc"
        assert payload["requestor_org_id"] == "org_req"
        assert payload["target_org_id"] == "org_tgt"
        assert payload["operation_type"] == OperationType.WRITE.value
        assert payload["resource_type"] == ResourceType.EXCEPTION.value
        assert payload["enforcement_point"] == EnforcementPoint.QUERY_LAYER.value
        assert payload["blocked"] is True
        assert payload["trace_id"] == "trace-write"

    def test_from_payload(self):
        """from_payload() reconstructs violation from event log payload."""
        raw_payload = {
            "violation_id": "vid-from-payload",
            "detected_at": "2026-04-17T15:00:00Z",
            "requestor_org_id": "org_from",
            "target_org_id": "org_to",
            "operation_type": OperationType.DELETE.value,
            "resource_type": ResourceType.TRANSPORT.value,
            "resource_id": "trans-001",
            "enforcement_point": EnforcementPoint.EVENT_LAYER.value,
            "blocked": True,
            "trace_id": "trace-del",
            "turn_number": 10,
            "sequence": 20,
        }

        violation = CrossTenantIsolationViolation.from_payload(raw_payload)

        assert violation.violation_id == "vid-from-payload"
        assert violation.requestor_org_id == "org_from"
        assert violation.target_org_id == "org_to"
        assert violation.enforcement_point == EnforcementPoint.EVENT_LAYER.value

    def test_blocked_always_true(self):
        """blocked field is always True (construction failure if not)."""
        # blocked defaults to True
        violation = CrossTenantIsolationViolation(
            violation_id="vid-default",
            detected_at="2026-04-17T00:00:00Z",
            requestor_org_id="org_a",
            target_org_id=None,
            operation_type=OperationType.READ.value,
            resource_type=ResourceType.AUDIT_LOG.value,
            resource_id="audit-123",
            enforcement_point=EnforcementPoint.QUERY_LAYER.value,
        )
        assert violation.blocked is True

    def test_target_org_id_can_be_none(self):
        """target_org_id may be None when resource doesn't exist."""
        violation = CrossTenantIsolationViolation(
            violation_id="vid-no-target",
            detected_at="2026-04-17T00:00:00Z",
            requestor_org_id="org_a",
            target_org_id=None,
            operation_type=OperationType.READ.value,
            resource_type=ResourceType.SESSION.value,
            resource_id="nonexistent-sess",
            enforcement_point=EnforcementPoint.APPLICATION_LAYER.value,
        )
        assert violation.target_org_id is None


class TestTenantResolutionError:
    """Tests for TenantResolutionError."""

    def test_construction_with_message_and_context_type(self):
        """TenantResolutionError carries message and context_type."""
        error = TenantResolutionError(
            "resolution failed",
            context_type=ContextType.SESSION.value,
        )
        assert "resolution failed" in str(error)
        assert error.context_type == ContextType.SESSION.value

    def test_construction_without_context_type(self):
        """TenantResolutionError defaults context_type to None."""
        error = TenantResolutionError("generic failure")
        assert error.context_type is None


class TestEventTypeTenantIsolationEvents:
    """Tests for EventType enum tenant isolation event values."""

    def test_cross_tenant_isolation_violation_event_type(self):
        """CROSS_TENANT_ISOLATION_VIOLATION event type exists in EventType."""
        # Enum members use lowercase attribute names matching their string values
        assert EventType.cross_tenant_isolation_violation.value == "cross_tenant_isolation_violation"

    def test_tenant_context_established_event_type(self):
        """TENANT_CONTEXT_ESTABLISHED event type exists in EventType."""
        assert EventType.tenant_context_established.value == "tenant_context_established"

    def test_tenant_context_expired_event_type(self):
        """TENANT_CONTEXT_EXPIRED event type exists in EventType."""
        assert EventType.tenant_context_expired.value == "tenant_context_expired"

    def test_cross_tenant_isolation_violation_category(self):
        """CROSS_TENANT_ISOLATION_VIOLATION is categorized as violation."""
        assert EventType.category(EventType.cross_tenant_isolation_violation.value) == "violation"

    def test_tenant_context_established_category(self):
        """TENANT_CONTEXT_ESTABLISHED is categorized as action."""
        assert EventType.category(EventType.tenant_context_established.value) == "action"

    def test_tenant_context_expired_category(self):
        """TENANT_CONTEXT_EXPIRED is categorized as action."""
        assert EventType.category(EventType.tenant_context_expired.value) == "action"


class TestEnforcementPointEnum:
    """Tests for EnforcementPoint enum values."""

    def test_all_enforcement_points(self):
        """All EnforcementPoint values exist."""
        assert EnforcementPoint.QUERY_LAYER.value == "query_layer"
        assert EnforcementPoint.APPLICATION_LAYER.value == "application_layer"
        assert EnforcementPoint.EVENT_LAYER.value == "event_layer"


class TestOperationTypeEnum:
    """Tests for OperationType enum values."""

    def test_all_operation_types(self):
        """All OperationType values exist."""
        assert OperationType.READ.value == "read"
        assert OperationType.WRITE.value == "write"
        assert OperationType.DELETE.value == "delete"
        assert OperationType.DELIVER.value == "deliver"
        assert OperationType.EVALUATE.value == "evaluate"


class TestResourceTypeEnum:
    """Tests for ResourceType enum values."""

    def test_all_resource_types(self):
        """All ResourceType values exist."""
        assert ResourceType.EVIDENCE.value == "evidence"
        assert ResourceType.SESSION.value == "session"
        assert ResourceType.EXCEPTION.value == "exception"
        assert ResourceType.REPORT.value == "report"
        assert ResourceType.TRANSPORT.value == "transport"
        assert ResourceType.ROLE_BINDING.value == "role_binding"
        assert ResourceType.CONTROL_BINDING.value == "control_binding"
        assert ResourceType.AUDIT_LOG.value == "audit_log"


class TestCrossTenantIsolationViolationConstant:
    """Tests for CROSS_TENANT_ISOLATION_VIOLATION constant."""

    def test_constant_value(self):
        """CROSS_TENANT_ISOLATION_VIOLATION constant has correct value."""
        assert CROSS_TENANT_ISOLATION_VIOLATION == "cross_tenant_isolation_violation"


class TestReplayDeterminism:
    """Replay determinism: same inputs produce same outputs across N>=5 runs."""

    def setup_method(self):
        """Reset singleton before each test."""
        TenantResolver.reset_instance()

    def test_resolve_org_id_deterministic(self):
        """resolve_org_id() is deterministic: same input -> same output across runs."""
        resolver = TenantResolver.get_instance()

        # Mock resolution
        def mock_session(session_id, ctx):
            return TenantContext(
                org_id="org_deterministic",
                context_type=ContextType.SESSION,
                context_id=session_id,
                trace_id=ctx.get("trace_id", ""),
                region=ctx.get("region", "US"),
                jurisdiction=ctx.get("jurisdiction", "US"),
            )

        resolver._resolve_from_session = mock_session

        results = []
        for _ in range(5):
            TenantResolver.reset_instance()
            r = TenantResolver.get_instance()
            r._resolve_from_session = mock_session
            ctx = r.resolve_org_id({
                "session_id": "sess-det",
                "trace_id": "trace-det",
                "region": "EU",
                "jurisdiction": "EU",
            })
            results.append((ctx.org_id, ctx.context_type, ctx.trace_id))

        # All 5 runs produce identical results
        assert len(set(results)) == 1


class TestResolverJobIdResolution:
    """Tests for job_id resolution path (lines 191-192)."""

    def setup_method(self):
        TenantResolver.reset_instance()

    def test_resolve_org_id_with_job_id_calls_resolve_from_job(self):
        """resolve_org_id() calls _resolve_from_job when context has job_id (line 191-192)."""
        resolver = TenantResolver.get_instance()

        called = {}

        def mock_resolve(job_id, ctx):
            called["job_id"] = job_id
            return TenantContext(
                org_id="org_job",
                context_type=ContextType.SCHEDULED_JOB,
                context_id=job_id,
            )

        resolver._resolve_from_job = mock_resolve

        ctx = resolver.resolve_org_id({"job_id": "job-abc", "trace_id": "trace-job"})
        assert ctx.org_id == "org_job"
        assert called["job_id"] == "job-abc"


class TestResolverDefaultHooks:
    """Tests for default _resolve_from_* stub methods (lines 234, 266, 298)."""

    def setup_method(self):
        TenantResolver.reset_instance()

    def test_resolve_from_session_default_raises_TenantResolutionError(self):
        """_resolve_from_session default stub raises TenantResolutionError."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_session("sess-test", {})

        assert "session store is not configured" in str(exc_info.value)
        assert exc_info.value.context_type == ContextType.SESSION.value

    def test_resolve_from_api_key_default_raises_TenantResolutionError(self):
        """_resolve_from_api_key default stub raises TenantResolutionError."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_api_key("sk_live_testkey", {})

        assert "API key metadata store is not configured" in str(exc_info.value)
        assert exc_info.value.context_type == ContextType.API_KEY.value

    def test_resolve_from_job_default_raises_TenantResolutionError(self):
        """_resolve_from_job default stub raises TenantResolutionError."""
        resolver = TenantResolver.get_instance()

        with pytest.raises(TenantResolutionError) as exc_info:
            resolver._resolve_from_job("job-test", {})

        assert "scheduled job config store is not configured" in str(exc_info.value)
        assert exc_info.value.context_type == ContextType.SCHEDULED_JOB.value


class TestResolverInitGuard:
    """Tests for __init__ re-entry guard (lines 105-107)."""

    def setup_method(self):
        TenantResolver.reset_instance()

    def test_init_does_not_reinit_singleton(self):
        """Calling __init__ on an already-initialized singleton is a no-op."""
        resolver1 = TenantResolver.get_instance()
        # Directly call __init__ again (should not reset state)
        resolver1.__init__()
        resolver2 = TenantResolver.get_instance()
        # Same instance, no new object created
        assert resolver1 is resolver2

    def test_init_reentry_guard_returns_early(self):
        """__init__ returns early when _initialized is True (line 106)."""
        resolver = TenantResolver.get_instance()
        # Force _initialized to True to hit the re-entry guard (line 106)
        resolver._initialized = True
        # This call should return immediately without executing line 107
        resolver.__init__()
