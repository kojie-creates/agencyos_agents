"""
WQ-303: Legal Hold & Evidence Preservation Controls — QA test suite.

Tests the hold guards on DecisionArtifactStore.put() and InMemorySnapshotStore.put(),
the /api/legal-hold/apply and /api/legal-hold/status endpoints, and the
LegalHoldRegistry.find_hold_id() method added for WQ-303.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src.protocols.runtime.decision_artifact import InMemoryDecisionArtifactStore
from src.protocols.runtime.decision_artifact.schema import CanonicalDecisionArtifact
from src.protocols.runtime.retention import DataCategory, LegalHoldRegistry
from src.protocols.runtime.retention.schema import LegalHoldActiveError
from src.protocols.runtime.snapshot import InMemorySnapshotStore
from src.protocols.runtime.snapshot.schema import SnapshotKind, SystemStateSnapshot


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _event_log():
    """Return a mock event log that silently accepts append() calls."""
    return MagicMock()


# ---------------------------------------------------------------------------
# LegalHoldRegistry.find_hold_id — WQ-303
# ---------------------------------------------------------------------------


def test_find_hold_id_returns_hold_id():
    """find_hold_id() returns the hold_id of the first active hold covering the object."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-001", "dec-002"],
        held_by="legal-team",
        reason="Litigation hold",
    )
    result = registry.find_hold_id(DataCategory.decision_chain, "dec-001")
    assert result == hold.hold_id


def test_find_hold_id_returns_none_when_not_held():
    """find_hold_id() returns None when no active hold covers the object."""
    registry = LegalHoldRegistry(event_log=_event_log())
    result = registry.find_hold_id(DataCategory.snapshot, "snap-999")
    assert result is None


def test_find_hold_id_returns_none_after_release():
    """find_hold_id() returns None after the hold has been released."""
    registry = LegalHoldRegistry(event_log=_event_log())
    hold = registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-003"],
        held_by="legal",
        reason="Temporary hold",
    )
    registry.release_hold(hold.hold_id, released_by="legal")
    result = registry.find_hold_id(DataCategory.decision_chain, "dec-003")
    assert result is None


def test_find_hold_id_only_returns_for_matching_category():
    """find_hold_id() returns None if the category does not match, even if the object_id is held in another category."""
    registry = LegalHoldRegistry(event_log=_event_log())
    registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-004"],
        held_by="legal",
        reason="Hold in decision_chain",
    )
    # Same object_id but different category — should return None
    result = registry.find_hold_id(DataCategory.snapshot, "dec-004")
    assert result is None


# ---------------------------------------------------------------------------
# InMemoryDecisionArtifactStore — WQ-303 hold guard
# ---------------------------------------------------------------------------


def _make_artifact(decision_id: str) -> CanonicalDecisionArtifact:
    """Factory to create a minimal CanonicalDecisionArtifact for testing."""
    return CanonicalDecisionArtifact(
        decision_id=decision_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        input_hash="test_input_hash_" + decision_id,
        rule_set=(),
        trace_hash="test_trace_hash_" + decision_id,
        decision="pass",
        execution_metadata={},
        artifact_metadata={"generator": "WQ-303-test"},
        issuer_id="test-issuer",
        key_id="test-key",
        algorithm="Ed25519",
        signature="test-signature-" + decision_id,
    )


def test_store_put_raises_legal_hold_active_error_when_decision_id_on_hold():
    """put() raises LegalHoldActiveError when the decision_id is under a legal hold."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemoryDecisionArtifactStore(hold_registry=registry)

    hold = registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-hold-001"],
        held_by="compliance",
        reason="Legal hold for litigation",
    )

    artifact = _make_artifact("dec-hold-001")

    with pytest.raises(LegalHoldActiveError) as exc_info:
        store.put(artifact)

    assert exc_info.value.hold_id == hold.hold_id
    assert exc_info.value.object_id == "dec-hold-001"


def test_store_put_succeeds_when_decision_id_not_on_hold():
    """put() stores normally when the decision_id is not under a hold."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemoryDecisionArtifactStore(hold_registry=registry)

    artifact = _make_artifact("dec-free-001")
    store.put(artifact)

    retrieved = store.get("dec-free-001")
    assert retrieved is not None
    assert retrieved.decision_id == "dec-free-001"


