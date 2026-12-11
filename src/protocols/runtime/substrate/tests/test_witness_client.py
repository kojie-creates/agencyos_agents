"""WitnessClient — happy-path + protocol round-trip tests (WQ-UNI-3120).

Drives :class:`runtime.substrate.witness_client.WitnessClient` against a
mock daemon bound to a TCP-loopback (universally portable; the daemon's UDS
path is exercised in 3117 daemon tests).
"""

from __future__ import annotations

import socket
from datetime import datetime, timezone
from typing import Any

import pytest

from src.protocols.runtime.state.witness_bandwidth import DEFAULT_LATENCY_BOUNDS
from src.protocols.runtime.substrate.schema import GateVerdict
from src.protocols.runtime.substrate.tests.conftest import MockDaemon
from src.protocols.runtime.substrate.witness_client import (
    ClientBlockReason,
    WitnessClient,
    WitnessClientConfig,
    resolve_timeout_ms,
)
from src.protocols.runtime.witness.protocol import (
    ObservationResponse,
    parse_observation_request,
    validate_protocol_version,
    write_frame,
)


HandlerFn = Any  # Callable[[socket.socket, dict], None]


def _client_for(daemon: MockDaemon, **kw: Any) -> WitnessClient:
    cfg = WitnessClientConfig(
        socket_path=None,  # force TCP path
        tcp_host=daemon.host,
        tcp_port=daemon.port,
        **kw,
    )
    return WitnessClient(cfg)


def _ok_handler(verdict: str = "pass", reasons: tuple[str, ...] = ()) -> HandlerFn:
    """Return a handler that responds with a well-formed ObservationResponse."""

    def handler(conn: socket.socket, frame: dict[str, Any]) -> None:
        validate_protocol_version(frame)
        req = parse_observation_request(frame)
        write_frame(
            conn,
            ObservationResponse(
                correlation_id=req.correlation_id,
                observation={
                    "verdict": verdict,
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "checks": [["fs:/tmp/x", True]],
                    "reasons": list(reasons),
                    "source": "witness_daemon",
                },
            ).to_dict(),
        )

    return handler


# --------------------------------------------------------------------------- #
# Tests — happy paths + sanity
# --------------------------------------------------------------------------- #


class TestResolveTimeoutMs:
    def test_sub_second(self) -> None:
        assert resolve_timeout_ms("SUB_SECOND") == DEFAULT_LATENCY_BOUNDS["SUB_SECOND"]

    def test_human_readable(self) -> None:
        assert (
            resolve_timeout_ms("HUMAN_READABLE")
            == DEFAULT_LATENCY_BOUNDS["HUMAN_READABLE"]
        )

    def test_batch(self) -> None:
        assert resolve_timeout_ms("BATCH") == DEFAULT_LATENCY_BOUNDS["BATCH"]

    def test_unknown_raises(self) -> None:
        with pytest.raises(ValueError):
            resolve_timeout_ms("FOREVER")


class TestWitnessClientConfigFromEnv:
    def test_defaults(self) -> None:
        cfg = WitnessClientConfig.from_env(env={})
        assert cfg.socket_path is None
        assert cfg.tcp_host == "127.0.0.1"
        assert cfg.tcp_port == 47451
        assert cfg.auth_token is None

    def test_from_env_with_socket_and_port(self, tmp_path) -> None:
        cfg = WitnessClientConfig.from_env(
            env={
                "WITNESS_SOCKET_PATH": str(tmp_path / "w.sock"),
                "WITNESS_TCP_HOST": "127.0.0.1",
                "WITNESS_TCP_PORT": "47999",
            }
        )
        assert cfg.socket_path == tmp_path / "w.sock"
        assert cfg.tcp_port == 47999

    def test_from_env_reads_token_file(self, tmp_path) -> None:
        token_path = tmp_path / "token"
        token_path.write_text("secrettoken\n", encoding="ascii")
        cfg = WitnessClientConfig.from_env(
            env={"WITNESS_TOKEN_PATH": str(token_path)}
        )
        assert cfg.auth_token == "secrettoken"

    def test_from_env_token_path_missing(self, tmp_path) -> None:
        cfg = WitnessClientConfig.from_env(
            env={"WITNESS_TOKEN_PATH": str(tmp_path / "missing")}
        )
        assert cfg.auth_token is None

    def test_from_env_token_file_empty(self, tmp_path) -> None:
        tp = tmp_path / "empty"
        tp.write_text("", encoding="ascii")
        cfg = WitnessClientConfig.from_env(env={"WITNESS_TOKEN_PATH": str(tp)})
        assert cfg.auth_token is None

    def test_from_env_real_environ_branch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("WITNESS_TCP_PORT", "47777")
        monkeypatch.delenv("WITNESS_SOCKET_PATH", raising=False)
        monkeypatch.delenv("WITNESS_TOKEN_PATH", raising=False)
        cfg = WitnessClientConfig.from_env()
        assert cfg.tcp_port == 47777


