"""Witness daemon — separate-process Witness observation server.

Implements WQ-UNI-3117 per joint ADR §2 (transport, framing, auth, lifecycle).

Process model (§2.1): owns ``WitnessObserver``; the gate process never imports
the observer in production IPC mode.

Transport (§2.2):
  - POSIX: Unix-domain socket at ``$WITNESS_SOCKET_PATH`` (default
    ``/run/witness/witness.sock``), file mode 0600 (FS-permission auth).
  - Windows / containers without UDS: TCP loopback (127.0.0.1:47451 by default),
    shared-secret token at ``$WITNESS_TOKEN_PATH``.

Wire (§2.3): length-prefixed JSON, 65 KiB cap, one request per connection.

Lifecycle (§2.7): writes PID file, signals systemd ``READY=1`` after the
socket is listening, drains in-flight requests up to 5 s on SIGTERM.

Auth (§2.4): UDS = filesystem perms (0600). TCP = constant-time token compare.

Coverage policy: 100% strict. Run modes (CLI / signal handlers) that are awkward
to drive in unit tests are exercised through public functions; the
``main()``/``__main__`` glue is excluded with ``# pragma: no cover``.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hmac
import logging
import os
import secrets
import signal
import socket
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness.observer import WitnessObserver
from src.protocols.runtime.witness.protocol import (
    KIND_HISTORY_QUERY_REQUEST,
    KIND_OBSERVATION_REQUEST,
    KIND_PING,
    ErrorCode,
    ErrorFrame,
    FrameTooLargeError,
    HistoryQueryRequest,
    HistoryQueryResponse,
    MalformedFrameError,
    ObservationResponse,
    PongResponse,
    VersionMismatchError,
    encode_frame,
    parse_history_query_request,
    parse_observation_request,
    parse_ping_request,
    read_frame,
    validate_protocol_version,
    write_frame,
)

logger = logging.getLogger(__name__)

DEFAULT_SOCKET_PATH = "/run/witness/witness.sock"
DEFAULT_TCP_HOST = "127.0.0.1"
DEFAULT_TCP_PORT = 47451
DEFAULT_TOKEN_PATH = "/run/witness/witness.token"
DEFAULT_PID_PATH = "/run/witness/witness.pid"
DEFAULT_DRAIN_SECONDS = 5.0
DEFAULT_BACKLOG = 16
SOCKET_FILE_MODE = 0o600
TOKEN_FILE_MODE = 0o600

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class DaemonConfig:
    """Runtime configuration for the Witness daemon.

    All fields are env-overridable per ADR §2.9. ``transport`` is auto-detected
    if omitted: UDS on POSIX, TCP otherwise.
    """

    transport: str  # "uds" | "tcp"
    socket_path: Path | None
    tcp_host: str
    tcp_port: int
    token_path: Path | None
    pid_path: Path | None
    drain_seconds: float = DEFAULT_DRAIN_SECONDS
    backlog: int = DEFAULT_BACKLOG


def _detect_default_transport() -> str:
    """UDS is the production primary on POSIX; TCP loopback elsewhere."""
    if hasattr(socket, "AF_UNIX"):
        return "uds"  # pragma: no cover -- POSIX-only branch
    return "tcp"


def load_config_from_env(env: dict[str, str] | None = None) -> DaemonConfig:
    """Build a :class:`DaemonConfig` from environment variables (ADR §2.9)."""
    e = env if env is not None else os.environ
    transport = e.get("WITNESS_TRANSPORT_KIND") or _detect_default_transport()
    if transport not in ("uds", "tcp"):
        raise ValueError(f"WITNESS_TRANSPORT_KIND must be 'uds' or 'tcp', got {transport!r}")
    socket_path = e.get("WITNESS_SOCKET_PATH", DEFAULT_SOCKET_PATH)
    tcp_host = e.get("WITNESS_TCP_HOST", DEFAULT_TCP_HOST)
    tcp_port = int(e.get("WITNESS_TCP_PORT", str(DEFAULT_TCP_PORT)))
    token_path = e.get("WITNESS_TOKEN_PATH", DEFAULT_TOKEN_PATH)
    pid_path = e.get("WITNESS_PID_PATH", DEFAULT_PID_PATH)
    return DaemonConfig(
        transport=transport,
        socket_path=Path(socket_path) if transport == "uds" else None,
        tcp_host=tcp_host,
        tcp_port=tcp_port,
        token_path=Path(token_path) if transport == "tcp" else None,
        pid_path=Path(pid_path),
    )


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #


def generate_auth_token() -> str:
    """Return 32 bytes of random hex (ADR §2.4 — TCP shared-secret rotation)."""
    return secrets.token_hex(32)


def write_token_file(token: str, path: Path) -> None:
    """Write the auth token to ``path`` with mode 0600. Idempotent."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, TOKEN_FILE_MODE)
    try:
        os.write(fd, token.encode("ascii"))
    finally:
        os.close(fd)
    with contextlib.suppress(PermissionError, OSError):
        os.chmod(str(path), TOKEN_FILE_MODE)


