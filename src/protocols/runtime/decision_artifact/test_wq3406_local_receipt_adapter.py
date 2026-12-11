"""Tests for WQ-UNI-3406 local receipt adapter + integration.

REQ-3406-001..015. Covers:
- BoundaryState -> ReceiptDecision total mapping (incl. unmapped raises).
- TrustReceipt -> LocalReceipt field mapping.
- persist_trust_receipt_local writes sqlite row + jsonl line.
- build_tca_receipt single integration point (with + without local store).
- Failure surfaces (no silent success).
- receipt_archival flow untouched.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.decision_artifact.local_receipt_adapter import (
    LocalPersistenceError,
    boundary_state_to_decision,
    persist_trust_receipt_local,
    trust_receipt_to_local,
)
from src.protocols.runtime.decision_artifact.storage.jsonl_bridge import JsonlSyncBridge
from src.protocols.runtime.decision_artifact.storage.local_receipt import (
    ReceiptDecision,
    ReceiptStatus,
)
from src.protocols.runtime.decision_artifact.storage.sqlite_store import LocalReceiptStore
from src.protocols.runtime.decision_artifact.tca_receipt_mapper import build_tca_receipt
from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    generate_trust_receipt,
)


def _mk_receipt(boundary_state: BoundaryState = BoundaryState.approve, **overrides):
    kwargs = dict(
        receipt_id="rcpt-3406-001",
        decision_id="dec-3406-001",
        action_id="act-3406-001",
        trace_id="trace-3406-001",
        boundary_state=boundary_state,
        production_event=True,
        simulated=False,
        action_type="generate_report",
        reason_code="OK",
        decision_outcome="approved",
        artifact_content_hash="a" * 64,
    )
    kwargs.update(overrides)
    return generate_trust_receipt(**kwargs)


# ---------------------------------------------------------------- REQ-3406-005
class TestBoundaryStateMapping:
    @pytest.mark.parametrize(
        "state,expected",
        [
            (BoundaryState.observe, ReceiptDecision.allow),
            (BoundaryState.approve, ReceiptDecision.allow),
            (BoundaryState.hold, ReceiptDecision.hold),
            (BoundaryState.block, ReceiptDecision.deny),
            (BoundaryState.deny, ReceiptDecision.deny),
            (BoundaryState.escalate, ReceiptDecision.escalate),
            (BoundaryState.override, ReceiptDecision.allow),
        ],
    )
    def test_total_mapping(self, state, expected):
        assert boundary_state_to_decision(state) == expected

    def test_unmapped_raises(self):
        with pytest.raises(ValueError, match="unmapped BoundaryState"):
            boundary_state_to_decision("not_a_state")  # type: ignore[arg-type]


# ---------------------------------------------------------------- REQ-3406-001..009
class TestTrustReceiptToLocal:
    def test_preserves_identity_fields(self):
        tr = _mk_receipt()
        lr = trust_receipt_to_local(
            tr,
            layer_id="layer-a",
            evaluator_id="eval-1",
            device_site_id="site-1",
        )
        # REQ-3406-002
        assert lr.receipt_id == tr.receipt_id
        # REQ-3406-003
        assert lr.action_hash == tr.artifact_content_hash
        assert lr.action_type == tr.action_type
        # REQ-3406-004
        assert lr.timestamp == tr.generated_at
        # REQ-3406-007
        assert lr.consent_hash == tr.consent_record_hash
        # REQ-3406-008/009
        assert lr.evidence_origin == "system_observed"
        assert lr.status == ReceiptStatus.local_provisional

    def test_policy_version_falls_back_to_unspecified(self):
        tr = _mk_receipt()
        lr = trust_receipt_to_local(
            tr, layer_id="l", evaluator_id="e", device_site_id="d",
        )
        assert lr.policy_version == "unspecified"
        assert lr.policy_hash == "unspecified"

    def test_policy_version_uses_pack_version_when_present(self):
        tr = _mk_receipt(policy_pack_version="v1.2.3", policy_pack_id="pack-x")
        lr = trust_receipt_to_local(
            tr, layer_id="l", evaluator_id="e", device_site_id="d",
        )
        assert lr.policy_version == "v1.2.3"
        # policy_hash kwarg not given -> falls back to policy_pack_id
        assert lr.policy_hash == "pack-x"

    def test_policy_hash_kwarg_overrides(self):
        tr = _mk_receipt(policy_pack_id="pack-x")
        lr = trust_receipt_to_local(
            tr,
            layer_id="l",
            evaluator_id="e",
            device_site_id="d",
            policy_hash="explicit-hash",
        )
        assert lr.policy_hash == "explicit-hash"

    def test_required_kwargs_validated(self):
        tr = _mk_receipt()
        with pytest.raises(ValueError, match="layer_id"):
            trust_receipt_to_local(
                tr, layer_id="", evaluator_id="e", device_site_id="d",
            )
        with pytest.raises(ValueError, match="evaluator_id"):
            trust_receipt_to_local(
                tr, layer_id="l", evaluator_id="", device_site_id="d",
            )
        with pytest.raises(ValueError, match="device_site_id"):
            trust_receipt_to_local(
                tr, layer_id="l", evaluator_id="e", device_site_id="",
            )


# ---------------------------------------------------------------- REQ-3406-010
class TestPersistTrustReceiptLocal:
    def test_sqlite_row_written_no_bridge(self, tmp_path):
        tr = _mk_receipt()
        store = LocalReceiptStore(tmp_path / "receipts.db")
        try:
            seq, h = persist_trust_receipt_local(
                tr,
                local_store=store,
                layer_id="l",
                evaluator_id="e",
                device_site_id="d",
            )
            assert seq == 1
            assert h
            row = store.get_receipt(tr.receipt_id)
            assert row is not None
            assert row["action_hash"] == tr.artifact_content_hash
            assert row["decision"] == "allow"
        finally:
            store.close()

    def test_jsonl_line_appended_when_bridge_present(self, tmp_path):
        tr = _mk_receipt()
        store = LocalReceiptStore(tmp_path / "receipts.db")
        bridge = JsonlSyncBridge(tmp_path)
        try:
            persist_trust_receipt_local(
                tr,
                local_store=store,
                jsonl_bridge=bridge,
                layer_id="l",
                evaluator_id="e",
                device_site_id="d",
            )
        finally:
            store.close()
        entries = list(bridge.iter_entries())
        assert len(entries) == 1
        assert entries[0]["kind"] == "receipt"
        assert entries[0]["receipt_id"] == tr.receipt_id

    # ----------------------------------------------------------- REQ-3406-011
    def test_sqlite_failure_raises_local_persistence_error(self, tmp_path):
        tr = _mk_receipt()

        class _BoomStore:
            def write_receipt(self, _):
                raise RuntimeError("sqlite boom")

        with pytest.raises(LocalPersistenceError, match="sqlite write_receipt failed"):
            persist_trust_receipt_local(
                tr,
                local_store=_BoomStore(),
                layer_id="l",
                evaluator_id="e",
                device_site_id="d",
            )

    # ----------------------------------------------------------- REQ-3406-012
    def test_jsonl_failure_raises_and_includes_sequence_info(self, tmp_path):
        tr = _mk_receipt()
        store = LocalReceiptStore(tmp_path / "receipts.db")

        class _BoomBridge:
            def append_receipt(self, _):
                raise RuntimeError("jsonl boom")

        try:
            with pytest.raises(LocalPersistenceError) as ei:
                persist_trust_receipt_local(
                    tr,
                    local_store=store,
                    jsonl_bridge=_BoomBridge(),
                    layer_id="l",
                    evaluator_id="e",
                    device_site_id="d",
                )
            err = ei.value
            assert err.sequence_number == 1
            assert err.receipt_hash
            assert "sqlite already committed" in str(err)
            # sqlite row still present (not rolled back)
            assert store.get_receipt(tr.receipt_id) is not None
        finally:
            store.close()


# ---------------------------------------------------------------- REQ-3406-013
class TestBuildTcaReceiptIntegration:
    def test_no_local_store_backward_compat(self):
        # No local_store -> identical to legacy behaviour, no persistence.
        receipt = build_tca_receipt(
            receipt_id="rcpt-bc-1",
            decision_id="dec-bc-1",
            action_id="act-bc-1",
            trace_id="trace-bc-1",
            boundary_state=BoundaryState.approve,
            production_event=True,
            simulated=False,
            action_type="t",
            reason_code="OK",
            decision_outcome="approved",
            artifact_content_hash="b" * 64,
        )
        assert receipt.receipt_id == "rcpt-bc-1"
        assert receipt.receipt_hash

    def test_local_store_triggers_persistence(self, tmp_path):
        store = LocalReceiptStore(tmp_path / "rcpt.db")
        bridge = JsonlSyncBridge(tmp_path)
        try:
            receipt = build_tca_receipt(
                receipt_id="rcpt-int-1",
                decision_id="dec-int-1",
                action_id="act-int-1",
                trace_id="trace-int-1",
                boundary_state=BoundaryState.approve,
                production_event=True,
                simulated=False,
                action_type="t",
                reason_code="OK",
                decision_outcome="approved",
                artifact_content_hash="c" * 64,
                local_store=store,
                jsonl_bridge=bridge,
                local_layer_id="layer-int",
                local_evaluator_id="eval-int",
                local_device_site_id="site-int",
            )
            # Sqlite row present
            row = store.get_receipt("rcpt-int-1")
            assert row is not None
            assert row["layer_id"] == "layer-int"
            # Jsonl line present
            entries = list(bridge.iter_entries())
            assert len(entries) == 1
            assert entries[0]["receipt_id"] == "rcpt-int-1"
            # Returned TrustReceipt unchanged
            assert receipt.receipt_id == "rcpt-int-1"
        finally:
            store.close()

    def test_local_store_requires_identity_kwargs(self, tmp_path):
        store = LocalReceiptStore(tmp_path / "rcpt2.db")
        try:
            with pytest.raises(ValueError, match="local_layer_id"):
                build_tca_receipt(
                    receipt_id="rcpt-missing-1",
                    decision_id="dec-missing-1",
                    action_id="act-missing-1",
                    trace_id="trace-missing-1",
                    boundary_state=BoundaryState.approve,
                    production_event=True,
                    simulated=False,
                    action_type="t",
                    reason_code="OK",
                    decision_outcome="approved",
                    artifact_content_hash="d" * 64,
                    local_store=store,
                )
        finally:
            store.close()


# ---------------------------------------------------------------- REQ-3406-014
class TestArchivalUntouched:
    def test_archive_window_still_accepts_trust_receipt(self, tmp_path, monkeypatch):
        """Archival flow remains usable independent of local persistence."""
        from src.protocols.runtime.governance.infrastructure import receipt_archival
        from src.protocols.runtime.governance.infrastructure.retention_policy import RetentionPolicy
        from src.protocols.runtime.governance.infrastructure.store import InfrastructureStore

        # Build a trust receipt with the sync/ack duck-typed attrs that
        # archival expects. We piggyback on TrustReceipt.for_export() by
        # passing a thin dict adapter that satisfies the duck contract.
        tr = _mk_receipt(receipt_id="rcpt-arch-1")
        payload = tr.for_export()
        # archival reads is_synced + is_acknowledged off the object itself,
        # so wrap the payload in a simple shim.
        class _ArchReceipt:
            def __init__(self, payload):
                self._payload = payload
                self.receipt_id = payload["receipt_id"]
                self.recorded_at = payload["generated_at"]
                self.is_synced = True
                self.is_acknowledged = True
                self.kind = "action"
                self.jurisdiction = None

            def to_dict(self):
                return dict(self._payload)

        store = InfrastructureStore(base_path=tmp_path)
        policy = RetentionPolicy(default_days=30, void_retention_days=30, dispute_extension_days=30, jurisdiction_overrides={})
        manifest = receipt_archival.archive_window(
            [_ArchReceipt(payload)],
            window_key="wq3406-test-window",
            policy=policy,
            store=store,
            now="2026-05-19T00:00:00+00:00",
        )
        assert manifest.record_count == 1
        assert manifest.first_receipt_id == "rcpt-arch-1"
