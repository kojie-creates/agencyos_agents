"""WQ-UNI-3110 — dashboard_queries unit tests."""

from __future__ import annotations

from src.protocols.runtime.compliance.orchestrator.dashboard_queries import (
    _scope_tier_for,
    get_decision,
    list_decisions,
    list_frameworks,
)
from src.protocols.runtime.compliance.orchestrator.decision_context import (
    TenantComplianceConfig,
)
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    ORCHESTRATION_EVENT_TYPE,
)


class _FakeRecord:
    def __init__(self, *, event_id, trace_id, event_type, payload, timestamp,
                 region="EU", jurisdiction="EU"):
        self.event_id = event_id
        self.trace_id = trace_id
        self.event_type = event_type
        self.payload = payload
        self.timestamp = timestamp
        self.region = region
        self.jurisdiction = jurisdiction


class _FakeLog:
    def __init__(self, records):
        self._records = list(records)

    def get_events(self):
        return list(self._records)


def _orch_event(event_id, tenant_id, frameworks, ts):
    return _FakeRecord(
        event_id=event_id, trace_id=f"trace-{event_id}",
        event_type=ORCHESTRATION_EVENT_TYPE,
        payload={
            "tenant_id": tenant_id,
            "selected_framework_ids": list(frameworks),
            "aggregated": {"overall_state": "allowed"},
        },
        timestamp=ts,
    )


def test_list_frameworks_with_explicit_config():
    cfg = TenantComplianceConfig(
        tenant_id="t", jurisdiction="EU",
        enabled_frameworks=frozenset({"gdpr_art22", "hipaa"}),
    )
    log = _FakeLog([
        _orch_event("e1", "t", ["gdpr_art22"], "2026-04-30T01:00:00Z"),
        _orch_event("e2", "other", ["gdpr_art22"], "2026-04-30T02:00:00Z"),
    ])
    out = list_frameworks(event_log=log, tenant_id="t", tenant_config=cfg)
    by_id = {f["framework_id"]: f for f in out}
    assert by_id["gdpr_art22"]["last_evaluated_at"] == "2026-04-30T01:00:00Z"
    assert by_id["hipaa"]["last_evaluated_at"] is None
    assert by_id["hipaa"]["scope_tier"] == "domain"
    assert by_id["gdpr_art22"]["scope_tier"] == "jurisdiction"


def test_list_frameworks_default_loader_when_no_config(tmp_path, monkeypatch):
    from src.protocols.runtime.compliance.orchestrator import compliance_orchestrator as co
    monkeypatch.setattr(co, "DEFAULT_TENANT_CONFIG_DIR", tmp_path)
    log = _FakeLog([])
    out = list_frameworks(event_log=log, tenant_id="ghost")
    assert out == []


def test_list_decisions_filter_and_limit():
    log = _FakeLog([
        _orch_event("a", "t", ["gdpr_art22"], "2026-04-30T01:00:00Z"),
        _orch_event("b", "t", ["hipaa"], "2026-04-30T02:00:00Z"),
        _orch_event("c", "t", ["gdpr_art22"], "2026-04-30T03:00:00Z"),
        # Non-orch events ignored
        _FakeRecord(event_id="d", trace_id="t", event_type="other",
                    payload={"tenant_id": "t"},
                    timestamp="2026-04-30T04:00:00Z"),
    ])
    decisions = list_decisions(
        event_log=log, tenant_id="t",
        framework_id="gdpr_art22",
        since="2026-04-30T00:00:00Z",
        limit=10,
    )
    ids = [d["decision_id"] for d in decisions]
    assert ids == ["c", "a"]  # most recent first


def test_list_decisions_invalid_limit_clamped():
    log = _FakeLog([
        _orch_event("a", "t", ["gdpr_art22"], "2026-04-30T01:00:00Z"),
    ])
    out = list_decisions(event_log=log, tenant_id="t", limit=0)
    assert out == []


def test_get_decision_found_and_not_found():
    log = _FakeLog([
        _orch_event("a", "t", ["gdpr_art22"], "2026-04-30T01:00:00Z"),
        _FakeRecord(event_id="z", trace_id="t", event_type="other",
                    payload={}, timestamp="2026-04-30T02:00:00Z"),
    ])
    found = get_decision(event_log=log, decision_id="a")
    assert found is not None
    assert found["decision_id"] == "a"
    assert get_decision(event_log=log, decision_id="missing") is None
    # An event_id matching a non-orchestration event should also miss.
    assert get_decision(event_log=log, decision_id="z") is None


def test_scope_tier_classification():
    assert _scope_tier_for("hipaa") == "domain"
    assert _scope_tier_for("fda_samd") == "domain"
    assert _scope_tier_for("gdpr_art22") == "jurisdiction"
    assert _scope_tier_for("uk_smcr") == "jurisdiction"
