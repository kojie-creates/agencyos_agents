"""TDD tests for WQ-UNI-3441 — page status contract."""
from __future__ import annotations

import pytest
from src.protocols.runtime.dashboard_api.page_status import (
    SourceStatus,
    DocPath,
    PageSource,
    PageStatus,
    IrregularityEntry,
    PAGE_STATUS_REGISTRY,
    DEMO_MODE_SEEDED_ROUTES,
    get_page_status,
    get_irregularities,
)


class TestSourceStatus:
    def test_all_status_values_exist(self):
        """REQ-3441-005: live/stale/degraded/demo/placeholder/unavailable."""
        assert SourceStatus.LIVE == "live"
        assert SourceStatus.STALE == "stale"
        assert SourceStatus.DEGRADED == "degraded"
        assert SourceStatus.DEMO == "demo"
        assert SourceStatus.PLACEHOLDER == "placeholder"
        assert SourceStatus.UNAVAILABLE == "unavailable"

    def test_live_is_not_placeholder_or_demo(self):
        """REQ-3441-007: live must be distinct from placeholder/demo."""
        assert SourceStatus.LIVE != SourceStatus.PLACEHOLDER
        assert SourceStatus.LIVE != SourceStatus.DEMO


class TestDocPath:
    def test_all_doc_path_values_exist(self):
        """REQ-3441-006: receipt/evidence_bundle/audit_log/sse_event/runtime_event/not_yet_documented."""
        assert DocPath.RECEIPT == "receipt"
        assert DocPath.EVIDENCE_BUNDLE == "evidence_bundle"
        assert DocPath.AUDIT_LOG == "audit_log"
        assert DocPath.SSE_EVENT == "sse_event"
        assert DocPath.RUNTIME_EVENT == "runtime_event"
        assert DocPath.NOT_YET_DOCUMENTED == "not_yet_documented"


class TestPageStatus:
    def test_page_status_construction(self):
        """REQ-3441-001: PageStatus dataclass with all required fields."""
        entry = PageStatus(
            route="/dashboard",
            label="Admin Dashboard",
            source=PageSource(
                data_source="DashboardPipeline",
                refresh_mechanism="poll_30s",
                freshness_expectation="30s",
            ),
            status=SourceStatus.LIVE,
            monitors=["runtime.monitor.policy"],
        )
        assert entry.route == "/dashboard"
        assert entry.status == SourceStatus.LIVE
        assert entry.source.data_source == "DashboardPipeline"

    def test_placeholder_status_not_live(self):
        """REQ-3441-007: placeholder entries must not be live."""
        entry = PageStatus(
            route="/placeholder-page",
            label="Placeholder",
            source=PageSource(
                data_source="none",
                refresh_mechanism="none",
                freshness_expectation="none",
            ),
            status=SourceStatus.PLACEHOLDER,
        )
        assert entry.status != SourceStatus.LIVE
        assert entry.status == SourceStatus.PLACEHOLDER

    def test_demo_status_not_live(self):
        """REQ-3441-007: demo entries must not be live."""
        entry = PageStatus(
            route="/demo-page",
            label="Demo",
            source=PageSource(
                data_source="seed_data",
                refresh_mechanism="static",
                freshness_expectation="none",
            ),
            status=SourceStatus.DEMO,
        )
        assert entry.status != SourceStatus.LIVE


class TestIrregularityEntry:
    def test_irregularity_with_doc_path(self):
        """REQ-3441-004: irregularity includes documentation path."""
        entry = IrregularityEntry(
            irregularity_id="irr-001",
            page_route="/compliance/live",
            description="Drift detected in SOC2 coverage",
            doc_path=DocPath.SSE_EVENT,
            detected_at="2026-05-19T00:00:00Z",
            monitor_ref="runtime.monitor.policy",
        )
        assert entry.doc_path == DocPath.SSE_EVENT
        assert entry.page_route == "/compliance/live"

    def test_irregularity_not_yet_documented(self):
        """REQ-3441-004: not_yet_documented is a valid doc path."""
        entry = IrregularityEntry(
            irregularity_id="irr-002",
            page_route="/governance",
            description="Unknown signal from monitor",
            doc_path=DocPath.NOT_YET_DOCUMENTED,
            detected_at="2026-05-19T00:00:00Z",
            monitor_ref="runtime.governance_monitor.alert_engine",
        )
        assert entry.doc_path == DocPath.NOT_YET_DOCUMENTED


