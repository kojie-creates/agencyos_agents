"""WQ-UNI-3415 — facade re-export contract for runtime.continuity.action_memory.

Asserts the continuity facade exposes the actual WQ-UNI-3290 action-memory
symbols and re-exports them object-identically. Behavior tests for the
underlying implementation live in
runtime/governance/infrastructure/tests/test_action_memory.py and are not
duplicated here.
"""
from __future__ import annotations

import runtime.continuity.action_memory as facade
from src.protocols.runtime.governance.infrastructure import (
    action_memory as src,
    alert_threshold as src_threshold,
    pattern_signature as src_signature,
)


SOURCE_FUNCTIONS_AND_TYPES = [
    "ActionMemory",
    "AlertReceipt",
    "MemoryEntry",
    "MemoryUpdateResult",
    "confidence_for_count",
    "evaluate_thresholds",
    "export_alerts",
    "export_memory",
    "iter_expiring",
    "observe",
    "parse_iso_duration",
    "persist_alert",
    "persist_entry",
    "recommend_from_alert",
]

COMPANION_TYPES = [
    "AlertThreshold",
    "AlertThresholdPolicy",
    "PatternKind",
    "PatternSignature",
]


def test_package_import():
    from src.protocols.runtime.continuity import action_memory as imported

    assert imported is facade


def test_facade_exposes_source_action_memory_exports():
    for name in SOURCE_FUNCTIONS_AND_TYPES:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_exposes_companion_types():
    for name in COMPANION_TYPES:
        assert hasattr(facade, name), f"facade missing {name}"


def test_facade_all_covers_exports():
    expected = set(SOURCE_FUNCTIONS_AND_TYPES) | set(COMPANION_TYPES)
    assert expected.issubset(set(facade.__all__))


def test_representative_exports_object_identity():
    assert facade.observe is src.observe
    assert facade.evaluate_thresholds is src.evaluate_thresholds
    assert facade.iter_expiring is src.iter_expiring
    assert facade.parse_iso_duration is src.parse_iso_duration
    assert facade.confidence_for_count is src.confidence_for_count
    assert facade.persist_alert is src.persist_alert
    assert facade.persist_entry is src.persist_entry
    assert facade.recommend_from_alert is src.recommend_from_alert
    assert facade.ActionMemory is src.ActionMemory
    assert facade.MemoryEntry is src.MemoryEntry
    assert facade.AlertReceipt is src.AlertReceipt
    assert facade.MemoryUpdateResult is src.MemoryUpdateResult


def test_companion_type_identity():
    assert facade.AlertThreshold is src_threshold.AlertThreshold
    assert facade.AlertThresholdPolicy is src_threshold.AlertThresholdPolicy
    assert facade.PatternSignature is src_signature.PatternSignature
    assert facade.PatternKind is src_signature.PatternKind


def test_no_runtime_memory_path_used():
    import runtime.continuity.action_memory as m

    src_file = (m.__file__ or "").replace("\\", "/")
    assert "runtime/memory/" not in src_file
    for name in SOURCE_FUNCTIONS_AND_TYPES + COMPANION_TYPES:
        obj = getattr(facade, name)
        mod = getattr(obj, "__module__", "")
        assert not mod.startswith("runtime.memory"), f"{name} sourced from src.protocols.runtime.memory"
