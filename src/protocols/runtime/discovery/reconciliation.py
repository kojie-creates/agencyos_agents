"""
Reconciler (WQ-UNI-3209) — diff(registered, discovered) → ReconciliationDiff.

Partitions a ScanResult against an AgentRegistry projection:

  unregistered — discovered ∧ ¬registered
  drifted      — discovered ∧ registered ∧ fingerprint mismatch
  clean        — discovered ∧ registered ∧ fingerprint matches

Drift definition: fingerprint mismatch on ANY of (detected_sdks, host_id, user)
between the discovered agent's metadata and the registered agent's stored
fingerprint. Missing-on-either-side counts as mismatch.
"""

from __future__ import annotations

from datetime import datetime, timezone

from src.protocols.runtime.discovery.agent_registry import AgentRegistry, RegisteredAgent
from src.protocols.runtime.discovery.schema import DiscoveredAgent, ScanResult
from src.protocols.runtime.discovery.schema_extensions import ReconciliationDiff


# Fields that participate in drift detection. Every discovered-vs-registered
# comparison must agree on every value in this tuple to count as ``clean``.
DRIFT_FIELDS = ("detected_sdks", "host_id", "user")


class Reconciler:
    """Compute a ReconciliationDiff for a scan against the registry."""

    def __init__(self, registry: AgentRegistry) -> None:
        self._registry = registry

    def reconcile(self, scan: ScanResult) -> ReconciliationDiff:
        """Partition scan.discovered_agents into (unregistered, drifted, clean).

        ``tenant_id`` is taken from ``scan.environment_id`` (which acts as the
        tenant scope for partitioned discovery) — daemon callers always pass the
        tenant_id as environment_id when invoking the scan.
        """
        tenant_id = scan.environment_id
        registered = self._registry.list_registered(tenant_id)
        registered_by_id: dict[str, RegisteredAgent] = {r.agent_id: r for r in registered}

        unregistered: list[DiscoveredAgent] = []
        drifted: list[DiscoveredAgent] = []
        clean: list[DiscoveredAgent] = []

        for agent in scan.discovered_agents:
            reg = registered_by_id.get(agent.agent_id)
            if reg is None:
                unregistered.append(agent)
                continue
            if self._fingerprint_matches(agent, reg):
                clean.append(agent)
            else:
                drifted.append(agent)

        return ReconciliationDiff(
            tenant_id=tenant_id,
            scan_id=scan.scan_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            unregistered=tuple(unregistered),
            drifted=tuple(drifted),
            clean=tuple(clean),
        )

    @staticmethod
    def _fingerprint_matches(
        agent: DiscoveredAgent, registered: RegisteredAgent
    ) -> bool:
        """Return True iff every DRIFT_FIELDS value matches between the two."""
        registered_fp = registered.fingerprint_dict()
        discovered_fp = agent.metadata or {}
        for field_name in DRIFT_FIELDS:
            disc_val = discovered_fp.get(field_name)
            reg_val = registered_fp.get(field_name)
            if disc_val is None or reg_val is None:
                return False
            # Normalise list/tuple SDK collections to a comparable form
            if isinstance(disc_val, (list, tuple)):
                disc_val = ",".join(sorted(str(x) for x in disc_val))
            if isinstance(reg_val, (list, tuple)):  # pragma: no cover - registry projection always coerces fingerprint values to str
                reg_val = ",".join(sorted(str(x) for x in reg_val))
            if str(disc_val) != str(reg_val):
                return False
        return True
