"""
test_wq276_scope.py — QA Tester pass for WQ-276.

Validates governance scope declaration and boundary definition implemented in
runtime/scope/.

Success criteria covered:
  - System can prove what IS governed (declared with included=True)
  - System can prove what IS NOT governed (detected as undeclared by ScopeGapDetector)
  - No implicit or assumed coverage (NullDiscoverySource returns empty — gap
    detector with real source surfaces ungoverned assets correctly)
  - Explicit exclusions (included=False + reason) are distinguished from gaps
  - Data-quality gaps (included=False, no reason) are surfaced by ScopeRegistry
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.scope.gap_detector import (
    DiscoverySource,
    NullDiscoverySource,
    ScopeGapDetector,
)
from src.protocols.runtime.scope.registry import ScopeRegistry
from src.protocols.runtime.scope.schema import (
    ScopeDeclaration,
    ScopeEntry,
    ScopeEntryType,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime.now(timezone.utc)


def _entry(
    entry_id: str,
    name: str,
    included: bool = True,
    exclusion_reason: str | None = None,
    entry_type: ScopeEntryType = ScopeEntryType.system,
) -> ScopeEntry:
    return ScopeEntry(
        entry_id=entry_id,
        entry_type=entry_type,
        name=name,
        description=f"Description of {name}",
        included=included,
        exclusion_reason=exclusion_reason,
        declared_at=_NOW,
        declared_by="compliance-team",
    )


def _declaration(
    org_id: str = "org-001",
    entries: tuple = (),
    version: str = "1.0.0",
) -> ScopeDeclaration:
    return ScopeDeclaration(
        org_id=org_id,
        entries=entries,
        declared_at=_NOW,
        version=version,
    )


class _StubDiscovery(DiscoverySource):
    """Injects a fixed list of asset names for testing."""

    def __init__(self, names: list[str]) -> None:
        self._names = names

    def list_asset_names(self, org_id: str) -> list[str]:
        return list(self._names)


# ---------------------------------------------------------------------------
# ScopeRegistry — declare and retrieve
# ---------------------------------------------------------------------------

def test_declare_and_get_current(tmp_path):
    """declare() persists; get_current() retrieves the same declaration."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    entries = (
        _entry("e1", "ModelA", included=True),
        _entry("e2", "WorkflowB", included=True, entry_type=ScopeEntryType.workflow),
    )
    decl = _declaration(entries=entries)
    registry.declare(decl)

    retrieved = registry.get_current("org-001")
    assert retrieved is not None
    assert retrieved.org_id == "org-001"
    assert len(retrieved.entries) == 2


def test_get_current_returns_none_for_unknown_org(tmp_path):
    """get_current() returns None when no declaration exists for an org."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    assert registry.get_current("org-not-declared") is None


def test_later_declaration_replaces_earlier(tmp_path):
    """A newer declaration replaces the prior one for the same org."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    decl_v1 = _declaration(entries=(_entry("e1", "SystemA"),), version="1.0.0")
    decl_v2 = _declaration(entries=(_entry("e2", "SystemB"),), version="2.0.0")
    registry.declare(decl_v1)
    registry.declare(decl_v2)

    current = registry.get_current("org-001")
    assert current.version == "2.0.0"
    names = [e.name for e in current.entries]
    assert "SystemB" in names
    assert "SystemA" not in names


def test_declarations_for_different_orgs_are_independent(tmp_path):
    """Declarations for different orgs do not overwrite each other."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    registry.declare(_declaration("org-A", entries=(_entry("e1", "SysA"),)))
    registry.declare(_declaration("org-B", entries=(_entry("e2", "SysB"),)))

    a = registry.get_current("org-A")
    b = registry.get_current("org-B")
    assert a.entries[0].name == "SysA"
    assert b.entries[0].name == "SysB"


# ---------------------------------------------------------------------------
# ScopeRegistry — gap detection (data-quality: missing exclusion_reason)
# ---------------------------------------------------------------------------

def test_list_gaps_returns_entries_without_exclusion_reason(tmp_path):
    """list_gaps() surfaces excluded entries that have no exclusion_reason."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    entries = (
        _entry("e1", "InScope", included=True),
        _entry("e2", "ExplicitlyExcluded", included=False, exclusion_reason="Third-party SaaS"),
        _entry("e3", "ExcludedNoReason", included=False, exclusion_reason=None),
    )
    registry.declare(_declaration(entries=entries))

    gaps = registry.list_gaps()
    gap_names = [g.name for g in gaps]
    assert "ExcludedNoReason" in gap_names
    assert "InScope" not in gap_names
    assert "ExplicitlyExcluded" not in gap_names


def test_list_gaps_empty_when_all_exclusions_have_reasons(tmp_path):
    """No data-quality gaps when all excluded entries carry a reason."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    entries = (
        _entry("e1", "A", included=True),
        _entry("e2", "B", included=False, exclusion_reason="Out of scope — no data access"),
    )
    registry.declare(_declaration(entries=entries))
    assert registry.list_gaps() == []


# ---------------------------------------------------------------------------
# ScopeGapDetector — ungoverned asset detection
# ---------------------------------------------------------------------------

def test_detector_with_null_source_returns_no_gaps(tmp_path):
    """NullDiscoverySource returns empty — no gaps reported (stub behaviour)."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    registry.declare(_declaration(entries=(_entry("e1", "System1"),)))
    detector = ScopeGapDetector(registry=registry, discovery_source=NullDiscoverySource())
    gaps = detector.detect("org-001")
    assert gaps == []


