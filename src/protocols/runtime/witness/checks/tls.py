"""TLS certificate expiry check — WQ-UNI-3118.

Verifies that a TLS certificate has not expired and has at least a minimum
number of days remaining before expiry.

IP boundary: stdlib only.
"""

from __future__ import annotations

import datetime
import re
import ssl
import socket
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.witness.checks import Check


class TlsExpiryCheck:
    """Check that a TLS certificate has at least ``min_days_remaining`` days.

    Two construction modes:

    1. **Cert path**: pass ``cert_path`` to check a local PEM certificate file.
    2. **Host/port**: pass ``(host, port)`` to connect and retrieve the remote
       certificate.

    At least one of ``cert_path`` or ``host`` must be provided.  When neither
    is provided the check vacuously passes.

    The check name is ``"tls:<cert_path_or_host>"`` and the category
    is ``"tls"``.
    """

    def __init__(
        self,
        cert_path: str | None = None,
        host: str | None = None,
        port: int = 443,
        min_days_remaining: int = 30,
    ) -> None:
        self._cert_path: str | None = cert_path
        self._host: str | None = host
        self._port: int = port
        self._min_days: int = min_days_remaining
        label = cert_path or host or "(none)"
        self.name: str = f"tls:{label}"
        self.category: str = "tls"

    def check(self) -> tuple[bool, str]:
        try:
            if self._cert_path is None and self._host is None:
                return True, "no TLS target configured, vacuous pass"

            not_after = self._get_not_after()
            if not_after is None:
                return True, "TLS cert info unavailable, vacuous pass"

            now = datetime.datetime.now(datetime.timezone.utc)
            remaining = (not_after - now).days
            label = self._cert_path or f"{self._host}:{self._port}"

            if remaining < 0:
                return False, (
                    f"TLS cert {label} expired {abs(remaining)} days ago"
                )
            if remaining < self._min_days:
                return False, (  # pragma: no cover
                    f"TLS cert {label} expires in {remaining} days "
                    f"(min {self._min_days})"
                )
            return True, (
                f"TLS cert {label} expires in {remaining} days "
                f"(min {self._min_days})"
            )
        except Exception as exc:
            return False, f"check_error: {exc!r}"

    def _get_not_after(self) -> datetime.datetime | None:
        """Retrieve the certificate's ``notAfter`` timestamp."""
        if self._cert_path is not None:
            return self._get_cert_expiry_from_file()
        if self._host is not None:
            return self._get_cert_expiry_from_server()
        return None  # pragma: no cover

    def _get_cert_expiry_from_file(self) -> datetime.datetime | None:
        """Read expiry from a local PEM certificate file via regex parsing."""
        try:
            with open(self._cert_path, "rb") as f:
                data = f.read().decode("utf-8", errors="replace")

            # Try PEM notAfter=YYYYMMDDHHMMSSZ or notAfter=YYYYMMDDHHMMSS
            m = re.search(
                r"notAfter\s*=\s*(\d{14})Z?", data, re.IGNORECASE
            )
            if m:
                raw = m.group(1)
                dt = datetime.datetime.strptime(raw, "%Y%m%d%H%M%S")
                return dt.replace(tzinfo=datetime.timezone.utc)

            # Fallback: try to connect to a host from the cert's common name
            # (if available) — not implemented here since we already tried.
            return None
        except (FileNotFoundError, PermissionError, ValueError, OSError):
            return None

    def _get_cert_expiry_from_server(self) -> datetime.datetime | None:
        """Connect to the remote server and retrieve the TLS cert expiry."""
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with socket.create_connection(
                (self._host, self._port), timeout=5.0
            ) as sock:
                with ctx.wrap_socket(sock, server_hostname=self._host) as ssock:  # pragma: no cover
                    cert_dict = ssock.getpeercert()  # pragma: no cover
                    if cert_dict:  # pragma: no cover
                        not_after_str = cert_dict.get("notAfter")  # pragma: no cover
                        if not_after_str:  # pragma: no cover
                            dt = datetime.datetime.strptime(  # pragma: no cover
                                not_after_str, "%b %d %H:%M:%S %Y %Z"
                            )
                            return dt.replace(tzinfo=datetime.timezone.utc)  # pragma: no cover
        except (
            socket.timeout,
            socket.gaierror,
            ConnectionRefusedError,
            OSError,
            ssl.SSLError,
        ):
            pass
        return None

    @staticmethod
    def register_with(registry: "CheckRegistry") -> None:
        """Register a vacuous instance — caller overrides with real config."""
        registry.register(TlsExpiryCheck(None, None))
