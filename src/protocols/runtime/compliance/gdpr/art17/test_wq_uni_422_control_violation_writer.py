"""
ControlViolationWriter wiring tests for GDPR Art 17 Engine — WQ-UNI-422.

Tests:
  - test_violation_path_refusal: refusal ground applies -> writer.write() called
  - test_compliant_path: no refusal grounds apply -> writer.write() not called
  - test_none_writer: writer=None -> no crash
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock
from datetime import datetime, timezone

from src.protocols.runtime.compliance.gdpr.art17.engine import Art17Engine
from src.protocols.runtime.compliance.gdpr.art17.schema import (
    ErasureRequestTrigger,
    RefusalGround,
    GroundEvaluationResult,
    StoreErasureStatus,
)


class TestArt17ControlViolationWriter:
    """WQ-UNI-422: Art17Engine control_violation_writer wiring."""

    # ---- Violation path: refusal grounds apply ----

    def test_violation_path_refusal(self):
        """Refusal ground applies -> writer.write() is called."""
        mock_writer = MagicMock()
        engine = Art17Engine(control_writer=mock_writer)

        # Use actor_ prefix to satisfy the actor store stub
        result = engine.submit_erasure_request(
            data_subject_id="actor_001",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            processing_activity_id="pa-001",
        )
        req_id = result.erasure_request.request_id

        # Evaluate: ground applies (freedom of expression)
        ground_evals = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=True,
                reason="Refusal ground applies",
            ),
        }

        result2 = engine.evaluate_refusal_grounds(req_id, ground_evals)

        # Refusal path should have been triggered
        assert result2.refusal_attestation is not None

        # writer.write() should have been called
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args[1]
        violation = call_kwargs["violation"]
        assert violation.control_id == "UCL-032"
        assert violation.violation_type == "gdpr_art17_erasure_violation"
        assert violation.actor_id == "actor_001"
        assert violation.rule_id == "art17-refusal-grounds"

    # ---- Compliant path: no refusal grounds apply ----

    def test_compliant_path(self):
        """No refusal grounds apply -> writer.write() is not called."""
        mock_writer = MagicMock()
        engine = Art17Engine(control_writer=mock_writer)

        result = engine.submit_erasure_request(
            data_subject_id="actor_002",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            processing_activity_id="pa-001",
        )
        req_id = result.erasure_request.request_id

        # Evaluate: no ground applies
        ground_evals = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=False,
                reason="Not applicable",
            ),
            RefusalGround.LEGAL_OBLIGATION: GroundEvaluationResult(
                ground=RefusalGround.LEGAL_OBLIGATION,
                applies=False,
                reason="Not applicable",
            ),
        }

        result2 = engine.evaluate_refusal_grounds(req_id, ground_evals)

        # Erasure path should be taken
        assert result2.refusal_attestation is None

        # writer.write() should not have been called
        mock_writer.write.assert_not_called()

    # ---- None writer ----

    def test_none_writer(self):
        """writer=None -> no crash."""
        engine = Art17Engine(control_writer=None)

        result = engine.submit_erasure_request(
            data_subject_id="actor_003",
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            processing_activity_id="pa-001",
        )
        req_id = result.erasure_request.request_id

        ground_evals = {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION,
                applies=True,
                reason="Refusal ground applies",
            ),
        }

        # Should not raise
        result2 = engine.evaluate_refusal_grounds(req_id, ground_evals)
        assert result2 is not None
        assert result2.refusal_attestation is not None


# ---------------------------------------------------------------------------
# WQ-ATTEST-12: Art17Engine coverage 63% -> >=90% — real erasure-lifecycle behavior.
# execute_erasure + update_store_status to completion, art5-breach path,
# accessors, properties, not-found errors.
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.gdpr.art5.events import StorageLimitationBreach  # noqa: E402


class TestArt17EngineAttest:
    def _submit_and_clear(self, engine, dsid="actor_x"):
        result = engine.submit_erasure_request(
            data_subject_id=dsid,
            trigger=ErasureRequestTrigger.DATA_SUBJECT_REQUEST,
            processing_activity_id="pa-001",
        )
        req_id = result.erasure_request.request_id
        engine.evaluate_refusal_grounds(req_id, {
            RefusalGround.FREEDOM_OF_EXPRESSION: GroundEvaluationResult(
                ground=RefusalGround.FREEDOM_OF_EXPRESSION, applies=False, reason="n/a"),
        })
        return req_id

    def test_full_erasure_workflow_to_attestation(self):
        engine = Art17Engine(control_writer=None)
        req_id = self._submit_and_clear(engine, "actor_w")
        # Execute across two stores
        exec_result = engine.execute_erasure(req_id, ["store-a", "store-b"])
        assert exec_result.erasure_request.phase is not None
        # Mark both erased -> completion attestation
        engine.update_store_status(req_id, "store-a", StoreErasureStatus.ERASED)
        final = engine.update_store_status(req_id, "store-b", StoreErasureStatus.ERASED)
        assert final.erasure_attestation is not None

    def test_submit_from_art5_breach(self):
        engine = Art17Engine(control_writer=None)
        breach = StorageLimitationBreach(
            processing_activity_id="pa-breach",
            retention_days=400,
            policy_limit_days=365,
            breach_detected_at="2026-06-15T00:00:00+00:00",
        )
        result = engine.submit_from_art5_breach(breach)
        assert result.erasure_request is not None
        assert result.erasure_request.triggered_by == ErasureRequestTrigger.ART5_STORAGE_BREACH

    def test_accessors_and_properties(self):
        engine = Art17Engine(control_writer=None)
        req_id = self._submit_and_clear(engine, "actor_a")
        assert engine.get_request(req_id) is not None
        assert engine.get_request("nope") is None
        assert any(r.request_id == req_id for r in engine.list_requests())
        assert engine.instrument_id == "gdpr-art17-v1"
        assert engine.instrument_version == "1.0"

    def test_execute_unknown_request_raises(self):
        engine = Art17Engine(control_writer=None)
        with pytest.raises(ValueError):
            engine.execute_erasure("missing", ["store-a"])

    def test_update_unknown_request_raises(self):
        engine = Art17Engine(control_writer=None)
        with pytest.raises(ValueError):
            engine.update_store_status("missing", "store-a", StoreErasureStatus.ERASED)

    def test_evaluate_unknown_request_raises(self):
        engine = Art17Engine(control_writer=None)
        with pytest.raises(ValueError):
            engine.evaluate_refusal_grounds("missing", {})