def test_store_put_without_hold_registry_backward_compatible():
    """put() with hold_registry=None (default) stores normally — no guard applied."""
    store = InMemoryDecisionArtifactStore(hold_registry=None)

    artifact = _make_artifact("dec-no-registry-001")
    store.put(artifact)  # Must not raise

    retrieved = store.get("dec-no-registry-001")
    assert retrieved is not None


def test_store_put_on_existing_held_object_after_hold_released():
    """After a hold is released, put() succeeds for that decision_id."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemoryDecisionArtifactStore(hold_registry=registry)

    hold = registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-release-001"],
        held_by="legal",
        reason="Temporary hold",
    )

    artifact = _make_artifact("dec-release-001")
    with pytest.raises(LegalHoldActiveError):
        store.put(artifact)

    registry.release_hold(hold.hold_id, released_by="legal")

    # Now succeeds
    store.put(artifact)
    assert store.get("dec-release-001") is not None


def test_store_put_raises_for_held_object_not_others():
    """If a hold covers multiple object_ids, only the held ones are blocked."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemoryDecisionArtifactStore(hold_registry=registry)

    registry.place_hold(
        category=DataCategory.decision_chain,
        object_ids=["dec-batch-001", "dec-batch-002", "dec-batch-003"],
        held_by="legal",
        reason="Batch hold",
    )

    # Held object — must raise
    with pytest.raises(LegalHoldActiveError):
        store.put(_make_artifact("dec-batch-001"))

    # Non-held object — must succeed
    store.put(_make_artifact("dec-other-001"))
    assert store.get("dec-other-001") is not None


# ---------------------------------------------------------------------------
# InMemorySnapshotStore — WQ-303 hold guard
# ---------------------------------------------------------------------------


def _make_snapshot(snapshot_id: str, decision_id: str | None = None) -> SystemStateSnapshot:
    """Factory to create a minimal SystemStateSnapshot for testing."""
    from src.protocols.runtime.snapshot.schema import RuleVersionEntry
    return SystemStateSnapshot(
        snapshot_id=snapshot_id,
        kind=SnapshotKind.decision_point,
        captured_at=datetime.now(timezone.utc).isoformat(),
        decision_id=decision_id,
        rule_versions=(RuleVersionEntry(rule_id="GOV-R001", version="1.0"),),
        policy_versions={},
        environment_metadata={},
    )


