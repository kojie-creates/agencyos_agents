"""Witness daemon healthcheck CLI — sends a ping, expects a pong.

Used by container HEALTHCHECK and operator tooling per joint ADR §2.7.

Exit codes:
  0 — daemon responded with a valid pong
  1 — protocol-level failure (malformed response, version mismatch, error frame)
  2 — connect failure / IO failure / timeout
  3 — invalid CLI invocation
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import uuid
from pathlib import Path

from src.protocols.runtime.witness.daemon import (
    DEFAULT_SOCKET_PATH,
    DEFAULT_TCP_HOST,
    DEFAULT_TCP_PORT,
    DEFAULT_TOKEN_PATH,
    LOOPBACK_HOSTS,
    _detect_default_transport,
)
from src.protocols.runtime.witness.protocol import (
    KIND_ERROR,
    KIND_PONG,
    PingRequest,
    ProtocolError,
    read_frame,
    validate_protocol_version,
    write_frame,
)

EXIT_OK = 0
EXIT_PROTOCOL_FAIL = 1
EXIT_IO_FAIL = 2
EXIT_USAGE = 3


def _read_token(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return path.read_text(encoding="ascii").strip()
    except (FileNotFoundError, PermissionError, OSError):
        return None


def _connect(transport: str, *, socket_path: Path | None, host: str, port: int, timeout: float) -> socket.socket:
    if transport == "uds":  # pragma: no cover -- POSIX-only path
        if not hasattr(socket, "AF_UNIX"):
            raise ConnectionError("UDS transport unavailable on this platform")
        if socket_path is None:
            raise ConnectionError("UDS transport requires socket_path")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(str(socket_path))
        return sock
    if host not in LOOPBACK_HOSTS:
        raise ConnectionError(f"refusing TCP connect to non-loopback host {host!r}")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    sock.connect((host, port))
    return sock


def ping(
    transport: str,
    *,
    socket_path: Path | None,
    host: str,
    port: int,
    auth_token: str | None,
    timeout: float = 2.0,
) -> int:
    """Send one ping; return an EXIT_* code."""
    try:
        sock = _connect(transport, socket_path=socket_path, host=host, port=port, timeout=timeout)
    except (OSError, ConnectionError) as e:
        sys.stderr.write(f"witness-healthcheck: connect failed: {e}\n")
        return EXIT_IO_FAIL
    try:
        cid = str(uuid.uuid4())
        req = PingRequest(correlation_id=cid, auth_token=auth_token)
        try:
            write_frame(sock, req.to_dict())
            frame = read_frame(sock)
        except (OSError, ProtocolError) as e:
            sys.stderr.write(f"witness-healthcheck: io error: {e}\n")
            return EXIT_IO_FAIL
        try:
            validate_protocol_version(frame)
        except ProtocolError as e:
            sys.stderr.write(f"witness-healthcheck: version mismatch: {e}\n")
            return EXIT_PROTOCOL_FAIL
        kind = frame.get("kind") if isinstance(frame, dict) else None
        if kind == KIND_ERROR:
            sys.stderr.write(
                f"witness-healthcheck: daemon returned error: "
                f"{frame.get('error_code')!r} {frame.get('detail')!r}\n"
            )
            return EXIT_PROTOCOL_FAIL
        if kind != KIND_PONG:
            sys.stderr.write(f"witness-healthcheck: unexpected kind {kind!r}\n")
            return EXIT_PROTOCOL_FAIL
        if frame.get("correlation_id") != cid:
            sys.stderr.write("witness-healthcheck: correlation_id mismatch\n")
            return EXIT_PROTOCOL_FAIL
        return EXIT_OK
    finally:
        try:
            sock.close()
        except OSError:  # pragma: no cover -- defensive close
            pass


def main(argv: list[str] | None = None, env: dict[str, str] | None = None) -> int:
    e = env if env is not None else os.environ
    parser = argparse.ArgumentParser(description="Witness daemon healthcheck.")
    parser.add_argument(
        "--transport",
        choices=("uds", "tcp"),
        default=e.get("WITNESS_TRANSPORT_KIND") or _detect_default_transport(),
    )
    parser.add_argument("--socket-path", default=e.get("WITNESS_SOCKET_PATH", DEFAULT_SOCKET_PATH))
    parser.add_argument("--host", default=e.get("WITNESS_TCP_HOST", DEFAULT_TCP_HOST))
    parser.add_argument("--port", type=int, default=int(e.get("WITNESS_TCP_PORT", str(DEFAULT_TCP_PORT))))
    parser.add_argument("--token-path", default=e.get("WITNESS_TOKEN_PATH", DEFAULT_TOKEN_PATH))
    parser.add_argument("--timeout", type=float, default=2.0)
    args = parser.parse_args(argv)

    socket_path = Path(args.socket_path) if args.transport == "uds" else None
    auth_token = _read_token(Path(args.token_path)) if args.transport == "tcp" else None
    return ping(
        args.transport,
        socket_path=socket_path,
        host=args.host,
        port=args.port,
        auth_token=auth_token,
        timeout=args.timeout,
    )


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
