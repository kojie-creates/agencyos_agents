"""Fail-closed table — one test per row of joint ADR §2.5 (rows 1-7 + 8/9).

Each row asserts that :meth:`WitnessClient.observe` returns a BLOCK
:class:`WitnessObservation` whose first reason is the canonical
:class:`ClientBlockReason` for the failure.

(Rows 10/11 cover the in-process / config-default branch, which is
:class:`GateIntegrator`'s responsibility — exercised in
``test_gate_integrator``.)
"""

from __future__ import annotations

import socket
import struct
import threading
from datetime import datetime, timezone
from typing import Any

import pytest

from src.protocols.runtime.substrate.schema import GateVerdict
from src.protocols.runtime.substrate.witness_client import (
    ClientBlockReason,
    WitnessClient,
    WitnessClientConfig,
)
from src.protocols.runtime.witness.protocol import (
    PROTOCOL_VERSION,
    ErrorCode,
    ErrorFrame,
    ObservationResponse,
    encode_frame,
    parse_observation_request,
    read_frame,
    validate_protocol_version,
    write_frame,
)

from src.protocols.runtime.substrate.tests.conftest import MockDaemon


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _client_for(daemon: MockDaemon, **kw: Any) -> WitnessClient:
    return WitnessClient(
        WitnessClientConfig(
            socket_path=None,
            tcp_host=daemon.host,
            tcp_port=daemon.port,
            connect_timeout_ms=200,
            **kw,
        )
    )


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# --------------------------------------------------------------------------- #
# Row 1 — daemon not running / connection refused
# --------------------------------------------------------------------------- #


class TestRow1DaemonUnreachable:
    def test_daemon_not_running_blocks(self) -> None:
        # Bind + close to free a port that nothing is listening on.
        port = _free_port()
        client = WitnessClient(
            WitnessClientConfig(
                socket_path=None,
                tcp_host="127.0.0.1",
                tcp_port=port,
                connect_timeout_ms=200,
            )
        )
        obs = client.observe(velocity_class="HUMAN_READABLE")
        assert obs.verdict == GateVerdict.BLOCK
        # Connection-refused on POSIX → DAEMON_UNREACHABLE.
        # On some Windows kernels the freed port times out instead of refusing.
        assert obs.reasons[0] in (
            ClientBlockReason.DAEMON_UNREACHABLE,
            ClientBlockReason.CONNECT_TIMEOUT,
        )
        assert obs.source == "witness_client"


# --------------------------------------------------------------------------- #
# Row 2 — connect timeout (kernel doesn't refuse but never accepts)
# --------------------------------------------------------------------------- #


class TestRow2ConnectTimeout:
    def test_connect_timeout_blocks(self) -> None:
        # 192.0.2.0/24 is TEST-NET-1 — guaranteed unroutable. connect() will
        # not be refused; it will time out.
        client = WitnessClient(
            WitnessClientConfig(
                socket_path=None,
                tcp_host="192.0.2.1",
                tcp_port=47451,
                connect_timeout_ms=200,
            )
        )
        obs = client.observe(velocity_class="SUB_SECOND")
        # Either connect_timeout or daemon_unreachable depending on platform
        # behavior; both are valid fail-closed BLOCK semantics. We accept the
        # connect_timeout reason as the primary expectation but tolerate
        # platform-specific OSError translations.
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] in (
            ClientBlockReason.CONNECT_TIMEOUT,
            ClientBlockReason.DAEMON_UNREACHABLE,
        )


# --------------------------------------------------------------------------- #
# Row 3 — request timeout (no response within velocity-class bound)
# --------------------------------------------------------------------------- #


class TestRow3RequestTimeout:
    def test_request_timeout_blocks(self, mock_daemon) -> None:  # noqa: F811
        def hang(conn: socket.socket, frame: dict[str, Any]) -> None:
            # Read the request but never write a response.
            import time
            time.sleep(2.0)

        d = mock_daemon(hang)
        client = _client_for(d)
        obs = client.observe(velocity_class="SUB_SECOND")  # 100ms bound
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.REQUEST_TIMEOUT


# --------------------------------------------------------------------------- #
# Row 4 — malformed response
# --------------------------------------------------------------------------- #


class TestRow4MalformedResponse:
    def test_invalid_json_body_blocks(self, mock_daemon) -> None:  # noqa: F811
        def junk(conn: socket.socket, frame: dict[str, Any]) -> None:
            # Length prefix says 8 bytes, body is invalid UTF-8 / invalid JSON.
            body = b"\xff\xff{notjson"
            conn.sendall(struct.pack(">I", len(body)) + body)

        d = mock_daemon(junk)
        client = _client_for(d)
        obs = client.observe(velocity_class="HUMAN_READABLE")
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_unexpected_kind_blocks(self, mock_daemon) -> None:  # noqa: F811
        def bad_kind(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "something_else",
                    "correlation_id": frame["correlation_id"],
                },
            )

        d = mock_daemon(bad_kind)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_observation_field_missing_blocks(self, mock_daemon) -> None:  # noqa: F811
        def no_obs(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    # observation missing
                },
            )

        d = mock_daemon(no_obs)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_observation_missing_required_fields_blocks(self, mock_daemon) -> None:  # noqa: F811
        def bad_obs(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    "observation": {"verdict": "pass"},  # missing observed_at
                },
            )

        d = mock_daemon(bad_obs)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_observation_bad_verdict_value_blocks(self, mock_daemon) -> None:  # noqa: F811
        def bad_verdict(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    "observation": {
                        "verdict": "maybe",
                        "observed_at": datetime.now(timezone.utc).isoformat(),
                    },
                },
            )

        d = mock_daemon(bad_verdict)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_observation_checks_not_a_list_blocks(self, mock_daemon) -> None:  # noqa: F811
        def bad_checks(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    "observation": {
                        "verdict": "pass",
                        "observed_at": datetime.now(timezone.utc).isoformat(),
                        "checks": "not-a-list",
                    },
                },
            )

        d = mock_daemon(bad_checks)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_observation_reasons_not_a_list_blocks(self, mock_daemon) -> None:  # noqa: F811
        def bad_reasons(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    "observation": {
                        "verdict": "pass",
                        "observed_at": datetime.now(timezone.utc).isoformat(),
                        "checks": [],
                        "reasons": "nope",
                    },
                },
            )

        d = mock_daemon(bad_reasons)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_correlation_id_mismatch_blocks(self, mock_daemon) -> None:  # noqa: F811
        def wrong_cid(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                ObservationResponse(
                    correlation_id="not-the-id",
                    observation={
                        "verdict": "pass",
                        "observed_at": datetime.now(timezone.utc).isoformat(),
                        "checks": [],
                        "reasons": [],
                        "source": "witness_daemon",
                    },
                ).to_dict(),
            )

        d = mock_daemon(wrong_cid)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_eof_mid_frame_blocks(self, mock_daemon) -> None:  # noqa: F811
        def half_frame(conn: socket.socket, frame: dict[str, Any]) -> None:
            # Send only 2 bytes of the 4-byte length prefix, then close.
            conn.sendall(b"\x00\x00")

        d = mock_daemon(half_frame)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE


