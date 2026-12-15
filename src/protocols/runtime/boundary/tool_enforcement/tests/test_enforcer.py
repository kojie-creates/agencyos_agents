"""
WQ-UNI-061 — Tool Boundary Enforcement Engine: Test Suite.

Tests cover all admissibility criteria and success criteria:

Admissibility:
1. Outputs derived from validated inputs
2. Deterministic and reproducible
3. No implicit assumptions about permissions
4. All tool states explicitly validated
5. Undefined tool = failure state
6. All permissions explicitly enumerated
7. Temporal validity context on all records
8. No downstream reliance on unvalidated access

Success:
1. All tool permissions explicitly defined (ToolPermission enum)
2. Tool access validated against defined permissions
3. All boundary violations tracked and reported
"""

import pytest
from src.protocols.runtime.boundary.tool_enforcement.schema import (
    ToolPermission,
    ToolDefinition,
    ToolAccessRecord,
    ToolBoundaryReport,
    ToolAccessDeniedError,
    ToolUndefinedError,
    TOOL_PERMISSIONS,
)
from src.protocols.runtime.boundary.tool_enforcement.enforcer import (
    define_tool,
    check_tool_access,
    generate_boundary_report,
    clear_registry,
    _matches_pattern,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clean_registry():
    """Clear registry before and after each test."""
    clear_registry()
    yield
    clear_registry()


# ---------------------------------------------------------------------------
# Test ToolPermission enum (Success Criterion 1)
# ---------------------------------------------------------------------------


class TestToolPermissionEnum:
    """Test closed taxonomy of tool permissions."""

    def test_all_permissions_defined(self):
        """All six permissions are defined."""
        perms = [p.value for p in ToolPermission]
        assert "read" in perms
        assert "write" in perms
        assert "execute" in perms
        assert "admin" in perms
        assert "network" in perms
        assert "filesystem" in perms

    def test_permissions_are_str_enum(self):
        """Permissions are string enum values."""
        assert ToolPermission.READ.value == "read"
        assert ToolPermission.WRITE.value == "write"
        assert ToolPermission.EXECUTE.value == "execute"
        assert ToolPermission.ADMIN.value == "admin"
        assert ToolPermission.NETWORK.value == "network"
        assert ToolPermission.FILESYSTEM.value == "filesystem"

    def test_tool_permissions_frozenset(self):
        """TOOL_PERMISSIONS is a frozenset."""
        assert isinstance(TOOL_PERMISSIONS, frozenset)
        assert len(TOOL_PERMISSIONS) == 6

    def test_cannot_create_invalid_permission(self):
        """Cannot create permission outside closed taxonomy."""
        with pytest.raises(ValueError):
            ToolPermission("invalid_permission")


# ---------------------------------------------------------------------------
# Test ToolDefinition dataclass
# ---------------------------------------------------------------------------


class TestToolDefinition:
    """Test ToolDefinition frozen dataclass."""

    def test_creation(self):
        """ToolDefinition can be created with all fields."""
        tool = ToolDefinition(
            tool_id="data-exporter",
            tool_name="Data Exporter",
            required_permissions=(ToolPermission.READ, ToolPermission.NETWORK),
            allowed_resources=("data/*",),
            blocked_resources=("sensitive/*",),
            audit_enabled=True,
        )
        assert tool.tool_id == "data-exporter"
        assert ToolPermission.READ in tool.required_permissions

    def test_frozen(self):
        """ToolDefinition is immutable."""
        tool = ToolDefinition(
            tool_id="t",
            tool_name="n",
            required_permissions=(ToolPermission.READ,),
            allowed_resources=(),
            blocked_resources=(),
            audit_enabled=True,
        )
        with pytest.raises(AttributeError):
            tool.tool_name = "modified"  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        tool = ToolDefinition(
            tool_id="test-tool",
            tool_name="Test Tool",
            required_permissions=(ToolPermission.READ, ToolPermission.WRITE),
            allowed_resources=("res/*",),
            blocked_resources=("blocked/*",),
            audit_enabled=False,
        )
        d = tool.to_dict()
        assert d["tool_id"] == "test-tool"
        assert "read" in d["required_permissions"]
        assert "write" in d["required_permissions"]
        assert d["audit_enabled"] is False


# ---------------------------------------------------------------------------
# Test ToolAccessRecord dataclass
# ---------------------------------------------------------------------------


class TestToolAccessRecord:
    """Test ToolAccessRecord frozen dataclass."""

    def test_creation(self):
        """ToolAccessRecord can be created with all fields."""
        record = ToolAccessRecord(
            record_id="rec-123",
            tool_id="data-exporter",
            actor_id="user-456",
            action="read",
            permissions_checked=("read", "network"),
            access_granted=True,
            denial_reason="",
            temporal_context="2026-04-15T00:00:00Z",
        )
        assert record.access_granted is True
        assert record.record_id == "rec-123"

    def test_frozen(self):
        """ToolAccessRecord is immutable."""
        record = ToolAccessRecord(
            record_id="r",
            tool_id="t",
            actor_id="a",
            action="act",
            permissions_checked=(),
            access_granted=True,
            denial_reason="",
            temporal_context="t",
        )
        with pytest.raises(AttributeError):
            record.access_granted = False  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        record = ToolAccessRecord(
            record_id="rec-123",
            tool_id="tool",
            actor_id="actor",
            action="read",
            permissions_checked=("read",),
            access_granted=False,
            denial_reason="Missing permission",
            temporal_context="2026-04-15T00:00:00Z",
        )
        d = record.to_dict()
        assert d["record_id"] == "rec-123"
        assert d["access_granted"] is False
        assert "Missing" in d["denial_reason"]


# ---------------------------------------------------------------------------
# Test ToolBoundaryReport dataclass
# ---------------------------------------------------------------------------


class TestToolBoundaryReport:
    """Test ToolBoundaryReport frozen dataclass."""

    def test_creation(self):
        """ToolBoundaryReport can be created with all fields."""
        report = ToolBoundaryReport(
            report_id="report-123",
            tool_id="data-exporter",
            access_records=(),
            violations=(),
            total_requests=10,
            granted_count=8,
            denied_count=2,
            generated_at="2026-04-15T00:00:00Z",
            temporal_context="2026-04-15T00:00:00Z",
        )
        assert report.total_requests == 10
        assert report.granted_count == 8

    def test_frozen(self):
        """ToolBoundaryReport is immutable."""
        report = ToolBoundaryReport(
            report_id="r",
            tool_id="t",
            access_records=(),
            violations=(),
            total_requests=0,
            granted_count=0,
            denied_count=0,
            generated_at="g",
            temporal_context="t",
        )
        with pytest.raises(AttributeError):
            report.total_requests = 100  # type: ignore

    def test_to_dict(self):
        """to_dict() produces plain dict."""
        report = ToolBoundaryReport(
            report_id="report-123",
            tool_id="tool",
            access_records=(),
            violations=("violation-1",),
            total_requests=5,
            granted_count=3,
            denied_count=2,
            generated_at="g",
            temporal_context="t",
        )
        d = report.to_dict()
        assert d["report_id"] == "report-123"
        assert "violation-1" in d["violations"]

    def test_record_ids(self):
        """record_ids() returns tuple of record IDs."""
        record = ToolAccessRecord(
            record_id="rec-1",
            tool_id="t",
            actor_id="a",
            action="act",
            permissions_checked=(),
            access_granted=True,
            denial_reason="",
            temporal_context="t",
        )
        report = ToolBoundaryReport(
            report_id="r",
            tool_id="t",
            access_records=(record,),
            violations=(),
            total_requests=1,
            granted_count=1,
            denied_count=0,
            generated_at="g",
            temporal_context="t",
        )
        assert report.record_ids() == ("rec-1",)


# ---------------------------------------------------------------------------
# Test define_tool — Success paths
# ---------------------------------------------------------------------------


class TestDefineToolSuccess:
    """Test successful tool definition."""

    def test_define_tool_with_single_permission(self):
        """Tool can be defined with single permission."""
        tool = define_tool(
            tool_id="reader",
            tool_name="Reader Tool",
            required_permissions=["read"],
            allowed_resources=["data/*"],
            blocked_resources=[],
        )
        assert tool.tool_id == "reader"
        assert ToolPermission.READ in tool.required_permissions

    def test_define_tool_with_multiple_permissions(self):
        """Tool can be defined with multiple permissions."""
        tool = define_tool(
            tool_id="admin-tool",
            tool_name="Admin Tool",
            required_permissions=["read", "write", "admin"],
            allowed_resources=[],
            blocked_resources=[],
        )
        assert len(tool.required_permissions) == 3

    def test_define_tool_with_audit_disabled(self):
        """Tool can be defined with audit_enabled=False."""
        tool = define_tool(
            tool_id="silent-tool",
            tool_name="Silent Tool",
            required_permissions=["execute"],
            allowed_resources=[],
            blocked_resources=[],
            audit_enabled=False,
        )
        assert tool.audit_enabled is False

    def test_define_tool_returns_definition(self):
        """define_tool returns ToolDefinition."""
        tool = define_tool(
            tool_id="test",
            tool_name="Test",
            required_permissions=["read"],
            allowed_resources=[],
            blocked_resources=[],
        )
        assert isinstance(tool, ToolDefinition)


# ---------------------------------------------------------------------------
# Test define_tool — Error paths
# ---------------------------------------------------------------------------


class TestDefineToolErrors:
    """Test error handling in define_tool."""

    def test_empty_permissions_raises_valueerror(self):
        """Empty required_permissions raises ValueError."""
        with pytest.raises(ValueError, match="at least one required permission"):
            define_tool(
                tool_id="no-perms",
                tool_name="No Perms",
                required_permissions=[],
                allowed_resources=[],
                blocked_resources=[],
            )

    def test_invalid_permission_raises_valueerror(self):
        """Invalid permission string raises ValueError."""
        with pytest.raises(ValueError, match="Invalid permission"):
            define_tool(
                tool_id="bad-perm",
                tool_name="Bad Perm",
                required_permissions=["invalid_permission"],
                allowed_resources=[],
                blocked_resources=[],
            )


# ---------------------------------------------------------------------------
# Test check_tool_access — Success paths
# ---------------------------------------------------------------------------


class TestCheckToolAccessSuccess:
    """Test successful tool access checks."""

    def test_access_granted_with_all_permissions(self):
        """Access granted when actor has all required permissions."""
        define_tool(
            tool_id="reader",
            tool_name="Reader",
            required_permissions=["read"],
            allowed_resources=[],
            blocked_resources=[],
        )
        record = check_tool_access(
            tool_id="reader",
            action="read",
            actor_id="user-1",
            actor_permissions=["read", "write"],
        )
        assert record.access_granted is True

    def test_access_record_has_unique_id(self):
        """Each access record has unique record_id."""
        define_tool(
            tool_id="reader",
            tool_name="Reader",
            required_permissions=["read"],
            allowed_resources=[],
            blocked_resources=[],
        )
        r1 = check_tool_access("reader", "read", "user-1", ["read"])
        r2 = check_tool_access("reader", "read", "user-1", ["read"])
        assert r1.record_id != r2.record_id

    def test_permissions_checked_sorted(self):
        """permissions_checked is sorted for determinism."""
        define_tool(
            tool_id="multi",
            tool_name="Multi",
            required_permissions=["write", "read", "execute"],
            allowed_resources=[],
            blocked_resources=[],
        )
        record = check_tool_access(
            "multi", "act", "user-1", ["read", "write", "execute"]
        )
        assert record.permissions_checked == ("execute", "read", "write")


# ---------------------------------------------------------------------------
# Test check_tool_access — Error paths
# ---------------------------------------------------------------------------


class TestCheckToolAccessErrors:
    """Test error handling in check_tool_access."""

    def test_undefined_tool_raises_toolundefinederror(self):
        """Accessing undefined tool raises ToolUndefinedError."""
        with pytest.raises(ToolUndefinedError, match="not defined"):
            check_tool_access(
                tool_id="nonexistent",
                action="read",
                actor_id="user-1",
                actor_permissions=["read"],
            )

    def test_missing_permission_raises_toolaccessdeniederror(self):
        """Missing permission raises ToolAccessDeniedError."""
        define_tool(
            tool_id="admin-only",
            tool_name="Admin Only",
            required_permissions=["admin"],
            allowed_resources=[],
            blocked_resources=[],
        )
        with pytest.raises(ToolAccessDeniedError, match="lacks permission"):
            check_tool_access(
                tool_id="admin-only",
                action="admin",
                actor_id="user-1",
                actor_permissions=["read"],
            )

    def test_blocked_resource_raises_denied_error(self):
        """Blocked resource raises ToolAccessDeniedError."""
        define_tool(
            tool_id="restricted",
            tool_name="Restricted",
            required_permissions=["read"],
            allowed_resources=["data/*"],
            blocked_resources=["sensitive/*"],
        )
        with pytest.raises(ToolAccessDeniedError, match="resource_blocked"):
            check_tool_access(
                tool_id="restricted",
                action="read",
                actor_id="user-1",
                actor_permissions=["read"],
                resource="sensitive/secret.txt",
            )

    def test_resource_not_in_allowed_raises_denied_error(self):
        """Resource not in allowed patterns raises ToolAccessDeniedError."""
        define_tool(
            tool_id="limited",
            tool_name="Limited",
            required_permissions=["read"],
            allowed_resources=["data/*"],
            blocked_resources=[],
        )
        with pytest.raises(ToolAccessDeniedError, match="resource_not_allowed"):
            check_tool_access(
                tool_id="limited",
                action="read",
                actor_id="user-1",
                actor_permissions=["read"],
                resource="other/file.txt",
            )


# ---------------------------------------------------------------------------
# Test _matches_pattern helper
# ---------------------------------------------------------------------------


class TestMatchesPattern:
    """Test resource pattern matching."""

    def test_exact_match(self):
        """Exact pattern match returns True."""
        assert _matches_pattern("data/file.txt", "data/file.txt") is True

    def test_exact_mismatch(self):
        """Exact pattern mismatch returns False."""
        assert _matches_pattern("data/file.txt", "other/file.txt") is False

    def test_wildcard_end(self):
        """Wildcard at end matches prefix."""
        assert _matches_pattern("data/secret.txt", "data/*") is True
        assert _matches_pattern("data/", "data/*") is True

    def test_wildcard_start(self):
        """Wildcard at start matches suffix."""
        assert _matches_pattern("path/file.txt", "*.txt") is True

    def test_wildcard_alone(self):
        """Single wildcard matches everything."""
        assert _matches_pattern("anything", "*") is True


# ---------------------------------------------------------------------------
# Test generate_boundary_report — Success paths
# ---------------------------------------------------------------------------


class TestGenerateBoundaryReportSuccess:
    """Test successful boundary report generation."""

    def test_report_with_single_record(self):
        """Report generated from single record."""
        record = ToolAccessRecord(
            record_id="rec-1",
            tool_id="tool",
            actor_id="user",
            action="read",
            permissions_checked=("read",),
            access_granted=True,
            denial_reason="",
            temporal_context="t",
        )
        report = generate_boundary_report("tool", [record])
        assert report.total_requests == 1
        assert report.granted_count == 1

    def test_report_counts_correct(self):
        """Report counts are correct."""
        records = [
            ToolAccessRecord("r1", "t", "u", "a", (), True, "", "t"),
            ToolAccessRecord("r2", "t", "u", "a", (), True, "", "t"),
            ToolAccessRecord("r3", "t", "u", "a", (), False, "denied", "t"),
        ]
        report = generate_boundary_report("t", records)
        assert report.total_requests == 3
        assert report.granted_count == 2
        assert report.denied_count == 1

    def test_violations_collected(self):
        """Violations are collected from denied records."""
        records = [
            ToolAccessRecord("r1", "t", "u", "a", (), True, "", "t"),
            ToolAccessRecord("r2", "t", "u", "a", (), False, "missing perm", "t"),
        ]
        report = generate_boundary_report("t", records)
        assert len(report.violations) == 1
        assert "missing perm" in report.violations[0]

    def test_records_sorted_deterministically(self):
        """Records sorted by record_id for determinism."""
        records = [
            ToolAccessRecord("z", "t", "u", "a", (), True, "", "t"),
            ToolAccessRecord("a", "t", "u", "a", (), True, "", "t"),
            ToolAccessRecord("m", "t", "u", "a", (), True, "", "t"),
        ]
        report = generate_boundary_report("t", records)
        assert report.record_ids() == ("a", "m", "z")

    def test_report_has_unique_id(self):
        """Each report has unique report_id."""
        record = ToolAccessRecord("r", "t", "u", "a", (), True, "", "t")
        r1 = generate_boundary_report("t", [record])
        r2 = generate_boundary_report("t", [record])
        assert r1.report_id != r2.report_id


# ---------------------------------------------------------------------------
# Test generate_boundary_report — Error paths
# ---------------------------------------------------------------------------


class TestGenerateBoundaryReportErrors:
    """Test error handling in generate_boundary_report."""

    def test_empty_records_raises_valueerror(self):
        """Empty records list raises ValueError."""
        with pytest.raises(ValueError, match="empty records"):
            generate_boundary_report("tool", [])


# ---------------------------------------------------------------------------
# Test determinism (Admissibility Criterion 2)
# ---------------------------------------------------------------------------


class TestDeterminism:
    """Test outputs are deterministic."""

    def test_define_tool_deterministic(self):
        """Tool definition is deterministic."""
        t1 = define_tool("t", "n", ["read"], [], [])
        t2 = define_tool("t", "n", ["read"], [], [])
        # Second call overwrites, but should produce same result
        assert t1.tool_id == t2.tool_id
        assert t1.required_permissions == t2.required_permissions

    def test_report_generation_deterministic(self):
        """Report generation is deterministic."""
        records = [
            ToolAccessRecord(f"r{i}", "t", "u", "a", (), True, "", "t")
            for i in range(5)
        ]
        reports = [generate_boundary_report("t", records) for _ in range(3)]
        for i in range(len(reports) - 1):
            assert reports[i].record_ids() == reports[i + 1].record_ids()


# ---------------------------------------------------------------------------
# Test temporal context (Admissibility Criterion 7)
# ---------------------------------------------------------------------------


class TestTemporalContext:
    """Test temporal context presence."""

    def test_access_record_has_temporal_context(self):
        """ToolAccessRecord has temporal_context."""
        define_tool("t", "n", ["read"], [], [])
        record = check_tool_access("t", "a", "u", ["read"])
        assert record.temporal_context is not None
        assert "T" in record.temporal_context  # ISO8601 format

    def test_boundary_report_has_temporal_context(self):
        """ToolBoundaryReport has temporal_context."""
        record = ToolAccessRecord("r", "t", "u", "a", (), True, "", "t")
        report = generate_boundary_report("t", [record])
        assert report.temporal_context is not None
        assert "T" in report.temporal_context


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestIntegration:
    """Integration tests with full workflow."""

    def test_full_access_workflow(self):
        """Complete workflow from tool definition to report."""
        # Define tools
        define_tool(
            tool_id="data-reader",
            tool_name="Data Reader",
            required_permissions=["read", "filesystem"],
            allowed_resources=["data/*"],
            blocked_resources=["data/sensitive/*"],
        )

        # Successful access
        record1 = check_tool_access(
            tool_id="data-reader",
            action="read",
            actor_id="analyst-1",
            actor_permissions=["read", "filesystem", "write"],
            resource="data/public.csv",
        )
        assert record1.access_granted is True

        # Denied access (missing permission)
        with pytest.raises(ToolAccessDeniedError):
            check_tool_access(
                tool_id="data-reader",
                action="read",
                actor_id="viewer-1",
                actor_permissions=["read"],  # Missing filesystem
                resource="data/public.csv",
            )

        # Generate report (need to capture the denied record somehow)
        # For this test, just verify the successful record works
        report = generate_boundary_report("data-reader", [record1])
        assert report.total_requests == 1
        assert report.granted_count == 1
        assert report.denied_count == 0

    def test_multiple_tools_independent(self):
        """Multiple tools are independent."""
        define_tool("tool-a", "A", ["read"], [], [])
        define_tool("tool-b", "B", ["write"], [], [])

        # Access to tool-a with read permission
        record_a = check_tool_access("tool-a", "read", "u", ["read"])
        assert record_a.access_granted is True

        # Access to tool-b with read permission (should fail - needs write)
        with pytest.raises(ToolAccessDeniedError):
            check_tool_access("tool-b", "write", "u", ["read"])