class TestPageStatusRegistry:
    """REQ-3441-002: registry maps system-backed pages to sources."""

    def test_registry_is_dict(self):
        assert isinstance(PAGE_STATUS_REGISTRY, dict)

    def test_registry_has_entries(self):
        assert len(PAGE_STATUS_REGISTRY) > 0

    def test_registry_routes_are_unique(self):
        routes = [e.route for e in PAGE_STATUS_REGISTRY.values()]
        assert len(routes) == len(set(routes))

    def test_no_placeholder_entry_is_live(self):
        """REQ-3441-007: placeholder pages must not appear as live."""
        for entry in PAGE_STATUS_REGISTRY.values():
            if entry.status == SourceStatus.PLACEHOLDER:
                assert entry.status != SourceStatus.LIVE

    def test_no_demo_entry_is_live(self):
        """REQ-3441-007: demo pages must not appear as live."""
        for entry in PAGE_STATUS_REGISTRY.values():
            if entry.status == SourceStatus.DEMO:
                assert entry.status != SourceStatus.LIVE

    def test_all_entries_have_valid_status(self):
        valid = set(SourceStatus)
        for entry in PAGE_STATUS_REGISTRY.values():
            assert entry.status in valid

    def test_all_entries_have_source(self):
        for entry in PAGE_STATUS_REGISTRY.values():
            assert isinstance(entry.source, PageSource)
            assert entry.source.data_source != ""


class TestGetPageStatus:
    """REQ-3441-003: get_page_status returns registry entries."""

    def test_returns_dict_with_pages_and_computed_at(self):
        result = get_page_status()
        assert "pages" in result
        assert "computed_at" in result
        assert isinstance(result["pages"], list)

    def test_pages_are_page_status_instances(self):
        result = get_page_status()
        for page in result["pages"]:
            assert isinstance(page, PageStatus)

    def test_no_placeholder_in_pages_is_live(self):
        """REQ-3441-007/008: placeholder pages in output must not be live."""
        result = get_page_status()
        for page in result["pages"]:
            if page.status == SourceStatus.PLACEHOLDER:
                assert page.status != SourceStatus.LIVE
            if page.status == SourceStatus.DEMO:
                assert page.status != SourceStatus.LIVE


class TestWQUNI3558DemoModeSurfacing:
    """REQ-3558-005/006 — caller-supplied demo_mode + effective status override."""

    def test_default_demo_mode_false_in_response(self):
        result = get_page_status()
        assert result["demo_mode"] is False

    def test_demo_mode_true_in_response(self):
        result = get_page_status(demo_mode=True)
        assert result["demo_mode"] is True

    def test_seeded_route_reports_live_when_flag_off(self):
        result = get_page_status(demo_mode=False)
        by_route = {p.route: p for p in result["pages"]}
        assert by_route["/invariant/enforcement"].status == SourceStatus.LIVE

    def test_seeded_route_reports_demo_when_flag_on(self):
        result = get_page_status(demo_mode=True)
        by_route = {p.route: p for p in result["pages"]}
        assert by_route["/invariant/enforcement"].status == SourceStatus.DEMO

    def test_all_registered_seeded_routes_overridden(self):
        result = get_page_status(demo_mode=True)
        by_route = {p.route: p for p in result["pages"]}
        for route in DEMO_MODE_SEEDED_ROUTES:
            if route in PAGE_STATUS_REGISTRY:
                assert by_route[route].status == SourceStatus.DEMO, route

    def test_non_seeded_routes_untouched_when_flag_on(self):
        result = get_page_status(demo_mode=True)
        by_route = {p.route: p for p in result["pages"]}
        assert by_route["/dashboard"].status == SourceStatus.LIVE

    def test_registry_rows_never_mutated(self):
        get_page_status(demo_mode=True)
        assert PAGE_STATUS_REGISTRY["/invariant/enforcement"].status == SourceStatus.LIVE

    def test_seeded_routes_is_frozenset(self):
        assert isinstance(DEMO_MODE_SEEDED_ROUTES, frozenset)
        assert "/reflect" in DEMO_MODE_SEEDED_ROUTES


