"""WitnessBridge — bidirectional event bridge between Witness and Reflect.

Phase 1 (shipped): ``emit_reflect_event`` writes to a Reflect-specific JSONL
log so that Reflect's own outputs are auditable independently of Witness.

Phase 2 (WQ-UNI-3206): ``subscribe`` connects to the Witness daemon via its
wire protocol (``runtime.witness.protocol``) to fetch authoritative event data.
Falls back to JSONL file reading when the daemon is unreachable.

Architectural constraints:
- Asymmetric coupling: Reflect reads Witness output, never writes back.
- Tetrad invariant preserved: Reflect's outputs are not fed into runtime gates.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

logger = logging.getLogger(__name__)

REFLECT_LOG_RELPATH = Path("runtime_state") / "reflect_events.jsonl"

# Witness daemon connection defaults.
DEFAULT_TCP_HOST = "127.0.0.1"
DEFAULT_TCP_PORT = 47451
DEFAULT_TOKEN_PATH = "/run/witness/witness.token"
DEFAULT_SOCKET_PATH = "/run/witness/witness.sock"
DAEMON_TIMEOUT_SECONDS = 5


# ---------------------------------------------------------------------------
# Daemon connector — Phase 2
# ---------------------------------------------------------------------------


def _read_token(path: str | Path) -> str | None:
    """Read the shared-secret auth token from *path*.

    Returns ``None`` if the file does not exist or cannot be read (caller
    degrades gracefully — Reflect never blocks on Witness connectivity).
    """
    try:
        p = Path(path)
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return None


def _connect_daemon() -> socket.socket | None:
    """Attempt to connect to the Witness daemon.

    Tries Unix-domain socket first (POSIX), then TCP loopback (cross-platform).
    Returns a connected socket or ``None``.

    ``_connect_daemon`` may raise ``socket.timeout``; the callers handle it.
    """
    sock: socket.socket | None = None
    # Try Unix socket first.
    sock_path = os.environ.get("WITNESS_SOCKET_PATH") or DEFAULT_SOCKET_PATH
    if hasattr(socket, "AF_UNIX"):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(DAEMON_TIMEOUT_SECONDS)
            s.connect(sock_path)
            logger.debug("WitnessBridge connected via Unix socket %s", sock_path)
            return s
        except (FileNotFoundError, ConnectionRefusedError, OSError):
            if sock is None:
                sock = s
            else:
                s.close()

    # Fall back to TCP loopback.
    tcp_host = os.environ.get("WITNESS_TCP_HOST") or DEFAULT_TCP_HOST
    tcp_port = int(os.environ.get("WITNESS_TCP_PORT") or str(DEFAULT_TCP_PORT))
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(DAEMON_TIMEOUT_SECONDS)
        s.connect((tcp_host, tcp_port))
        logger.debug("WitnessBridge connected via TCP %s:%s", tcp_host, tcp_port)
        if sock is not None:
            sock.close()
        return s
    except (ConnectionRefusedError, OSError, socket.timeout):
        if sock is not None:
            sock.close()
        return None


def _request_history(
    sock: socket.socket,
    auth_token: str | None = None,
    limit: int = 100,
) -> list[dict] | None:
    """Send a ``history_query_request`` to the daemon and read the response.

    Returns the records list, or ``None`` on protocol error.
    """
    try:
        from src.protocols.runtime.witness.protocol import (
            KIND_HISTORY_QUERY_REQUEST,
            HistoryQueryRequest,
            encode_frame,
            read_frame,
        )

        correlation_id = str(uuid.uuid4())

        req = HistoryQueryRequest(
            correlation_id=correlation_id,
            limit=limit,
            auth_token=auth_token,
        )
        sock.sendall(encode_frame(req.to_dict()))

        response = read_frame(sock)
        kind = response.get("kind", "")
        if kind == "error":
            logger.warning(
                "WitnessBridge history query error: %s",
                response.get("detail", "unknown"),
            )
            return None
        records = response.get("records", [])
        return records

    except Exception as exc:
        logger.warning(
            "WitnessBridge history query failed: %s", exc,
        )
        return None


# ---------------------------------------------------------------------------
# JSONL log helper — Phase 1 (kept as fallback)
# ---------------------------------------------------------------------------


def _read_jsonl_log(
    project_root: Path | None = None,
    limit: int = 100,
) -> list[dict]:
    """Read the last *limit* events from the Reflect JSONL log."""
    reflect_log = (project_root or Path.cwd()) / REFLECT_LOG_RELPATH
    records: list[dict] = []
    try:
        if reflect_log.exists():
            with open(reflect_log, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return records[-limit:]
    except OSError as exc:
        logger.debug("WitnessBridge JSONL read failed: %s", exc)
        return []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


class WitnessBridge:
    """Bridge between Witness and Reflect.

    Phase 2: attempts to subscribe to the Witness daemon for authoritative
    event data, falling back to JSONL file reading when the daemon is
    unreachable.

    Phase 1: ``emit_reflect_event`` (standalone function) persists Reflect's own
    artefacts to a Reflect-scoped JSONL log — always available, no dependency on
    Witness daemon connectivity.
    """

    def __init__(
        self,
        reflect_log_path: str | Path = REFLECT_LOG_RELPATH,
        *,
        daemon_enabled: bool = True,
    ):
        self._log_path = Path(reflect_log_path)
        self._daemon_enabled = daemon_enabled
        self._auth_token: str | None = None

    def subscribe(self, limit: int = 100) -> list[dict]:
        """Fetch recent events from Witness, daemon-first with JSONL fallback.

        Returns a list of event dicts (newest first if from daemon, file order
        if from JSONL fallback).
        """
        if not self._daemon_enabled:
            return self._fallback(limit)

        sock = _connect_daemon()
        if sock is None:
            logger.debug("WitnessBridge daemon unreachable; falling back to JSONL")
            return self._fallback(limit)

        try:
            if self._auth_token is None:
                token_path = (
                    os.environ.get("WITNESS_TOKEN_PATH") or DEFAULT_TOKEN_PATH
                )
                self._auth_token = _read_token(token_path)

            records = _request_history(sock, auth_token=self._auth_token, limit=limit)
            if records is not None:
                return records

            logger.debug("WitnessBridge daemon returned no records; falling back to JSONL")
            return self._fallback(limit)
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def _fallback(self, limit: int = 100) -> list[dict]:
        """Fallback: read from JSONL file."""
        return _read_jsonl_log(limit=limit)

    def emit(self, artefact_type: str, payload: dict) -> str:
        """Emit a Reflect artefact to the Reflect-scoped JSONL log.

        This is always available — no dependency on Witness daemon connectivity.
        Phase 3 (future): may also push to Supabase via persistence adapter.
        """
        return emit_reflect_event(artefact_type=artefact_type, payload=payload)


# -- standalone helper -------------------------------------------------------


def emit_reflect_event(
    artefact_type: str,
    payload: dict,
    project_root: Path | None = None,
) -> str:
    """Append a Reflect event to the reflect_events.jsonl log.

    This is the preferred way for Reflect components to persist their own
    outputs without creating circular dependencies on Witness.

    Parameters
    ----------
    artefact_type:
        A short label describing the kind of artefact
        (e.g. ``"drift_signal"``, ``"trust_score"``, ``"intelligence_pattern"``).
    payload:
        The event body (will be serialised to JSON).
    project_root:
        Override for the project root directory (defaults to ``Path.cwd()``).

    Returns
    -------
    str
        The generated event ID.
    """
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    event: dict = {
        "event_id": event_id,
        "event_type": f"reflect.{artefact_type}",
        "emitted_at": now,
        "emitted_by": "runtime.reflect",
        "payload": payload,
    }

    reflect_path = (project_root or Path.cwd()) / REFLECT_LOG_RELPATH
    try:
        reflect_path.parent.mkdir(parents=True, exist_ok=True)
        with open(reflect_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception as exc:
        logger.error(
            "[reflect] event log write failed (%s); continuing", exc,
        )

    return event_id
