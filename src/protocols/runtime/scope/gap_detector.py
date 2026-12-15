"""
ScopeGapDetector — WQ-276.

Detects assets that appear in the runtime environment but have NO entry in the
governance scope declaration for an org.  This is the core mechanism by which
the system can prove what IS and IS NOT governed.

Design intent
-------------
- An asset is "ungoverned" if it is discoverable at runtime but absent from the
  org's current ScopeDeclaration.
- An asset is "explicitly excluded" if it appears in the declaration with
  included=False and a non-empty exclusion_reason.  This is governed (the org
  has made an intentional decision); it does NOT count as a gap.
- An asset with included=False and no exclusion_reason is a data-quality gap
  reported by ScopeRegistry.list_gaps(), not here.

Stub contract
-------------
detect(org_id) returns the names of assets that are discoverable but undeclared.

The stub ships with a hardcoded empty discovery source.  Engineering must wire
in a real DiscoverySource (e.g. reading from runtime_state/, a config manifest,
or an asset inventory API) before the detector can surface real gaps.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.schema import ScopeDeclaration


class DiscoverySource(ABC):
    """
    Abstract source of discoverable asset names within a deployment.

    Engineering replaces the NullDiscoverySource stub with a real
    implementation wired to the asset inventory for the org.
    """

    @abstractmethod
    def list_asset_names(self, org_id: str) -> list[str]:
        """Return names of all assets discoverable for org_id."""
        ...


class NullDiscoverySource(DiscoverySource):
    """
    No-op discovery source.  Returns an empty list for every org.

    Replaced by Engineering with a real inventory adapter.
    """

    def list_asset_names(self, org_id: str) -> list[str]:
        return []


class ScopeGapDetector:
    """
    Identifies assets present in the deployment that have no governance
    scope declaration entry.

    Parameters
    ----------
    registry        : ScopeRegistry to resolve current declarations from.
    discovery_source: DiscoverySource that lists runtime-visible assets.
                      Defaults to NullDiscoverySource (stub — no real gaps
                      will surface until replaced).
    """

    def __init__(
        self,
        registry: ScopeRegistry | None = None,
        discovery_source: DiscoverySource | None = None,
    ) -> None:
        self._registry = registry or ScopeRegistry()
        if discovery_source is not None:
            self._discovery = discovery_source
        else:
            # Lazy import to avoid a circular dependency at module load time.
            from src.protocols.runtime.scope.discovery import RuntimeRegistryDiscoverySource
            self._discovery = RuntimeRegistryDiscoverySource(self._registry)

    def detect(self, org_id: str) -> list[str]:
        """
        Return the names of assets that are discoverable for org_id but have
        no entry (included or excluded) in the org's current ScopeDeclaration.

        An empty list means either:
          (a) all discovered assets are declared, or
          (b) the DiscoverySource is the NullDiscoverySource stub and no
              assets are visible yet.

        Callers should check (b) by inspecting whether a real DiscoverySource
        has been wired in before treating an empty result as "no gaps".
        """
        declaration: ScopeDeclaration | None = self._registry.get_current(org_id)

        # If the org has no declaration at all, every discovered asset is a gap.
        declared_names: set[str] = set()
        if declaration is not None:
            declared_names = {entry.name for entry in declaration.entries}

        discovered = self._discovery.list_asset_names(org_id)
        return [name for name in discovered if name not in declared_names]