def constant_time_compare(a: str | None, b: str | None) -> bool:
    """Constant-time string compare. Returns False if either side is None."""
    if a is None or b is None:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


# --------------------------------------------------------------------------- #
# Observation serialization
# --------------------------------------------------------------------------- #


def serialize_observation(obs: WitnessObservation, *, source_override: str | None = None) -> dict[str, Any]:
    """Serialize a :class:`WitnessObservation` to wire-form per ADR §2.3."""
    return {
        "verdict": obs.verdict.value,
        "observed_at": obs.observed_at,
        "checks": [list(c) for c in obs.checks],
        "reasons": list(obs.reasons),
        "source": source_override or obs.source,
    }


def fail_closed_observation(reason: str) -> WitnessObservation:
    """Construct a BLOCK observation used when daemon-side observation fails (§2.5)."""
    return WitnessObservation(
        verdict=GateVerdict.BLOCK,
        observed_at=datetime.now(timezone.utc).isoformat(),
        checks=(),
        reasons=(reason,),
        source="witness_daemon",
    )


# --------------------------------------------------------------------------- #
# Daemon
# --------------------------------------------------------------------------- #


class WitnessDaemon:
    """Thread-per-connection Witness IPC server.

    One request per connection: accept, read one frame, write one response,
    close. Matches §2.3 "no head-of-line concerns" model.
    """

    def __init__(
        self,
        config: DaemonConfig,
        observer: WitnessObserver,
        *,
        auth_token: str | None = None,
        notify_ready: Callable[[], None] | None = None,
        time_fn: Callable[[], float] = time.monotonic,
        jester: Any | None = None,
    ) -> None:
        self.config = config
        self.observer = observer
        self.auth_token = auth_token
        self.notify_ready = notify_ready or _noop
        self._time = time_fn
        self._listener: socket.socket | None = None
        self._stop = threading.Event()
        self._workers: list[threading.Thread] = []
        self._workers_lock = threading.Lock()
        self._jester = jester

    # ---- bind ---------------------------------------------------------- #

    def bind(self) -> None:
        """Create and bind the listening socket. Caller invokes :meth:`serve` next."""
        if self.config.transport == "uds":
            self._listener = self._bind_uds()  # pragma: no cover -- POSIX-only branch
        else:
            self._listener = self._bind_tcp()
        self._listener.listen(self.config.backlog)
        self._listener.settimeout(0.5)
        if self.config.pid_path is not None:
            self._write_pid_file(self.config.pid_path)
        if self._jester is not None:
            self._jester.start()

    def _bind_uds(self) -> socket.socket:  # pragma: no cover -- POSIX-only path
        if not hasattr(socket, "AF_UNIX"):
            raise RuntimeError("UDS transport unavailable on this platform")
        path = self.config.socket_path
        assert path is not None
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(path))
        with contextlib.suppress(PermissionError, OSError):
            os.chmod(str(path), SOCKET_FILE_MODE)
        return sock

    def _bind_tcp(self) -> socket.socket:
        host = self.config.tcp_host
        if host not in LOOPBACK_HOSTS:
            raise ValueError(
                f"refusing to bind TCP host {host!r}: only loopback ({sorted(LOOPBACK_HOSTS)}) allowed"
            )
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, self.config.tcp_port))
        return sock

    def _write_pid_file(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(os.getpid()), encoding="ascii")

    @property
    def bound_address(self) -> Any:
        """Return the listener's bound address (path or (host, port))."""
        assert self._listener is not None, "bind() must be called first"
        return self._listener.getsockname()

    # ---- serve --------------------------------------------------------- #

    def serve(self) -> None:
        """Run the accept loop until :meth:`stop` is called."""
        assert self._listener is not None, "bind() must be called first"
        self.notify_ready()
        while not self._stop.is_set():
            try:
                conn, _peer = self._listener.accept()
            except socket.timeout:
                continue
            except OSError as e:  # pragma: no cover -- defensive accept-loop fallthrough
                if self._stop.is_set():
                    break
                if e.errno in (errno.EBADF, errno.EINVAL):
                    break
                logger.warning("accept() error: %s", e)
                continue
            t = threading.Thread(
                target=self._handle_connection_safely,
                args=(conn,),
                name="witness-conn",
                daemon=True,
            )
            with self._workers_lock:
                self._workers.append(t)
            t.start()

    # ---- stop ---------------------------------------------------------- #

    def stop(self) -> None:
        """Signal the accept loop and jester threads to exit. Idempotent."""
        self._stop.set()
        if self._jester is not None:
            self._jester.stop()
        if self._listener is not None:
            with contextlib.suppress(OSError):
                self._listener.close()

    def drain(self, timeout_seconds: float | None = None) -> int:
        """Wait up to ``timeout_seconds`` for in-flight workers and jester threads to finish.

        Returns the count of workers still alive after the deadline (0 = clean).
        """
        deadline = self._time() + (
            self.config.drain_seconds if timeout_seconds is None else timeout_seconds
        )
        # Drain IPC workers.
        with self._workers_lock:
            workers = list(self._workers)
        for t in workers:
            remaining = max(0.0, deadline - self._time())
            t.join(timeout=remaining)
        # Drain jester cohort threads.
        if self._jester is not None:
            remaining = max(0.0, deadline - self._time())
            self._jester.drain(timeout_seconds=remaining)
        return sum(1 for t in workers if t.is_alive())

    def cleanup(self) -> None:
        """Remove transient FS artifacts (socket file, PID file). Best effort."""
        if self.config.transport == "uds" and self.config.socket_path is not None:  # pragma: no cover -- POSIX-only path
            with contextlib.suppress(FileNotFoundError, OSError):
                self.config.socket_path.unlink()
        if self.config.pid_path is not None:
            with contextlib.suppress(FileNotFoundError, OSError):
                self.config.pid_path.unlink()

    # ---- request handling --------------------------------------------- #

    def _handle_connection_safely(self, conn: socket.socket) -> None:
        try:
            self._handle_connection(conn)
        except Exception:  # pragma: no cover -- defense in depth
            logger.exception("uncaught error in connection handler")
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def _handle_connection(self, conn: socket.socket) -> None:
        # Read one frame (one request per connection per §2.3).
        # Bound the read with a generous default; per-request timeout is
        # carried on the request itself.
        conn.settimeout(30.0)
        correlation_id: str | None = None
        try:
            frame = read_frame(conn)
        except FrameTooLargeError as e:
            self._send_error(conn, ErrorCode.FRAME_TOO_LARGE, str(e), None)
            return
        except (MalformedFrameError, ConnectionResetError, OSError) as e:
            self._send_error(conn, ErrorCode.MALFORMED_REQUEST, str(e), None)
            return

        correlation_id = frame.get("correlation_id") if isinstance(frame, dict) else None

        try:
            validate_protocol_version(frame)
        except VersionMismatchError as e:
            self._send_error(conn, ErrorCode.VERSION_MISMATCH, str(e), correlation_id)
            return

        kind = frame.get("kind")
        if kind == KIND_PING:
            self._handle_ping(conn, frame, correlation_id)
            return
        if kind == KIND_OBSERVATION_REQUEST:
            self._handle_observation(conn, frame, correlation_id)
            return
        if kind == KIND_HISTORY_QUERY_REQUEST:
            self._handle_history_query(conn, frame, correlation_id)
            return
        self._send_error(
            conn,
            ErrorCode.MALFORMED_REQUEST,
            f"unknown kind: {kind!r}",
            correlation_id,
        )

    def _handle_ping(
        self, conn: socket.socket, frame: dict[str, Any], correlation_id: str | None
    ) -> None:
        try:
            req = parse_ping_request(frame)
        except MalformedFrameError as e:
            self._send_error(conn, ErrorCode.MALFORMED_REQUEST, str(e), correlation_id)
            return
        if not self._auth_ok(req.auth_token):
            self._send_error(conn, ErrorCode.AUTH_FAILURE, "auth token mismatch", req.correlation_id)
            return
        write_frame(conn, PongResponse(correlation_id=req.correlation_id).to_dict())

    def _handle_observation(
        self, conn: socket.socket, frame: dict[str, Any], correlation_id: str | None
    ) -> None:
        try:
            req = parse_observation_request(frame)
        except MalformedFrameError as e:
            self._send_error(conn, ErrorCode.MALFORMED_REQUEST, str(e), correlation_id)
            return
        if not self._auth_ok(req.auth_token):
            self._send_error(conn, ErrorCode.AUTH_FAILURE, "auth token mismatch", req.correlation_id)
            return
        try:
            obs = self.observer.observe()
        except Exception as e:
            logger.exception("observer.observe() raised")
            obs = fail_closed_observation(f"observer_error: {e!r}")
        try:
            payload = ObservationResponse(
                correlation_id=req.correlation_id,
                observation=serialize_observation(obs, source_override="witness_daemon"),
            ).to_dict()
            write_frame(conn, payload)
        except FrameTooLargeError as e:
            self._send_error(
                conn, ErrorCode.FRAME_TOO_LARGE, str(e), req.correlation_id
            )

    def _handle_history_query(
        self, conn: socket.socket, frame: dict[str, Any], correlation_id: str | None
    ) -> None:
        if self._jester is None:
            self._send_error(
                conn,
                ErrorCode.INTERNAL_ERROR,
                "jester not configured on this daemon",
                correlation_id,
            )
            return
        try:
            req = parse_history_query_request(frame)
        except MalformedFrameError as e:
            self._send_error(conn, ErrorCode.MALFORMED_REQUEST, str(e), correlation_id)
            return
        if not self._auth_ok(req.auth_token):
            self._send_error(
                conn, ErrorCode.AUTH_FAILURE, "auth token mismatch", req.correlation_id
            )
            return

        # Read tail from history.
        try:
            records, truncated = self._jester.history_writer().read_tail(limit=req.limit)
        except Exception as e:
            logger.exception("history read failed")
            self._send_error(
                conn,
                ErrorCode.INTERNAL_ERROR,
                f"history read failed: {e!r}",
                req.correlation_id,
            )
            return

        # Filter by cohort velocity class if specified.
        if req.cohort_velocity_class is not None:
            records = [
                r
                for r in records
                if r.get("cohort_velocity_class") == req.cohort_velocity_class
            ]
            truncated = False  # re-truncation is best-effort after filter

        # Filter by since_iso if specified.
        if req.since_iso is not None:
            records = [r for r in records if r.get("observed_at", "") >= req.since_iso]
            truncated = False

        # Apply limit again after filtering.
        if len(records) > req.limit:
            records = records[: req.limit]
            truncated = True

        payload = HistoryQueryResponse(
            correlation_id=req.correlation_id,
            records=records,
            truncated=truncated,
        ).to_dict()
        try:
            write_frame(conn, payload)
        except FrameTooLargeError as e:
            self._send_error(
                conn, ErrorCode.FRAME_TOO_LARGE, str(e), req.correlation_id
            )

    def _auth_ok(self, presented: str | None) -> bool:
        if self.auth_token is None:
            # UDS path: filesystem perms are the authority. Token field ignored.
            return True
        return constant_time_compare(self.auth_token, presented)

    def _send_error(
        self,
        conn: socket.socket,
        code: str,
        detail: str,
        correlation_id: str | None,
    ) -> None:
        with contextlib.suppress(OSError, FrameTooLargeError):
            write_frame(
                conn,
                ErrorFrame(error_code=code, detail=detail, correlation_id=correlation_id).to_dict(),
            )


