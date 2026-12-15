"""
AgentRegistry (WQ-UNI-3209) — projection of agent.registered events from
the witness JSONL log.

Reads ``runtime_state/witness_events.jsonl`` (default; override via constructor),
filters events whose ``event_type`` (canonical) or ``kind`` equals
``agent.registered``, and dedupes by ``agent_id`` keeping the latest
fingerprint.

Tolerates:
  - missing log file → empty result, warn-once log
  - malformed JSONL line → skip + counter increment, warn-once log

Tenant scoping: only events whose ``tenant_id`` matches the requested tenant
are projected. Events lacking a ``tenant_id`` are treated as belonging to
the implicit ``default`` tenant (mirrors runtime convention pre-3209).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RegisteredAgent:
    """A single agent.registered projection row.

    Fingerprint captures the union of identity-bearing fields — used by
    Reconciler to detect drift.
    """
    agent_id: str
    tenant_id: str
    agent_name: str
    agent_type: str
    registered_at: str
    fingerprint: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def fingerprint_dict(self) -> dict:
        return {k: v for k, v in self.fingerprint}


class AgentRegistry:
    """Registry projection over the witness event log."""

    REGISTERED_KIND = "agent.registered"

    def __init__(self, witness_log_path: Path) -> None:
        self._witness_log_path = Path(witness_log_path)
        self._malformed_lines = 0

    @property
    def malformed_lines(self) -> int:
        """Number of malformed JSONL lines skipped during the last read."""
        return self._malformed_lines

    def list_registered(self, tenant_id: str) -> tuple[RegisteredAgent, ...]:
        """Project ``agent.registered`` events for ``tenant_id``.

        Returns the latest registration per ``agent_id`` (last-write-wins).
        Missing log file → empty tuple. Malformed lines are skipped.
        """
        if not tenant_id:
            raise ValueError("tenant_id is required")
        if not self._witness_log_path.exists():
            logger.warning(
                "AgentRegistry: witness log missing (path redacted) — empty registry"
            )
            return ()

        self._malformed_lines = 0
        latest: dict[str, RegisteredAgent] = {}

        with open(self._witness_log_path, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    self._malformed_lines += 1
                    continue
                if not isinstance(event, dict):
                    self._malformed_lines += 1
                    continue

                kind = event.get("event_type") or event.get("kind")
                if kind != self.REGISTERED_KIND:
                    continue

                event_tenant = event.get("tenant_id") or "default"
                if event_tenant != tenant_id:
                    continue

                agent_id = event.get("agent_id")
                if not agent_id:
                    continue

                fingerprint_src = event.get("fingerprint") or {}
                if isinstance(fingerprint_src, dict):
                    fingerprint = tuple(
                        sorted((str(k), str(v)) for k, v in fingerprint_src.items())
                    )
                else:
                    fingerprint = ()

                latest[agent_id] = RegisteredAgent(
                    agent_id=agent_id,
                    tenant_id=event_tenant,
                    agent_name=event.get("agent_name", agent_id),
                    agent_type=event.get("agent_type", "unknown"),
                    registered_at=event.get("emitted_at", ""),
                    fingerprint=fingerprint,
                )

        if self._malformed_lines:
            logger.warning(
                "AgentRegistry: skipped %d malformed JSONL line(s)",
                self._malformed_lines,
            )

        # Stable ordering by agent_id for deterministic test output
        return tuple(latest[k] for k in sorted(latest))