class TestWitnessClientHappyPath:
    def test_observe_returns_pass(self, mock_daemon) -> None:
        d = mock_daemon(_ok_handler(verdict="pass"))
        client = _client_for(d)
        obs = client.observe(velocity_class="HUMAN_READABLE")
        assert obs.verdict == GateVerdict.PASS
        assert obs.source == "witness_daemon"
        assert obs.checks == (("fs:/tmp/x", True),)

    def test_observe_returns_block_passthrough(self, mock_daemon) -> None:
        d = mock_daemon(_ok_handler(verdict="block", reasons=("missing dep",)))
        client = _client_for(d)
        obs = client.observe(velocity_class="HUMAN_READABLE")
        assert obs.verdict == GateVerdict.BLOCK
        assert "missing dep" in obs.reasons

    def test_observe_default_velocity_class(self, mock_daemon) -> None:
        captured: dict[str, Any] = {}

        def handler(conn: socket.socket, frame: dict[str, Any]) -> None:
            captured.update(frame)
            _ok_handler()(conn, frame)

        d = mock_daemon(handler)
        client = _client_for(d)
        obs = client.observe()  # default
        assert obs.verdict == GateVerdict.PASS
        assert captured["velocity_class"] == "HUMAN_READABLE"
        assert captured["timeout_ms"] == DEFAULT_LATENCY_BOUNDS["HUMAN_READABLE"]

    def test_observe_sub_second_timeout_propagated(self, mock_daemon) -> None:
        captured: dict[str, Any] = {}

        def handler(conn: socket.socket, frame: dict[str, Any]) -> None:
            captured.update(frame)
            _ok_handler()(conn, frame)

        d = mock_daemon(handler)
        client = _client_for(d)
        client.observe(velocity_class="SUB_SECOND")
        assert captured["timeout_ms"] == DEFAULT_LATENCY_BOUNDS["SUB_SECOND"]

    def test_observe_correlation_id_round_trip(self, mock_daemon) -> None:
        captured: dict[str, Any] = {}

        def handler(conn: socket.socket, frame: dict[str, Any]) -> None:
            captured.update(frame)
            _ok_handler()(conn, frame)

        d = mock_daemon(handler)
        client = _client_for(d)
        client.observe()
        # uuid4 string
        assert isinstance(captured["correlation_id"], str)
        assert len(captured["correlation_id"]) > 0

    def test_observe_auth_token_propagated(self, mock_daemon) -> None:
        captured: dict[str, Any] = {}

        def handler(conn: socket.socket, frame: dict[str, Any]) -> None:
            captured.update(frame)
            _ok_handler()(conn, frame)

        d = mock_daemon(handler)
        client = _client_for(d, auth_token="abc123")
        client.observe()
        assert captured["auth_token"] == "abc123"

    def test_default_constructor_no_config(self) -> None:
        # Default constructor should not raise; observe will fail-closed since
        # there's no daemon to talk to (covered in fail-closed tests).
        client = WitnessClient()
        assert isinstance(client.config, WitnessClientConfig)