def _noop() -> None:
    return None


# --------------------------------------------------------------------------- #
# systemd / container readiness
# --------------------------------------------------------------------------- #


def sd_notify_ready(env: dict[str, str] | None = None) -> bool:
    """Send ``READY=1`` to systemd via ``$NOTIFY_SOCKET``. Returns True on success.

    No-op (returns False) if NOTIFY_SOCKET is unset, which is the dev case.
    """
    e = env if env is not None else os.environ
    addr = e.get("NOTIFY_SOCKET")
    if not addr or not hasattr(socket, "AF_UNIX"):
        return False
    if addr.startswith("@"):  # pragma: no cover  -- abstract namespace, Linux-only
        addr = "\0" + addr[1:]
    try:  # pragma: no cover -- POSIX-only path
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(b"READY=1\n", addr)
        return True
    except OSError:  # pragma: no cover -- best-effort notify
        return False


# --------------------------------------------------------------------------- #
# CLI entrypoint
# --------------------------------------------------------------------------- #


def build_observer_from_env(env: dict[str, str] | None = None) -> WitnessObserver:
    """Construct a default :class:`WitnessObserver` from env (no-op safe default).

    Without explicit configuration the observer has zero checks and always
    returns PASS — useful for smoke tests and the initial daemon bring-up.
    Real deployments inject a configured observer via the programmatic API.

    Uses :meth:`WitnessObserver.from_legacy` so existing env-based config paths
    (WITNESS_DEP_PATHS, WITNESS_REQUIRED_ENV_VARS, WITNESS_PIDFILE_PATHS)
    continue to work without changes.
    """
    e = env if env is not None else os.environ
    deps_raw = e.get("WITNESS_DEP_PATHS", "")
    envs_raw = e.get("WITNESS_REQUIRED_ENV_VARS", "")
    pids_raw = e.get("WITNESS_PIDFILE_PATHS", "")
    dep_paths = tuple(Path(p) for p in deps_raw.split(os.pathsep) if p)
    env_vars = tuple(v for v in envs_raw.split(os.pathsep) if v)
    pid_paths = tuple(Path(p) for p in pids_raw.split(os.pathsep) if p)
    return WitnessObserver.from_legacy(
        dep_paths=dep_paths, required_env_vars=env_vars, pidfile_paths=pid_paths
    )


