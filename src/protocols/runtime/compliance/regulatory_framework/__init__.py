# WQ-UNI-3545
"""
Regulatory Framework Ingestion Pipeline.

Public API surface for framework versioning, control mapping, and
staleness detection.  All mutation operates on in-memory stores;
Supabase persistence is deferred to a follow-on ticket.

Backward-compatibility: this package shadows the legacy
``runtime/compliance/regulatory_framework.py`` module (WQ-258).  The legacy
symbols ``RegulatoryFramework``, ``FrameworkVersion`` (legacy), and
``RegulatoryFrameworkStore`` are re-exported from here so that existing
importers are not broken.

The new WQ-UNI-3545 schema ``FrameworkVersion`` is accessible from
``runtime.compliance.regulatory_framework.schema`` -- import it explicitly
to avoid ambiguity with the legacy ``FrameworkVersion`` exported at
package level.

Usage::

    from src.protocols.runtime.compliance.regulatory_framework import (
        IngestionEngine, MappingEngine, StalenessDetector,
    )
    # New schema types:
    from src.protocols.runtime.compliance.regulatory_framework.schema import FrameworkVersion
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

# New WQ-UNI-3545 schema exports (no FrameworkVersion at package level to
# avoid shadowing the legacy class of the same name).
from src.protocols.runtime.compliance.regulatory_framework.schema import (
    Control,
    ControlCategory,
    ControlMapping,
    FrameworkDefinition,
    IngestionReport,
    MappingType,
    MappingVersion,
    StalenessReport,
    StalenessStatus,
    VersionDiff,
)

from src.protocols.runtime.compliance.regulatory_framework.ingestion import IngestionEngine
from src.protocols.runtime.compliance.regulatory_framework.mapping import MappingEngine
from src.protocols.runtime.compliance.regulatory_framework.staleness import StalenessDetector

# ---------------------------------------------------------------------------
# Backward-compatibility: load the legacy regulatory_framework.py module
# that this package shadows.  Its symbols (RegulatoryFramework,
# FrameworkVersion, RegulatoryFrameworkStore) must remain importable
# via ``from src.protocols.runtime.compliance.regulatory_framework import ...``
# for the existing compliance module to work.
# ---------------------------------------------------------------------------

_LEGACY_MODULE_NAME = "runtime.compliance._regulatory_framework_legacy"

if _LEGACY_MODULE_NAME not in sys.modules:
    _legacy_path = (
        Path(__file__).resolve().parent.parent / "regulatory_framework.py"
    )
    _spec = importlib.util.spec_from_file_location(
        _LEGACY_MODULE_NAME, _legacy_path
    )
    _legacy_mod = importlib.util.module_from_spec(_spec)
    sys.modules[_LEGACY_MODULE_NAME] = _legacy_mod
    _spec.loader.exec_module(_legacy_mod)
else:  # pragma: no cover — re-import guard, never hit in fresh test runs
    _legacy_mod = sys.modules[_LEGACY_MODULE_NAME]

# Re-export legacy symbols so existing importers continue to work.
# ``FrameworkVersion`` at package level = legacy class (WQ-258).
# The new WQ-UNI-3545 ``FrameworkVersion`` is in .schema — import explicitly.
RegulatoryFramework = _legacy_mod.RegulatoryFramework
FrameworkVersion = _legacy_mod.FrameworkVersion   # legacy (WQ-258)
RegulatoryFrameworkStore = _legacy_mod.RegulatoryFrameworkStore

__all__ = [
    # New WQ-UNI-3545 schema
    "Control",
    "ControlCategory",
    "ControlMapping",
    "FrameworkDefinition",
    "IngestionEngine",
    "IngestionReport",
    "MappingEngine",
    "MappingType",
    "MappingVersion",
    "StalenessDetector",
    "StalenessReport",
    "StalenessStatus",
    "VersionDiff",
    # Legacy backward-compatibility (WQ-258)
    "RegulatoryFramework",
    "FrameworkVersion",          # legacy class (WQ-258)
    "RegulatoryFrameworkStore",
]
