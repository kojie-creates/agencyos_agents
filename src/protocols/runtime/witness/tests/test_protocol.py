"""Tests for runtime.witness.protocol — wire framing, encoding, parsing."""

from __future__ import annotations

import io
import json
import socket
import struct
from typing import Any

import pytest

from src.protocols.runtime.witness import protocol as P


# --------------------------------------------------------------------------- #
# encode / decode round-trip
# --------------------------------------------------------------------------- #


def test_encode_decode_roundtrip():
    payload = {
        "protocol_version": "1",
        "kind": "observation_request",
        "correlation_id": "abc",
        "velocity_class": "SUB_SECOND",
        "timeout_ms": 100,
        "auth_token": None,
    }
    frame = P.encode_frame(payload)
    assert len(frame) >= P.LENGTH_PREFIX_BYTES
    (length,) = struct.unpack(">I", frame[:4])
    assert length == len(frame) - 4
    decoded = P.decode_frame(frame[4:])
    assert decoded == payload


def test_encode_frame_too_large_raises():
    big = {"x": "A" * (P.MAX_FRAME_BYTES + 10)}
    with pytest.raises(P.FrameTooLargeError):
        P.encode_frame(big)


def test_decode_frame_invalid_utf8():
    with pytest.raises(P.MalformedFrameError):
        P.decode_frame(b"\xff\xff\xff")


def test_decode_frame_invalid_json():
    with pytest.raises(P.MalformedFrameError):
        P.decode_frame(b"not-json")


def test_decode_frame_non_object():
    with pytest.raises(P.MalformedFrameError):
        P.decode_frame(b'["array","not","object"]')


# --------------------------------------------------------------------------- #
# read_frame / write_frame on a socket pair
# --------------------------------------------------------------------------- #


def _socket_pair() -> tuple[socket.socket, socket.socket]:
    a, b = socket.socketpair() if hasattr(socket, "socketpair") else _tcp_loopback_pair()
    return a, b


def _tcp_loopback_pair() -> tuple[socket.socket, socket.socket]:  # pragma: no cover -- exercised on Windows
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()
    a = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    a.connect((host, port))
    b, _ = listener.accept()
    listener.close()
    return a, b


def test_write_and_read_frame_socket_roundtrip():
    a, b = _socket_pair()
    try:
        payload = {"protocol_version": "1", "kind": "ping", "correlation_id": "x"}
        P.write_frame(a, payload)
        a.shutdown(socket.SHUT_WR)
        got = P.read_frame(b)
        assert got == payload
    finally:
        a.close()
        b.close()


def test_read_frame_eof_mid_prefix_raises():
    a, b = _socket_pair()
    try:
        a.sendall(b"\x00\x00")  # only 2 of 4 bytes
        a.close()
        with pytest.raises(P.ConnectionClosedError):
            P.read_frame(b)
    finally:
        b.close()


def test_read_frame_eof_mid_body_raises():
    a, b = _socket_pair()
    try:
        # advertise 100 bytes then send only 5
        a.sendall(struct.pack(">I", 100) + b"hello")
        a.close()
        with pytest.raises(P.ConnectionClosedError):
            P.read_frame(b)
    finally:
        b.close()


def test_read_frame_too_large_raises():
    a, b = _socket_pair()
    try:
        a.sendall(struct.pack(">I", P.MAX_FRAME_BYTES + 1))
        a.close()
        with pytest.raises(P.FrameTooLargeError):
            P.read_frame(b)
    finally:
        b.close()


def test_read_frame_malformed_body_raises():
    a, b = _socket_pair()
    try:
        body = b"not-json"
        a.sendall(struct.pack(">I", len(body)) + body)
        a.close()
        with pytest.raises(P.MalformedFrameError):
            P.read_frame(b)
    finally:
        b.close()


# --------------------------------------------------------------------------- #
# validate_protocol_version
# --------------------------------------------------------------------------- #


def test_validate_protocol_version_pass():
    P.validate_protocol_version({"protocol_version": P.PROTOCOL_VERSION})


@pytest.mark.parametrize("pv", ["2", "0", None, "v1"])
def test_validate_protocol_version_mismatch(pv):
    with pytest.raises(P.VersionMismatchError):
        P.validate_protocol_version({"protocol_version": pv})


# --------------------------------------------------------------------------- #
# parse_observation_request
# --------------------------------------------------------------------------- #