class TestGetIrregularities:
    """REQ-3441-004: get_irregularities returns irregularity list."""

    def test_returns_dict_with_irregularities_and_computed_at(self):
        result = get_irregularities()
        assert "irregularities" in result
        assert "computed_at" in result
        assert isinstance(result["irregularities"], list)

    def test_irregularities_are_irregularity_entry_instances(self):
        result = get_irregularities()
        for irr in result["irregularities"]:
            assert isinstance(irr, IrregularityEntry)

    def test_all_irregularities_have_valid_doc_path(self):
        """REQ-3441-006: doc_path must be valid vocabulary."""
        valid = set(DocPath)
        result = get_irregularities()
        for irr in result["irregularities"]:
            assert irr.doc_path in valid


class TestWQUNI3500PlaceholderRoutes:
    """REQ-3500-001..004: thin-stub routes registered as PLACEHOLDER."""

    EXPECTED_ROUTES = [
        ("/invariant/shadow-mode", "Shadow Mode Configuration"),
        ("/invariant/criticality-queue", "Criticality Review Queue"),
        ("/invariant/waves", "Wave Orchestrator"),
        ("/invariant/escalations", "Escalation Contracts"),
        ("/admissibility/denials", "Denial Aggregation"),
        ("/admissibility/adversarial", "Adversarial Inputs"),
        ("/admissibility/external-actions", "External Action Holds"),
        ("/admissibility/external-actions/inventory", "External Action Inventory"),
        ("/admissibility/queue", "Queue Ingestion Gate"),
        ("/admissibility/proofs", "Proof Emitter"),
        ("/admissibility/caps", "Cap Enforcement"),
        ("/admissibility/execution-boundary", "Execution Boundary Gate"),
        ("/metering/trends", "Usage Trends"),
    ]

    def test_each_route_present_as_placeholder(self):
        for route, _label in self.EXPECTED_ROUTES:
            assert route in PAGE_STATUS_REGISTRY, f"missing {route}"
            entry = PAGE_STATUS_REGISTRY[route]
            assert entry.status == SourceStatus.PLACEHOLDER

    def test_each_route_label_set(self):
        for route, label in self.EXPECTED_ROUTES:
            assert PAGE_STATUS_REGISTRY[route].label == label

    def test_each_route_source_marked_none(self):
        for route, _label in self.EXPECTED_ROUTES:
            entry = PAGE_STATUS_REGISTRY[route]
            assert entry.source.data_source == "none"
            assert entry.source.refresh_mechanism == "none"
            assert entry.source.freshness_expectation == "none"
            assert entry.monitors == []


class TestWQUNI3534IsoReadinessRoute:
    """REQ-3534-007: ISO/IEC 42001 readiness route registered with conservative status."""

    ROUTE = "/compliance/iso-42001"

    def test_route_present(self):
        assert self.ROUTE in PAGE_STATUS_REGISTRY

    def test_status_is_demo_not_live(self):
        # Snapshot-backed surface MUST NOT claim LIVE status.
        entry = PAGE_STATUS_REGISTRY[self.ROUTE]
        assert entry.status == SourceStatus.DEMO

    def test_label_carries_scope_qualifier(self):
        entry = PAGE_STATUS_REGISTRY[self.ROUTE]
        assert "scoped" in entry.label
        assert "wired_not_attested" in entry.label

    def test_source_points_at_canonical_register(self):
        entry = PAGE_STATUS_REGISTRY[self.ROUTE]
        assert "iso42001_readiness.json" in entry.source.data_source
        assert "requirement_matrix.py" in entry.source.data_source
        assert entry.source.refresh_mechanism == "manual_regeneration"


class TestWQUNI3502LandingRouteAlignment:
    """REQ-3502-001: landing route registry key matches SPA router ("/")."""

    def test_landing_key_is_slash(self):
        # Router landing is "/", not "/home". Registry must align so
        # PageSourceStatusHeader renders on landing.
        assert "/" in PAGE_STATUS_REGISTRY
        entry = PAGE_STATUS_REGISTRY["/"]
        assert entry.route == "/"
        assert entry.label == "Home"
        assert entry.status == SourceStatus.DEMO

    def test_legacy_home_key_removed(self):
        # Stale "/home" key must be gone so there is no duplicate entry.
        assert "/home" not in PAGE_STATUS_REGISTRY