def run_daemon(
    config: DaemonConfig,
    observer: WitnessObserver,
    *,
    auth_token: str | None = None,
    notify_ready: Callable[[], None] | None = None,
    install_signal_handlers: bool = True,
) -> WitnessDaemon:  # pragma: no cover -- integration-only entrypoint
    """Bind, signal-handler-install, then ``serve()`` blocking. Returns daemon on stop."""
    daemon = WitnessDaemon(
        config=config,
        observer=observer,
        auth_token=auth_token,
        notify_ready=notify_ready,
    )
    daemon.bind()

    if install_signal_handlers:
        def _on_signal(_signum: int, _frame: Any) -> None:
            daemon.stop()

        signal.signal(signal.SIGTERM, _on_signal)
        signal.signal(signal.SIGINT, _on_signal)

    try:
        daemon.serve()
    finally:
        daemon.drain()
        daemon.cleanup()
    return daemon


def main(argv: list[str] | None = None) -> int:  # pragma: no cover -- CLI glue
    parser = argparse.ArgumentParser(description="Witness IPC daemon.")
    parser.add_argument("--no-token", action="store_true", help="Skip TCP shared-secret token (UDS only).")
    args = parser.parse_args(argv)

    logging.basicConfig(level=os.environ.get("WITNESS_LOG_LEVEL", "INFO"))
    config = load_config_from_env()
    observer = build_observer_from_env()

    auth_token: str | None = None
    if config.transport == "tcp" and not args.no_token:
        auth_token = generate_auth_token()
        assert config.token_path is not None
        write_token_file(auth_token, config.token_path)

    run_daemon(
        config=config,
        observer=observer,
        auth_token=auth_token,
        notify_ready=sd_notify_ready,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