def _good_obs_req() -> dict[str, Any]:
    return {
        "protocol_version": "1",
        "kind": P.KIND_OBSERVATION_REQUEST,
        "correlation_id": "cid-1",
        "velocity_class": P.VELOCITY_HUMAN_READABLE,
        "timeout_ms": 5000,
        "auth_token": None,
    }


def test_parse_observation_request_ok():
    req = P.parse_observation_request(_good_obs_req())
    assert req.correlation_id == "cid-1"
    assert req.velocity_class == "HUMAN_READABLE"
    assert req.timeout_ms == 5000
    assert req.auth_token is None


def test_parse_observation_request_with_token():
    f = _good_obs_req()
    f["auth_token"] = "abc123"
    req = P.parse_observation_request(f)
    assert req.auth_token == "abc123"


@pytest.mark.parametrize("missing", ["kind", "correlation_id", "velocity_class", "timeout_ms"])
def test_parse_observation_request_missing_field(missing):
    f = _good_obs_req()
    f.pop(missing)
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_wrong_kind():
    f = _good_obs_req()
    f["kind"] = "ping"
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_bad_correlation_id():
    f = _good_obs_req()
    f["correlation_id"] = ""
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_correlation_id_wrong_type():
    f = _good_obs_req()
    f["correlation_id"] = 123
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_unknown_velocity_class():
    f = _good_obs_req()
    f["velocity_class"] = "WARP"
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_bad_timeout_negative():
    f = _good_obs_req()
    f["timeout_ms"] = -1
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_bad_timeout_type():
    f = _good_obs_req()
    f["timeout_ms"] = "5000"
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


def test_parse_observation_request_bad_auth_token_type():
    f = _good_obs_req()
    f["auth_token"] = 42
    with pytest.raises(P.MalformedFrameError):
        P.parse_observation_request(f)


# --------------------------------------------------------------------------- #
# parse_ping_request
# --------------------------------------------------------------------------- #


def test_parse_ping_request_ok():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": "p", "auth_token": None}
    req = P.parse_ping_request(f)
    assert req.correlation_id == "p"
    assert req.auth_token is None


def test_parse_ping_request_with_token():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": "p", "auth_token": "tok"}
    req = P.parse_ping_request(f)
    assert req.auth_token == "tok"


def test_parse_ping_request_missing_kind():
    f = {"protocol_version": "1", "correlation_id": "p"}
    with pytest.raises(P.MalformedFrameError):
        P.parse_ping_request(f)


def test_parse_ping_request_wrong_kind():
    f = {"protocol_version": "1", "kind": "observation_request", "correlation_id": "p"}
    with pytest.raises(P.MalformedFrameError):
        P.parse_ping_request(f)


def test_parse_ping_request_empty_correlation_id():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": ""}
    with pytest.raises(P.MalformedFrameError):
        P.parse_ping_request(f)


def test_parse_ping_request_correlation_id_wrong_type():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": 1}
    with pytest.raises(P.MalformedFrameError):
        P.parse_ping_request(f)


def test_parse_ping_request_bad_auth_token_type():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": "p", "auth_token": 1}
    with pytest.raises(P.MalformedFrameError):
        P.parse_ping_request(f)


# --------------------------------------------------------------------------- #
# Dataclass to_dict round-trips
# --------------------------------------------------------------------------- #


def test_observation_request_to_dict():
    r = P.ObservationRequest(
        correlation_id="c", velocity_class="BATCH", timeout_ms=60000, auth_token="t"
    )
    d = r.to_dict()
    assert d["kind"] == P.KIND_OBSERVATION_REQUEST
    assert d["protocol_version"] == P.PROTOCOL_VERSION
    assert d["timeout_ms"] == 60000


def test_observation_response_to_dict():
    r = P.ObservationResponse(correlation_id="c", observation={"verdict": "pass"})
    d = r.to_dict()
    assert d["kind"] == P.KIND_OBSERVATION_RESPONSE
    assert d["observation"]["verdict"] == "pass"


def test_ping_request_to_dict():
    r = P.PingRequest(correlation_id="c", auth_token="t")
    d = r.to_dict()
    assert d["kind"] == P.KIND_PING
    assert d["auth_token"] == "t"


def test_pong_response_to_dict():
    r = P.PongResponse(correlation_id="c")
    d = r.to_dict()
    assert d["kind"] == P.KIND_PONG


def test_error_frame_to_dict_no_correlation():
    r = P.ErrorFrame(error_code=P.ErrorCode.AUTH_FAILURE, detail="nope")
    d = r.to_dict()
    assert d["kind"] == P.KIND_ERROR
    assert d["error_code"] == "auth_failure"
    assert d["correlation_id"] is None


