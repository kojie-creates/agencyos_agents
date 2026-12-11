"""Witness IPC client — gate-process side of WQ-UNI-3120.

Sends an ``observation_request`` to the Witness daemon over the wire protocol
defined in :mod:`runtime.witness.protocol` (frozen by joint ADR
``team/handoffs/WQ-UNI-3117_3120_joint_adr.md`` §2.3) and reconstructs the
:class:`~runtime.substrate.schema.WitnessObservation` returned by the daemon.

Fail-closed semantics (ADR §2.5): any IPC failure when the configured
transport is ``ipc`` produces a BLOCK observation. There is no silent fallback
to the in-process observer — that path is opt-in via configuration and is the
caller's responsibility (see :mod:`runtime.substrate.gate_integrator`).

IP boundary: Kojie's Witness primitive. No EVF / Niti coupling — this module
imports only from :mod:`runtime.witness.protocol`,
:mod:`runtime.substrate.schema`, :mod:`runtime.state.witness_bandwidth`, and
the Python stdlib.
"""

from __future__ import annotations

import contextlib
import logging
import os
import socket
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.protocols.runtime.state.witness_bandwidth import DEFAULT_LATENCY_BOUNDS
from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness.protocol import (
    KIND_ERROR,
    KIND_HISTORY_QUERY_RESPONSE,
    KIND_OBSERVATION_RESPONSE,
    PROTOCOL_VERSION,
    ConnectionClosedError,
    ErrorCode,
    FrameTooLargeError,
    HistoryQueryRequest,
    MalformedFrameError,
    ObservationRequest,
    VersionMismatchError,
    read_frame,
    validate_protocol_version,
    write_frame,
)

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Public BLOCK reason codes (used inside the WitnessObservation.reasons tuple
# and as the prefix of the human-readable detail). ADR §2.5.
# --------------------------------------------------------------------------- #


class ClientBlockReason:
    """Stable identifiers for the BLOCK reasons surfaced by the client."""

    DAEMON_UNREACHABLE = "witness_daemon_unreachable"
    CONNECT_TIMEOUT = "witness_connect_timeout"
    REQUEST_TIMEOUT = "witness_request_timeout"
    MALFORMED_RESPONSE = "witness_malformed_response"
    VERSION_MISMATCH = "witness_version_mismatch"
    AUTH_FAILURE = "witness_auth_failure"
    FRAME_TOO_LARGE = "witness_frame_too_large"
    DAEMON_ERROR = "witness_daemon_error"


_ERROR_CODE_TO_BLOCK_REASON = {
    ErrorCode.VERSION_MISMATCH: ClientBlockReason.VERSION_MISMATCH,
    ErrorCode.AUTH_FAILURE: ClientBlockReason.AUTH_FAILURE,
    ErrorCode.FRAME_TOO_LARGE: ClientBlockReason.FRAME_TOO_LARGE,
    ErrorCode.MALFORMED_REQUEST: ClientBlockReason.MALFORMED_RESPONSE,
    ErrorCode.INTERNAL_ERROR: ClientBlockReason.DAEMON_ERROR,
}


# --------------------------------------------------------------------------- #
# Velocity-class → timeout helper (single source of truth = DEFAULT_LATENCY_BOUNDS).
# --------------------------------------------------------------------------- #


def resolve_timeout_ms(velocity_class: str) -> int:
    """Return the timeout in milliseconds for a given velocity class string.

    Pulls from :data:`runtime.state.witness_bandwidth.DEFAULT_LATENCY_BOUNDS`
    (no hardcoding per ADR §2.6). Unknown classes raise :class:`ValueError`.
    """
    if velocity_class not in DEFAULT_LATENCY_BOUNDS:
        raise ValueError(
            f"unknown velocity_class: {velocity_class!r}; "
            f"expected one of {sorted(DEFAULT_LATENCY_BOUNDS)}"
        )
    return DEFAULT_LATENCY_BOUNDS[velocity_class]


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class WitnessClientConfig:
    """Connection settings for the IPC client (gate-side mirror of the daemon).

    UDS path takes precedence when set and the platform supports
    ``AF_UNIX``. Otherwise TCP loopback is used.
    """

    socket_path: Path | None = None
    tcp_host: str = "127.0.0.1"
    tcp_port: int = 47451
    auth_token: str | None = None
    connect_timeout_ms: int = 1000

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "WitnessClientConfig":
        """Build a config from environment variables (ADR §2.9).

        Reads ``WITNESS_SOCKET_PATH`` / ``WITNESS_TCP_HOST`` / ``WITNESS_TCP_PORT``
        / ``WITNESS_TOKEN_PATH``. Token file is read on construction (not on
        each call) so that token rotation requires re-creating the client —
        matching the daemon's "token rotates on restart" model.
        """
        e = env if env is not None else os.environ
        sp_raw = e.get("WITNESS_SOCKET_PATH")
        socket_path = Path(sp_raw) if sp_raw else None
        tcp_host = e.get("WITNESS_TCP_HOST", "127.0.0.1")
        tcp_port = int(e.get("WITNESS_TCP_PORT", "47451"))
        token_path_raw = e.get("WITNESS_TOKEN_PATH")
        auth_token: str | None = None
        if token_path_raw:
            tp = Path(token_path_raw)
            if tp.exists():
                auth_token = tp.read_text(encoding="ascii").strip() or None
        return cls(
            socket_path=socket_path,
            tcp_host=tcp_host,
            tcp_port=tcp_port,
            auth_token=auth_token,
        )


# --------------------------------------------------------------------------- #
# Client
# --------------------------------------------------------------------------- #


class WitnessClient:
    """IPC-side replacement for in-process :class:`WitnessObserver`.

    Public surface is intentionally minimal: :meth:`observe` connects to the
    daemon, sends one ``observation_request``, parses one response, returns a
    :class:`WitnessObservation`. Any IPC failure produces a BLOCK observation
    with a stable reason code (ADR §2.5 rows 1-7).
    """

    def __init__(self, config: WitnessClientConfig | None = None) -> None:
        self.config = config or WitnessClientConfig()

    # ---- public API --------------------------------------------------- #

    def observe(self, velocity_class: str = "HUMAN_READABLE") -> WitnessObservation:
        """Submit one observation request and return the resulting observation.

        On success: returns the daemon's observation (PASS or BLOCK).
        On any IPC failure: returns a BLOCK observation whose first reason is
        the stable code from :class:`ClientBlockReason`.
        """
        timeout_ms = resolve_timeout_ms(velocity_class)
        correlation_id = str(uuid.uuid4())
        request = ObservationRequest(
            correlation_id=correlation_id,
            velocity_class=velocity_class,
            timeout_ms=timeout_ms,
            auth_token=self.config.auth_token,
        )

        sock = self._connect_or_block(timeout_ms)
        if isinstance(sock, WitnessObservation):
            return sock  # already a fail-closed BLOCK

        try:
            return self._exchange(sock, request, timeout_ms)
        finally:
            with contextlib.suppress(OSError):
                sock.close()

    def query_history(
        self,
        *,
        cohort_velocity_class: str | None = None,
        since_iso: str | None = None,
        limit: int = 100,
        velocity_class: str = "HUMAN_READABLE",
    ) -> tuple[list[dict] | None, bool]:
        """Query the daemon's Jester history.

        Returns ``(records, truncated)`` on success where *records* is a
        list of history JSONL rows (newest first) and *truncated* is True if
        more rows exist past the limit.

        Returns ``(None, False)`` on any IPC failure (fail-closed per ADR
        §2.5 — same contract as :meth:`observe`).
        """
        timeout_ms = resolve_timeout_ms(velocity_class)
        correlation_id = str(uuid.uuid4())
        request = HistoryQueryRequest(
            correlation_id=correlation_id,
            cohort_velocity_class=cohort_velocity_class,
            since_iso=since_iso,
            limit=limit,
            auth_token=self.config.auth_token,
        )

        sock = self._connect_or_block(timeout_ms)
        if isinstance(sock, WitnessObservation):
            logger.warning("query_history fail-closed: connection failed")
            return None, False

        try:
            return self._exchange_history(sock, request, timeout_ms)
        finally:
            with contextlib.suppress(OSError):
                sock.close()

    # ---- internals ---------------------------------------------------- #

    def _connect_or_block(
        self, timeout_ms: int
    ) -> "socket.socket | WitnessObservation":
        """Open the configured socket or return a fail-closed BLOCK observation."""
        connect_timeout_s = max(self.config.connect_timeout_ms, 1) / 1000.0
        # Cap the connect timeout by the velocity-class bound — connect must
        # not consume more than the entire request budget (rows 1 + 2 of §2.5).
        connect_timeout_s = min(connect_timeout_s, max(timeout_ms, 1) / 1000.0)
        try:
            sock = self._open_socket(connect_timeout_s)
        except (FileNotFoundError, ConnectionRefusedError) as e:
            return _block(
                ClientBlockReason.DAEMON_UNREACHABLE,
                f"cannot reach witness daemon: {e!r}",
            )
        except socket.timeout as e:
            return _block(
                ClientBlockReason.CONNECT_TIMEOUT,
                f"connect timed out: {e!r}",
            )
        except OSError as e:
            # ENOENT-bearing OSError on UDS, etc.
            return _block(
                ClientBlockReason.DAEMON_UNREACHABLE,
                f"socket open failed: {e!r}",
            )
        # Set the read/write timeout to the velocity-class bound (ADR §2.6).
        sock.settimeout(max(timeout_ms, 1) / 1000.0)
        return sock

    def _open_socket(self, connect_timeout_s: float) -> socket.socket:
        """Open and connect a UDS or TCP-loopback socket per the active config."""
        if self.config.socket_path is not None and hasattr(socket, "AF_UNIX"):  # pragma: no cover -- POSIX-only branch
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(connect_timeout_s)
            try:
                sock.connect(str(self.config.socket_path))
            except BaseException:
                sock.close()
                raise
            return sock
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(connect_timeout_s)
        try:
            sock.connect((self.config.tcp_host, self.config.tcp_port))
        except BaseException:
            sock.close()
            raise
        return sock

    def _exchange(
        self,
        sock: socket.socket,
        request: ObservationRequest,
        timeout_ms: int,
    ) -> WitnessObservation:
        """Write the request, read one response frame, decode."""
        try:
            write_frame(sock, request.to_dict())
        except FrameTooLargeError as e:
            return _block(ClientBlockReason.FRAME_TOO_LARGE, str(e))
        except socket.timeout as e:
            return _block(ClientBlockReason.REQUEST_TIMEOUT, f"send timed out: {e!r}")
        except OSError as e:
            return _block(ClientBlockReason.DAEMON_UNREACHABLE, f"send failed: {e!r}")

        try:
            frame = read_frame(sock)
        except socket.timeout as e:
            return _block(ClientBlockReason.REQUEST_TIMEOUT, f"read timed out: {e!r}")
        except FrameTooLargeError as e:
            return _block(ClientBlockReason.FRAME_TOO_LARGE, str(e))
        except (MalformedFrameError, ConnectionClosedError) as e:
            return _block(ClientBlockReason.MALFORMED_RESPONSE, str(e))
        except OSError as e:
            return _block(ClientBlockReason.DAEMON_UNREACHABLE, f"read failed: {e!r}")

        return self._interpret_frame(frame, expected_correlation_id=request.correlation_id)

    def _interpret_frame(
        self, frame: dict[str, Any], expected_correlation_id: str
    ) -> WitnessObservation:
        """Validate version + kind, dispatch to response/error parsing."""
        try:
            validate_protocol_version(frame)
        except VersionMismatchError as e:
            return _block(ClientBlockReason.VERSION_MISMATCH, str(e))

        kind = frame.get("kind")
        if kind == KIND_ERROR:
            return self._interpret_error_frame(frame)
        if kind == KIND_OBSERVATION_RESPONSE:
            return self._interpret_observation_frame(frame, expected_correlation_id)
        return _block(
            ClientBlockReason.MALFORMED_RESPONSE,
            f"unexpected response kind: {kind!r}",
        )

    def _interpret_error_frame(self, frame: dict[str, Any]) -> WitnessObservation:
        code = frame.get("error_code")
        detail = frame.get("detail", "")
        block_reason = _ERROR_CODE_TO_BLOCK_REASON.get(
            code, ClientBlockReason.DAEMON_ERROR
        )
        return _block(block_reason, f"daemon error: code={code!r} detail={detail!r}")

    def _exchange_history(
        self,
        sock: socket.socket,
        request: HistoryQueryRequest,
        timeout_ms: int,
    ) -> tuple[list[dict] | None, bool]:
        """Write the history query request, read one response frame, decode."""
        try:
            write_frame(sock, request.to_dict())
        except FrameTooLargeError as e:
            logger.warning("query_history fail-closed: frame too large: %s", e)
            return None, False
        except socket.timeout as e:
            logger.warning("query_history fail-closed: send timeout: %s", e)
            return None, False
        except OSError as e:
            logger.warning("query_history fail-closed: send failed: %s", e)
            return None, False

        try:
            frame = read_frame(sock)
        except socket.timeout as e:
            logger.warning("query_history fail-closed: read timeout: %s", e)
            return None, False
        except FrameTooLargeError as e:
            logger.warning("query_history fail-closed: frame too large: %s", e)
            return None, False
        except (MalformedFrameError, ConnectionClosedError) as e:
            logger.warning("query_history fail-closed: read error: %s", e)
            return None, False
        except OSError as e:
            logger.warning("query_history fail-closed: read failed: %s", e)
            return None, False

        return self._interpret_history_frame(frame, expected_correlation_id=request.correlation_id)

    def _interpret_history_frame(
        self, frame: dict[str, Any], expected_correlation_id: str
    ) -> tuple[list[dict] | None, bool]:
        """Validate version + kind and parse a history query response."""
        try:
            validate_protocol_version(frame)
        except VersionMismatchError as e:
            logger.warning("query_history fail-closed: version mismatch: %s", e)
            return None, False

        kind = frame.get("kind")
        if kind == KIND_ERROR:
            code = frame.get("error_code")
            detail = frame.get("detail", "")
            logger.warning(
                "query_history fail-closed: daemon error: code=%r detail=%r", code, detail
            )
            return None, False
        if kind == KIND_HISTORY_QUERY_RESPONSE:
            cid = frame.get("correlation_id")
            if cid != expected_correlation_id:
                logger.warning(
                    "query_history fail-closed: correlation_id mismatch: sent %r got %r",
                    expected_correlation_id,
                    cid,
                )
                return None, False
            records = frame.get("records", [])
            if not isinstance(records, list):
                logger.warning("query_history fail-closed: records not a list")
                return None, False
            truncated = bool(frame.get("truncated", False))
            return records, truncated
        logger.warning(
            "query_history fail-closed: unexpected kind %r", kind
        )
        return None, False

    def _interpret_observation_frame(
        self, frame: dict[str, Any], expected_correlation_id: str
    ) -> WitnessObservation:
        cid = frame.get("correlation_id")
        if cid != expected_correlation_id:
            return _block(
                ClientBlockReason.MALFORMED_RESPONSE,
                f"correlation_id mismatch: sent {expected_correlation_id!r}, got {cid!r}",
            )
        obs = frame.get("observation")
        if not isinstance(obs, dict):
            return _block(
                ClientBlockReason.MALFORMED_RESPONSE,
                "observation field missing or not an object",
            )
        try:
            return _deserialize_observation(obs)
        except (KeyError, ValueError, TypeError) as e:
            return _block(
                ClientBlockReason.MALFORMED_RESPONSE,
                f"could not reconstruct WitnessObservation: {e!r}",
            )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _block(reason_code: str, detail: str) -> WitnessObservation:
    """Construct a fail-closed BLOCK observation tagged with ``reason_code``."""
    logger.warning("witness_client BLOCK reason=%s detail=%s", reason_code, detail)
    return WitnessObservation(
        verdict=GateVerdict.BLOCK,
        observed_at=datetime.now(timezone.utc).isoformat(),
        checks=(),
        reasons=(reason_code, detail),
        source="witness_client",
    )


def _deserialize_observation(payload: dict[str, Any]) -> WitnessObservation:
    """Reconstruct a :class:`WitnessObservation` from its on-the-wire dict.

    Tolerant of optional/missing fields the daemon may add later, but strict
    about the required core (``verdict`` + ``observed_at``).
    """
    try:
        verdict_raw = payload["verdict"]
        observed_at = payload["observed_at"]
    except KeyError as e:
        raise KeyError(f"missing required field: {e.args[0]}") from e
    if not isinstance(observed_at, str) or not observed_at:
        raise ValueError("observed_at must be a non-empty string")
    verdict = GateVerdict(verdict_raw)
    checks_raw = payload.get("checks", [])
    if not isinstance(checks_raw, list):
        raise TypeError("checks must be a list")
    checks: tuple[tuple[str, bool], ...] = tuple(
        (str(c[0]), bool(c[1]))
        for c in checks_raw
        if isinstance(c, (list, tuple)) and len(c) == 2
    )
    reasons_raw = payload.get("reasons", [])
    if not isinstance(reasons_raw, list):
        raise TypeError("reasons must be a list")
    reasons = tuple(str(r) for r in reasons_raw)
    source = str(payload.get("source", "witness_daemon"))
    return WitnessObservation(
        verdict=verdict,
        observed_at=observed_at,
        checks=checks,
        reasons=reasons,
        source=source,
    )


__all__ = [
    "ClientBlockReason",
    "WitnessClient",
    "WitnessClientConfig",
    "resolve_timeout_ms",
]
