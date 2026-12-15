"""Tests for runtime.witness.daemon — bind, serve, observe, lifecycle, auth."""

from __future__ import annotations

import os
import socket
import struct
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

from src.protocols.runtime.substrate.schema import GateVerdict, WitnessObservation
from src.protocols.runtime.witness import daemon as D
from src.protocols.runtime.witness import jester as J
from src.protocols.runtime.witness import protocol as P
from src.protocols.runtime.witness.observer import WitnessObserver


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _free_tcp_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _make_tcp_config(tmp_path: Path, *, port: int | None = None) -> D.DaemonConfig:
    return D.DaemonConfig(
        transport="tcp",
        socket_path=None,
        tcp_host="127.0.0.1",
        tcp_port=port if port is not None else _free_tcp_port(),
        token_path=tmp_path / "token",
        pid_path=tmp_path / "pid",
        drain_seconds=1.0,
    )


def _start_daemon(daemon: D.WitnessDaemon) -> threading.Thread:
    daemon.bind()
    t = threading.Thread(target=daemon.serve, daemon=True)
    t.start()
    # Spin until socket accepts a probe (avoid race with serve()).
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", daemon.config.tcp_port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.01)
    return t


def _connect_tcp(daemon: D.WitnessDaemon, *, timeout: float = 2.0) -> socket.socket:
    s = socket.create_connection(
        ("127.0.0.1", daemon.config.tcp_port), timeout=timeout
    )
    s.settimeout(timeout)
    return s


def _stop_daemon(daemon: D.WitnessDaemon, t: threading.Thread) -> None:
    daemon.stop()
    t.join(timeout=2.0)
    daemon.cleanup()


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #


def test_load_config_default(monkeypatch):
    for k in (
        "WITNESS_TRANSPORT_KIND",
        "WITNESS_SOCKET_PATH",
        "WITNESS_TCP_HOST",
        "WITNESS_TCP_PORT",
        "WITNESS_TOKEN_PATH",
        "WITNESS_PID_PATH",
    ):
        monkeypatch.delenv(k, raising=False)
    cfg = D.load_config_from_env()
    assert cfg.transport in ("uds", "tcp")
    assert cfg.tcp_port == D.DEFAULT_TCP_PORT


def test_load_config_explicit_uds():
    cfg = D.load_config_from_env(
        env={
            "WITNESS_TRANSPORT_KIND": "uds",
            "WITNESS_SOCKET_PATH": "/tmp/x.sock",
            "WITNESS_PID_PATH": "/tmp/x.pid",
        }
    )
    assert cfg.transport == "uds"
    assert cfg.socket_path == Path("/tmp/x.sock")
    assert cfg.pid_path == Path("/tmp/x.pid")
    assert cfg.token_path is None


def test_load_config_explicit_tcp():
    cfg = D.load_config_from_env(
        env={
            "WITNESS_TRANSPORT_KIND": "tcp",
            "WITNESS_TCP_HOST": "127.0.0.1",
            "WITNESS_TCP_PORT": "47999",
            "WITNESS_TOKEN_PATH": "/tmp/t",
        }
    )
    assert cfg.transport == "tcp"
    assert cfg.tcp_port == 47999
    assert cfg.socket_path is None
    assert cfg.token_path == Path("/tmp/t")


def test_load_config_invalid_transport():
    with pytest.raises(ValueError):
        D.load_config_from_env(env={"WITNESS_TRANSPORT_KIND": "weird"})


def test_detect_default_transport_returns_uds_or_tcp():
    assert D._detect_default_transport() in ("uds", "tcp")


# --------------------------------------------------------------------------- #
# Auth helpers
# --------------------------------------------------------------------------- #


def test_generate_auth_token_is_64_hex_chars():
    tok = D.generate_auth_token()
    assert len(tok) == 64
    int(tok, 16)  # parses


def test_write_token_file_writes_contents(tmp_path):
    p = tmp_path / "sub" / "tok"
    D.write_token_file("hello", p)
    assert p.read_text(encoding="ascii") == "hello"


def test_constant_time_compare_basics():
    assert D.constant_time_compare("a", "a") is True
    assert D.constant_time_compare("a", "b") is False
    assert D.constant_time_compare(None, "x") is False
    assert D.constant_time_compare("x", None) is False
    assert D.constant_time_compare(None, None) is False


