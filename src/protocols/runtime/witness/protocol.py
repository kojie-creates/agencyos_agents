"""Witness IPC wire protocol — CONTRACT-FROZEN per WQ-UNI-3117/3120 joint ADR §2.3.

Length-prefixed JSON framing. 4-byte big-endian uint32 length, then UTF-8 JSON
body. Maximum body size 65 KiB. Frames larger than that are rejected with
``error.frame_too_large`` and the connection is closed.

This module is shared between the daemon (3117) and the client (3120). It
defines:

  - PROTOCOL_VERSION         current wire-format version
  - MAX_FRAME_BYTES          65536 — hard cap on JSON body size
  - LENGTH_PREFIX_BYTES      4 — big-endian uint32 frame length prefix
  - Request / Response / Error dataclasses
  - encode_frame / decode_frame / read_frame / write_frame helpers
  - ErrorCode constants used in error frames AND in client-side BLOCK reasons
  - FrameTooLargeError / MalformedFrameError / VersionMismatchError exceptions

It must remain dependency-free aside from stdlib so the IP boundary stays
clean (no Niti / EVF coupling).
"""

from __future__ import annotations

import json
import socket
import struct
from dataclasses import asdict, dataclass, field
from typing import Any

PROTOCOL_VERSION = "1"
MAX_FRAME_BYTES = 65536
LENGTH_PREFIX_BYTES = 4
LENGTH_PREFIX_FORMAT = ">I"  # big-endian uint32

# Request kinds
KIND_OBSERVATION_REQUEST = "observation_request"
KIND_OBSERVATION_RESPONSE = "observation_response"
KIND_PING = "ping"
KIND_PONG = "pong"
KIND_ERROR = "error"
KIND_HISTORY_QUERY_REQUEST = "history_query_request"
KIND_HISTORY_QUERY_RESPONSE = "history_query_response"

# Velocity classes accepted on the wire (mirrors runtime.evf.bandwidth_classifier
# values without importing it — IP-boundary firewall).
VELOCITY_SUB_SECOND = "SUB_SECOND"
VELOCITY_HUMAN_READABLE = "HUMAN_READABLE"
VELOCITY_BATCH = "BATCH"
VALID_VELOCITY_CLASSES = frozenset(
    {VELOCITY_SUB_SECOND, VELOCITY_HUMAN_READABLE, VELOCITY_BATCH}
)


class ErrorCode:
    """Wire error codes (also used as BLOCK reasons by the client). ADR §2.3 + §2.5."""

    VERSION_MISMATCH = "version_mismatch"
    AUTH_FAILURE = "auth_failure"
    MALFORMED_REQUEST = "malformed_request"
    FRAME_TOO_LARGE = "frame_too_large"
    INTERNAL_ERROR = "internal_error"


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #


class ProtocolError(Exception):
    """Base for all protocol-layer failures."""


class FrameTooLargeError(ProtocolError):
    """Raised when a frame exceeds MAX_FRAME_BYTES."""


class MalformedFrameError(ProtocolError):
    """Raised on JSON parse failure or schema-shape failure."""


class VersionMismatchError(ProtocolError):
    """Raised when an inbound frame's protocol_version != PROTOCOL_VERSION."""


class ConnectionClosedError(ProtocolError):
    """Raised when peer closes the connection mid-frame."""


# --------------------------------------------------------------------------- #
# Dataclasses
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ObservationRequest:
    correlation_id: str
    velocity_class: str
    timeout_ms: int
    auth_token: str | None = None
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_OBSERVATION_REQUEST

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "velocity_class": self.velocity_class,
            "timeout_ms": self.timeout_ms,
            "auth_token": self.auth_token,
        }


@dataclass(frozen=True)
class ObservationResponse:
    correlation_id: str
    observation: dict[str, Any]
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_OBSERVATION_RESPONSE

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "observation": self.observation,
        }


@dataclass(frozen=True)
class PingRequest:
    correlation_id: str
    auth_token: str | None = None
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_PING

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "auth_token": self.auth_token,
        }


@dataclass(frozen=True)
class PongResponse:
    correlation_id: str
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_PONG

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
        }


@dataclass(frozen=True)
class HistoryQueryRequest:
    correlation_id: str
    cohort_velocity_class: str | None = None  # None = all cohorts
    since_iso: str | None = None  # None = last N
    limit: int = 100
    auth_token: str | None = None
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_HISTORY_QUERY_REQUEST

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "cohort_velocity_class": self.cohort_velocity_class,
            "since_iso": self.since_iso,
            "limit": self.limit,
            "auth_token": self.auth_token,
        }