def test_snapshot_store_put_raises_legal_hold_active_error_when_snapshot_id_on_hold():
    """put() raises LegalHoldActiveError when the snapshot_id is under a legal hold."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemorySnapshotStore(hold_registry=registry)

    registry.place_hold(
        category=DataCategory.snapshot,
        object_ids=["snap-hold-001"],
        held_by="compliance",
        reason="Snapshot hold for audit",
    )

    snapshot = _make_snapshot("snap-hold-001")

    with pytest.raises(LegalHoldActiveError) as exc_info:
        store.put(snapshot)

    assert exc_info.value.object_id == "snap-hold-001"


def test_snapshot_store_put_succeeds_when_snapshot_id_not_on_hold():
    """put() stores normally when the snapshot_id is not under a hold."""
    registry = LegalHoldRegistry(event_log=_event_log())
    store = InMemorySnapshotStore(hold_registry=registry)

    snapshot = _make_snapshot("snap-free-001")
    store.put(snapshot)

    retrieved = store.get("snap-free-001")
    assert retrieved is not None
    assert retrieved.snapshot_id == "snap-free-001"


def test_snapshot_store_put_without_hold_registry_backward_compatible():
    """put() with hold_registry=None (default) stores normally — no guard applied."""
    store = InMemorySnapshotStore(hold_registry=None)

    snapshot = _make_snapshot("snap-no-registry-001")
    store.put(snapshot)  # Must not raise

    retrieved = store.get("snap-no-registry-001")
    assert retrieved is not None


# ---------------------------------------------------------------------------
# API endpoint tests — WQ-303
# ---------------------------------------------------------------------------

import os
os.environ["INNERLIGHT_API_TOKEN"] = "test-token-303"


def _build_app():
    """Build FastAPI app for testing."""
    from tools.mcp.server.main import app
    return app


def test_api_legal_hold_apply_401_without_token():
    """POST /api/legal-hold/apply returns 401 without a bearer token."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = ""
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.post(
            "/api/legal-hold/apply",
            json={"category": "decision_chain", "object_ids": ["x"], "held_by": "legal", "reason": "test"},
        )
        assert response.status_code == 401
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_apply_400_on_empty_object_ids():
    """POST /api/legal-hold/apply returns 400 when object_ids is empty."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.post(
            "/api/legal-hold/apply",
            json={"category": "decision_chain", "object_ids": [], "held_by": "legal", "reason": "test"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 400
        assert "object_ids" in response.json().get("detail", "").lower()
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_apply_400_on_empty_held_by():
    """POST /api/legal-hold/apply returns 400 when held_by is empty."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.post(
            "/api/legal-hold/apply",
            json={"category": "decision_chain", "object_ids": ["x"], "held_by": "", "reason": "test"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 400
        assert "held_by" in response.json().get("detail", "").lower()
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_apply_400_on_unknown_category():
    """POST /api/legal-hold/apply returns 400 when category is not a valid DataCategory."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.post(
            "/api/legal-hold/apply",
            json={"category": "not_a_real_category", "object_ids": ["x"], "held_by": "legal", "reason": "test"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 400
        assert "category" in response.json().get("detail", "").lower()
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_apply_200_returns_legal_hold():
    """POST /api/legal-hold/apply returns 200 with a valid LegalHold.to_dict()."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.post(
            "/api/legal-hold/apply",
            json={
                "category": "decision_chain",
                "object_ids": ["api-dec-001"],
                "held_by": "qa-tester",
                "reason": "QA test hold",
            },
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "hold" in data
        hold = data["hold"]
        assert hold["category"] == "decision_chain"
        assert hold["object_ids"] == ["api-dec-001"]
        assert hold["held_by"] == "qa-tester"
        assert hold["reason"] == "QA test hold"
        assert hold["released_at"] is None
        assert "hold_id" in hold
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_status_401_without_token():
    """GET /api/legal-hold/status returns 401 without a bearer token."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = ""
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.get(
            "/api/legal-hold/status",
            params={"category": "decision_chain", "object_id": "x"},
        )
        assert response.status_code == 401
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_status_400_on_unknown_category():
    """GET /api/legal-hold/status returns 400 when category is unknown."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.get(
            "/api/legal-hold/status",
            params={"category": "invalid_cat", "object_id": "x"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 400
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_status_200_on_hold_false_for_unheld_object():
    """GET /api/legal-hold/status returns on_hold=false for an object with no hold."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)
        response = client.get(
            "/api/legal-hold/status",
            params={"category": "decision_chain", "object_id": "never-held-001"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["on_hold"] is False
        assert data["hold_id"] is None
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token


def test_api_legal_hold_status_200_on_hold_true_after_apply():
    """After POST /api/legal-hold/apply, GET /api/legal-hold/status returns on_hold=true with the hold_id."""
    import tools.mcp.server.main as _main
    original_token = _main._INNERLIGHT_API_TOKEN
    _main._INNERLIGHT_API_TOKEN = "test-token-303"
    try:
        client = TestClient(_build_app(), raise_server_exceptions=False)

        # Apply a hold
        apply_resp = client.post(
            "/api/legal-hold/apply",
            json={
                "category": "snapshot",
                "object_ids": ["status-snap-001"],
                "held_by": "qa-tester",
                "reason": "QA status test",
            },
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert apply_resp.status_code == 200
        hold_id = apply_resp.json()["hold"]["hold_id"]

        # Check status
        status_resp = client.get(
            "/api/legal-hold/status",
            params={"category": "snapshot", "object_id": "status-snap-001"},
            headers={"Authorization": "Bearer test-token-303"},
        )
        assert status_resp.status_code == 200
        data = status_resp.json()
        assert data["on_hold"] is True
        assert data["hold_id"] == hold_id
    finally:
        _main._INNERLIGHT_API_TOKEN = original_token

