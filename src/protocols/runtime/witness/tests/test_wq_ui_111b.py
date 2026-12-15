"""Tests for WQ-UI-111b: Witness receipt list + verify endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from src.protocols.runtime.witness.rest_api import (
    register_witness_routes,
    ERR_WITNESS_NOT_AUTHORIZED,
    ERR_WITNESS_PERSISTENCE_UNAVAILABLE,
    ERR_RECEIPT_NOT_FOUND,
)
from src.protocols.runtime.decision_artifact.trust_receipt import (
    TrustReceipt,
    BoundaryState,
    generate_trust_receipt,
    compute_receipt_hash,
)


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_receipt(**kwargs):
    """Factory for TrustReceipt — frozen dataclass."""
    defaults = {
        "receipt_id": "rcpt_001",
        "decision_id": "dec_001",
        "action_id": "act_001",
        "trace_id": "trace_001",
        "boundary_state": BoundaryState.approve,
        "production_event": True,
        "simulated": False,
        "action_type": "submit",
        "reason_code": "clean",
        "decision_outcome": "pass",
        "artifact_content_hash": "abc123def456",
    }
    defaults.update(kwargs)
    return generate_trust_receipt(**defaults)


class _ReceiptWrapper:
    """Wraps a TrustReceipt and lets tests override specific dict entries."""

    def __init__(self, receipt: TrustReceipt, **overrides):
        object.__setattr__(self, "_receipt", receipt)
        object.__setattr__(self, "_overrides", overrides)

    def __getattr__(self, name: str):
        if name == "_receipt":
            return object.__getattribute__(self, "_receipt")
        if name == "_overrides":
            return object.__getattribute__(self, "_overrides")
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._receipt, name)

    def to_dict(self) -> dict:
        d = self._receipt.to_dict()
        d.update(self._overrides)
        return d

    @property
    def receipt_hash(self):
        return self._overrides.get("receipt_hash", self._receipt.receipt_hash)


# ── List endpoint tests ───────────────────────────────────────────────────────


class TestListWitnessReceipts:
    """GET /v1/witness/receipts"""

    def _make_app(self, store):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = store
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        return app

    def test_returns_receipts_as_list(self):
        store = MagicMock()
        r1 = _make_receipt(receipt_id="rcpt_001")
        r2 = _make_receipt(receipt_id="rcpt_002")
        store.list_trust_receipts.return_value = [r1, r2]
        client = TestClient(self._make_app(store))
        res = client.get("/v1/witness/receipts")
        assert res.status_code == 200
        data = res.json()
        assert "receipts" in data
        ids = [r["receipt_id"] for r in data["receipts"]]
        assert "rcpt_001" in ids
        assert "rcpt_002" in ids

    def test_filters_by_time_window(self):
        store = MagicMock()
        r1 = _make_receipt(receipt_id="rcpt_old")
        r2 = _make_receipt(receipt_id="rcpt_new")
        # Time-relative fixtures: the handler computes cutoff =
        # datetime.now(timezone.utc) - timedelta(...) (rest_api.py:237), so the
        # record dates must be relative to real now, not a frozen calendar date.
        from datetime import datetime, timedelta, timezone

        def _iso(dt):
            return dt.isoformat().replace("+00:00", "Z")

        now = datetime.now(timezone.utc)
        # rcpt_old is 30d ago (outside a 7d window); rcpt_new is 3d ago (inside).
        w1 = _ReceiptWrapper(r1, generated_at=_iso(now - timedelta(days=30)))
        w2 = _ReceiptWrapper(r2, generated_at=_iso(now - timedelta(days=3)))
        store.list_trust_receipts.return_value = [w1, w2]
        client = TestClient(self._make_app(store))
        # 7d window: cutoff = now - 7d.
        # rcpt_old (now-30d) is outside, rcpt_new (now-3d) is inside.
        res = client.get("/v1/witness/receipts?time_window=7d")
        assert res.status_code == 200
        ids = [r["receipt_id"] for r in res.json()["receipts"]]
        assert "rcpt_new" in ids
        assert "rcpt_old" not in ids

    def test_filters_by_verification_status(self):
        store = MagicMock()
        r1 = _make_receipt(receipt_id="rcpt_001")
        r2 = _make_receipt(receipt_id="rcpt_002")
        store.list_trust_receipts.return_value = [r1, r2]
        client = TestClient(self._make_app(store))
        res = client.get("/v1/witness/receipts?verification_status=pending")
        assert res.status_code == 200
        assert all(r["verification_status"] == "pending" for r in res.json()["receipts"])

    def test_returns_503_when_store_unavailable(self):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = None
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        client = TestClient(app)
        res = client.get("/v1/witness/receipts")
        assert res.status_code == 503
        assert res.json()["error"] == ERR_WITNESS_PERSISTENCE_UNAVAILABLE

    def test_returns_403_when_not_super_admin(self):
        from fastapi import FastAPI
        app = FastAPI()
        store = MagicMock()
        store.list_trust_receipts.return_value = []
        app.state.decision_artifact_store = store
        app.state.witness_super_admin_check = lambda _: False
        register_witness_routes(app)
        client = TestClient(app)
        res = client.get("/v1/witness/receipts")
        assert res.status_code == 403
        assert res.json()["error"] == ERR_WITNESS_NOT_AUTHORIZED


# ── WQ-UNI-3561 REQ-3561-003: read-time derived rationale ────────────────────


class TestReceiptRowRationale:
    """List rows carry a derived rationale; stored receipts stay untouched."""

    def _make_app(self, store):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = store
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        return app

    def test_list_rows_carry_non_empty_rationale(self):
        store = MagicMock()
        store.list_trust_receipts.return_value = [
            _make_receipt(receipt_id="rcpt_appr", boundary_state=BoundaryState.approve),
            _make_receipt(
                receipt_id="rcpt_blk",
                boundary_state=BoundaryState.block,
                reason_code="consent_withdrawn",
                decision_outcome="denied",
            ),
        ]
        client = TestClient(self._make_app(store))
        res = client.get("/v1/witness/receipts")
        assert res.status_code == 200
        rows = {r["receipt_id"]: r for r in res.json()["receipts"]}
        assert rows["rcpt_appr"]["rationale"]
        assert "approved" in rows["rcpt_appr"]["rationale"]
        blocked = rows["rcpt_blk"]["rationale"]
        assert "blocked" in blocked
        assert "consent withdrawn" in blocked
        assert "You may contest this decision." in blocked

    def test_rationale_is_read_time_only_receipt_and_hash_untouched(self):
        receipt = _make_receipt(receipt_id="rcpt_hash", boundary_state=BoundaryState.block)
        stored_dict_before = receipt.to_dict()
        stored_hash_before = receipt.receipt_hash
        store = MagicMock()
        store.list_trust_receipts.return_value = [receipt]
        store.get_trust_receipt.return_value = receipt
        client = TestClient(self._make_app(store))

        res = client.get("/v1/witness/receipts")
        assert res.status_code == 200
        assert res.json()["receipts"][0]["rationale"]

        # Stored receipt dict and hash are byte-identical after serialization.
        assert receipt.to_dict() == stored_dict_before
        assert "rationale" not in receipt.to_dict()
        assert receipt.receipt_hash == stored_hash_before

        # Verify endpoint still passes on the same genuine receipt.
        verify = client.post("/v1/witness/receipts/rcpt_hash/verify")
        assert verify.status_code == 200
        assert verify.json()["status"] == "verified"


# ── Verify endpoint tests ─────────────────────────────────────────────────────


class TestVerifyWitnessReceipt:
    """POST /v1/witness/receipts/{receipt_id}/verify"""

    def _make_app(self, store):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = store
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        return app

    def test_returns_verified_for_genuine_receipt(self):
        receipt = _make_receipt(receipt_id="rcpt_genuine", decision_id="dec_genuine")
        # receipt_hash is already set correctly by generate_trust_receipt
        store = MagicMock()
        store.get_trust_receipt.return_value = receipt
        client = TestClient(self._make_app(store))
        res = client.post("/v1/witness/receipts/rcpt_genuine/verify")
        assert res.status_code == 200
        data = res.json()
        assert data["receipt_id"] == "rcpt_genuine"
        assert data["status"] == "verified"
        assert data["reason"] is None

    def test_returns_failed_for_tampered_receipt(self):
        receipt = _make_receipt(receipt_id="rcpt_tampered", decision_id="dec_tampered")
        # Tamper: override receipt_hash to something wrong
        fake = _ReceiptWrapper(receipt, receipt_hash="tampered_hash_value")
        store = MagicMock()
        store.get_trust_receipt.return_value = fake
        client = TestClient(self._make_app(store))
        res = client.post("/v1/witness/receipts/rcpt_tampered/verify")
        assert res.status_code == 200
        data = res.json()
        assert data["receipt_id"] == "rcpt_tampered"
        assert data["status"] == "failed"
        assert "mismatch" in data["reason"].lower()

    def test_returns_404_when_receipt_not_found(self):
        store = MagicMock()
        store.get_trust_receipt.return_value = None
        client = TestClient(self._make_app(store))
        res = client.post("/v1/witness/receipts/nonexistent/verify")
        assert res.status_code == 404
        assert res.json()["error"] == ERR_RECEIPT_NOT_FOUND

    def test_returns_503_when_store_unavailable(self):
        from fastapi import FastAPI
        app = FastAPI()
        app.state.decision_artifact_store = None
        app.state.witness_super_admin_check = lambda _: True
        register_witness_routes(app)
        client = TestClient(app)
        res = client.post("/v1/witness/receipts/rcpt_001/verify")
        assert res.status_code == 503
        assert res.json()["error"] == ERR_WITNESS_PERSISTENCE_UNAVAILABLE

    def test_returns_403_when_not_super_admin(self):
        from fastapi import FastAPI
        app = FastAPI()
        store = MagicMock()
        app.state.decision_artifact_store = store
        app.state.witness_super_admin_check = lambda _: False
        register_witness_routes(app)
        client = TestClient(app)
        res = client.post("/v1/witness/receipts/rcpt_001/verify")
        assert res.status_code == 403
        assert res.json()["error"] == ERR_WITNESS_NOT_AUTHORIZED