def test_error_codes_constants_present():
    # Names + stable string values per ADR §2.5.
    assert P.ErrorCode.VERSION_MISMATCH == "version_mismatch"
    assert P.ErrorCode.AUTH_FAILURE == "auth_failure"
    assert P.ErrorCode.MALFORMED_REQUEST == "malformed_request"
    assert P.ErrorCode.FRAME_TOO_LARGE == "frame_too_large"
    assert P.ErrorCode.INTERNAL_ERROR == "internal_error"


# --------------------------------------------------------------------------- #
# History query request / response — WQ-UNI-3119 additive kinds
# --------------------------------------------------------------------------- #


def test_kind_history_query_constants():
    assert P.KIND_HISTORY_QUERY_REQUEST == "history_query_request"
    assert P.KIND_HISTORY_QUERY_RESPONSE == "history_query_response"


def test_protocol_version_unchanged():
    assert P.PROTOCOL_VERSION == "1"


def test_history_query_request_to_dict():
    r = P.HistoryQueryRequest(
        correlation_id="hq-1",
        cohort_velocity_class="SUB_SECOND",
        since_iso="2026-04-30T00:00:00Z",
        limit=50,
        auth_token="tok",
    )
    d = r.to_dict()
    assert d["kind"] == P.KIND_HISTORY_QUERY_REQUEST
    assert d["protocol_version"] == P.PROTOCOL_VERSION
    assert d["correlation_id"] == "hq-1"
    assert d["cohort_velocity_class"] == "SUB_SECOND"
    assert d["since_iso"] == "2026-04-30T00:00:00Z"
    assert d["limit"] == 50
    assert d["auth_token"] == "tok"


def test_history_query_request_minimal():
    r = P.HistoryQueryRequest(correlation_id="hq-2")
    d = r.to_dict()
    assert d["limit"] == 100
    assert d["cohort_velocity_class"] is None
    assert d["since_iso"] is None
    assert d["auth_token"] is None


def test_history_query_response_to_dict():
    r = P.HistoryQueryResponse(
        correlation_id="hq-1",
        records=[{"record_id": "r1"}, {"record_id": "r2"}],
        truncated=True,
    )
    d = r.to_dict()
    assert d["kind"] == P.KIND_HISTORY_QUERY_RESPONSE
    assert d["correlation_id"] == "hq-1"
    assert len(d["records"]) == 2
    assert d["truncated"] is True


def test_parse_history_query_request_ok():
    f = {
        "protocol_version": "1",
        "kind": P.KIND_HISTORY_QUERY_REQUEST,
        "correlation_id": "hq-1",
        "cohort_velocity_class": "SUB_SECOND",
        "since_iso": "2026-04-30T00:00:00Z",
        "limit": 50,
        "auth_token": "tok",
    }
    req = P.parse_history_query_request(f)
    assert req.correlation_id == "hq-1"
    assert req.cohort_velocity_class == "SUB_SECOND"
    assert req.since_iso == "2026-04-30T00:00:00Z"
    assert req.limit == 50
    assert req.auth_token == "tok"


def test_parse_history_query_request_minimal():
    f = {
        "protocol_version": "1",
        "kind": P.KIND_HISTORY_QUERY_REQUEST,
        "correlation_id": "hq-2",
    }
    req = P.parse_history_query_request(f)
    assert req.correlation_id == "hq-2"
    assert req.cohort_velocity_class is None
    assert req.since_iso is None
    assert req.limit == 100
    assert req.auth_token is None


def test_parse_history_query_request_missing_kind():
    f = {"protocol_version": "1", "correlation_id": "x"}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_wrong_kind():
    f = {"protocol_version": "1", "kind": "ping", "correlation_id": "x"}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_bad_correlation_id():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": ""}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_bad_cohort_type():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "cohort_velocity_class": 42}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_bad_since_type():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "since_iso": 42}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_bad_limit_type():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "limit": "100"}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_limit_capped_at_100():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "limit": 9999}
    req = P.parse_history_query_request(f)
    assert req.limit == 100  # capped


def test_parse_history_query_request_zero_limit():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "limit": 0}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)


def test_parse_history_query_request_bad_auth_token_type():
    f = {"protocol_version": "1", "kind": P.KIND_HISTORY_QUERY_REQUEST, "correlation_id": "x",
         "auth_token": 42}
    with pytest.raises(P.MalformedFrameError):
        P.parse_history_query_request(f)

