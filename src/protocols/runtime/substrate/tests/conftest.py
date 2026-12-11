"""Substrate test conftest — pin Witness transport + mock-daemon fixture.

Production runpack sets ``WITNESS_TRANSPORT=ipc`` (fail-closed default). Unit
tests targeting :class:`GateIntegrator` should not require a live Witness
daemon, so we pin the dev default here per joint ADR
``team/handoffs/WQ-UNI-3117_3120_joint_adr.md`` §2.9.

Provides :func:`mock_daemon` — a TCP-loopback fake of the Witness daemon
that runs a caller-supplied handler per accepted connection. Used by
``test_witness_client.py`` and ``test_witness_client_fail_closed.py``.
"""

from __future__ import annotations

import socket
import threading
import time
from typing import Any, Callable

import pytest

from src.protocols.runtime.witness.protocol import read_frame


HandlerFn = Callable[[socket.socket, dict[str, Any]], None]


class MockDaemon:
    """One-request-per-connection TCP-loopback fake.

    The handler is invoked with ``(conn, request_frame)`` for each accepted
    connection. It is responsible for writing the response (or doing nothing
    to simulate a hang).
    """

    def __init__(self, handler: HandlerFn, *, accept_delay_s: float = 0.0) -> None:
        self.handler = handler
        self.accept_delay_s = accept_delay_s
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(8)
        self._sock.settimeout(0.2)
        self.host, self.port = self._sock.getsockname()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> "MockDaemon":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if self.accept_delay_s:
                threading.Thread(
                    target=self._delayed_handle, args=(conn,), daemon=True
                ).start()
                continue
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _delayed_handle(self, conn: socket.socket) -> None:
        try:
            time.sleep(self.accept_delay_s)
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _handle(self, conn: socket.socket) -> None:
        conn.settimeout(2.0)
        try:
            try:
                frame = read_frame(conn)
            except Exception:
                return
            try:
                self.handler(conn, frame)
            except Exception:
                return
        finally:
            try:
                conn.close()
            except OSError:
                pass


@pytest.fixture(autouse=True)
def _default_witness_transport_in_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default ``WITNESS_TRANSPORT=in_process`` for substrate unit tests."""
    monkeypatch.setenv("WITNESS_TRANSPORT", "in_process")


@pytest.fixture
def mock_daemon():
    """Spawn ephemeral TCP-loopback mock daemons; auto-cleanup on teardown."""
    daemons: list[MockDaemon] = []

    def factory(handler: HandlerFn, *, accept_delay_s: float = 0.0) -> MockDaemon:
        d = MockDaemon(handler, accept_delay_s=accept_delay_s).start()
        daemons.append(d)
        return d

    yield factory
    for d in daemons:
        d.stop()
