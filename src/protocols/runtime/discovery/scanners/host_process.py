"""
HostProcessScanner (WQ-UNI-3209).

Iterates running processes via psutil and emits DiscoveredAgent records for
processes whose argv shows imports / loads of known LLM SDKs.

Strict guarantees:
  - Read-only: no signals, no kills, no environment mutation.
  - Argv is hashed; the raw argv string is NEVER persisted, logged, or
    placed on a DiscoveredAgent. Only the sha256 digest is exposed.
  - Failures iterating an individual process are swallowed (NoSuchProcess /
    AccessDenied) — the scan continues on remaining processes.
"""

from __future__ import annotations

import hashlib
import socket
from datetime import datetime, timezone

import psutil

from src.protocols.runtime.discovery.scanner import ScannerProvider
from src.protocols.runtime.discovery.schema import DiscoveredAgent
from src.protocols.runtime.discovery.schema_extensions import HostProcessObservation
from src.protocols.runtime.discovery.classify import classify


# SDK token → canonical provider name. Token matching is case-insensitive
# substring on argv elements; deliberately conservative to avoid false positives.
_SDK_TOKENS: tuple[tuple[str, str], ...] = (
    ("openai", "openai"),
    ("anthropic", "anthropic"),
    ("langchain", "langchain"),
    ("autogen", "autogen"),
    ("crewai", "crewai"),
    ("llama_index", "llama_index"),
    ("llamaindex", "llama_index"),
    ("@anthropic-ai/sdk", "anthropic"),
)


def _detect_sdks(argv: list[str]) -> tuple[str, ...]:
    if not argv:  # pragma: no cover - caller filters empty cmdline before invoking
        return ()
    found: set[str] = set()
    joined = " ".join(argv).lower()
    for token, provider in _SDK_TOKENS:
        if token in joined:
            found.add(provider)
    return tuple(sorted(found))


def _hash_argv(argv: list[str]) -> str:
    payload = "\x00".join(argv).encode("utf-8", errors="replace")
    return hashlib.sha256(payload).hexdigest()


class HostProcessScanner(ScannerProvider):
    """Scanner provider that discovers shadow agents via running processes."""

    def __init__(self, host_id: str | None = None) -> None:
        self._host_id = host_id or socket.gethostname()

    @property
    def provider_name(self) -> str:
        return "host_process"

    def scan(self, environment_id: str) -> list[DiscoveredAgent]:
        """Iterate running processes, emit DiscoveredAgent for SDK matches."""
        now = datetime.now(timezone.utc).isoformat()
        results: list[DiscoveredAgent] = []

        for proc in psutil.process_iter(
            ["pid", "name", "cmdline", "username"]
        ):
            try:
                info = proc.info
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

            cmdline = info.get("cmdline") or []
            if not cmdline:
                continue
            sdks = _detect_sdks(cmdline)
            if not sdks:
                continue

            category, confidence = classify(
                str(info.get("name") or "unknown"), cmdline, sdks
            )
            argv_hash = _hash_argv(cmdline)
            observation = HostProcessObservation(
                host_id=self._host_id,
                pid=int(info.get("pid", 0)),
                process_name=str(info.get("name") or "unknown"),
                argv_hash=argv_hash,
                detected_sdks=sdks,
                user=str(info.get("username") or "unknown"),
                first_seen=now,
                last_seen=now,
            )

            agent_id = f"host_process://{self._host_id}/{argv_hash[:16]}"
            results.append(
                DiscoveredAgent(
                    agent_id=agent_id,
                    agent_name=f"{observation.process_name} (host_process)",
                    agent_type="host_process",
                    discovered_at=now,
                    source_provider=self.provider_name,
                    source_label="live_local",
                    endpoint=None,
                    metadata={
                        "host_id": self._host_id,
                        "user": observation.user,
                        "detected_sdks": list(sdks),
                        "category": category,
                        "confidence": confidence,
                        "observation": observation.to_dict(),
                    },
                )
            )

        return results