def test_null_discovery_source_does_not_imply_all_governed():
    """NullDiscoverySource returning [] must not be interpreted as 'no gaps exist'."""
    # This test documents the known limitation — the source must be wired with a
    # real DiscoverySource before gaps can be proved absent.
    null = NullDiscoverySource()
    result = null.list_asset_names("org-001")
    assert result == [], "NullDiscoverySource must return empty list"
    # An empty result from a null source is NOT proof of full coverage.
    # Callers must check whether a real DiscoverySource is wired.


def test_detector_surfaces_undeclared_asset(tmp_path):
    """Assets discovered but not declared are returned as gaps."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    # Org declares System1 only
    registry.declare(_declaration(entries=(_entry("e1", "System1"),)))
    # Runtime has System1 + System2
    discovery = _StubDiscovery(["System1", "System2"])
    detector = ScopeGapDetector(registry=registry, discovery_source=discovery)
    gaps = detector.detect("org-001")
    assert "System2" in gaps
    assert "System1" not in gaps


def test_detector_all_assets_declared_returns_no_gaps(tmp_path):
    """When all discovered assets are declared, detect() returns []."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    registry.declare(_declaration(entries=(
        _entry("e1", "System1"),
        _entry("e2", "ModelX"),
    )))
    discovery = _StubDiscovery(["System1", "ModelX"])
    detector = ScopeGapDetector(registry=registry, discovery_source=discovery)
    assert detector.detect("org-001") == []


def test_detector_no_declaration_all_discovered_assets_are_gaps(tmp_path):
    """When org has no declaration at all, every discovered asset is a gap."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    # No declaration registered for org-001
    discovery = _StubDiscovery(["System1", "System2", "System3"])
    detector = ScopeGapDetector(registry=registry, discovery_source=discovery)
    gaps = detector.detect("org-001")
    assert set(gaps) == {"System1", "System2", "System3"}


def test_detector_explicitly_excluded_assets_are_not_gaps(tmp_path):
    """Explicitly excluded assets (included=False) count as declared — not gaps."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    registry.declare(_declaration(entries=(
        _entry("e1", "SystemA", included=True),
        _entry("e2", "ThirdPartySaaS", included=False, exclusion_reason="No data access"),
    )))
    discovery = _StubDiscovery(["SystemA", "ThirdPartySaaS"])
    detector = ScopeGapDetector(registry=registry, discovery_source=discovery)
    gaps = detector.detect("org-001")
    # ThirdPartySaaS is declared (excluded, with reason) — not a gap
    assert gaps == []


def test_detector_multiple_orgs_independent(tmp_path):
    """Gaps are detected per-org; org-B's undeclared assets don't affect org-A."""
    registry = ScopeRegistry(registry_path=tmp_path / "scope.json")
    registry.declare(_declaration("org-A", entries=(_entry("e1", "SysA"),)))
    registry.declare(_declaration("org-B", entries=(_entry("e2", "SysB"),)))

    discovery_a = _StubDiscovery(["SysA"])
    discovery_b = _StubDiscovery(["SysB", "SysC_undeclared"])

    det_a = ScopeGapDetector(registry=registry, discovery_source=discovery_a)
    det_b = ScopeGapDetector(registry=registry, discovery_source=discovery_b)

    assert det_a.detect("org-A") == []
    gaps_b = det_b.detect("org-B")
    assert "SysC_undeclared" in gaps_b
    assert "SysB" not in gaps_b


# ---------------------------------------------------------------------------
# ScopeEntry / ScopeDeclaration schema
# ---------------------------------------------------------------------------

def test_scope_entry_types_cover_system_model_workflow():
    """All three entry types are representable."""
    s = _entry("e1", "MySystem", entry_type=ScopeEntryType.system)
    m = _entry("e2", "MyModel", entry_type=ScopeEntryType.model)
    w = _entry("e3", "MyWorkflow", entry_type=ScopeEntryType.workflow)
    assert s.entry_type == ScopeEntryType.system
    assert m.entry_type == ScopeEntryType.model
    assert w.entry_type == ScopeEntryType.workflow


def test_scope_entry_is_frozen():
    """ScopeEntry is immutable."""
    entry = _entry("e1", "Sys")
    with pytest.raises((AttributeError, TypeError)):
        entry.name = "NewName"  # type: ignore


def test_scope_declaration_is_frozen():
    """ScopeDeclaration is immutable."""
    decl = _declaration(entries=(_entry("e1", "Sys"),))
    with pytest.raises((AttributeError, TypeError)):
        decl.org_id = "changed"  # type: ignore


def test_scope_declaration_entries_are_tuple():
    """Entries are stored as a tuple (immutable sequence)."""
    decl = _declaration(entries=(_entry("e1", "Sys"),))
    assert isinstance(decl.entries, tuple)
