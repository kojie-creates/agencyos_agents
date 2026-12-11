"""Tests for cluster 5c Governance Action Memory (WQ-UNI-3290).

Covers REQ 3290-R1 .. R15 per docs/architecture/cluster_5c_memory_archival.md §3.1.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.governance.infrastructure.action_memory import (
    ActionMemory,
    AlertReceipt,
    MemoryEntry,
    MemoryUpdateResult,
    confidence_for_count,
    evaluate_thresholds,
    export_alerts,
    export_memory,
    iter_expiring,
    observe,
    parse_iso_duration,
    persist_alert,
    persist_entry,
    recommend_from_alert,
)
from src.protocols.runtime.governance.infrastructure.alert_threshold import (
    DEFAULT_THRESHOLDS,
    AlertThreshold,
    AlertThresholdPolicy,
    confidence_rank,
)
from src.protocols.runtime.governance.infrastructure.pattern_signature import (
    ActionMemoryError,
    MemoryRoutingError,
    PatternKind,
    PatternSignature,
    PiiLeakError,
    ThresholdConfigError,
    compute_dimension_key,
)
from src.protocols.runtime.governance.infrastructure.store import (
    InfrastructureStore,
    get_default_store,
)


# --------------------------------------------------------------------- helpers
def _sig(kind: PatternKind, *, suffix: str = "x", labels: tuple[str, ...] = ()) -> PatternSignature:
    key = compute_dimension_key({"k": kind.value, "s": suffix})
    return PatternSignature(
        kind=kind,
        dimension_key=key,
        dimension_labels=labels,
        source_ref=f"src/{kind.value}/{suffix}",
    )


def _iso(year: int = 2026, month: int = 5, day: int = 1, hour: int = 0) -> str:
    return datetime(year, month, day, hour, tzinfo=timezone.utc).isoformat()


# ===================================================================== REQ 3290-R1 — 7 PatternKinds (inc. WQ-UNI-3384 rule_drift)
def test_pattern_kind_has_six_members():
    """REQ 3290-R1 — enum cardinality (7 with WQ-UNI-3384 rule_drift)."""
    assert len(list(PatternKind)) == 7
    expected = {
        "consent_gap", "adapter_evidence_gap", "override_frequency",
        "stale_lan_receipt", "policy_pack_hold", "model_derived_only_evidence",
        "rule_drift",
    }
    assert {k.value for k in PatternKind} == expected


# ===================================================================== REQ 3290-R2 — PatternSignature round-trip
def test_pattern_signature_round_trip():
    sig = _sig(PatternKind.consent_gap, labels=("adapter:openai", "jurisdiction:EU"))
    d = sig.to_dict()
    restored = PatternSignature.from_dict(d)
    assert restored == sig


def test_dimension_key_is_stable_and_salted_hash():
    k1 = compute_dimension_key({"a": "1", "b": "2"})
    k2 = compute_dimension_key({"b": "2", "a": "1"})  # order-independent
    assert k1 == k2
    assert len(k1) == 64  # sha256 hex


def test_pattern_signature_is_frozen():
    sig = _sig(PatternKind.consent_gap)
    with pytest.raises(Exception):
        sig.source_ref = "mutated"  # type: ignore[misc]


# ===================================================================== REQ 3290-R3 — PII invariant
def test_pii_rejection_email():
    with pytest.raises(PiiLeakError):
        PatternSignature(
            kind=PatternKind.consent_gap,
            dimension_key="abc",
            dimension_labels=("user:alice@example.com",),
            source_ref="x",
        )


def test_pii_rejection_phone():
    with pytest.raises(PiiLeakError):
        PatternSignature(
            kind=PatternKind.consent_gap,
            dimension_key="abc",
            dimension_labels=("contact:+1 555 123 4567",),
            source_ref="x",
        )


def test_pii_clean_labels_accepted():
    sig = PatternSignature(
        kind=PatternKind.consent_gap,
        dimension_key="abc",
        dimension_labels=("adapter:openai", "jurisdiction:EU"),
        source_ref="x",
    )
    assert sig.dimension_labels == ("adapter:openai", "jurisdiction:EU")


# ===================================================================== REQ 3290-R4 — confidence transitions
def test_confidence_low_below_three():
    assert confidence_for_count(1) == "low"
    assert confidence_for_count(2) == "low"


def test_confidence_medium_three_to_nine():
    assert confidence_for_count(3) == "medium"
    assert confidence_for_count(9) == "medium"


def test_confidence_high_ten_or_more():
    assert confidence_for_count(10) == "high"
    assert confidence_for_count(100) == "high"


# ===================================================================== REQ 3290-R5 — observe sliding window + was_new
def test_observe_first_sets_was_new_true_and_count_one():
    mem = ActionMemory()
    sig = _sig(PatternKind.override_frequency)
    res = observe(mem, sig, observed_at=_iso())
    assert res.was_new is True
    assert res.prior_count == 0
    assert res.entry.count == 1
    assert res.entry.confidence == "low"


def test_observe_extends_expires_at_on_reobservation():
    mem = ActionMemory()
    sig = _sig(PatternKind.override_frequency)
    r1 = observe(mem, sig, observed_at=_iso(2026, 5, 1))
    r2 = observe(r1.memory, sig, observed_at=_iso(2026, 5, 10))
    assert r2.was_new is False
    assert r2.prior_count == 1
    assert r2.entry.count == 2
    # P30D window: expires_at extends from observation 2 forward
    expected = (datetime(2026, 5, 10, tzinfo=timezone.utc) + timedelta(days=30)).isoformat()
    assert r2.entry.expires_at == expected
    # first_seen preserved
    assert r2.entry.first_seen == _iso(2026, 5, 1)


def test_observe_advances_confidence_low_medium_high():
    mem = ActionMemory()
    sig = _sig(PatternKind.override_frequency)
    res = MemoryUpdateResult(
        entry=MemoryEntry(sig, 0, _iso(), _iso(), _iso(), "low"),
        was_new=False,
        prior_count=0,
        memory=mem,
    )
    confidences: list[str] = []
    for i in range(1, 13):
        res = observe(res.memory, sig, observed_at=_iso(2026, 5, i))
        confidences.append(res.entry.confidence)
    assert confidences[0] == "low"        # count=1
    assert confidences[1] == "low"        # count=2
    assert confidences[2] == "medium"     # count=3
    assert confidences[8] == "medium"     # count=9
    assert confidences[9] == "high"       # count=10
    assert confidences[-1] == "high"


# ===================================================================== REQ 3290-R6 — replace-by-key + sorted
def test_memory_entries_sorted_by_dimension_key():
    mem = ActionMemory()
    sig_a = _sig(PatternKind.consent_gap, suffix="a")
    sig_b = _sig(PatternKind.adapter_evidence_gap, suffix="b")
    r1 = observe(mem, sig_a, observed_at=_iso())
    r2 = observe(r1.memory, sig_b, observed_at=_iso())
    keys = [e.signature.dimension_key for e in r2.memory.entries]
    assert keys == sorted(keys)


def test_memory_replace_by_key_not_duplicate():
    mem = ActionMemory()
    sig = _sig(PatternKind.consent_gap)
    r1 = observe(mem, sig, observed_at=_iso())
    r2 = observe(r1.memory, sig, observed_at=_iso(2026, 5, 2))
    assert len(r2.memory.entries) == 1
    assert r2.memory.entries[0].count == 2


# ===================================================================== REQ 3290-R7 — AlertThreshold
def test_alert_threshold_named_and_validated():
    t = AlertThreshold("custom.x", PatternKind.override_frequency, 5, "medium", "P3D")
    assert t.threshold_id == "custom.x"
    assert t.cool_off == "P3D"


def test_alert_threshold_empty_id_rejected():
    with pytest.raises(ThresholdConfigError):
        AlertThreshold("", PatternKind.override_frequency, 5, "medium", "P3D")


def test_alert_threshold_min_count_must_be_positive():
    with pytest.raises(ThresholdConfigError):
        AlertThreshold("t", PatternKind.override_frequency, 0, "medium", "P3D")


def test_alert_threshold_invalid_confidence_rejected():
    with pytest.raises(ThresholdConfigError):
        AlertThreshold("t", PatternKind.override_frequency, 5, "extreme", "P3D")  # type: ignore[arg-type]


# ===================================================================== REQ 3290-R8 — AlertThresholdPolicy defaults + duplicates
def test_default_thresholds_match_appendix_a():
    policy = AlertThresholdPolicy()
    assert len(policy) == 6
    by_kind = {t.pattern_kind: t for t in policy}
    assert by_kind[PatternKind.consent_gap].min_count == 3
    assert by_kind[PatternKind.consent_gap].cool_off == "P7D"
    assert by_kind[PatternKind.policy_pack_hold].min_count == 1
    assert by_kind[PatternKind.model_derived_only_evidence].min_confidence == "high"
    assert len(DEFAULT_THRESHOLDS) == 6


def test_duplicate_threshold_id_raises_value_error():
    t1 = AlertThreshold("dup", PatternKind.consent_gap, 1, "low", "P1D")
    t2 = AlertThreshold("dup", PatternKind.override_frequency, 5, "medium", "P3D")
    with pytest.raises(ValueError):
        AlertThresholdPolicy([t1, t2])


def test_policy_get_and_unknown():
    policy = AlertThresholdPolicy()
    assert policy.get("default.consent_gap").pattern_kind is PatternKind.consent_gap
    with pytest.raises(ThresholdConfigError):
        policy.get("nope")
    assert "default.consent_gap" in policy
    assert policy.for_kind(PatternKind.consent_gap)[0].threshold_id == "default.consent_gap"


def test_confidence_rank_invalid():
    with pytest.raises(ThresholdConfigError):
        confidence_rank("extreme")  # type: ignore[arg-type]


# ===================================================================== REQ 3290-R9 — evaluate_thresholds crossing + cool-off
def _build_memory_with_count(kind: PatternKind, count: int, suffix: str = "x") -> ActionMemory:
    mem = ActionMemory()
    sig = _sig(kind, suffix=suffix)
    for i in range(count):
        res = observe(mem, sig, observed_at=_iso(2026, 5, i + 1))
        mem = res.memory
    return mem


def test_evaluate_thresholds_emits_alert_on_crossing():
    mem = _build_memory_with_count(PatternKind.override_frequency, 5)
    policy = AlertThresholdPolicy()
    alerts = evaluate_thresholds(mem, policy, now=_iso(2026, 5, 6))
    assert len(alerts) == 1
    assert alerts[0].threshold_id == "default.override_frequency"
    assert alerts[0].entry_count_at_alert == 5


def test_evaluate_thresholds_no_alert_below_min_count():
    mem = _build_memory_with_count(PatternKind.override_frequency, 4)
    policy = AlertThresholdPolicy()
    alerts = evaluate_thresholds(mem, policy, now=_iso(2026, 5, 6))
    assert alerts == ()


def test_evaluate_thresholds_no_alert_below_min_confidence():
    # consent_gap needs medium (count >= 3). count=2 -> low -> no alert.
    mem = _build_memory_with_count(PatternKind.consent_gap, 2)
    policy = AlertThresholdPolicy()
    alerts = evaluate_thresholds(mem, policy, now=_iso(2026, 5, 6))
    assert alerts == ()


def test_evaluate_thresholds_min_confidence_filter_below_count_pass():
    """min_count passes but min_confidence fails -> suppressed (covers conf check)."""
    # Build a memory entry with count=3 (-> medium). Threshold demands high.
    mem = _build_memory_with_count(PatternKind.override_frequency, 3)
    custom = AlertThreshold(
        threshold_id="custom.high_only",
        pattern_kind=PatternKind.override_frequency,
        min_count=3,
        min_confidence="high",
        cool_off="P1D",
    )
    policy = AlertThresholdPolicy([custom])
    alerts = evaluate_thresholds(mem, policy, now=_iso(2026, 5, 10))
    assert alerts == ()


def test_evaluate_thresholds_cool_off_suppresses_reemission():
    mem = _build_memory_with_count(PatternKind.override_frequency, 5)
    policy = AlertThresholdPolicy()
    first_alert = AlertReceipt(
        alert_id="a-1",
        threshold_id="default.override_frequency",
        signature=mem.entries[0].signature,
        entry_count_at_alert=5,
        recorded_at=_iso(2026, 5, 6),
    )
    alerts = evaluate_thresholds(
        mem, policy, now=_iso(2026, 5, 7), prior_alerts=[first_alert]
    )
    assert alerts == ()  # P3D cool-off still active


def test_evaluate_thresholds_cool_off_expired_reemits():
    mem = _build_memory_with_count(PatternKind.override_frequency, 5)
    policy = AlertThresholdPolicy()
    first_alert = AlertReceipt(
        alert_id="a-1",
        threshold_id="default.override_frequency",
        signature=mem.entries[0].signature,
        entry_count_at_alert=5,
        recorded_at=_iso(2026, 5, 1),
    )
    alerts = evaluate_thresholds(
        mem, policy, now=_iso(2026, 5, 10), prior_alerts=[first_alert]
    )
    assert len(alerts) == 1


def test_evaluate_thresholds_default_now_uses_utcnow():
    mem = _build_memory_with_count(PatternKind.policy_pack_hold, 1)
    policy = AlertThresholdPolicy()
    alerts = evaluate_thresholds(mem, policy)
    assert len(alerts) == 1


# ----------- per-kind fire / no-fire (REQ 3290-R15 — each of 6 kinds covered)
@pytest.mark.parametrize(
    "kind,count_fire,count_no_fire",
    [
        (PatternKind.consent_gap, 3, 2),
        (PatternKind.adapter_evidence_gap, 5, 4),
        (PatternKind.override_frequency, 5, 4),
        (PatternKind.stale_lan_receipt, 3, 2),
        (PatternKind.policy_pack_hold, 1, 0),
        (PatternKind.model_derived_only_evidence, 10, 9),
    ],
)
def test_each_pattern_kind_fires_and_no_fires_at_boundary(kind, count_fire, count_no_fire):
    policy = AlertThresholdPolicy()
    # fire
    if count_fire > 0:
        mem_fire = _build_memory_with_count(kind, count_fire)
        alerts_fire = evaluate_thresholds(mem_fire, policy, now=_iso(2026, 6, 1))
        assert len(alerts_fire) == 1, f"{kind} should fire at count {count_fire}"
    # no-fire
    if count_no_fire == 0:
        mem_nofire = ActionMemory()
    else:
        mem_nofire = _build_memory_with_count(kind, count_no_fire, suffix="nf")
    alerts_nofire = evaluate_thresholds(mem_nofire, policy, now=_iso(2026, 6, 1))
    assert alerts_nofire == (), f"{kind} should NOT fire below threshold"


# ===================================================================== REQ 3290-R10 — AlertReceipt round-trip + append-only
def test_alert_receipt_round_trip():
    sig = _sig(PatternKind.consent_gap)
    a = AlertReceipt("a-1", "t", sig, 7, _iso())
    restored = AlertReceipt.from_dict(a.to_dict())
    assert restored == a


def test_alert_receipt_append_only_via_store(tmp_path):
    store = InfrastructureStore(tmp_path)
    sig = _sig(PatternKind.consent_gap)
    a1 = AlertReceipt("a-1", "t", sig, 5, _iso(2026, 5, 1))
    a2 = AlertReceipt("a-2", "t", sig, 6, _iso(2026, 5, 2))
    persist_alert(a1, store=store)
    persist_alert(a2, store=store)
    out = list(store.iter_memory_alerts())
    assert len(out) == 2
    assert out[0]["alert_id"] == "a-1"


# ===================================================================== REQ 3290-R11 — recommend_from_alert routes to 5b
def test_recommend_from_alert_routes_to_submit_observation():
    captured: dict[str, object] = {}

    class _FakeProposal:
        def __init__(self, pid: str) -> None:
            self.proposal_id = pid

    def fake_submit(**kwargs):
        captured.update(kwargs)
        return _FakeProposal(kwargs["proposal_id"]), object()

    sig = _sig(PatternKind.override_frequency)
    alert = AlertReceipt("a-x", "default.override_frequency", sig, 5, _iso())
    pid = recommend_from_alert(alert, observer_id="action_memory", submit_observation=fake_submit)
    assert pid == "action-memory-a-x"
    assert captured["pattern_source"] == "action_memory:default.override_frequency"
    assert captured["observation_author"] == "action_memory"
    delta = captured["proposed_policy_delta"]
    assert delta["alert_id"] == "a-x"
    assert delta["pattern_kind"] == "override_frequency"


def test_recommend_from_alert_handles_proposal_only_return():
    class _FakeProposal:
        def __init__(self, pid: str) -> None:
            self.proposal_id = pid

    def fake_submit(**kwargs):
        return _FakeProposal(kwargs["proposal_id"])  # not a tuple

    sig = _sig(PatternKind.policy_pack_hold)
    alert = AlertReceipt("a-y", "default.policy_pack_hold", sig, 1, _iso())
    pid = recommend_from_alert(alert, observer_id="obs", submit_observation=fake_submit)
    assert pid == "action-memory-a-y"


def test_recommend_from_alert_handles_unknown_return_shape():
    def fake_submit(**kwargs):
        return None  # neither tuple nor proposal-like

    sig = _sig(PatternKind.policy_pack_hold)
    alert = AlertReceipt("a-z", "default.policy_pack_hold", sig, 1, _iso())
    pid = recommend_from_alert(alert, observer_id="obs", submit_observation=fake_submit)
    assert pid == "action-memory-a-z"  # falls through to local default


def test_recommend_from_alert_wraps_failure_in_memory_routing_error():
    def boom(**kwargs):
        raise RuntimeError("downstream 5b unavailable")

    sig = _sig(PatternKind.consent_gap)
    alert = AlertReceipt("a-err", "default.consent_gap", sig, 3, _iso())
    with pytest.raises(MemoryRoutingError):
        recommend_from_alert(alert, observer_id="obs", submit_observation=boom)


def test_no_bypass_api_for_apply_or_approve():
    """REQ 3290-R11 — module surface must not expose apply/approve."""
    import runtime.governance.infrastructure.action_memory as mod
    surface = set(dir(mod))
    assert "approve_proposal" not in surface
    assert "apply_approved" not in surface


# ===================================================================== REQ 3290-R12 — iter_expiring
def test_iter_expiring_yields_within_lead():
    mem = ActionMemory()
    sig = _sig(PatternKind.consent_gap)
    res = observe(mem, sig, observed_at=_iso(2026, 5, 1))
    mem = res.memory
    # expires_at = 2026-05-31; with lead P7D, "now" = 2026-05-25 -> 06-01 >= 05-31 yes
    expiring = list(iter_expiring(mem, _iso(2026, 5, 25)))
    assert len(expiring) == 1


def test_iter_expiring_does_not_yield_far_future():
    mem = ActionMemory()
    sig = _sig(PatternKind.consent_gap)
    res = observe(mem, sig, observed_at=_iso(2026, 5, 1))
    mem = res.memory
    expiring = list(iter_expiring(mem, _iso(2026, 5, 1), lead="P1D"))
    assert expiring == []


def test_iter_expiring_default_lead_is_p7d():
    mem = ActionMemory()
    sig = _sig(PatternKind.consent_gap)
    res = observe(mem, sig, observed_at=_iso(2026, 5, 1))
    mem = res.memory
    # default lead P7D: at now=05-24, threshold = 05-31 inclusive -> expires_at 05-31 yields
    expiring = list(iter_expiring(mem, _iso(2026, 5, 24)))
    assert len(expiring) == 1


# ===================================================================== REQ 3290-R13 — audit export determinism
def test_export_memory_deterministic_order(tmp_path):
    mem = ActionMemory()
    for s in ("z", "a", "m"):
        res = observe(mem, _sig(PatternKind.consent_gap, suffix=s), observed_at=_iso())
        mem = res.memory
    e1 = export_memory(mem)
    e2 = export_memory(mem)
    s1 = json.dumps(e1["entries"], sort_keys=True)
    s2 = json.dumps(e2["entries"], sort_keys=True)
    assert s1 == s2
    keys = [e["signature"]["dimension_key"] for e in e1["entries"]]
    assert keys == sorted(keys)


def test_export_alerts_deterministic_and_since_filter(tmp_path):
    store = InfrastructureStore(tmp_path)
    sig = _sig(PatternKind.consent_gap)
    a1 = AlertReceipt("a-1", "t", sig, 3, _iso(2026, 5, 1))
    a2 = AlertReceipt("a-2", "t", sig, 4, _iso(2026, 5, 2))
    persist_alert(a1, store=store)
    persist_alert(a2, store=store)
    full = export_alerts(store=store)
    assert [a["alert_id"] for a in full["alerts"]] == ["a-1", "a-2"]
    filtered = export_alerts(since=_iso(2026, 5, 2), store=store)
    assert [a["alert_id"] for a in filtered["alerts"]] == ["a-2"]
    # determinism
    e1 = export_alerts(store=store)
    e2 = export_alerts(store=store)
    assert json.dumps(e1["alerts"], sort_keys=True) == json.dumps(e2["alerts"], sort_keys=True)


def test_export_memory_includes_schema_version():
    exp = export_memory(ActionMemory())
    assert exp["schema_version"] == "1"
    assert "generated_at" in exp


# ===================================================================== REQ 3290-R14 — exception hierarchy
def test_exception_hierarchy_under_action_memory_error():
    assert issubclass(PiiLeakError, ActionMemoryError)
    assert issubclass(ThresholdConfigError, ActionMemoryError)
    assert issubclass(MemoryRoutingError, ActionMemoryError)


# ===================================================================== duration parser coverage
def test_parse_iso_duration_days():
    assert parse_iso_duration("P30D") == timedelta(days=30)


def test_parse_iso_duration_hours_and_minutes():
    assert parse_iso_duration("PT1H30M") == timedelta(hours=1, minutes=30)


def test_parse_iso_duration_seconds():
    assert parse_iso_duration("PT45S") == timedelta(seconds=45)


def test_parse_iso_duration_invalid_empty():
    with pytest.raises(ValueError):
        parse_iso_duration("P")


def test_parse_iso_duration_invalid_empty_t():
    with pytest.raises(ValueError):
        parse_iso_duration("PT")


def test_parse_iso_duration_invalid_format():
    with pytest.raises(ValueError):
        parse_iso_duration("30 days")


def test_parse_iso_duration_zero_components_invalid():
    with pytest.raises(ValueError):
        parse_iso_duration("P0D")


# ===================================================================== store + persistence coverage
def test_persist_entry_round_trip(tmp_path):
    store = InfrastructureStore(tmp_path)
    sig = _sig(PatternKind.consent_gap)
    entry = MemoryEntry(sig, 3, _iso(), _iso(), _iso(2026, 6, 1), "medium")
    persist_entry(entry, store=store)
    out = list(store.iter_memory_entries())
    assert len(out) == 1
    assert out[0]["count"] == 3


def test_store_default_paths_and_helpers():
    store = get_default_store()
    assert str(store.memory_path).endswith("memory.jsonl")
    assert str(store.memory_alerts_path).endswith("memory_alerts.jsonl")
    assert str(store.archive_index_path).endswith("archive_index.jsonl")
    assert str(store.restores_path).endswith("restores.jsonl")
    assert str(store.archives_dir).endswith("archives")
    assert str(store.archive_path_for("2026-04")).endswith("2026-04.jsonl.gz")
    assert str(store.manifest_path_for("2026-04")).endswith("2026-04.manifest.json")


def test_store_iter_empty_paths(tmp_path):
    store = InfrastructureStore(tmp_path)
    assert list(store.iter_memory_entries()) == []
    assert list(store.iter_memory_alerts()) == []
    assert list(store.iter_archive_index()) == []
    assert list(store.iter_restore_receipts()) == []


def test_store_skips_blank_lines(tmp_path):
    store = InfrastructureStore(tmp_path)
    store.memory_path.parent.mkdir(parents=True, exist_ok=True)
    store.memory_path.write_text('{"count":1}\n\n{"count":2}\n', encoding="utf-8")
    out = list(store.iter_memory_entries())
    assert [d["count"] for d in out] == [1, 2]


def test_store_archive_index_round_trip(tmp_path):
    store = InfrastructureStore(tmp_path)
    store.append_archive_index({"window_key": "2026-04", "record_count": 7})
    store.append_restore_receipt({"restore_id": "r-1", "restored_count": 7})
    assert list(store.iter_archive_index())[0]["window_key"] == "2026-04"
    assert list(store.iter_restore_receipts())[0]["restore_id"] == "r-1"


def test_store_gzip_write_and_read(tmp_path):
    store = InfrastructureStore(tmp_path)
    path = store.write_gzip_jsonl("2026-04", ['{"a":1}', '{"a":2}'])
    raw = store.read_gzip_bytes(path)
    import gzip
    text = gzip.decompress(raw).decode("utf-8")
    assert text == '{"a":1}\n{"a":2}\n'


# ===================================================================== sanity: parse_iso_dt naive timezone branch
def test_observe_handles_naive_observed_at():
    """parse_iso_dt assumes UTC for naive datetimes."""
    mem = ActionMemory()
    sig = _sig(PatternKind.consent_gap)
    naive_iso = "2026-05-01T00:00:00"
    res = observe(mem, sig, observed_at=naive_iso)
    assert res.entry.count == 1
