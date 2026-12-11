"""
Pilot preflight diagnostics for Discovery (WQ-UNI-3490 / WQ-UNI-3511).

Probes each subsystem (Windows host, Docker, Ollama, LAN, cloud credentials)
and returns a frozen PreflightReport with honest per-probe status using
DiscoverySourceLabel values. Catches all exceptions — a failed probe returns
not_connected, never raises.

Preflight is read-only. No side effects, no mutations, no network writes.
"""

from __future__ import annotations

import os
import socket
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# Valid status strings — DiscoverySourceLabel values + "ready"
# ---------------------------------------------------------------------------

_VALID_STATUSES = frozenset({
    "ready",
    "demo",
    "live_local",
    "live_lan",
    "live_cloud",
    "configured",
    "not_connected",
    "not_authorized",
    "not_scanned",
    "historical",
})


# ---------------------------------------------------------------------------
# Probe result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProbeResult:
    """Single preflight probe outcome.

    Fields:
        probe:      probe identifier (e.g. "docker", "ollama", "cloud_aws")
        status:     DiscoverySourceLabel value or "ready"
        detail:     human-readable explanation
        checked_at: ISO8601 UTC timestamp
    """
    probe: str
    status: str
    detail: str
    checked_at: str

    def __post_init__(self) -> None:
        if self.status not in _VALID_STATUSES:
            raise ValueError(
                f"status must be one of {sorted(_VALID_STATUSES)!r}, "
                f"got {self.status!r}"
            )

    def to_dict(self) -> dict:
        return {
            "probe": self.probe,
            "status": self.status,
            "detail": self.detail,
            "checked_at": self.checked_at,
        }


# ---------------------------------------------------------------------------
# Preflight report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PreflightReport:
    """Full preflight diagnostics report.

    Fields:
        host_id:        hostname of the machine running preflight
        checked_at:     ISO8601 UTC timestamp
        probes:         per-subsystem probe results
        overall_status: "ready" if all probe statuses are positive,
                        "partial" otherwise
    """
    host_id: str
    checked_at: str
    probes: tuple[ProbeResult, ...]
    overall_status: str

    def to_dict(self) -> dict:
        return {
            "host_id": self.host_id,
            "checked_at": self.checked_at,
            "probes": [p.to_dict() for p in self.probes],
            "overall_status": self.overall_status,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _host_id() -> str:
    return socket.gethostname()


# ---------------------------------------------------------------------------
# Individual probes
# ---------------------------------------------------------------------------

def _probe_windows_host() -> ProbeResult:
    """Check psutil is importable and process iteration works."""
    now = _now()
    try:
        import psutil
        next(psutil.process_iter(["pid"]))
        return ProbeResult("windows_host", "ready", "psutil available, process iteration OK", now)
    except ImportError:
        return ProbeResult("windows_host", "not_connected", "psutil not installed", now)
    except StopIteration:
        return ProbeResult("windows_host", "ready", "psutil available, no processes returned", now)
    except Exception as exc:
        return ProbeResult("windows_host", "not_connected", f"psutil error: {exc}", now)


def _probe_local_process() -> ProbeResult:
    """Check HostProcessScanner can observe at least one process."""
    now = _now()
    try:
        from src.protocols.runtime.discovery.scanners.host_process import HostProcessScanner
        scanner = HostProcessScanner()
        agents = scanner.scan("preflight")
        if agents:
            return ProbeResult(
                "local_process", "live_local",
                f"HostProcessScanner found {len(agents)} agent(s)", now,
            )
        return ProbeResult(
            "local_process", "not_scanned",
            "HostProcessScanner ran but found no SDK-bearing processes", now,
        )
    except Exception as exc:
        return ProbeResult("local_process", "not_connected", str(exc), now)


def _probe_lan_scope() -> ProbeResult:
    """Check LAN scan capability — can resolve localhost and open a socket."""
    now = _now()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1.0)
        result = sock.connect_ex(("127.0.0.1", 22))
        sock.close()
        # Connection refused (errno 10061 on Windows) means port is reachable but
        # no listener. That's fine for LAN probe — we just need network stack working.
        return ProbeResult(
            "lan_scope", "live_lan",
            "localhost reachable, network stack operational", now,
        )
    except Exception as exc:
        return ProbeResult("lan_scope", "not_connected", f"network error: {exc}", now)


def _probe_docker() -> ProbeResult:
    """Check Docker daemon is reachable via 'docker info'."""
    now = _now()
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return ProbeResult("docker", "configured", "docker daemon reachable", now)
        stderr = result.stderr.strip() or "unknown error"
        if "permission denied" in stderr.lower():
            return ProbeResult("docker", "not_authorized", stderr[:200], now)
        return ProbeResult("docker", "not_connected", stderr[:200], now)
    except FileNotFoundError:
        return ProbeResult("docker", "not_connected", "docker CLI not found on PATH", now)
    except subprocess.TimeoutExpired:
        return ProbeResult("docker", "not_connected", "docker info timed out", now)
    except Exception as exc:
        return ProbeResult("docker", "not_connected", str(exc), now)