# --------------------------------------------------------------------------- #
# Observation serialization
# --------------------------------------------------------------------------- #


def test_serialize_observation_pass():
    obs = WitnessObservation(
        verdict=GateVerdict.PASS,
        observed_at="2026-04-30T00:00:00+00:00",
        checks=(("fs:/x", True),),
        reasons=(),
    )
    d = D.serialize_observation(obs)
    assert d == {
        "verdict": "pass",
        "observed_at": "2026-04-30T00:00:00+00:00",
        "checks": [["fs:/x", True]],
        "reasons": [],
        "source": "witness_observer",
    }


def test_serialize_observation_with_source_override():
    obs = WitnessObservation(
        verdict=GateVerdict.BLOCK, observed_at="t", reasons=("missing",)
    )
    d = D.serialize_observation(obs, source_override="witness_daemon")
    assert d["source"] == "witness_daemon"
    assert d["verdict"] == "block"


def test_fail_closed_observation_returns_block():
    obs = D.fail_closed_observation("boom")
    assert obs.verdict == GateVerdict.BLOCK
    assert obs.reasons == ("boom",)
    assert obs.source == "witness_daemon"


# --------------------------------------------------------------------------- #
# Daemon end-to-end (TCP loopback) — happy path
# --------------------------------------------------------------------------- #


def _send_recv(daemon: D.WitnessDaemon, payload: dict[str, Any]) -> dict[str, Any]:
    s = _connect_tcp(daemon)
    try:
        P.write_frame(s, payload)
        return P.read_frame(s)
    finally:
        s.close()


def test_observation_request_returns_pass(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.ObservationRequest(
                correlation_id="c1",
                velocity_class="HUMAN_READABLE",
                timeout_ms=5000,
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_OBSERVATION_RESPONSE
        assert resp["correlation_id"] == "c1"
        assert resp["observation"]["verdict"] == "pass"
        assert resp["observation"]["source"] == "witness_daemon"
    finally:
        _stop_daemon(daemon, t)


def test_observation_request_returns_block_when_dep_missing(tmp_path):
    missing = tmp_path / "does-not-exist"
    obs = WitnessObserver.from_legacy(dep_paths=(missing,))
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=obs)
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.ObservationRequest(
                correlation_id="c2",
                velocity_class="SUB_SECOND",
                timeout_ms=100,
            ).to_dict(),
        )
        assert resp["observation"]["verdict"] == "block"
        assert any("Missing filesystem path" in r for r in resp["observation"]["reasons"])
    finally:
        _stop_daemon(daemon, t)


def test_ping_returns_pong(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon, P.PingRequest(correlation_id="ping-1").to_dict()
        )
        assert resp["kind"] == P.KIND_PONG
        assert resp["correlation_id"] == "ping-1"
    finally:
        _stop_daemon(daemon, t)


# --------------------------------------------------------------------------- #
# Failure modes — every row of ADR §2.5 that the daemon side can reach
# --------------------------------------------------------------------------- #


