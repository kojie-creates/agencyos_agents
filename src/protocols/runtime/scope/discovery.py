"""
runtime/scope/discovery.py

Concrete DiscoverySource implementations for ScopeGapDetector (WQ-396).

RuntimeRegistryDiscoverySource enumerates assets from the ScopeRegistry —
specifically, all entry names declared across ALL orgs in the backing store.
This allows the gap detector to surface assets that are known to the registry
but not declared for a specific org.

For a truly deployment-wide source (e.g. reading from runtime_state/ manifests
or an external inventory API), callers may subclass DiscoverySource directly.
"""

from __future__ import annotations

from src.protocols.runtime.scope.gap_detector import DiscoverySource
from src.protocols.runtime.scope.registry import ScopeRegistry


class RuntimeRegistryDiscoverySource(DiscoverySource):
    """
    DiscoverySource backed by the ScopeRegistry.

    Enumerates the union of all asset names declared across every org in the
    registry.  This gives ScopeGapDetector a concrete set of discoverable
    assets — any name present in another org's declaration but absent from the
    queried org's declaration is surfaced as a gap.

    Parameters
    ----------
    registry : ScopeRegistry
        The scope registry to enumerate assets from.  If not supplied, a
        default-path instance is constructed automatically.
    """

    def __init__(self, registry: ScopeRegistry | None = None) -> None:
        self._registry = registry or ScopeRegistry()

    def list_asset_names(self, org_id: str) -> list[str]:
        """Return all asset names visible across all orgs in the registry.

        The full cross-org asset set is used as the discovery universe so that
        assets declared by any org are visible to the gap detector for every
        other org.

        Args:
            org_id: The org for which discovery is being performed.  Not used
                    to filter here — the full registry is the source of truth.

        Returns:
            Sorted, deduplicated list of all declared asset names.
        """
        store = self._registry._load()
        names: set[str] = set()
        for raw_decl in store.values():
            for entry in raw_decl.get("entries", []):
                name = entry.get("name")
                if name:
                    names.add(name)
        return sorted(names)