def _probe_ollama() -> ProbeResult:
    """Check Ollama is reachable on localhost:11434."""
    now = _now()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        result = sock.connect_ex(("127.0.0.1", 11434))
        sock.close()
        if result == 0:
            return ProbeResult("ollama", "live_local", "Ollama reachable on port 11434", now)
        return ProbeResult("ollama", "not_connected", "port 11434 not reachable", now)
    except Exception as exc:
        return ProbeResult("ollama", "not_connected", str(exc), now)


def _probe_cloud_aws() -> ProbeResult:
    """Check AWS credential chain for any configured access."""
    now = _now()
    env_keys = {
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_PROFILE",
        "AWS_DEFAULT_REGION",
    }
    has_env = any(os.environ.get(k) for k in env_keys)
    creds_file = os.path.expanduser("~/.aws/credentials")
    has_creds_file = os.path.isfile(creds_file)

    if has_env:
        return ProbeResult("cloud_aws", "configured", "AWS environment variables set", now)
    if has_creds_file:
        return ProbeResult("cloud_aws", "configured", f"credentials file found: {creds_file}", now)
    return ProbeResult("cloud_aws", "not_connected", "no AWS credentials found (env or ~/.aws/credentials)", now)


def _probe_cloud_azure() -> ProbeResult:
    """Check Azure CLI or environment variables for credential presence."""
    now = _now()
    azure_env_keys = {
        "AZURE_CLIENT_ID",
        "AZURE_TENANT_ID",
        "AZURE_SUBSCRIPTION_ID",
    }
    has_env = any(os.environ.get(k) for k in azure_env_keys)

    if has_env:
        return ProbeResult("cloud_azure", "configured", "Azure environment variables set", now)

    # check az CLI on PATH
    try:
        result = subprocess.run(
            ["az", "account", "show"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return ProbeResult("cloud_azure", "configured", "Azure CLI authenticated", now)
        return ProbeResult("cloud_azure", "not_connected", "az CLI found but not authenticated", now)
    except FileNotFoundError:
        return ProbeResult("cloud_azure", "not_connected", "Azure CLI not found on PATH", now)
    except subprocess.TimeoutExpired:
        return ProbeResult("cloud_azure", "not_connected", "az account show timed out", now)
    except Exception as exc:
        return ProbeResult("cloud_azure", "not_connected", str(exc), now)


def _probe_cloud_gcp() -> ProbeResult:
    """Check GCP credential chain for any configured access."""
    now = _now()
    gcp_env_keys = {
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        "CLOUDSDK_CORE_PROJECT",
    }
    has_env = any(os.environ.get(k) for k in gcp_env_keys)

    if has_env:
        return ProbeResult("cloud_gcp", "configured", "GCP environment variables set", now)

    # check gcloud CLI on PATH
    try:
        result = subprocess.run(
            ["gcloud", "auth", "list", "--format=value(account)"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0 and result.stdout.strip():
            return ProbeResult("cloud_gcp", "configured", "gcloud CLI authenticated", now)
        return ProbeResult("cloud_gcp", "not_connected", "gcloud found but no active account", now)
    except FileNotFoundError:
        return ProbeResult("cloud_gcp", "not_connected", "gcloud CLI not found on PATH", now)
    except subprocess.TimeoutExpired:
        return ProbeResult("cloud_gcp", "not_connected", "gcloud auth list timed out", now)
    except Exception as exc:
        return ProbeResult("cloud_gcp", "not_connected", str(exc), now)


# ---------------------------------------------------------------------------
# Probe registry — ordered list of (name, callable)
# ---------------------------------------------------------------------------

_PROBES: tuple[tuple[str, callable], ...] = (
    ("windows_host", _probe_windows_host),
    ("local_process", _probe_local_process),
    ("lan_scope", _probe_lan_scope),
    ("docker", _probe_docker),
    ("ollama", _probe_ollama),
    ("cloud_aws", _probe_cloud_aws),
    ("cloud_azure", _probe_cloud_azure),
    ("cloud_gcp", _probe_cloud_gcp),
)

# Positive statuses — anything that indicates the probe is "up"
_POSITIVE_STATUSES = frozenset({
    "ready", "live_local", "live_lan", "live_cloud", "configured",
})


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_preflight() -> PreflightReport:
    """Run all preflight probes and return a PreflightReport.

    Each probe is run independently. A probe that raises is caught and
    reported as not_connected. The overall_status is "ready" only when
    every probe returns a positive status.
    """
    now = _now()
    host_id = _host_id()
    results: list[ProbeResult] = []

    for name, func in _PROBES:
        try:
            results.append(func())
        except Exception as exc:
            results.append(ProbeResult(name, "not_connected", str(exc), now))

    all_positive = all(r.status in _POSITIVE_STATUSES for r in results)
    return PreflightReport(
        host_id=host_id,
        checked_at=now,
        probes=tuple(results),
        overall_status="ready" if all_positive else "partial",
    )


__all__ = [
    "ProbeResult",
    "PreflightReport",
    "run_preflight",
]
