"""
WQ-UNI-3365 — Tests for the model and provider drift sentinel.

Covers all nine architect-design requirements (REQ-3365-001 through 009).
"""

from __future__ import annotations

import hashlib

import pytest

from src.protocols.runtime.governance.drift_sentinel import (
    DRIFT_VECTORS,
    ApiContractDetector,
    ConnectorDetector,
    DriftAnnotation,
    DriftAnnotator,
    DriftSentinelStore,
    DriftSignal,
    InvalidSignal,
    ModelUpgradeDetector,
    ProviderBehaviorDetector,
    ReceiptRef,
    ToolRoutingDetector,
    UnknownVector,
    diff_schemas,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _signal(
    *,
    vector: str = "model_upgrade",
    provider: str = "openai",
    model: str = "gpt-4o",
    component: str = "gpt-4o-2026-05-01",
    severity: str = "critical",
    detected_at: str = "2026-05-17T00:00:00+00:00",
    window_start: str = "2026-05-16T00:00:00+00:00",
    window_end: str = "2026-05-17T00:00:00+00:00",
    signal_id: str = "sig-1",
) -> DriftSignal:
    return DriftSignal(
        signal_id=signal_id,
        vector=vector,
        provider=provider,
        model=model,
        component=component,
        detected_at=detected_at,
        baseline_fingerprint="bp-1",
        observed_fingerprint="op-1",
        diff_summary="changed",
        severity=severity,
        affected_window_start=window_start,
        affected_window_end=window_end,
        detector_id="test.v1",
    )


# ---------------------------------------------------------------------------
# REQ-3365-001 — store records + queries across all 5 vectors
# ---------------------------------------------------------------------------

def test_req001_records_and_queries_all_five_vectors():
    store = DriftSentinelStore()
    for v in DRIFT_VECTORS:
        store.record(_signal(vector=v, signal_id=f"sig-{v}"))
    for v in DRIFT_VECTORS:
        results = store.query(vector=v)
        assert len(results) == 1
        assert results[0].vector == v
    assert len(store.query()) == len(DRIFT_VECTORS)


# ---------------------------------------------------------------------------
# REQ-3365-002 — DriftSignal includes all required fields
# ---------------------------------------------------------------------------

def test_req002_signal_has_all_required_fields():
    sig = _signal()
    for attr in (
        "signal_id", "vector", "provider", "model", "component",
        "detected_at", "baseline_fingerprint", "observed_fingerprint",
        "diff_summary", "severity", "affected_window_start",
        "affected_window_end", "detector_id",
    ):
        assert getattr(sig, attr) not in (None, "") or attr in {"provider", "model", "component"}


def test_req002_invalid_vector_rejected():
    with pytest.raises(InvalidSignal):
        DriftSignal(
            signal_id="x", vector="invented", provider=None, model=None,
            component=None, detected_at="t", baseline_fingerprint="b",
            observed_fingerprint="o", diff_summary="d", severity="info",
            affected_window_start="a", affected_window_end="b",
            detector_id="d",
        )


def test_req002_invalid_severity_rejected():
    with pytest.raises(InvalidSignal):
        _signal(severity="emergency")


def test_req002_missing_required_field_rejected():
    with pytest.raises(InvalidSignal):
        DriftSignal(
            signal_id="", vector="model_upgrade", provider=None, model=None,
            component=None, detected_at="t", baseline_fingerprint="b",
            observed_fingerprint="o", diff_summary="d", severity="info",
            affected_window_start="a", affected_window_end="b",
            detector_id="d",
        )


# ---------------------------------------------------------------------------
# REQ-3365-003 — model_upgrade detector flags pinned alias mismatch
# ---------------------------------------------------------------------------

def test_req003_model_upgrade_flags_mismatch():
    store = DriftSentinelStore()
    detector = ModelUpgradeDetector(store)
    sig = detector.detect(
        provider="openai", alias="gpt-4o",
        current_model_id="gpt-4o-2026-05-01",
        pinned_model_id="gpt-4o-2026-01-01",
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    assert sig.severity == "critical"
    assert sig.vector == "model_upgrade"
    assert store.query(vector="model_upgrade")[0].signal_id == sig.signal_id


def test_req003_model_upgrade_returns_none_when_pinned_matches():
    store = DriftSentinelStore()
    detector = ModelUpgradeDetector(store)
    sig = detector.detect(
        provider="openai", alias="gpt-4o",
        current_model_id="gpt-4o-2026-05-01",
        pinned_model_id="gpt-4o-2026-05-01",
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is None
    assert store.query() == []


# ---------------------------------------------------------------------------
# REQ-3365-004 — provider_behavior flags response-shape change
# ---------------------------------------------------------------------------

def test_req004_provider_behavior_flags_shape_change():
    store = DriftSentinelStore()
    detector = ProviderBehaviorDetector(store)
    baseline = detector.fingerprint({"keys": ["a", "b"], "types": ["str", "int"]})
    sig = detector.detect(
        provider="anthropic", model="claude-opus-4-7",
        response_shape={"keys": ["a", "b", "c"], "types": ["str", "int", "bool"]},
        baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    assert sig.severity == "warning"
    assert sig.vector == "provider_behavior"


def test_req004_provider_behavior_no_signal_on_match():
    store = DriftSentinelStore()
    detector = ProviderBehaviorDetector(store)
    shape = {"keys": ["a"], "types": ["str"]}
    baseline = detector.fingerprint(shape)
    assert detector.detect(
        provider="anthropic", model="claude-opus-4-7",
        response_shape=shape, baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    ) is None


# ---------------------------------------------------------------------------
# REQ-3365-005 — tool_routing detector flags route fingerprint change
# ---------------------------------------------------------------------------

def test_req005_tool_routing_flags_route_change():
    store = DriftSentinelStore()
    detector = ToolRoutingDetector(store)
    baseline = detector.fingerprint("search", "search.v1", "1.0", "rule-A")
    sig = detector.detect(
        logical_tool_id="search",
        concrete_tool_id="search.v2",
        tool_version="2.0",
        router_rule_id="rule-A",
        baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    assert sig.severity == "warning"
    assert sig.component == "search"


def test_req005_tool_routing_returns_none_on_match():
    store = DriftSentinelStore()
    detector = ToolRoutingDetector(store)
    baseline = detector.fingerprint("search", "search.v1", "1.0", "rule-A")
    assert detector.detect(
        logical_tool_id="search", concrete_tool_id="search.v1",
        tool_version="1.0", router_rule_id="rule-A",
        baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    ) is None


# ---------------------------------------------------------------------------
# REQ-3365-006 — connector detector flags capability fingerprint change
# ---------------------------------------------------------------------------

def test_req006_connector_flags_capability_change():
    store = DriftSentinelStore()
    detector = ConnectorDetector(store)
    baseline = detector.fingerprint("1.0", "https://x.example", "bearer", "sh1")
    sig = detector.detect(
        connector_id="vectorstore",
        version="1.1", endpoint="https://x.example", auth_scheme="bearer",
        returned_schema_hash="sh2",
        baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    assert sig.severity == "critical"
    assert sig.component == "vectorstore"


def test_req006_connector_returns_none_on_match():
    store = DriftSentinelStore()
    detector = ConnectorDetector(store)
    baseline = detector.fingerprint("1.0", "https://x.example", "bearer", "sh1")
    assert detector.detect(
        connector_id="vectorstore",
        version="1.0", endpoint="https://x.example", auth_scheme="bearer",
        returned_schema_hash="sh1",
        baseline_fingerprint=baseline,
        affected_window_start="2026-04-01T00:00:00+00:00",
    ) is None


# ---------------------------------------------------------------------------
# REQ-3365-007 — api_contract enumerates added/removed/renamed/type-changed
# ---------------------------------------------------------------------------

def test_req007_api_contract_enumerates_field_diff():
    store = DriftSentinelStore()
    detector = ApiContractDetector(store)
    baseline = {
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer"},
            "tags": {"type": "array"},
        }
    }
    observed = {
        "properties": {
            "full_name": {"type": "string"},   # renamed from "name"
            "age": {"type": "string"},          # type changed
            "tags": {"type": "array"},
            "email": {"type": "string"},        # added (plus "string" already used by renamed)
        }
    }
    sig = detector.detect(
        endpoint="/v1/users",
        baseline_schema=baseline,
        observed_schema=observed,
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    # diff_summary lists field-level changes
    summary = sig.diff_summary
    assert "renamed" in summary
    assert "type_changed" in summary
    # email is added; name was consumed by rename heuristic
    assert "email" in summary


def test_req007_api_contract_returns_none_when_schemas_match():
    store = DriftSentinelStore()
    detector = ApiContractDetector(store)
    schema = {"properties": {"a": {"type": "string"}}}
    assert detector.detect(
        endpoint="/x", baseline_schema=schema, observed_schema=schema,
        affected_window_start="2026-04-01T00:00:00+00:00",
    ) is None


def test_req007_diff_schemas_basic_cases():
    base = {"properties": {"a": {"type": "string"}, "b": {"type": "integer"}}}
    obs = {"properties": {"a": {"type": "string"}, "c": {"type": "integer"}}}
    diff = diff_schemas(base, obs)
    # b removed, c added; same type so rename heuristic fires
    assert diff["renamed"] == ["b->c"]
    assert diff["added"] == []
    assert diff["removed"] == []


def test_req007_diff_schemas_handles_none_inputs():
    diff = diff_schemas(None, {"properties": {"x": {"type": "string"}}})  # type: ignore[arg-type]
    assert diff["added"] == ["x"]
    diff2 = diff_schemas({"properties": {"y": {"type": "integer"}}}, None)  # type: ignore[arg-type]
    assert diff2["removed"] == ["y"]


def test_req007_diff_summary_fallback_when_only_fingerprint_changes():
    store = DriftSentinelStore()
    detector = ApiContractDetector(store)
    # Same properties but extra top-level key shifts fingerprint while
    # producing no field-level diff
    baseline = {"properties": {"a": {"type": "string"}}}
    observed = {"properties": {"a": {"type": "string"}}, "extra": True}
    sig = detector.detect(
        endpoint="/y", baseline_schema=baseline, observed_schema=observed,
        affected_window_start="2026-04-01T00:00:00+00:00",
    )
    assert sig is not None
    assert sig.diff_summary == "schema fingerprint changed"


# ---------------------------------------------------------------------------
# REQ-3365-008 — annotator marks affected receipts additively
# ---------------------------------------------------------------------------

def test_req008_annotator_marks_affected_and_preserves_original():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal(
        provider="openai", model="gpt-4o", component="gpt-4o-2026-05-01",
        window_start="2026-05-15T00:00:00+00:00",
        window_end="2026-05-17T00:00:00+00:00",
    )
    receipt = ReceiptRef(
        receipt_id="r-1",
        provider="openai", model="gpt-4o",
        component="gpt-4o-2026-05-01",
        created_at="2026-05-16T12:00:00+00:00",
        original_hash="h-original",
    )
    pre_hash = receipt.original_hash
    affected = annotator.annotate(sig, [receipt])
    assert affected == [receipt]
    annotations = annotator.annotations_for("r-1")
    assert len(annotations) == 1
    assert annotations[0].status == "drift_invalidated"
    assert annotations[0].drift_signal_id == sig.signal_id
    # Receipt remains byte-identical
    assert receipt.original_hash == pre_hash


def test_req008_annotator_skips_receipts_outside_window():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal(
        window_start="2026-05-15T00:00:00+00:00",
        window_end="2026-05-17T00:00:00+00:00",
    )
    early = ReceiptRef(
        receipt_id="r-early", provider="openai", model="gpt-4o",
        component="gpt-4o-2026-05-01",
        created_at="2026-05-10T00:00:00+00:00", original_hash="h",
    )
    affected = annotator.annotate(sig, [early])
    assert affected == []
    assert annotator.annotations_for("r-early") == []


def test_req008_annotator_skips_unmatched_components():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal(
        provider="openai", model="gpt-4o", component="gpt-4o-2026-05-01",
    )
    other = ReceiptRef(
        receipt_id="r-other", provider="anthropic", model="claude",
        component="claude-opus-4-7",
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    assert annotator.annotate(sig, [other]) == []


def test_req008_annotator_warning_severity_marks_suspect():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal(severity="warning")
    receipt = ReceiptRef(
        receipt_id="r-w", provider="openai", model="gpt-4o",
        component="gpt-4o-2026-05-01",
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    annotator.annotate(sig, [receipt])
    annotations = annotator.annotations_for("r-w")
    assert annotations[0].status == "drift_suspect"


def test_req008_annotator_custom_status_fn():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal()
    receipt = ReceiptRef(
        receipt_id="r-custom", provider="openai", model="gpt-4o",
        component="gpt-4o-2026-05-01",
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    annotator.annotate(
        sig, [receipt],
        status_fn=lambda s, r: "drift_invalidated",
    )
    annotations = annotator.annotations_for("r-custom")
    assert annotations[0].status == "drift_invalidated"


def test_req008_annotator_rejects_invalid_status():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = _signal()
    receipt = ReceiptRef(
        receipt_id="r-bad", provider="openai", model="gpt-4o",
        component="gpt-4o-2026-05-01",
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    with pytest.raises(InvalidSignal):
        annotator.annotate(sig, [receipt], status_fn=lambda s, r: "junk")


def test_req008_annotations_for_unknown_receipt_returns_empty():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    assert annotator.annotations_for("nobody") == []


def test_req008_provider_only_match_when_signal_model_absent():
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = DriftSignal(
        signal_id="sig-p", vector="provider_behavior",
        provider="openai", model=None, component=None,
        detected_at="2026-05-17T00:00:00+00:00",
        baseline_fingerprint="b", observed_fingerprint="o",
        diff_summary="d", severity="warning",
        affected_window_start="2026-05-15T00:00:00+00:00",
        affected_window_end="2026-05-17T00:00:00+00:00",
        detector_id="d.v1",
    )
    receipt = ReceiptRef(
        receipt_id="r-p", provider="openai", model="gpt-4o",
        component=None,
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    assert annotator.annotate(sig, [receipt]) == [receipt]


# ---------------------------------------------------------------------------
# REQ-3365-009 — observable: query by vector/provider/component/time/severity
# ---------------------------------------------------------------------------

def test_req009_query_by_each_filter():
    store = DriftSentinelStore()
    s1 = _signal(vector="model_upgrade", provider="openai",
                 component="gpt-4o-2026-05-01", severity="critical",
                 detected_at="2026-05-16T00:00:00+00:00", signal_id="s1",
                 window_start="2026-05-15T00:00:00+00:00",
                 window_end="2026-05-16T00:00:00+00:00")
    s2 = _signal(vector="tool_routing", provider=None, model=None,
                 component="search", severity="warning",
                 detected_at="2026-05-17T00:00:00+00:00", signal_id="s2",
                 window_start="2026-05-15T00:00:00+00:00",
                 window_end="2026-05-17T00:00:00+00:00")
    store.record(s1)
    store.record(s2)
    assert [s.signal_id for s in store.query(vector="model_upgrade")] == ["s1"]
    assert [s.signal_id for s in store.query(provider="openai")] == ["s1"]
    assert [s.signal_id for s in store.query(component="search")] == ["s2"]
    assert [s.signal_id for s in store.query(severity="warning")] == ["s2"]
    assert [s.signal_id for s in store.query(
        time_from="2026-05-16T12:00:00+00:00",
    )] == ["s2"]
    assert [s.signal_id for s in store.query(
        time_to="2026-05-16T12:00:00+00:00",
    )] == ["s1"]


def test_req009_query_unknown_vector_raises():
    store = DriftSentinelStore()
    with pytest.raises(UnknownVector):
        store.query(vector="invented")


def test_req009_query_unknown_severity_raises():
    store = DriftSentinelStore()
    with pytest.raises(InvalidSignal):
        store.query(severity="emergency")


# ---------------------------------------------------------------------------
# Baseline management
# ---------------------------------------------------------------------------

def test_baselines_are_versioned():
    store = DriftSentinelStore()
    store.set_baseline("model_upgrade", "gpt-4o", "fp-1")
    store.set_baseline("model_upgrade", "gpt-4o", "fp-2")
    assert store.latest_baseline("model_upgrade", "gpt-4o") == "fp-2"
    history = store.baseline_history("model_upgrade", "gpt-4o")
    assert [fp for _, fp in history] == ["fp-1", "fp-2"]


def test_baseline_lookup_missing_returns_none():
    store = DriftSentinelStore()
    assert store.latest_baseline("model_upgrade", "absent") is None
    assert store.baseline_history("model_upgrade", "absent") == []


def test_baseline_unknown_vector_raises():
    store = DriftSentinelStore()
    with pytest.raises(UnknownVector):
        store.set_baseline("invented", "x", "fp")
    with pytest.raises(UnknownVector):
        store.latest_baseline("invented", "x")
    with pytest.raises(UnknownVector):
        store.baseline_history("invented", "x")


def test_baseline_empty_component_or_fingerprint_raises():
    store = DriftSentinelStore()
    with pytest.raises(InvalidSignal):
        store.set_baseline("model_upgrade", "", "fp")
    with pytest.raises(InvalidSignal):
        store.set_baseline("model_upgrade", "comp", "")


# ---------------------------------------------------------------------------
# Summary + reset
# ---------------------------------------------------------------------------

def test_summary_counts_by_vector_and_severity():
    store = DriftSentinelStore()
    store.record(_signal(vector="model_upgrade", severity="critical",
                         detected_at="2026-05-16T00:00:00+00:00", signal_id="s1"))
    store.record(_signal(vector="model_upgrade", severity="warning",
                         detected_at="2026-05-17T00:00:00+00:00", signal_id="s2"))
    store.record(_signal(vector="connector", severity="critical",
                         detected_at="2026-05-15T00:00:00+00:00", signal_id="s3"))
    s = store.summary()
    assert s.total == 3
    assert s.by_vector["model_upgrade"] == 2
    assert s.by_vector["connector"] == 1
    assert s.by_severity["critical"] == 2
    assert s.by_severity["warning"] == 1
    assert s.latest_detected_at == "2026-05-17T00:00:00+00:00"


def test_summary_empty_store_has_no_latest():
    store = DriftSentinelStore()
    s = store.summary()
    assert s.total == 0
    assert s.latest_detected_at is None


def test_reset_clears_all_or_scoped():
    store = DriftSentinelStore()
    store.record(_signal(vector="model_upgrade", signal_id="s1"))
    store.record(_signal(vector="connector", signal_id="s2"))
    store.set_baseline("model_upgrade", "x", "fp")
    store.reset(vector="model_upgrade")
    assert [s.signal_id for s in store.query()] == ["s2"]
    assert store.latest_baseline("model_upgrade", "x") is None
    store.reset()
    assert store.query() == []


def test_diff_schemas_rename_heuristic_skips_already_used_candidate():
    """Two removed-fields competing for the same added field exercises the
    used_added continuation in the rename heuristic."""
    base = {
        "properties": {
            "a": {"type": "string"},
            "b": {"type": "string"},
        }
    }
    obs = {
        "properties": {
            "c": {"type": "string"},
        }
    }
    diff = diff_schemas(base, obs)
    # First removed pairs with c; second has no remaining string candidate
    assert diff["renamed"] == ["a->c"]
    assert diff["removed"] == ["b"]


def test_annotator_component_only_fallback():
    """Signal with provider=None and matching component-only pair takes the
    component-only branch in matching logic."""
    store = DriftSentinelStore()
    annotator = DriftAnnotator(store)
    sig = DriftSignal(
        signal_id="sig-c", vector="tool_routing",
        provider=None, model=None, component="search",
        detected_at="2026-05-17T00:00:00+00:00",
        baseline_fingerprint="b", observed_fingerprint="o",
        diff_summary="d", severity="warning",
        affected_window_start="2026-05-15T00:00:00+00:00",
        affected_window_end="2026-05-17T00:00:00+00:00",
        detector_id="d.v1",
    )
    receipt = ReceiptRef(
        receipt_id="r-c", provider=None, model=None, component="search",
        created_at="2026-05-16T00:00:00+00:00", original_hash="h",
    )
    assert annotator.annotate(sig, [receipt]) == [receipt]


def test_reset_unknown_vector_raises():
    store = DriftSentinelStore()
    with pytest.raises(UnknownVector):
        store.reset(vector="invented")
