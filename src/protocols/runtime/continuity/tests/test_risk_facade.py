"""WQ-UNI-3425 -- facade re-export contract for runtime.continuity.risk.

Asserts the risk subpackage exposes the discourse-feedback-loop risk
register as a submodule (NOT a flat symbol namespace) and re-exports
source symbols object-identically. Behavior tests for the register live
under tests/runtime/governance/test_discourse_risk_register.py and are
not duplicated here.
"""
from __future__ import annotations

import importlib
from datetime import datetime, timezone
from pathlib import Path

import runtime.continuity as continuity_pkg
import runtime.continuity.risk as risk
from src.protocols.runtime.continuity.risk import discourse_feedback

import runtime.governance.discourse_risk_register as src_register


EXPECTED_SUBMODULES = ["discourse_feedback"]

EXPECTED_SYMBOLS = [
    "DiscourseRiskEntry",
    "DiscourseRiskRegister",
    "EntryNotFoundError",
    "EntryStatus",
    "LoopKind",
    "Severity",
]

SPECULATIVE_NAMES = [
    "DiscourseRiskHandle",
    "RiskRegisterEntry",
    "record_discourse_risk",
    "emit_discourse_feedback",
]

RISK_FACADE_FILES = [
    Path(risk.__file__),
    Path(discourse_feedback.__file__),
]


# ---------------------------------------------------------------------------
# Package + submodule importability (REQ-3425-001, REQ-3425-007)
# ---------------------------------------------------------------------------


def test_risk_package_importable():
    pkg = importlib.import_module("runtime.continuity.risk")
    assert pkg is risk


def test_each_submodule_importable():
    for name in EXPECTED_SUBMODULES:
        mod = importlib.import_module(f"runtime.continuity.risk.{name}")
        assert getattr(risk, name) is mod


def test_risk_all_lists_submodules():
    assert list(risk.__all__) == EXPECTED_SUBMODULES


def test_continuity_all_contains_risk():
    assert "risk" in continuity_pkg.__all__
    assert getattr(continuity_pkg, "risk") is risk


# ---------------------------------------------------------------------------
# discourse_feedback __all__ contract (REQ-3425-003)
# ---------------------------------------------------------------------------


def test_discourse_feedback_all_lists_expected_symbols():
    expected = sorted(EXPECTED_SYMBOLS)
    actual = sorted(discourse_feedback.__all__)
    assert actual == expected, (actual, expected)


# ---------------------------------------------------------------------------
# Object identity vs source (REQ-3425-002)
# ---------------------------------------------------------------------------


def test_symbols_object_identical_to_source():
    for name in EXPECTED_SYMBOLS:
        assert getattr(discourse_feedback, name) is getattr(src_register, name), name


# ---------------------------------------------------------------------------
# Enum values preserved through facade (REQ-3425-004)
# ---------------------------------------------------------------------------


def test_loop_kind_values():
    LK = discourse_feedback.LoopKind
    assert LK.SELF_CITATION.value == "self_citation"
    assert LK.AI_SUMMARY_RECYCLE.value == "ai_summary_recycle"
    assert LK.ASTROTURF_AMPLIFICATION.value == "astroturf_amplification"
    assert LK.REGULATOR_ECHO.value == "regulator_echo"
    assert LK.INTERNAL_BRIEFING_RECYCLE.value == "internal_briefing_recycle"


def test_severity_values():
    S = discourse_feedback.Severity
    assert S.LOW.value == "low"
    assert S.MED.value == "med"
    assert S.HIGH.value == "high"
    assert S.CRITICAL.value == "critical"


def test_entry_status_values():
    E = discourse_feedback.EntryStatus
    assert E.OPEN.value == "open"
    assert E.MONITORING.value == "monitoring"
    assert E.CLOSED.value == "closed"


# ---------------------------------------------------------------------------
# to_dashboard_dict reachable through facade (REQ-3425-005)
# ---------------------------------------------------------------------------


def test_to_dashboard_dict_through_facade():
    entry = discourse_feedback.DiscourseRiskEntry(
        entry_id="dre_test_3425",
        created_at=datetime(2026, 5, 27, 0, 0, 0, tzinfo=timezone.utc),
        loop_kind=discourse_feedback.LoopKind.SELF_CITATION,
        description="facade smoke",
        evidence_refs=["ref1"],
        severity=discourse_feedback.Severity.LOW,
        affected_claims=[],
        mitigation="n/a",
        status=discourse_feedback.EntryStatus.OPEN,
    )
    out = entry.to_dashboard_dict()
    expected_keys = {
        "entry_id",
        "created_at",
        "loop_kind",
        "description",
        "evidence_refs",
        "severity",
        "affected_claims",
        "mitigation",
        "status",
        "revision",
        "revision_at",
    }
    assert set(out.keys()) == expected_keys
    assert out["loop_kind"] == "self_citation"
    assert out["severity"] == "low"
    assert out["status"] == "open"


# ---------------------------------------------------------------------------
# Boundary + no-speculative-names assertions (REQ-3425-006)
# ---------------------------------------------------------------------------


def test_no_runtime_memory_imports():
    for path in RISK_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        assert "runtime.memory" not in text, f"{path} imports runtime.memory"
        assert "runtime/memory/" not in text.replace("\\", "/"), f"{path} references runtime/memory/"


def test_facade_files_define_no_behavior():
    """Each facade file body must be import + __all__ + module docstring only.

    Heuristic: no `def`, no `class` statements outside the docstring.
    """
    for path in RISK_FACADE_FILES:
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                raise AssertionError(
                    f"{path}: facade file unexpectedly defines `{stripped[:40]}...`"
                )


def test_no_speculative_names_on_facade_module():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(discourse_feedback, name), name
        assert name not in discourse_feedback.__all__, name


def test_no_speculative_names_on_source():
    for name in SPECULATIVE_NAMES:
        assert not hasattr(src_register, name), name
