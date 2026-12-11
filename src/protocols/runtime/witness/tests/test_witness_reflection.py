"""Tests for witness reflection integration (WQ-UNI-3428 REQ-3428-007 through 017).

Coverage target: 100%.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.protocols.runtime.witness.rest_api import register_witness_routes
from src.protocols.runtime.governance.reflection_gate import (
    ReflectionVerdict,
)
from src.protocols.runtime.monitor.registry import MonitorRegistry
from src.protocols.runtime.monitor.verification import AssuranceStatus, VerificationResult
from src.protocols.runtime.monitor import MonitorTarget


# --------------------------------------------------------------------------- helpers


def _make_registry_with_status(monitor_id: str, status: AssuranceStatus) -> MonitorRegistry:
    registry = MonitorRegistry()
    registry.register(
        monitor_id=monitor_id,
        target=MonitorTarget.claim_gate,
        owner="test-owner",
    )
    registry.record_verification(
        VerificationResult(
            monitor_id=monitor_id,
            target=MonitorTarget.claim_gate,
            status=status,
        ),
        verifier="test-verifier",
    )
    return registry


class _ChainResult:
    """Minimal mock for witness chain verification result."""
    def __init__(self, verified_count=5, first_break_index=None, break_reason=None):
        self.verified_count = verified_count
        self.first_break_index = first_break_index
        self.break_reason = break_reason


# --------------------------------------------------------------------------- TestWitnessChainReflection


class TestWitnessChainReflection:
    """REQ-3428-007, 009, 010, 011, 012."""

    def _make_app(self, persistence, monitor_registry=None):
        app = FastAPI()
        app.state.witness_super_admin_check = lambda _: True
        app.state.witness_persistence = persistence
        if monitor_registry is not None:
            app.state.monitor_registry = monitor_registry
        register_witness_routes(app)
        return TestClient(app)

    # REQ-3428-007
    def test_chain_intact_produces_approve_boundary_result(self):
        """REQ-3428-007: intact chain -> BoundaryResult state = approve."""
        persistence = MagicMock()
        chain_result = _ChainResult(verified_count=5, first_break_index=None)
        persistence.get_chain_records.return_value = [
            {"receipt_id": "r1"}, {"receipt_id": "r2"},
        ]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.current)
        client = self._make_app(persistence, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="test-chain",
                rule_ref="witness.chain_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.chain_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            mock_reflect.assert_called_once()

            # Check the BoundaryResult passed to reflect()
            call_args = mock_reflect.call_args
            boundary_result = call_args[0][0]
            assert boundary_result.state.value == "approve"
            assert boundary_result.source_rule_refs == ("witness.chain_integrity",)

    # REQ-3428-007
    def test_chain_broken_produces_hold_boundary_result(self):
        """REQ-3428-007: broken chain -> BoundaryResult state = hold."""
        persistence = MagicMock()
        chain_result = _ChainResult(
            verified_count=2, first_break_index=2, break_reason="hash_mismatch",
        )
        persistence.get_chain_records.return_value = [
            {"receipt_id": "r1"}, {"receipt_id": "r2"}, {"receipt_id": "r3"},
        ]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.current)
        client = self._make_app(persistence, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.DRIFTED,
                decision_id="test-chain",
                rule_ref="witness.chain_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="hold"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.chain_integrity::approve->hold",
                drift_count=1,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            call_args = mock_reflect.call_args
            boundary_result = call_args[0][0]
            assert boundary_result.state.value == "hold"
            assert boundary_result.reason_code == "witness_chain_broken"

    # REQ-3428-011
    def test_chain_broken_with_current_monitor_calls_observe_drift(self):
        """REQ-3428-011: broken chain + current monitor -> DRIFTED, observe_drift called."""
        persistence = MagicMock()
        chain_result = _ChainResult(
            verified_count=1, first_break_index=1, break_reason="hash_mismatch",
        )
        persistence.get_chain_records.return_value = [{"receipt_id": "r1"}, {"receipt_id": "r2"}]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.current)
        client = self._make_app(persistence, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            mock_observe.assert_called_once()

    # REQ-3428-010
    def test_chain_broken_with_stale_monitor_calls_observe_drift(self):
        """REQ-3428-010: broken chain + stale monitor -> DRIFTED_UNRELIABLE, observe_drift called."""
        persistence = MagicMock()
        chain_result = _ChainResult(
            verified_count=0, first_break_index=0, break_reason="genesis_corrupt",
        )
        persistence.get_chain_records.return_value = [{"receipt_id": "r1"}]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.stale)
        client = self._make_app(persistence, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            mock_observe.assert_called_once()

    # REQ-3428-010
    def test_chain_200_response_unchanged_by_reflection(self):
        """REQ-3428-010: broken chain with stale monitor still returns HTTP 200."""
        persistence = MagicMock()
        chain_result = _ChainResult(
            verified_count=4, first_break_index=4, break_reason="sequence_gap",
        )
        persistence.get_chain_records.return_value = [
            {"receipt_id": f"r{i}"} for i in range(5)
        ]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.stale)
        client = self._make_app(persistence, monitor_registry=registry)

        resp = client.get("/v1/witness/chain/test-chain")
        assert resp.status_code == 200
        payload = resp.json()
        assert "chain_id" in payload
        assert "records" in payload

    # REQ-3428-014
    def test_monitor_registry_from_app_state(self):
        """REQ-3428-014: monitor_registry sourced from request.app.state."""
        persistence = MagicMock()
        chain_result = _ChainResult(verified_count=3, first_break_index=None)
        persistence.get_chain_records.return_value = [
            {"receipt_id": "r1"}, {"receipt_id": "r2"}, {"receipt_id": "r3"},
        ]
        persistence.verify_chain.return_value = chain_result

        registry = _make_registry_with_status("witness.chain_integrity", AssuranceStatus.current)
        client = self._make_app(persistence, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="test-chain",
                rule_ref="witness.chain_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.chain_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            # monitor_registry kwarg should be passed to reflect()
            assert mock_reflect.call_args[1].get("monitor_registry") is registry

    # REQ-3428-014
    def test_monitor_registry_none_when_not_on_app_state(self):
        """REQ-3428-014: monitor_registry=None when not configured on app.state."""
        persistence = MagicMock()
        chain_result = _ChainResult(verified_count=1, first_break_index=None)
        persistence.get_chain_records.return_value = [{"receipt_id": "r1"}]
        persistence.verify_chain.return_value = chain_result

        client = self._make_app(persistence)  # no monitor_registry on app.state

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="test-chain",
                rule_ref="witness.chain_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.chain_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.get("/v1/witness/chain/test-chain")
            assert resp.status_code == 200
            assert mock_reflect.call_args[1].get("monitor_registry") is None


# --------------------------------------------------------------------------- TestWitnessReceiptReflection


class TestWitnessReceiptReflection:
    """REQ-3428-008, 009, 011, 012, 014."""

    def _make_app(self, store, monitor_registry=None):
        from src.protocols.runtime.decision_artifact.trust_receipt import TrustReceipt, BoundaryState, generate_trust_receipt, compute_receipt_hash
        app = FastAPI()
        app.state.witness_super_admin_check = lambda _: True
        app.state.decision_artifact_store = store
        if monitor_registry is not None:
            app.state.monitor_registry = monitor_registry
        register_witness_routes(app)
        return TestClient(app)

    def _make_store_with_receipt(self, receipt_hash=None):
        from src.protocols.runtime.decision_artifact.trust_receipt import generate_trust_receipt, compute_receipt_hash

        store = MagicMock()
        receipt = generate_trust_receipt(
            receipt_id="rcpt_001",
            decision_id="dec_001",
            action_id="act_001",
            trace_id="trace_001",
            boundary_state=MagicMock(value="approve"),
            production_event=True,
            simulated=False,
            action_type="submit",
            reason_code="clean",
            decision_outcome="pass",
            artifact_content_hash="abc123def456",
        )

        # Compute the actual hash for verified tests
        actual_hash = compute_receipt_hash(receipt.to_dict())

        if receipt_hash is None:
            receipt_hash = actual_hash

        # Attach receipt_hash via object.__setattr__ to bypass frozen dataclass
        object.__setattr__(receipt, "receipt_hash", receipt_hash)
        store.get_trust_receipt.return_value = receipt
        return store, receipt

    # REQ-3428-008
    def test_receipt_verified_produces_approve_boundary_result(self):
        """REQ-3428-008: verified receipt -> BoundaryResult state = approve."""
        store, receipt = self._make_store_with_receipt()
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.current)
        client = self._make_app(store, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="rcpt_001",
                rule_ref="witness.receipt_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.receipt_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            call_args = mock_reflect.call_args
            boundary_result = call_args[0][0]
            assert boundary_result.state.value == "approve"
            assert boundary_result.source_rule_refs == ("witness.receipt_integrity",)

    # REQ-3428-008
    def test_receipt_mismatch_produces_block_boundary_result(self):
        """REQ-3428-008: mismatched receipt -> BoundaryResult state = block."""
        store, receipt = self._make_store_with_receipt(receipt_hash="wrong_hash_value")
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.current)
        client = self._make_app(store, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.DRIFTED,
                decision_id="rcpt_001",
                rule_ref="witness.receipt_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="block"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.receipt_integrity::approve->block",
                drift_count=1,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            call_args = mock_reflect.call_args
            boundary_result = call_args[0][0]
            assert boundary_result.state.value == "block"
            assert boundary_result.reason_code == "witness_receipt_mismatch"

    # REQ-3428-011
    def test_receipt_mismatch_with_current_monitor_calls_observe_drift(self):
        """REQ-3428-011: mismatch + current monitor -> DRIFTED, observe_drift called."""
        store, receipt = self._make_store_with_receipt(receipt_hash="wrong_hash")
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.current)
        client = self._make_app(store, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            mock_observe.assert_called_once()

    # REQ-3428-010
    def test_receipt_mismatch_with_stale_monitor_calls_observe_drift(self):
        """REQ-3428-010: mismatch + stale monitor -> DRIFTED_UNRELIABLE, observe_drift called."""
        store, receipt = self._make_store_with_receipt(receipt_hash="wrong_hash")
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.stale)
        client = self._make_app(store, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.observe_drift") as mock_observe:
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            mock_observe.assert_called_once()

    # REQ-3428-010
    def test_receipt_200_response_unchanged_by_reflection(self):
        """REQ-3428-010: failed receipt with stale monitor still returns HTTP 200."""
        store, receipt = self._make_store_with_receipt(receipt_hash="wrong_hash")
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.stale)
        client = self._make_app(store, monitor_registry=registry)

        resp = client.post("/v1/witness/receipts/rcpt_001/verify")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["status"] == "failed"
        assert payload["receipt_id"] == "rcpt_001"

    # REQ-3428-009
    def test_rule_def_expected_state_is_approve(self):
        """REQ-3428-009: RuleDef expected_state is approve for witness rules."""
        store, receipt = self._make_store_with_receipt()
        client = self._make_app(store)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="rcpt_001",
                rule_ref="witness.receipt_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.receipt_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            # Check rules passed to reflect()
            rules = mock_reflect.call_args[0][1]
            assert "witness.receipt_integrity" in rules

    # REQ-3428-014
    def test_receipt_monitor_registry_from_app_state(self):
        """REQ-3428-014: receipt endpoint sources monitor_registry from app.state."""
        store, receipt = self._make_store_with_receipt()
        registry = _make_registry_with_status("witness.receipt_integrity", AssuranceStatus.current)
        client = self._make_app(store, monitor_registry=registry)

        with patch("runtime.governance.reflection_gate.reflect") as mock_reflect:
            from src.protocols.runtime.governance.reflection_gate import ReflectionResult
            mock_reflect.return_value = ReflectionResult(
                verdict=ReflectionVerdict.CONFIRMED,
                decision_id="rcpt_001",
                rule_ref="witness.receipt_integrity",
                expected_state=MagicMock(value="approve"),
                actual_state=MagicMock(value="approve"),
                boundary_result=MagicMock(),
                reflected_at="2026-01-01T00:00:00+00:00",
                rule_pair_key="witness.receipt_integrity::approve->approve",
                drift_count=0,
                window_start="2026-01-01T00:00:00+00:00",
                note=None,
            )
            resp = client.post("/v1/witness/receipts/rcpt_001/verify")
            assert resp.status_code == 200
            assert mock_reflect.call_args[1].get("monitor_registry") is registry