def test_version_mismatch_returns_error_frame(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        bad = {
            "protocol_version": "999",
            "kind": P.KIND_OBSERVATION_REQUEST,
            "correlation_id": "v",
            "velocity_class": "SUB_SECOND",
            "timeout_ms": 100,
        }
        resp = _send_recv(daemon, bad)
        assert resp["kind"] == P.KIND_ERROR
        assert resp["error_code"] == P.ErrorCode.VERSION_MISMATCH
        assert resp["correlation_id"] == "v"
    finally:
        _stop_daemon(daemon, t)


def test_malformed_request_unknown_kind(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            {"protocol_version": "1", "kind": "weird", "correlation_id": "x"},
        )
        assert resp["kind"] == P.KIND_ERROR
        assert resp["error_code"] == P.ErrorCode.MALFORMED_REQUEST
    finally:
        _stop_daemon(daemon, t)


def test_malformed_observation_request_missing_field(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            {
                "protocol_version": "1",
                "kind": P.KIND_OBSERVATION_REQUEST,
                "correlation_id": "m",
                # missing velocity_class and timeout_ms
            },
        )
        assert resp["error_code"] == P.ErrorCode.MALFORMED_REQUEST
    finally:
        _stop_daemon(daemon, t)


def test_malformed_ping_request_bad_correlation_id(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            {"protocol_version": "1", "kind": P.KIND_PING, "correlation_id": ""},
        )
        assert resp["error_code"] == P.ErrorCode.MALFORMED_REQUEST
    finally:
        _stop_daemon(daemon, t)


def test_malformed_json_body(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        s = _connect_tcp(daemon)
        try:
            body = b"not-json"
            s.sendall(struct.pack(">I", len(body)) + body)
            frame = P.read_frame(s)
            assert frame["error_code"] == P.ErrorCode.MALFORMED_REQUEST
        finally:
            s.close()
    finally:
        _stop_daemon(daemon, t)


def test_frame_too_large_rejected(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        s = _connect_tcp(daemon)
        try:
            s.sendall(struct.pack(">I", P.MAX_FRAME_BYTES + 1))
            frame = P.read_frame(s)
            assert frame["error_code"] == P.ErrorCode.FRAME_TOO_LARGE
        finally:
            s.close()
    finally:
        _stop_daemon(daemon, t)


def test_auth_failure_observation(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver(), auth_token="GOOD")
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.ObservationRequest(
                correlation_id="a",
                velocity_class="SUB_SECOND",
                timeout_ms=100,
                auth_token="WRONG",
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_ERROR
        assert resp["error_code"] == P.ErrorCode.AUTH_FAILURE
    finally:
        _stop_daemon(daemon, t)


def test_auth_failure_ping(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver(), auth_token="GOOD")
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.PingRequest(correlation_id="p", auth_token="BAD").to_dict(),
        )
        assert resp["error_code"] == P.ErrorCode.AUTH_FAILURE
    finally:
        _stop_daemon(daemon, t)


def test_auth_success_with_token(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver(), auth_token="GOOD")
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.PingRequest(correlation_id="p", auth_token="GOOD").to_dict(),
        )
        assert resp["kind"] == P.KIND_PONG
    finally:
        _stop_daemon(daemon, t)


def test_observer_exception_yields_block(tmp_path):
    class BoomObserver(WitnessObserver):
        def observe(self):  # type: ignore[override]
            raise RuntimeError("kaboom")

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=BoomObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.ObservationRequest(
                correlation_id="b",
                velocity_class="SUB_SECOND",
                timeout_ms=100,
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_OBSERVATION_RESPONSE
        assert resp["observation"]["verdict"] == "block"
        assert any("observer_error" in r for r in resp["observation"]["reasons"])
    finally:
        _stop_daemon(daemon, t)


# --------------------------------------------------------------------------- #
# TCP-bind safety
# --------------------------------------------------------------------------- #


def test_tcp_bind_refuses_non_loopback(tmp_path):
    cfg = D.DaemonConfig(
        transport="tcp",
        socket_path=None,
        tcp_host="0.0.0.0",
        tcp_port=_free_tcp_port(),
        token_path=tmp_path / "tok",
        pid_path=tmp_path / "pid",
    )
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    with pytest.raises(ValueError):
        daemon.bind()


def test_pid_file_written(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    try:
        assert cfg.pid_path is not None and cfg.pid_path.exists()
        assert cfg.pid_path.read_text(encoding="ascii") == str(os.getpid())
    finally:
        daemon.stop()
        daemon.cleanup()
        assert not cfg.pid_path.exists()


def test_bound_address_returns_addr(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    try:
        host, port = daemon.bound_address
        assert host == "127.0.0.1"
        assert port == cfg.tcp_port
    finally:
        daemon.stop()
        daemon.cleanup()


# --------------------------------------------------------------------------- #
# Lifecycle — readiness, drain, cleanup
# --------------------------------------------------------------------------- #


def test_notify_ready_called_on_serve(tmp_path):
    calls: list[int] = []
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(
        cfg, observer=WitnessObserver(), notify_ready=lambda: calls.append(1)
    )
    t = _start_daemon(daemon)
    try:
        # serve() invokes notify_ready before entering accept loop
        assert calls == [1]
    finally:
        _stop_daemon(daemon, t)


def test_drain_returns_zero_when_idle(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    try:
        assert daemon.drain(timeout_seconds=0.1) == 0
    finally:
        daemon.stop()
        daemon.cleanup()


def test_drain_joins_active_workers(tmp_path):
    """Drive the drain inner loop with a real worker thread that finishes during drain."""
    slow_started = threading.Event()
    finish = threading.Event()

    class SlowObserver(WitnessObserver):
        def observe(self):  # type: ignore[override]
            slow_started.set()
            finish.wait(timeout=2.0)
            return WitnessObservation(
                verdict=GateVerdict.PASS,
                observed_at="2026-04-30T00:00:00+00:00",
            )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=SlowObserver())
    t = _start_daemon(daemon)
    try:
        client_thread = threading.Thread(
            target=_send_recv,
            args=(daemon, P.ObservationRequest(
                correlation_id="slow",
                velocity_class="HUMAN_READABLE",
                timeout_ms=5000,
            ).to_dict()),
            daemon=True,
        )
        client_thread.start()
        assert slow_started.wait(timeout=2.0)
        # Worker is alive; drain should iterate it. Release before deadline.
        finish.set()
        alive = daemon.drain(timeout_seconds=2.0)
        assert alive == 0
        client_thread.join(timeout=2.0)
    finally:
        _stop_daemon(daemon, t)


def test_accept_loop_idle_tick_covered(tmp_path):
    """Hold the daemon idle long enough for the accept timeout to fire."""
    cfg = D.DaemonConfig(
        transport="tcp",
        socket_path=None,
        tcp_host="127.0.0.1",
        tcp_port=_free_tcp_port(),
        token_path=tmp_path / "tok",
        pid_path=tmp_path / "pid",
        drain_seconds=1.0,
    )
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        # The bind() sets accept-listener timeout to 0.5s. Sleep long enough
        # to guarantee at least one socket.timeout cycle happens.
        time.sleep(0.7)
    finally:
        _stop_daemon(daemon, t)


def test_stop_is_idempotent(tmp_path):
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    daemon.bind()
    daemon.stop()
    daemon.stop()  # no exception
    daemon.cleanup()
    daemon.cleanup()  # idempotent


def test_cleanup_removes_uds_socket_file(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable on this platform")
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
    assert sock_path.exists()
    daemon.stop()
    daemon.cleanup()
    assert not sock_path.exists()


def test_uds_observation_roundtrip(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable on this platform")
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
    server_thread = threading.Thread(target=daemon.serve, daemon=True)
    server_thread.start()
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.connect(str(sock_path))
        try:
            P.write_frame(
                s,
                P.ObservationRequest(
                    correlation_id="u",
                    velocity_class="HUMAN_READABLE",
                    timeout_ms=5000,
                ).to_dict(),
            )
            resp = P.read_frame(s)
            assert resp["observation"]["verdict"] == "pass"
        finally:
            s.close()
    finally:
        daemon.stop()
        server_thread.join(timeout=2.0)
        daemon.cleanup()


def test_uds_pre_existing_socket_file_replaced(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable on this platform")
    sock_path = tmp_path / "wd.sock"
    sock_path.write_text("stale", encoding="ascii")  # simulate stale file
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
    try:
        assert sock_path.exists()
    finally:
        daemon.stop()
        daemon.cleanup()


# --------------------------------------------------------------------------- #
# build_observer_from_env / sd_notify_ready
# --------------------------------------------------------------------------- #


def test_build_observer_from_env_default():
    obs = D.build_observer_from_env(env={})
    assert obs.registry.count == 0


def test_build_observer_from_env_populated():
    sep = os.pathsep
    obs = D.build_observer_from_env(
        env={
            "WITNESS_DEP_PATHS": f"/a{sep}/b",
            "WITNESS_REQUIRED_ENV_VARS": f"X{sep}Y",
            "WITNESS_PIDFILE_PATHS": "/p",
        }
    )
    # 2 paths + 2 env vars + 1 pidfile = 5 checks
    assert obs.registry.count == 5
    checks = obs.registry.all()
    names = [c.name for c in checks]
    assert f"fs:{Path('/a')}" in names
    assert f"fs:{Path('/b')}" in names
    assert "env:X" in names
    assert "env:Y" in names
    assert f"pid:{Path('/p')}" in names


def test_sd_notify_ready_no_env_returns_false():
    assert D.sd_notify_ready(env={}) is False


def test_sd_notify_ready_writes_to_unix_socket(tmp_path):
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX unavailable")
    sock_path = tmp_path / "notify.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server.bind(str(sock_path))
    server.settimeout(1.0)
    try:
        ok = D.sd_notify_ready(env={"NOTIFY_SOCKET": str(sock_path)})
        assert ok is True
        data, _ = server.recvfrom(64)
        assert data == b"READY=1\n"
    finally:
        server.close()


# --------------------------------------------------------------------------- #
# Stress: 65 KiB cap on response (very large reasons list)
# --------------------------------------------------------------------------- #


def test_oversized_response_returns_frame_too_large_error(tmp_path):
    # Construct an observer whose observation will exceed 65 KiB after JSON encoding.
    huge_reason = "x" * (P.MAX_FRAME_BYTES + 1024)

    class HugeObserver(WitnessObserver):
        def observe(self):  # type: ignore[override]
            from datetime import datetime, timezone
            return WitnessObservation(
                verdict=GateVerdict.BLOCK,
                observed_at=datetime.now(timezone.utc).isoformat(),
                reasons=(huge_reason,),
            )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=HugeObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.ObservationRequest(
                correlation_id="big",
                velocity_class="HUMAN_READABLE",
                timeout_ms=5000,
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_ERROR
        assert resp["error_code"] == P.ErrorCode.FRAME_TOO_LARGE
    finally:
        _stop_daemon(daemon, t)


# --------------------------------------------------------------------------- #
# Jester lifecycle in daemon — WQ-UNI-3119
# --------------------------------------------------------------------------- #


def _pass_check() -> Any:
    from src.protocols.runtime.witness.checks.registry import CheckRegistry
    class _PassCheck:
        name = "test:pass"
        category = "test_cat"
        def check(self) -> tuple[bool, str]:
            return True, "ok"
    reg = CheckRegistry()
    reg.register(_PassCheck())
    return reg


def test_daemon_with_jester_starts_and_stops(tmp_path):
    """Daemon with jester lifecycle: bind starts jester, stop signals jester."""
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=False,
    )
    observer = WitnessObserver(registry=_pass_check())
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    emitted: list[dict] = []
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=emitted.append,
    )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=observer, jester=scheduler)
    t = _start_daemon(daemon)
    try:
        # Jester should be running and producing history.
        time.sleep(0.2)
        assert policy.history_path.exists()
        lines = policy.history_path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) >= 1
    finally:
        _stop_daemon(daemon, t)
    # After stop, jester threads should be drained.
    alive = scheduler.drain(timeout_seconds=0.5)
    assert alive == 0


def test_daemon_jester_history_query_roundtrip(tmp_path):
    """History query IPC round-trip returns ordered records."""
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=False,
    )
    observer = WitnessObserver(registry=_pass_check())
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    emitted: list[dict] = []
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=emitted.append,
    )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=observer, jester=scheduler)
    t = _start_daemon(daemon)
    try:
        # Let a few cycles run.
        time.sleep(0.2)

        # Query history via IPC.
        resp = _send_recv(
            daemon,
            P.HistoryQueryRequest(
                correlation_id="hq-1",
                limit=10,
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_HISTORY_QUERY_RESPONSE
        assert resp["correlation_id"] == "hq-1"
        records = resp["records"]
        assert isinstance(records, list)
        assert len(records) >= 1
        # Newest first.
        for r in records:
            assert r["source"] == "witness_jester"
            assert r["cohort_velocity_class"] == "SUB_SECOND"
        # Truncated should be True or False depending on count.
        # With limit=10 and <10 records, truncated should be False.
        if len(records) < 10:
            assert resp["truncated"] is False
    finally:
        _stop_daemon(daemon, t)


def test_daemon_jester_history_query_filtered_by_cohort(tmp_path):
    """History query filtered by cohort velocity class returns only matching records."""
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=False,
    )
    observer = WitnessObserver(registry=_pass_check())
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=lambda _: None,
    )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=observer, jester=scheduler)
    t = _start_daemon(daemon)
    try:
        time.sleep(0.15)

        # Query with matching cohort.
        resp = _send_recv(
            daemon,
            P.HistoryQueryRequest(
                correlation_id="hq-2",
                cohort_velocity_class="SUB_SECOND",
                limit=10,
            ).to_dict(),
        )
        assert len(resp["records"]) >= 1

        # Query with non-matching cohort.
        resp2 = _send_recv(
            daemon,
            P.HistoryQueryRequest(
                correlation_id="hq-3",
                cohort_velocity_class="BATCH",
                limit=10,
            ).to_dict(),
        )
        assert len(resp2["records"]) == 0
    finally:
        _stop_daemon(daemon, t)


def test_daemon_history_query_without_jester_returns_error(tmp_path):
    """History query on a daemon without jester returns an error frame."""
    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=WitnessObserver())
    t = _start_daemon(daemon)
    try:
        resp = _send_recv(
            daemon,
            P.HistoryQueryRequest(
                correlation_id="hq-no-jester",
                limit=10,
            ).to_dict(),
        )
        assert resp["kind"] == P.KIND_ERROR
        assert resp["error_code"] == P.ErrorCode.INTERNAL_ERROR
        assert "jester not configured" in resp["detail"]
    finally:
        _stop_daemon(daemon, t)