# --------------------------------------------------------------------------- #
# Row 5 — protocol version mismatch
# --------------------------------------------------------------------------- #


class TestRow5VersionMismatch:
    def test_version_mismatch_blocks(self, mock_daemon) -> None:  # noqa: F811
        def v2(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": "2",  # daemon "from the future"
                    "kind": "observation_response",
                    "correlation_id": frame["correlation_id"],
                    "observation": {
                        "verdict": "pass",
                        "observed_at": datetime.now(timezone.utc).isoformat(),
                    },
                },
            )

        d = mock_daemon(v2)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.VERSION_MISMATCH


# --------------------------------------------------------------------------- #
# Row 6 — auth failure (daemon-emitted error frame)
# --------------------------------------------------------------------------- #


class TestRow6AuthFailure:
    def test_auth_failure_error_frame_blocks(self, mock_daemon) -> None:  # noqa: F811
        def auth_err(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                ErrorFrame(
                    error_code=ErrorCode.AUTH_FAILURE,
                    detail="bad token",
                    correlation_id=frame["correlation_id"],
                ).to_dict(),
            )

        d = mock_daemon(auth_err)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.AUTH_FAILURE


# --------------------------------------------------------------------------- #
# Row 7 — frame too large (daemon-side error and client-side outbound)
# --------------------------------------------------------------------------- #


class TestRow7FrameTooLarge:
    def test_daemon_emitted_frame_too_large_blocks(self, mock_daemon) -> None:  # noqa: F811
        def too_big(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                ErrorFrame(
                    error_code=ErrorCode.FRAME_TOO_LARGE,
                    detail="frame too large",
                    correlation_id=frame["correlation_id"],
                ).to_dict(),
            )

        d = mock_daemon(too_big)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.FRAME_TOO_LARGE

    def test_inbound_length_prefix_too_large_blocks(self, mock_daemon) -> None:  # noqa: F811
        def huge_prefix(conn: socket.socket, frame: dict[str, Any]) -> None:
            # Declare a body 1 MiB long — exceeds MAX_FRAME_BYTES (64 KiB).
            conn.sendall(struct.pack(">I", 1_048_576))

        d = mock_daemon(huge_prefix)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.FRAME_TOO_LARGE


# --------------------------------------------------------------------------- #
# Internal-error and unknown error_code mapping
# --------------------------------------------------------------------------- #


class TestRowInternalError:
    def test_internal_error_maps_to_daemon_error(self, mock_daemon) -> None:  # noqa: F811
        def internal(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                ErrorFrame(
                    error_code=ErrorCode.INTERNAL_ERROR,
                    detail="boom",
                    correlation_id=frame["correlation_id"],
                ).to_dict(),
            )

        d = mock_daemon(internal)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_ERROR

    def test_malformed_request_error_code_maps(self, mock_daemon) -> None:  # noqa: F811
        def malformed(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                ErrorFrame(
                    error_code=ErrorCode.MALFORMED_REQUEST,
                    detail="bad",
                    correlation_id=frame["correlation_id"],
                ).to_dict(),
            )

        d = mock_daemon(malformed)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.MALFORMED_RESPONSE

    def test_unknown_error_code_falls_back_to_daemon_error(self, mock_daemon) -> None:  # noqa: F811
        def unknown(conn: socket.socket, frame: dict[str, Any]) -> None:
            write_frame(
                conn,
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "kind": "error",
                    "correlation_id": frame["correlation_id"],
                    "error_code": "something_new",
                    "detail": "future code",
                },
            )

        d = mock_daemon(unknown)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_ERROR


# --------------------------------------------------------------------------- #
# Send-path failure (peer drops mid-handshake — covers `write_frame` OSError).
# --------------------------------------------------------------------------- #


class TestSendPathFailure:
    def test_peer_close_before_response_blocks(self, mock_daemon) -> None:  # noqa: F811
        def close_immediately(conn: socket.socket, frame: dict[str, Any]) -> None:
            # Read the request, close before responding. Client's read_frame
            # will see EOF mid-frame.
            conn.close()

        d = mock_daemon(close_immediately)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] in (
            ClientBlockReason.MALFORMED_RESPONSE,
            ClientBlockReason.DAEMON_UNREACHABLE,
        )
