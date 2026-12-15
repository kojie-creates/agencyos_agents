"""Tests for Cross-Layer Evidence Downgrade Rules — WQ-UNI-3348."""
from __future__ import annotations

import pytest

from src.protocols.runtime.evidence.cross_layer_downgrade import (
    CrossLayerDowngradeEngine,
    DowngradeAction,
    DowngradeDimension,
    DowngradeRecord,
)


class TestOriginStrength:
    """Origin strength hierarchy tests."""

    def test_external_signed_strongest(self):
        engine = CrossLayerDowngradeEngine()
        r = engine.reconcile_origin("external_signed", "human_attested", "e1")
        assert r.action == DowngradeAction.no_change  # both strong, equal-ish

    def test_human_attested_stronger_than_system_observed(self):
        engine = CrossLayerDowngradeEngine()
        r = engine.reconcile_origin("system_observed", "human_attested", "e1")
        assert r.action == DowngradeAction.downgrade

    def test_system_observed_stronger_than_model_derived(self):
        engine = CrossLayerDowngradeEngine()
        r = engine.reconcile_origin("model_derived", "system_observed", "e1")
        assert r.action == DowngradeAction.downgrade


class TestReconcileOrigin:
    """Core origin reconciliation tests."""

    def setup_method(self):
        self.engine = CrossLayerDowngradeEngine()

    def test_local_weaker_downgrades_to_enterprise(self):
        r = self.engine.reconcile_origin("unknown", "system_observed", "e1")
        assert r.action == DowngradeAction.downgrade
        assert r.previous_value == "unknown"
        assert r.new_value == "system_observed"

    def test_model_derived_to_human_attested_rejected(self):
        r = self.engine.reconcile_origin("human_attested", "model_derived", "e1")
        assert r.action == DowngradeAction.upgrade_rejected
        assert r.previous_value == "human_attested"
        assert r.new_value == "model_derived"

    def test_system_observed_to_model_derived_rejected(self):
        r = self.engine.reconcile_origin("system_observed", "model_derived", "e1")
        assert r.action == DowngradeAction.upgrade_rejected

    def test_system_observed_to_unknown_rejected(self):
        r = self.engine.reconcile_origin("system_observed", "unknown", "e1")
        assert r.action == DowngradeAction.upgrade_rejected

    def test_system_observed_to_disputed_rejected(self):
        r = self.engine.reconcile_origin("system_observed", "disputed", "e1")
        assert r.action == DowngradeAction.upgrade_rejected

    def test_matching_origins_no_change(self):
        r = self.engine.reconcile_origin("human_attested", "human_attested", "e1")
        assert r.action == DowngradeAction.no_change

    def test_enterprise_none_downgrades_to_unknown(self):
        r = self.engine.reconcile_origin("human_attested", None, "e1")
        assert r.action == DowngradeAction.downgrade
        assert r.new_value == "unknown"

    def test_enterprise_none_system_observed_downgrades(self):
        r = self.engine.reconcile_origin("system_observed", None, "e1")
        assert r.action == DowngradeAction.downgrade
        assert r.new_value == "unknown"

    def test_external_signed_preserved_over_model_derived(self):
        r = self.engine.reconcile_origin("model_derived", "external_signed", "e1")
        assert r.action == DowngradeAction.downgrade
        assert r.new_value == "external_signed"

    def test_upgrade_rejected_has_correct_dimension(self):
        r = self.engine.reconcile_origin("human_attested", "model_derived", "e1")
        assert r.dimension == DowngradeDimension.origin


class TestDowngradeRecord:
    """DowngradeRecord serialisation tests."""

    def test_to_dict_includes_all_fields(self):
        record = DowngradeRecord(
            downgrade_id="d-001",
            dimension=DowngradeDimension.origin,
            action=DowngradeAction.downgrade,
            layer_id="enterprise:reconciliation",
            evidence_id="e1",
            previous_value="unknown",
            new_value="system_observed",
            reason="Enterprise has better data",
            detected_at="2026-05-12T00:00:00Z",
        )
        d = record.to_dict()
        assert d["downgrade_id"] == "d-001"
        assert d["action"] == "downgrade"
        assert d["dimension"] == "origin"

    def test_to_conflict_envelope(self):
        record = DowngradeRecord(
            downgrade_id="d-002",
            dimension=DowngradeDimension.origin,
            action=DowngradeAction.downgrade,
            layer_id="enterprise:reconciliation",
            evidence_id="e1",
            previous_value="model_derived",
            new_value="system_observed",
            reason="Enterprise origin more authoritative",
            detected_at="2026-05-12T00:00:00Z",
        )
        env = record.to_conflict_envelope()
        assert env["evidence_id"] == "e1"
        assert env["evidence_type"] == "conflict_report"
        assert env["layer_payload"]["action"] == "downgrade"


class TestReconcileOriginBatch:
    """Batch reconciliation tests."""

    def setup_method(self):
        self.engine = CrossLayerDowngradeEngine()

    def test_batch_with_downgrades(self):
        local = [
            {"evidence_id": "e1", "evidence_origin": "unknown"},
            {"evidence_id": "e2", "evidence_origin": "model_derived"},
        ]
        enterprise = {
            "e1": {"evidence_origin": "system_observed"},
            "e2": {"evidence_origin": "external_signed"},
        }
        records = self.engine.reconcile_origin_batch(local, enterprise)
        assert len(records) == 2
        assert all(r.action == DowngradeAction.downgrade for r in records)

    def test_batch_with_mixed_results(self):
        local = [
            {"evidence_id": "e1", "evidence_origin": "unknown"},
            {"evidence_id": "e2", "evidence_origin": "human_attested"},
            {"evidence_id": "e3", "evidence_origin": "system_observed"},
        ]
        enterprise = {
            "e1": {"evidence_origin": "system_observed"},  # downgrade
            "e2": {"evidence_origin": "model_derived"},     # upgrade_rejected
            # e3 missing enterprise data
        }
        records = self.engine.reconcile_origin_batch(local, enterprise)
        assert len(records) >= 2  # at least 2 non-no-change

    def test_batch_no_changes_returns_empty(self):
        local = [
            {"evidence_id": "e1", "evidence_origin": "human_attested"},
            {"evidence_id": "e2", "evidence_origin": "system_observed"},
        ]
        enterprise = {
            "e1": {"evidence_origin": "human_attested"},
            "e2": {"evidence_origin": "system_observed"},
        }
        records = self.engine.reconcile_origin_batch(local, enterprise)
        assert len(records) == 0

    def test_batch_missing_evidence_id_skipped(self):
        local = [
            {"evidence_origin": "unknown"},  # no evidence_id
        ]
        records = self.engine.reconcile_origin_batch(local, {})
        assert len(records) == 0

    def test_batch_enterprise_missing_downgrades_to_unknown(self):
        local = [
            {"evidence_id": "e1", "evidence_origin": "human_attested"},
        ]
        records = self.engine.reconcile_origin_batch(local, {})
        assert len(records) == 1
        assert records[0].action == DowngradeAction.downgrade
        assert records[0].new_value == "unknown"

    def test_batch_upgrade_rejected_preserved(self):
        local = [
            {"evidence_id": "e1", "evidence_origin": "human_attested"},
        ]
        enterprise = {
            "e1": {"evidence_origin": "model_derived"},
        }
        records = self.engine.reconcile_origin_batch(local, enterprise)
        assert len(records) == 1
        assert records[0].action == DowngradeAction.upgrade_rejected
        assert records[0].previous_value == "human_attested"