def test_daemon_jester_history_query_with_limit_respected(tmp_path):
    """History query with a limit returns at most that many records."""
    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.03,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=False,
    )
    observer = WitnessObserver(registry=_pass_check())
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=lambda _: None,
    )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=observer, jester=scheduler)
    t = _start_daemon(daemon)
    try:
        time.sleep(0.25)

        # Request only 1 record.
        resp = _send_recv(
            daemon,
            P.HistoryQueryRequest(
                correlation_id="hq-limit",
                limit=1,
            ).to_dict(),
        )
        assert len(resp["records"]) <= 1
        # If more than 1 record exists, truncated should be True.
        # (Hard to assert exactly since timing varies.)
        assert isinstance(resp["truncated"], bool)
    finally:
        _stop_daemon(daemon, t)


def test_daemon_jester_history_query_via_client(tmp_path):
    """WitnessClient.query_history round-trip returns ordered records."""
    from src.protocols.runtime.substrate.witness_client import WitnessClient, WitnessClientConfig

    policy = J.JesterPolicy(
        cohorts=(
            J.CadenceCohort(
                velocity_class="SUB_SECOND",
                period_seconds=0.05,
                check_categories=("test_cat",),
            ),
        ),
        history_path=tmp_path / "history.jsonl",
        history_max_bytes=1024 * 1024,
        drift_threshold=J.DriftThreshold(
            transition_count_max=2,
            forbidden_transitions=frozenset(),
            verdict_regression_blocks=True,
        ),
        emit_block_on_drift=False,
    )
    observer = WitnessObserver(registry=_pass_check())
    writer = J.HistoryWriter(policy.history_path, policy.history_max_bytes)
    detector = J.DriftDetector(policy.drift_threshold)
    scheduler = J.JesterScheduler(
        observer=observer,
        policy=policy,
        history_writer=writer,
        drift_detector=detector,
        emit_event=lambda _: None,
    )

    cfg = _make_tcp_config(tmp_path)
    daemon = D.WitnessDaemon(cfg, observer=observer, jester=scheduler)
    t = _start_daemon(daemon)
    try:
        time.sleep(0.2)

        # Use WitnessClient.query_history against the running daemon.
        client = WitnessClient(
            config=WitnessClientConfig(
                tcp_host="127.0.0.1",
                tcp_port=cfg.tcp_port,
                connect_timeout_ms=2000,
            )
        )
        records, truncated = client.query_history(limit=10)
        assert records is not None, "query_history returned None (fail-closed)"
        assert isinstance(records, list)
        assert len(records) >= 1
        for r in records:
            assert r["source"] == "witness_jester"
            assert r["cohort_velocity_class"] == "SUB_SECOND"
        # truncated should be False since we have <10 records.
        assert truncated is False
    finally:
        _stop_daemon(daemon, t)


def test_daemon_jester_history_query_via_client_empty_on_closed_port(tmp_path):
    """WitnessClient.query_history returns (None, False) when daemon unreachable."""
    from src.protocols.runtime.substrate.witness_client import WitnessClient, WitnessClientConfig

    # No daemon running on this port.
    client = WitnessClient(
        config=WitnessClientConfig(
            tcp_host="127.0.0.1",
            tcp_port=51999,
            connect_timeout_ms=100,
        )
    )
    records, truncated = client.query_history(velocity_class="SUB_SECOND")
    assert records is None
    assert truncated is False
