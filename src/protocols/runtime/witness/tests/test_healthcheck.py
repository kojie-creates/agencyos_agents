"""Tests for runtime.witness.healthcheck — ping CLI."""

from __future__ import annotations

import socket
import struct
import threading
import time
from pathlib import Path

import pytest

from src.protocols.runtime.witness import daemon as D
from src.protocols.runtime.witness import healthcheck as H
from src.protocols.runtime.witness import protocol as P
from src.protocols.runtime.witness.observer import WitnessObserver


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _start_tcp_daemon(tmp_path, *, auth_token=None) -> tuple[D.WitnessDaemon, threading.Thread]:
    cfg = D.DaemonConfig(
        transport="tcp",
        socket_path=None,
        tcp_host="127.0.0.1",
        tcp_port=_free_port(),
        token_path=tmp_path / "tok",
        pid_path=tmp_path / "pid",
    )
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver(), auth_token=auth_token)
    daemon.bind()
    t = threading.Thread(target=daemon.serve, daemon=True)
    t.start()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", cfg.tcp_port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.01)
    return daemon, t


def test_ping_tcp_success(tmp_path):
    daemon, t = _start_tcp_daemon(tmp_path)
    try:
        rc = H.ping(
            "tcp",
            socket_path=None,
            host="127.0.0.1",
            port=daemon.config.tcp_port,
            auth_token=None,
            timeout=2.0,
        )
        assert rc == H.EXIT_OK
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()


def test_ping_tcp_auth_failure(tmp_path):
    daemon, t = _start_tcp_daemon(tmp_path, auth_token="REAL")
    try:
        rc = H.ping(
            "tcp",
            socket_path=None,
            host="127.0.0.1",
            port=daemon.config.tcp_port,
            auth_token="WRONG",
            timeout=2.0,
        )
        assert rc == H.EXIT_PROTOCOL_FAIL
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()


def test_ping_connect_refused_returns_io_fail(tmp_path):
    rc = H.ping(
        "tcp",
        socket_path=None,
        host="127.0.0.1",
        port=_free_port(),
        auth_token=None,
        timeout=0.5,
    )
    assert rc == H.EXIT_IO_FAIL


def test_ping_non_loopback_refused():
    rc = H.ping(
        "tcp",
        socket_path=None,
        host="8.8.8.8",
        port=80,
        auth_token=None,
        timeout=0.5,
    )
    assert rc == H.EXIT_IO_FAIL


def test_ping_uds_success(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable")
    sock_path = tmp_path / "wd.sock"
    cfg = D.DaemonConfig(
        transport="uds",
        socket_path=sock_path,
        tcp_host="127.0.0.1",
        tcp_port=0,
        token_path=None,
        pid_path=tmp_path / "pid",
    )
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    t = threading.Thread(target=daemon.serve, daemon=True)
    t.start()
    try:
        rc = H.ping(
            "uds",
            socket_path=sock_path,
            host="127.0.0.1",
            port=0,
            auth_token=None,
            timeout=2.0,
        )
        assert rc == H.EXIT_OK
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()


def test_ping_uds_no_path_returns_io_fail():
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable")
    rc = H.ping(
        "uds",
        socket_path=None,
        host="127.0.0.1",
        port=0,
        auth_token=None,
        timeout=0.5,
    )
    assert rc == H.EXIT_IO_FAIL


def test_ping_version_mismatch(tmp_path, monkeypatch):
    """Daemon serves protocol_version=1; force the client to expect a different one."""
    daemon, t = _start_tcp_daemon(tmp_path)
    try:
        # Server responds with v1; client validates against PROTOCOL_VERSION.
        # Patch PROTOCOL_VERSION temporarily to force a mismatch on the client side.
        original = P.PROTOCOL_VERSION
        monkeypatch.setattr(P, "PROTOCOL_VERSION", "999")
        rc = H.ping(
            "tcp",
            socket_path=None,
            host="127.0.0.1",
            port=daemon.config.tcp_port,
            auth_token=None,
            timeout=2.0,
        )
        # The healthcheck sends a v999 ping (because PROTOCOL_VERSION patched);
        # daemon replies error.version_mismatch — protocol fail.
        assert rc == H.EXIT_PROTOCOL_FAIL
        monkeypatch.setattr(P, "PROTOCOL_VERSION", original)
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()


def test_ping_correlation_id_mismatch(tmp_path):
    """Spin a fake server that returns the wrong correlation_id."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()

    def serve():
        conn, _ = listener.accept()
        try:
            P.read_frame(conn)
            P.write_frame(
                conn,
                {
                    "protocol_version": "1",
                    "kind": P.KIND_PONG,
                    "correlation_id": "DIFFERENT",
                },
            )
        finally:
            conn.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    try:
        rc = H.ping(
            "tcp",
            socket_path=None,
            host=host,
            port=port,
            auth_token=None,
            timeout=2.0,
        )
        assert rc == H.EXIT_PROTOCOL_FAIL
    finally:
        listener.close()
        t.join(timeout=2.0)


def test_ping_unexpected_kind(tmp_path):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()

    def serve():
        conn, _ = listener.accept()
        try:
            req = P.read_frame(conn)
            P.write_frame(
                conn,
                {
                    "protocol_version": "1",
                    "kind": "weird",
                    "correlation_id": req.get("correlation_id"),
                },
            )
        finally:
            conn.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    try:
        rc = H.ping("tcp", socket_path=None, host=host, port=port, auth_token=None, timeout=2.0)
        assert rc == H.EXIT_PROTOCOL_FAIL
    finally:
        listener.close()
        t.join(timeout=2.0)


def test_ping_io_error_on_truncated_response(tmp_path):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    host, port = listener.getsockname()

    def serve():
        conn, _ = listener.accept()
        try:
            P.read_frame(conn)
            conn.sendall(struct.pack(">I", 100) + b"oops")  # truncated
        finally:
            conn.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    try:
        rc = H.ping("tcp", socket_path=None, host=host, port=port, auth_token=None, timeout=2.0)
        assert rc == H.EXIT_IO_FAIL
    finally:
        listener.close()
        t.join(timeout=2.0)


def test_read_token_returns_none_when_missing(tmp_path):
    assert H._read_token(tmp_path / "nope") is None


def test_read_token_returns_contents(tmp_path):
    p = tmp_path / "t"
    p.write_text("abc\n", encoding="ascii")
    assert H._read_token(p) == "abc"


def test_read_token_returns_none_when_path_is_none():
    assert H._read_token(None) is None


def test_main_dispatches_to_ping_tcp(tmp_path):
    daemon, t = _start_tcp_daemon(tmp_path)
    try:
        rc = H.main(
            argv=[
                "--transport", "tcp",
                "--host", "127.0.0.1",
                "--port", str(daemon.config.tcp_port),
                "--timeout", "2.0",
            ],
            env={},
        )
        assert rc == H.EXIT_OK
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()


def test_main_uds_with_token_path(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable")
    sock_path = tmp_path / "wd.sock"
    cfg = D.DaemonConfig(
        transport="uds",
        socket_path=sock_path,
        tcp_host="127.0.0.1",
        tcp_port=0,
        token_path=None,
        pid_path=tmp_path / "pid",
    )
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    t = threading.Thread(target=daemon.serve, daemon=True)
    t.start()
    try:
        rc = H.main(
            argv=[
                "--transport", "uds",
                "--socket-path", str(sock_path),
                "--timeout", "2.0",
            ],
            env={},
        )
        assert rc == H.EXIT_OK
    finally:
        daemon.stop()
        t.join(timeout=2.0)
        daemon.cleanup()