@dataclass(frozen=True)
class HistoryQueryResponse:
    correlation_id: str
    records: list[dict]  # JSONL rows verbatim, newest first
    truncated: bool
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_HISTORY_QUERY_RESPONSE

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "records": self.records,
            "truncated": self.truncated,
        }


@dataclass(frozen=True)
class ErrorFrame:
    error_code: str
    detail: str
    correlation_id: str | None = None
    protocol_version: str = PROTOCOL_VERSION
    kind: str = KIND_ERROR

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "kind": self.kind,
            "correlation_id": self.correlation_id,
            "error_code": self.error_code,
            "detail": self.detail,
        }


# --------------------------------------------------------------------------- #
# Encoding / decoding
# --------------------------------------------------------------------------- #


def encode_frame(payload: dict[str, Any]) -> bytes:
    """Serialize ``payload`` to a length-prefixed JSON frame.

    Raises ``FrameTooLargeError`` if the JSON body exceeds MAX_FRAME_BYTES.
    """
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_FRAME_BYTES:
        raise FrameTooLargeError(
            f"frame body {len(body)} bytes exceeds MAX_FRAME_BYTES={MAX_FRAME_BYTES}"
        )
    return struct.pack(LENGTH_PREFIX_FORMAT, len(body)) + body


def decode_frame(body_bytes: bytes) -> dict[str, Any]:
    """Parse a JSON body (no length prefix) into a dict.

    Raises ``MalformedFrameError`` on any JSON / shape failure.
    """
    try:
        obj = json.loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MalformedFrameError(f"failed to decode JSON: {e}") from e
    if not isinstance(obj, dict):
        raise MalformedFrameError(f"frame body must be a JSON object, got {type(obj).__name__}")
    return obj


def _recv_exactly(sock: socket.socket, n: int) -> bytes:
    """Read exactly ``n`` bytes from ``sock`` or raise ConnectionClosedError."""
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionClosedError(
                f"connection closed after {len(buf)} of {n} bytes"
            )
        buf.extend(chunk)
    return bytes(buf)


def read_frame(sock: socket.socket) -> dict[str, Any]:
    """Blocking-read one length-prefixed JSON frame from a socket.

    Honors the socket's existing timeout. Raises:
      - ConnectionClosedError on EOF mid-frame
      - FrameTooLargeError if the prefix declares > MAX_FRAME_BYTES
      - MalformedFrameError on JSON parse failure
      - socket.timeout if the underlying socket times out
    """
    prefix = _recv_exactly(sock, LENGTH_PREFIX_BYTES)
    (length,) = struct.unpack(LENGTH_PREFIX_FORMAT, prefix)
    if length > MAX_FRAME_BYTES:
        raise FrameTooLargeError(
            f"declared frame length {length} exceeds MAX_FRAME_BYTES={MAX_FRAME_BYTES}"
        )
    body = _recv_exactly(sock, length)
    return decode_frame(body)