class TestInternalUnits:
    """Direct exercises of internal helpers (covers branches awkward via IPC)."""

    def test_open_socket_oserror_on_connect_returns_block(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Patch socket.socket to a class whose connect raises a generic OSError
        # (errno not refused/timeout). Should map to DAEMON_UNREACHABLE via the
        # outer catch in _connect_or_block.
        real_socket = socket.socket

        class BoomSocket:
            def __init__(self, *a, **kw) -> None:
                self._real = real_socket(*a, **kw)

            def settimeout(self, t) -> None:  # pragma: no cover -- delegate
                self._real.settimeout(t)

            def connect(self, addr) -> None:
                raise OSError(99, "boom")

            def close(self) -> None:
                self._real.close()

            def __getattr__(self, name):  # pragma: no cover -- delegate
                return getattr(self._real, name)

        monkeypatch.setattr(socket, "socket", BoomSocket)
        client = WitnessClient(
            WitnessClientConfig(socket_path=None, tcp_host="127.0.0.1", tcp_port=1)
        )
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_UNREACHABLE

    def test_send_oserror_returns_block(
        self, monkeypatch: pytest.MonkeyPatch, mock_daemon
    ) -> None:
        # Force write_frame to raise OSError after a successful connect.
        from src.protocols.runtime.substrate import witness_client as wc_mod

        def boom(sock, payload):  # noqa: ANN001
            raise OSError("send broke")

        d = mock_daemon(lambda c, f: None)  # daemon never responds
        monkeypatch.setattr(wc_mod, "write_frame", boom)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_UNREACHABLE

    def test_send_socket_timeout_returns_request_timeout(
        self, monkeypatch: pytest.MonkeyPatch, mock_daemon
    ) -> None:
        from src.protocols.runtime.substrate import witness_client as wc_mod

        def boom(sock, payload):  # noqa: ANN001
            raise socket.timeout("send took too long")

        d = mock_daemon(lambda c, f: None)
        monkeypatch.setattr(wc_mod, "write_frame", boom)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.REQUEST_TIMEOUT

    def test_send_frame_too_large_returns_block(
        self, monkeypatch: pytest.MonkeyPatch, mock_daemon
    ) -> None:
        from src.protocols.runtime.substrate import witness_client as wc_mod
        from src.protocols.runtime.witness.protocol import FrameTooLargeError

        def boom(sock, payload):  # noqa: ANN001
            raise FrameTooLargeError("outbound too big")

        d = mock_daemon(lambda c, f: None)
        monkeypatch.setattr(wc_mod, "write_frame", boom)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.FRAME_TOO_LARGE

    def test_read_oserror_returns_daemon_unreachable(
        self, monkeypatch: pytest.MonkeyPatch, mock_daemon
    ) -> None:
        from src.protocols.runtime.substrate import witness_client as wc_mod

        def real_write(sock, payload):  # noqa: ANN001
            return wc_mod.write_frame.__wrapped__(sock, payload)  # pragma: no cover

        def boom_read(sock):  # noqa: ANN001
            raise OSError("read broke")

        d = mock_daemon(lambda c, f: None)
        monkeypatch.setattr(wc_mod, "read_frame", boom_read)
        client = _client_for(d)
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_UNREACHABLE

    def test_connection_refused_returns_daemon_unreachable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real_socket = socket.socket

        class RefusedSocket:
            def __init__(self, *a, **kw) -> None:
                self._real = real_socket(*a, **kw)

            def settimeout(self, t) -> None:  # pragma: no cover -- delegate
                self._real.settimeout(t)

            def connect(self, addr) -> None:
                raise ConnectionRefusedError(111, "refused")

            def close(self) -> None:
                self._real.close()

            def __getattr__(self, name):  # pragma: no cover -- delegate
                return getattr(self._real, name)

        monkeypatch.setattr(socket, "socket", RefusedSocket)
        client = WitnessClient(
            WitnessClientConfig(socket_path=None, tcp_host="127.0.0.1", tcp_port=1)
        )
        obs = client.observe()
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_UNREACHABLE

    def test_deserialize_empty_observed_at_raises(self) -> None:
        from src.protocols.runtime.substrate.witness_client import _deserialize_observation

        with pytest.raises(ValueError):
            _deserialize_observation(
                {"verdict": "pass", "observed_at": ""}
            )

    def test_deserialize_skips_malformed_check_pairs(self) -> None:
        from src.protocols.runtime.substrate.witness_client import _deserialize_observation

        obs = _deserialize_observation(
            {
                "verdict": "pass",
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "checks": [["fs:/a", True], "not-a-pair", ["only-one"]],
                "reasons": ["r1"],
            }
        )
        assert obs.verdict == GateVerdict.PASS
        assert obs.checks == (("fs:/a", True),)


class TestSocketPathBranch:
    def test_uds_path_used_when_set_and_supported(self, tmp_path) -> None:
        # If AF_UNIX is available we pick the UDS path; we don't actually need
        # the daemon to be live — we only verify the connect attempt blocks,
        # which exercises the UDS branch.
        if not hasattr(socket, "AF_UNIX"):
            pytest.skip("AF_UNIX not available on this platform")
        cfg = WitnessClientConfig(socket_path=tmp_path / "missing.sock")
        client = WitnessClient(cfg)
        obs = client.observe(velocity_class="HUMAN_READABLE")
        assert obs.verdict == GateVerdict.BLOCK
        assert obs.reasons[0] == ClientBlockReason.DAEMON_UNREACHABLE
