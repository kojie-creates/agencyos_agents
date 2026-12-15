"""
WQ-UNI-3467 -- Post-market engine relocation regression tests.

Verifies:
    (a) New module construction + new violation_type literal.
    (b) Backward-compat shim emits DeprecationWarning and aliases resolve to
        the renamed class.
    (c) WQ-UNI-210 ART72PostMarketMonitoringEngine remains importable and
        functional; both engines coexist in the same namespace.
    (d) Portable mirror importable under new name and shim path emits warning.

WQ-UNI-3467 design reference: team/handoffs/WQ-UNI-3467_architect_design.md
"""

from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# (a) New-name construction + new violation_type
# ---------------------------------------------------------------------------


class TestART72PostMarketAssessmentEngine:

    def test_a_engine_constructs_under_new_name(self):
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
            ART72PostMarketAssessmentEngine,
        )
        engine = ART72PostMarketAssessmentEngine()
        assert engine.FRAMEWORK_ID == "EU-AI-ACT"
        assert engine.CONTROL_ID == "UCL-025"

    def test_a2_emits_new_violation_type_literal(self):
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
            ART72PostMarketAssessmentEngine,
            ART72PostMarketAssessmentInput,
        )
        mock_writer = MagicMock()
        engine = ART72PostMarketAssessmentEngine(control_writer=mock_writer)
        result = engine.check(ART72PostMarketAssessmentInput(
            system_id="sys-1",
            risk_classification="high-risk",
            monitoring_plan_exists=False,
            data_collection_active=False,
            review_intervals_set=False,
            incident_feedback_loop=False,
        ))
        assert result.passed is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "eu_ai_act_art72_post_market_assessment_violation"
        assert record.rule_id == "eu_ai_act_art72_assessment"
        assert call_kwargs["trace_id"].startswith("art72-assessment-violation-")


# ---------------------------------------------------------------------------
# (b) Backward-compat shim
# ---------------------------------------------------------------------------


class TestBackwardCompatShim:

    def test_b_deprecated_import_emits_warning_and_resolves_to_renamed_class(self):
        sys.modules.pop("runtime.compliance.eu_ai_act.art49_post_market_monitoring", None)
        with pytest.warns(DeprecationWarning, match="art72_post_market_assessment"):
            shim = importlib.import_module(
                "runtime.compliance.eu_ai_act.art49_post_market_monitoring"
            )
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
            ART72PostMarketAssessmentEngine,
            ART72PostMarketAssessmentInput,
            ART72PostMarketAssessment,
        )
        assert shim.ART49PostMarketMonitoringEngine is ART72PostMarketAssessmentEngine
        assert shim.ART49PostMarketMonitoringInput is ART72PostMarketAssessmentInput
        assert shim.ART49PostMarketMonitoringAssessment is ART72PostMarketAssessment


# ---------------------------------------------------------------------------
# (c) WQ-UNI-210 isolation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _MockEventRecord:
    event_id: str
    trace_id: str
    turn_number: int
    sequence: int
    event_type: str
    payload: dict
    timestamp: str
    region: str
    jurisdiction: str


class _MockEventLog:
    """Minimal stand-in for ImmutableEventLog used by WQ-UNI-210 engine."""

    def __init__(self) -> None:
        self._events: list[_MockEventRecord] = []
        self._counter = 0

    def append_event(self, **kwargs) -> _MockEventRecord:
        self._counter += 1
        record = _MockEventRecord(
            event_id=f"evt-{self._counter}",
            trace_id=kwargs.get("trace_id", "trace-1"),
            turn_number=kwargs.get("turn_number", 1),
            sequence=kwargs.get("sequence", self._counter),
            event_type=kwargs.get("event_type", "unknown"),
            payload=kwargs.get("payload", {}),
            timestamp=datetime.now(timezone.utc).isoformat(),
            region=kwargs.get("region", "EU"),
            jurisdiction=kwargs.get("jurisdiction", "EU"),
        )
        self._events.append(record)
        return record


class TestWQUNI210Isolation:

    def test_c_wq_uni_210_engine_still_importable_and_functional(self):
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import (
            ART72PostMarketMonitoringEngine,
        )
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring_schema import (
            TelemetrySourceKind,
        )
        engine = ART72PostMarketMonitoringEngine(
            event_log=_MockEventLog(),
            provider_name="X",
            system_id="sys-x",
        )
        plan = engine.register_monitoring_plan(
            data_collection_sources=(TelemetrySourceKind.FIELD_REPORT,),
            collection_cadence="continuous",
            performance_metrics=("acc",),
            thresholds=(),
            reportable_incident_types=(),
            art9_feedback_channel=False,
        )
        assert plan.plan_id

    def test_c2_two_engines_coexist_in_same_namespace(self):
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_assessment import (
            ART72PostMarketAssessmentEngine,
        )
        from src.protocols.runtime.compliance.eu_ai_act.art72_post_market_monitoring import (
            ART72PostMarketMonitoringEngine,
        )
        assert ART72PostMarketAssessmentEngine is not ART72PostMarketMonitoringEngine


# ---------------------------------------------------------------------------
# (d) Portable mirror
# ---------------------------------------------------------------------------


class TestPortableMirror:

    def test_d_portable_mirror_importable_under_new_name(self):
        # Portable mirror package __init__ chain depends on optional modules
        # that aren't always present in the dev environment; load the engine
        # + shim files directly via importlib.util to verify the rename + shim
        # landed in the portable subtree.
        import importlib.util
        from pathlib import Path

        repo_root = Path(__file__).resolve().parents[4]
        engine_path = (
            repo_root
            / "distributions" / "portable" / "evf_api_surface_v1"
            / "runtime" / "compliance" / "eu_ai_act"
            / "art72_post_market_assessment.py"
        )
        shim_path = (
            repo_root
            / "distributions" / "portable" / "evf_api_surface_v1"
            / "runtime" / "compliance" / "eu_ai_act"
            / "art49_post_market_monitoring.py"
        )
        assert engine_path.is_file(), f"portable engine mirror missing: {engine_path}"
        assert shim_path.is_file(), f"portable shim mirror missing: {shim_path}"

        # Load the engine module directly.
        engine_spec = importlib.util.spec_from_file_location(
            "_portable_art72_post_market_assessment", engine_path
        )
        assert engine_spec is not None and engine_spec.loader is not None
        engine_mod = importlib.util.module_from_spec(engine_spec)
        sys.modules["_portable_art72_post_market_assessment"] = engine_mod
        engine_spec.loader.exec_module(engine_mod)
        assert hasattr(engine_mod, "ART72PostMarketAssessmentEngine")

        # Load the shim and assert it emits DeprecationWarning.
        shim_spec = importlib.util.spec_from_file_location(
            "_portable_art49_post_market_monitoring", shim_path
        )
        assert shim_spec is not None and shim_spec.loader is not None
        sys.modules.pop("_portable_art49_post_market_monitoring", None)
        with pytest.warns(DeprecationWarning):
            shim_mod = importlib.util.module_from_spec(shim_spec)
            sys.modules["_portable_art49_post_market_monitoring"] = shim_mod
            shim_spec.loader.exec_module(shim_mod)
        assert hasattr(shim_mod, "ART49PostMarketMonitoringEngine")
