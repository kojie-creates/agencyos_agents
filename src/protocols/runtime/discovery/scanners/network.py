"""NetworkScanner — LAN-tier discovery (WQ-DISCO-P3).

Discovers AI model servers on the authorized local subnet (ollama, LM Studio,
vLLM, TGI, OpenAI-compatible gateways) and emits DiscoveredAgent records.

SECURITY GUARDRAIL (the core of this provider):
  - No valid ScanAuthorization -> no scan (returns []).
  - Scope-clamped to authorization cidr_ranges; ranges larger than /24 are
    hard-rejected (whole scan refused).
  - v1 scope: ACTIVE probing only (TCP connect + read-only identity GET to
    authorized known_ports). scan_mode='passive' performs NO probing (passive
    mDNS/SSDP discovery deferred). Active requires scan_mode='active'.
  - Read-only: connect + one identity probe, no writes, no auth attempts.
  - IDS-safe: per-probe timeout; total hosts capped.

All network I/O goes through an injectable `prober` so tests never touch a real
network.
"""
from __future__ import annotations

import ipaddress
import socket
from datetime import datetime, timezone
from typing import Callable, Optional

from src.protocols.runtime.discovery.activation.schema import (
    AIRuntimeInventory,
    EnvironmentScope,
    ScanAuthorization,
)
from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent

# Probe one host:port. Returns a service-identity dict on a hit, else None.
Prober = Callable[[str, int, float], Optional[dict]]

_MAX_HOSTS = 512          # safety cap even within authorized scope
_MIN_PREFIXLEN = 24       # hard-reject anything broader than /24 (prefix < 24)
_PROBE_TIMEOUT = 1.0      # seconds per host:port


def _authorized(auth: ScanAuthorization) -> bool:
    """A scan is authorized only with non-empty by/role/scope_limit."""
    return bool(
        auth.authorized_by.strip()
        and auth.authorized_role.strip()
        and auth.scope_limit.strip()
    )


def scope_hosts(scope: EnvironmentScope) -> list[str]:
    """Enumerate IPv4 hosts in scope. Hard-reject ranges broader than /24.

    Raises ValueError if any cidr is broader than /24. IPv6 ranges are skipped
    (out of scope for v1). Total hosts capped at _MAX_HOSTS.
    """
    hosts: list[str] = []
    for cidr in scope.cidr_ranges:
        net = ipaddress.ip_network(cidr, strict=False)
        if not isinstance(net, ipaddress.IPv4Network):
            continue  # v1 is IPv4-only; skip IPv6
        if net.prefixlen < _MIN_PREFIXLEN:
            raise ValueError(
                f"cidr {cidr!r} is broader than /{_MIN_PREFIXLEN}; refused"
            )
        hosts.extend(str(a) for a in net.hosts())
        if len(hosts) > _MAX_HOSTS:
            raise ValueError(f"scope exceeds {_MAX_HOSTS} hosts; narrow it")
    return hosts


def _default_prober(host: str, port: int, timeout: float) -> Optional[dict]:  # pragma: no cover - live network I/O
    """Real read-only probe: TCP connect + best-effort HTTP identity GET."""
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.sendall(b"GET /v1/models HTTP/1.0\r\nHost: probe\r\n\r\n")
            data = sock.recv(256)
    except OSError:
        return None
    text = data.decode("latin-1", errors="replace").lower()
    if "ollama" in text or "/api/tags" in text:
        return {"service": "ollama"}
    if "models" in text or "200" in text:
        return {"service": "openai_compatible"}
    return {"service": "unknown"}


class NetworkScanner(ScannerProvider):
    """LAN-tier scanner for AI model servers. Read-only, authorization-gated."""

    def __init__(
        self,
        authorization: ScanAuthorization,
        scope: EnvironmentScope,
        inventory: AIRuntimeInventory,
        *,
        prober: Optional[Prober] = None,
        host_id: str = "lan",
    ) -> None:
        self._auth = authorization
        self._scope = scope
        self._inventory = inventory
        self._prober = prober or _default_prober
        self._host_id = host_id

    @property
    def provider_name(self) -> str:
        return "network"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        # Guardrail 1: no authorization -> no scan.
        if not _authorized(self._auth):
            return []
        # Guardrail 3: v1 only probes in active mode; passive does nothing.
        if self._auth.scan_mode != "active":
            return []
        # Guardrail 2: scope clamp + overbroad rejection.
        try:
            hosts = scope_hosts(self._scope)
        except ValueError:
            return []

        now = datetime.now(timezone.utc).isoformat()
        auth_ref = f"{self._auth.authorized_by}@{self._auth.authorized_at}"
        results: list[DiscoveredAgent] = []
        for host in hosts:
            for port in self._inventory.known_ports:
                hit = self._prober(host, port, _PROBE_TIMEOUT)
                if not hit:
                    continue
                service = str(hit.get("service", "unknown"))
                endpoint = f"{host}:{port}"
                results.append(
                    DiscoveredAgent(
                        agent_id=f"network://{endpoint}",
                        agent_name=f"{service} ({endpoint})",
                        agent_type="model_server",
                        discovered_at=now,
                        source_provider=self.provider_name,
                        source_label="live_lan",
                        endpoint=endpoint,
                        metadata={
                            "category": "model_server",
                            "confidence": "high",
                            "service": service,
                            "authorization_ref": auth_ref,
                            "host_id": self._host_id,
                        },
                    )
                )
        return results
