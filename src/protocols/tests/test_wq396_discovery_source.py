"""
tests/test_wq396_discovery_source.py

Tests for RuntimeRegistryDiscoverySource and ScopeGapDetector integration — WQ-396.

Scenarios:
- RuntimeRegistryDiscoverySource returns non-empty list when assets are declared
- ScopeGapDetector.detect() returns non-empty gaps when undeclared assets exist
- ScopeGapDetector.detect() returns empty when all assets are declared
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.protocols.runtime.scope.discovery import RuntimeRegistryDiscoverySource
from src.protocols.runtime.scope.gap_detector import NullDiscoverySource, ScopeGapDetector
from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.schema import ScopeDeclaration, ScopeEntry, ScopeEntryType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime.now(timezone.utc)


def _make_entry(name: str, entry_id: str = None, included: bool = True) -> ScopeEntry:
    return ScopeEntry(
        entry_id=entry_id or f"eid-{name}",
        entry_type=ScopeEntryType.system,
        name=name,
        description=f"Description for {name}",
        included=included,
        exclusion_reason=None if included else "out of scope",
        declared_at=_NOW,
        declared_by="test-user",
    )


def _make_declaration(org_id: str, *names: str) -> ScopeDeclaration:
    entries = tuple(_make_entry(n) for n in names)
    return ScopeDeclaration(
        org_id=org_id,
        entries=entries,
        declared_at=_NOW,
        version="1.0.0",
    )


def _temp_registry(*declarations: ScopeDeclaration) -> ScopeRegistry:
    """Create a ScopeRegistry backed by a temp path (non-existent), pre-seeded."""
    import os
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    # Remove the empty file so ScopeRegistry._load() takes the "not exists" path.
    os.unlink(tmp.name)
    registry = ScopeRegistry(registry_path=Path(tmp.name))
    for decl in declarations:
        registry.declare(decl)
    return registry


# ---------------------------------------------------------------------------
# RuntimeRegistryDiscoverySource tests
# ---------------------------------------------------------------------------


def test_discovery_source_returns_non_empty_when_assets_declared():
    """list_asset_names() returns asset names when registry has declarations."""
    registry = _temp_registry(
        _make_declaration("org-A", "SystemAlpha", "SystemBeta"),
    )
    source = RuntimeRegistryDiscoverySource(registry=registry)
    names = source.list_asset_names("org-A")
    assert "SystemAlpha" in names
    assert "SystemBeta" in names


def test_discovery_source_returns_empty_for_empty_registry():
    """list_asset_names() returns [] when no declarations exist."""
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    Path(tmp.name).write_text("{}")
    registry = ScopeRegistry(registry_path=Path(tmp.name))
    source = RuntimeRegistryDiscoverySource(registry=registry)
    assert source.list_asset_names("org-X") == []


def test_discovery_source_unions_across_orgs():
    """Assets declared by any org are included in the discovery universe."""
    registry = _temp_registry(
        _make_declaration("org-A", "SystemAlpha"),
        _make_declaration("org-B", "SystemGamma"),
    )
    source = RuntimeRegistryDiscoverySource(registry=registry)
    # Queried for org-A but SystemGamma (declared under org-B) should still appear.
    names = source.list_asset_names("org-A")
    assert "SystemAlpha" in names
    assert "SystemGamma" in names


# ---------------------------------------------------------------------------
# ScopeGapDetector.detect() tests
# ---------------------------------------------------------------------------


def test_detect_returns_gaps_for_undeclared_assets():
    """detect() surfaces assets known to the registry but not declared for the org."""
    # org-B knows about SystemGamma but org-A does not.
    registry = _temp_registry(
        _make_declaration("org-A", "SystemAlpha"),
        _make_declaration("org-B", "SystemAlpha", "SystemGamma"),
    )
    source = RuntimeRegistryDiscoverySource(registry=registry)
    detector = ScopeGapDetector(registry=registry, discovery_source=source)

    gaps = detector.detect("org-A")
    # SystemGamma is in the discovery universe but absent from org-A's declaration.
    assert "SystemGamma" in gaps
    # SystemAlpha is declared for org-A — not a gap.
    assert "SystemAlpha" not in gaps


def test_detect_returns_empty_when_all_assets_declared():
    """detect() returns [] when the org's declaration covers all discovered assets."""
    registry = _temp_registry(
        _make_declaration("org-A", "SystemAlpha", "SystemBeta"),
        _make_declaration("org-B", "SystemAlpha"),
    )
    source = RuntimeRegistryDiscoverySource(registry=registry)
    detector = ScopeGapDetector(registry=registry, discovery_source=source)

    # org-A declares both SystemAlpha and SystemBeta.
    # org-B only adds SystemAlpha which org-A already covers.
    gaps = detector.detect("org-A")
    assert gaps == []


def test_detect_with_no_declaration_for_org_all_assets_are_gaps():
    """When an org has no declaration at all, every discovered asset is a gap."""
    registry = _temp_registry(
        _make_declaration("org-B", "SystemAlpha", "SystemBeta"),
    )
    source = RuntimeRegistryDiscoverySource(registry=registry)
    detector = ScopeGapDetector(registry=registry, discovery_source=source)

    # org-A has no declaration — all assets are gaps.
    gaps = detector.detect("org-A")
    assert "SystemAlpha" in gaps
    assert "SystemBeta" in gaps


def test_default_discovery_source_is_runtime_registry():
    """ScopeGapDetector without explicit source uses RuntimeRegistryDiscoverySource."""
    import os
    from src.protocols.runtime.scope.discovery import RuntimeRegistryDiscoverySource as RRDS

    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    tmp.close()
    os.unlink(tmp.name)
    registry = ScopeRegistry(registry_path=Path(tmp.name))

    detector = ScopeGapDetector(registry=registry)
    assert isinstance(detector._discovery, RRDS)


def test_null_source_still_works_explicitly():
    """Passing NullDiscoverySource explicitly still results in empty gaps."""
    registry = _temp_registry(_make_declaration("org-A", "SystemAlpha"))
    detector = ScopeGapDetector(registry=registry, discovery_source=NullDiscoverySource())
    assert detector.detect("org-A") == []