def write_frame(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Serialize ``payload`` and send it as one frame on ``sock``."""
    sock.sendall(encode_frame(payload))


# --------------------------------------------------------------------------- #
# Validation helpers
# --------------------------------------------------------------------------- #


def validate_protocol_version(frame: dict[str, Any]) -> None:
    """Raise VersionMismatchError if ``frame['protocol_version']`` != current."""
    pv = frame.get("protocol_version")
    if pv != PROTOCOL_VERSION:
        raise VersionMismatchError(
            f"protocol_version={pv!r} unsupported (this build serves {PROTOCOL_VERSION!r})"
        )


def parse_observation_request(frame: dict[str, Any]) -> ObservationRequest:
    """Validate and parse an inbound observation request frame.

    Raises ``MalformedFrameError`` on missing/invalid fields. Caller is
    responsible for calling ``validate_protocol_version`` first.
    """
    try:
        kind = frame["kind"]
        correlation_id = frame["correlation_id"]
        velocity_class = frame["velocity_class"]
        timeout_ms = frame["timeout_ms"]
    except KeyError as e:
        raise MalformedFrameError(f"missing required field: {e.args[0]}") from e
    if kind != KIND_OBSERVATION_REQUEST:
        raise MalformedFrameError(f"expected kind={KIND_OBSERVATION_REQUEST!r}, got {kind!r}")
    if not isinstance(correlation_id, str) or not correlation_id:
        raise MalformedFrameError("correlation_id must be a non-empty string")
    if velocity_class not in VALID_VELOCITY_CLASSES:
        raise MalformedFrameError(f"unknown velocity_class: {velocity_class!r}")
    if not isinstance(timeout_ms, int) or timeout_ms <= 0:
        raise MalformedFrameError("timeout_ms must be a positive int")
    auth_token = frame.get("auth_token")
    if auth_token is not None and not isinstance(auth_token, str):
        raise MalformedFrameError("auth_token must be string or null")
    return ObservationRequest(
        correlation_id=correlation_id,
        velocity_class=velocity_class,
        timeout_ms=timeout_ms,
        auth_token=auth_token,
    )


def parse_history_query_request(frame: dict[str, Any]) -> HistoryQueryRequest:
    """Validate and parse an inbound history query request frame.

    Raises ``MalformedFrameError`` on missing/invalid fields. Caller is
    responsible for calling ``validate_protocol_version`` first.
    """
    try:
        kind = frame["kind"]
        correlation_id = frame["correlation_id"]
    except KeyError as e:
        raise MalformedFrameError(f"missing required field: {e.args[0]}") from e
    if kind != KIND_HISTORY_QUERY_REQUEST:
        raise MalformedFrameError(
            f"expected kind={KIND_HISTORY_QUERY_REQUEST!r}, got {kind!r}"
        )
    if not isinstance(correlation_id, str) or not correlation_id:
        raise MalformedFrameError("correlation_id must be a non-empty string")
    cohort = frame.get("cohort_velocity_class")
    if cohort is not None and not isinstance(cohort, str):
        raise MalformedFrameError("cohort_velocity_class must be string or null")
    since = frame.get("since_iso")
    if since is not None and not isinstance(since, str):
        raise MalformedFrameError("since_iso must be string or null")
    limit_raw = frame.get("limit", 100)
    if not isinstance(limit_raw, int) or limit_raw <= 0:
        raise MalformedFrameError("limit must be a positive int")
    limit = min(limit_raw, 100)  # hard cap
    auth_token = frame.get("auth_token")
    if auth_token is not None and not isinstance(auth_token, str):
        raise MalformedFrameError("auth_token must be string or null")
    return HistoryQueryRequest(
        correlation_id=correlation_id,
        cohort_velocity_class=cohort,
        since_iso=since,
        limit=limit,
        auth_token=auth_token,
    )


def parse_ping_request(frame: dict[str, Any]) -> PingRequest:
    try:
        kind = frame["kind"]
        correlation_id = frame["correlation_id"]
    except KeyError as e:
        raise MalformedFrameError(f"missing required field: {e.args[0]}") from e
    if kind != KIND_PING:
        raise MalformedFrameError(f"expected kind={KIND_PING!r}, got {kind!r}")
    if not isinstance(correlation_id, str) or not correlation_id:
        raise MalformedFrameError("correlation_id must be a non-empty string")
    auth_token = frame.get("auth_token")
    if auth_token is not None and not isinstance(auth_token, str):
        raise MalformedFrameError("auth_token must be string or null")
    return PingRequest(correlation_id=correlation_id, auth_token=auth_token)


__all__ = [
    "PROTOCOL_VERSION",
    "MAX_FRAME_BYTES",
    "LENGTH_PREFIX_BYTES",
    "LENGTH_PREFIX_FORMAT",
    "KIND_OBSERVATION_REQUEST",
    "KIND_OBSERVATION_RESPONSE",
    "KIND_HISTORY_QUERY_REQUEST",
    "KIND_HISTORY_QUERY_RESPONSE",
    "KIND_PING",
    "KIND_PONG",
    "KIND_ERROR",
    "VELOCITY_SUB_SECOND",
    "VELOCITY_HUMAN_READABLE",
    "VELOCITY_BATCH",
    "VALID_VELOCITY_CLASSES",
    "ErrorCode",
    "ProtocolError",
    "FrameTooLargeError",
    "MalformedFrameError",
    "VersionMismatchError",
    "ConnectionClosedError",
    "ObservationRequest",
    "ObservationResponse",
    "HistoryQueryRequest",
    "HistoryQueryResponse",
    "PingRequest",
    "PongResponse",
    "ErrorFrame",
    "encode_frame",
    "decode_frame",
    "read_frame",
    "write_frame",
    "validate_protocol_version",
    "parse_observation_request",
    "parse_history_query_request",
    "parse_ping_request",
]
