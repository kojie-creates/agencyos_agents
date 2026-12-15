"""
Test suite for WQ-269 — Multi-Actor Decision Attribution.

Covers:
  - ActorAttribution schema validation
  - AttributionRecord construction and serialization
  - AttributionWriter.write (success + failure paths)
  - AttributionWriter.write_actors convenience method
  - AttributionWriter.get_attribution retrieval
  - Fire-and-forget: no exceptions re-raised on log failure
  - GET /api/attribution/{decision_id} endpoint (via TestClient)
"""

from __future__ import annotations

import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Package imports
# ---------------------------------------------------------------------------

from src.protocols.runtime.attribution.schema import (
    ACTOR_TYPES,
    ACTOR_TYPE_HUMAN,
    ACTOR_TYPE_MODEL,
    ACTOR_TYPE_SYSTEM,
    ActorAttribution,
    AttributionRecord,
)
from src.protocols.runtime.attribution.writer import AttributionWriter
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _tmp_log() -> ImmutableEventLog:
    """Return a fresh ImmutableEventLog backed by a temp file."""
    tmp = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
    tmp.close()
    return ImmutableEventLog(tmp.name)


def _make_actor(
    actor_id: str = "agent-1",
    actor_type: str = ACTOR_TYPE_MODEL,
    role: str = "evaluator",
    confidence: float | None = 0.9,
) -> ActorAttribution:
    return ActorAttribution(
        actor_id=actor_id,
        actor_type=actor_type,
        role=role,
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# ActorAttribution — schema tests
# ---------------------------------------------------------------------------


def test_actor_attribution_valid_human():
    a = ActorAttribution(actor_id="user-123", actor_type=ACTOR_TYPE_HUMAN, role="approver")
    assert a.actor_id == "user-123"
    assert a.actor_type == "human"
    assert a.role == "approver"
    assert a.confidence is None


def test_actor_attribution_valid_model():
    a = ActorAttribution(actor_id="gpt-4o", actor_type=ACTOR_TYPE_MODEL, role="generator", confidence=0.95)
    assert a.actor_type == "model"
    assert a.confidence == 0.95


def test_actor_attribution_valid_system():
    a = ActorAttribution(actor_id="rule-engine", actor_type=ACTOR_TYPE_SYSTEM, role="trigger")
    assert a.actor_type == "system"


def test_actor_attribution_invalid_type_raises():
    with pytest.raises(ValueError, match="actor_type"):
        ActorAttribution(actor_id="x", actor_type="robot", role="foo")


def test_actor_attribution_confidence_out_of_range_raises():
    with pytest.raises(ValueError, match="confidence"):
        ActorAttribution(actor_id="x", actor_type=ACTOR_TYPE_MODEL, role="foo", confidence=1.5)


def test_actor_attribution_confidence_negative_raises():
    with pytest.raises(ValueError, match="confidence"):
        ActorAttribution(actor_id="x", actor_type=ACTOR_TYPE_MODEL, role="foo", confidence=-0.1)


def test_actor_attribution_confidence_zero_is_valid():
    a = ActorAttribution(actor_id="x", actor_type=ACTOR_TYPE_SYSTEM, role="foo", confidence=0.0)
    assert a.confidence == 0.0


def test_actor_attribution_confidence_one_is_valid():
    a = ActorAttribution(actor_id="x", actor_type=ACTOR_TYPE_SYSTEM, role="foo", confidence=1.0)
    assert a.confidence == 1.0


def test_actor_types_constant():
    assert ACTOR_TYPES == {"human", "model", "system"}


# ---------------------------------------------------------------------------
# AttributionRecord — construction and serialization
# ---------------------------------------------------------------------------


def test_attribution_record_create_defaults_recorded_at():
    actors = [_make_actor()]
    rec = AttributionRecord.create(decision_id="dec-1", actors=actors)
    assert rec.decision_id == "dec-1"
    assert len(rec.actors) == 1
    assert isinstance(rec.recorded_at, datetime)


def test_attribution_record_create_custom_recorded_at():
    ts = datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    rec = AttributionRecord.create(decision_id="dec-2", actors=[], recorded_at=ts)
    assert rec.recorded_at == ts


def test_attribution_record_to_dict():
    actors = [
        ActorAttribution(actor_id="user-1", actor_type=ACTOR_TYPE_HUMAN, role="approver"),
        ActorAttribution(actor_id="model-1", actor_type=ACTOR_TYPE_MODEL, role="generator", confidence=0.8),
    ]
    rec = AttributionRecord.create(decision_id="dec-3", actors=actors)
    d = rec.to_dict()
    assert d["decision_id"] == "dec-3"
    assert len(d["actors"]) == 2
    assert d["actors"][0]["actor_id"] == "user-1"
    assert d["actors"][1]["confidence"] == 0.8
    assert "recorded_at" in d


def test_attribution_record_from_dict_roundtrip():
    actors = [_make_actor(actor_id="sys-1", actor_type=ACTOR_TYPE_SYSTEM, role="trigger")]
    rec = AttributionRecord.create(decision_id="dec-4", actors=actors)
    d = rec.to_dict()
    rec2 = AttributionRecord.from_dict(d)
    assert rec2.decision_id == rec.decision_id
    assert len(rec2.actors) == 1
    assert rec2.actors[0].actor_id == "sys-1"
    assert rec2.actors[0].actor_type == ACTOR_TYPE_SYSTEM


def test_attribution_record_empty_actors():
    rec = AttributionRecord.create(decision_id="dec-empty", actors=[])
    assert rec.actors == ()
    d = rec.to_dict()
    assert d["actors"] == []


# ---------------------------------------------------------------------------
# AttributionWriter — write path
# ---------------------------------------------------------------------------


def test_writer_write_returns_event_id():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    record = AttributionRecord.create("dec-w1", [_make_actor()])
    event_id = writer.write(record)
    assert event_id is not None
    assert isinstance(event_id, str)


def test_writer_write_actors_convenience():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    actors = [
        ActorAttribution(actor_id="human-1", actor_type=ACTOR_TYPE_HUMAN, role="reviewer"),
        ActorAttribution(actor_id="model-1", actor_type=ACTOR_TYPE_MODEL, role="assistant"),
    ]
    event_id = writer.write_actors("dec-w2", actors)
    assert event_id is not None


def test_writer_write_persisted_to_log():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    record = AttributionRecord.create("dec-persist", [_make_actor(actor_id="agent-x")])
    writer.write(record)
    events = log.get_events(trace_id="dec-persist")
    assert len(events) == 1
    assert events[0].event_type == "actor_attribution"
    assert events[0].payload["decision_id"] == "dec-persist"


def test_writer_fire_and_forget_no_exception_on_broken_log():
    """Write to a broken log must not raise."""
    broken_log = MagicMock(spec=ImmutableEventLog)
    broken_log.append_event.side_effect = RuntimeError("disk full")
    writer = AttributionWriter(event_log=broken_log)
    record = AttributionRecord.create("dec-fail", [_make_actor()])
    result = writer.write(record)  # must not raise
    assert result is None


def test_writer_write_actors_fire_and_forget():
    """write_actors on broken log must not raise."""
    broken_log = MagicMock(spec=ImmutableEventLog)
    broken_log.append_event.side_effect = OSError("no space")
    writer = AttributionWriter(event_log=broken_log)
    result = writer.write_actors("dec-fail2", [_make_actor()])
    assert result is None


# ---------------------------------------------------------------------------
# AttributionWriter — get_attribution retrieval
# ---------------------------------------------------------------------------


def test_writer_get_attribution_returns_record():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    actors = [ActorAttribution(actor_id="u1", actor_type=ACTOR_TYPE_HUMAN, role="admin")]
    writer.write_actors("dec-get1", actors)
    retrieved = writer.get_attribution("dec-get1")
    assert retrieved is not None
    assert retrieved.decision_id == "dec-get1"
    assert len(retrieved.actors) == 1
    assert retrieved.actors[0].actor_id == "u1"


def test_writer_get_attribution_missing_returns_none():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    result = writer.get_attribution("nonexistent-decision")
    assert result is None


def test_writer_get_attribution_fire_and_forget_on_broken_log():
    """get_attribution on broken log must not raise."""
    broken_log = MagicMock(spec=ImmutableEventLog)
    broken_log.get_events.side_effect = RuntimeError("read error")
    writer = AttributionWriter(event_log=broken_log)
    result = writer.get_attribution("dec-broken")
    assert result is None


def test_writer_multiple_actors_preserved():
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    actors = [
        ActorAttribution(actor_id="a1", actor_type=ACTOR_TYPE_HUMAN, role="initiator"),
        ActorAttribution(actor_id="a2", actor_type=ACTOR_TYPE_MODEL, role="planner", confidence=0.75),
        ActorAttribution(actor_id="a3", actor_type=ACTOR_TYPE_SYSTEM, role="enforcer"),
    ]
    writer.write_actors("dec-multi", actors)
    retrieved = writer.get_attribution("dec-multi")
    assert retrieved is not None
    assert len(retrieved.actors) == 3
    ids = [a.actor_id for a in retrieved.actors]
    assert "a1" in ids
    assert "a2" in ids
    assert "a3" in ids


# ---------------------------------------------------------------------------
# Package __init__ exports
# ---------------------------------------------------------------------------


def test_package_exports():
    from src.protocols.runtime.attribution import ActorAttribution, AttributionRecord, AttributionWriter
    assert ActorAttribution is not None
    assert AttributionRecord is not None
    assert AttributionWriter is not None


# ---------------------------------------------------------------------------
# GET /api/attribution/{decision_id} — endpoint tests (WQ-269)
# ---------------------------------------------------------------------------


def _make_test_client(writer_override: AttributionWriter):
    """
    Build a FastAPI TestClient with the attribution writer patched in.
    Patches both the module-level _ATTRIBUTION_WRITER and the env token.
    """
    import os
    from unittest.mock import patch as _patch
    from fastapi.testclient import TestClient
    import tools.mcp.server.main as _main

    token = "test-token-wq269"
    with _patch.dict(os.environ, {"INNERLIGHT_API_TOKEN": token}):
        # Re-evaluate the module-level token variable
        _main._INNERLIGHT_API_TOKEN = token
        _main._ATTRIBUTION_WRITER = writer_override
        client = TestClient(_main.app, raise_server_exceptions=False)
        return client, token


def test_endpoint_returns_200_with_record():
    """200 + correct JSON body when attribution exists."""
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    did = f"dec-ep-{uuid.uuid4()}"
    actors = [
        ActorAttribution(actor_id="u1", actor_type=ACTOR_TYPE_HUMAN, role="approver"),
        ActorAttribution(actor_id="m1", actor_type=ACTOR_TYPE_MODEL, role="generator", confidence=0.85),
    ]
    writer.write_actors(did, actors)

    client, token = _make_test_client(writer)
    resp = client.get(
        f"/api/attribution/{did}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["decision_id"] == did
    assert len(body["actors"]) == 2
    actor_ids = [a["actor_id"] for a in body["actors"]]
    assert "u1" in actor_ids
    assert "m1" in actor_ids


def test_endpoint_actors_include_role_field():
    """Every actor in the 200 response carries a 'role' field (success criterion)."""
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    did = f"dec-ep-role-{uuid.uuid4()}"
    actors = [
        ActorAttribution(actor_id="s1", actor_type=ACTOR_TYPE_SYSTEM, role="enforcer"),
    ]
    writer.write_actors(did, actors)

    client, token = _make_test_client(writer)
    resp = client.get(
        f"/api/attribution/{did}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    for actor in resp.json()["actors"]:
        assert "role" in actor
        assert actor["role"]  # non-empty


def test_endpoint_actors_include_actor_type_field():
    """Every actor in the 200 response carries an 'actor_type' field (success criterion)."""
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)
    did = f"dec-ep-type-{uuid.uuid4()}"
    actors = [
        ActorAttribution(actor_id="h1", actor_type=ACTOR_TYPE_HUMAN, role="reviewer"),
        ActorAttribution(actor_id="s1", actor_type=ACTOR_TYPE_SYSTEM, role="trigger"),
    ]
    writer.write_actors(did, actors)

    client, token = _make_test_client(writer)
    resp = client.get(
        f"/api/attribution/{did}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    for actor in resp.json()["actors"]:
        assert "actor_type" in actor
        assert actor["actor_type"] in {"human", "model", "system"}


def test_endpoint_returns_404_for_missing_decision():
    """404 when no attribution record exists for the decision_id."""
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)

    client, token = _make_test_client(writer)
    resp = client.get(
        "/api/attribution/does-not-exist-xyz",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


def test_endpoint_returns_401_without_token():
    """401 when Authorization header is missing."""
    log = _tmp_log()
    writer = AttributionWriter(event_log=log)

    client, token = _make_test_client(writer)
    resp = client.get("/api/attribution/any-id")
    assert resp.status_code == 401
