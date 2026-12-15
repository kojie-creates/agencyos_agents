"""
WQ-UNI-089 — Test suite for ART-15 Accuracy, Robustness & Cybersecurity Controls.

Tests cover:
  - ControlDomain enum completeness
  - ART15Control frozen dataclass construction and to_dict()
  - ART15ComplianceReport frozen dataclass and helper methods
  - ART15Engine built-in control loading (>= 2 per domain)
  - ART15Engine.register_control() (add and replace)
  - ART15Engine.assess_control() quantitative pass/fail
  - ART15Engine.assess_control() qualitative (threshold=None) always passes
  - ART15Engine.assess_control() raises KeyError for unknown IDs
  - ART15Engine.generate_report() overall_compliant logic
  - ART15Engine.generate_report() snapshot isolation
  - Thread-safety smoke test
"""
# WQ-UNI-089

from __future__ import annotations

import threading
from datetime import timezone

import pytest

from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
    ART15ComplianceReport,
    ART15Control,
    ART15Engine,
    ControlDomain,
    _build_default_controls,
)


# ---------------------------------------------------------------------------
# ControlDomain
# ---------------------------------------------------------------------------

class TestControlDomain:
    def test_all_required_domains_present(self):
        names = {d.value for d in ControlDomain}
        assert names == {
            "accuracy",
            "robustness",
            "cybersecurity",
            "resilience",
            "bias_monitoring",
        }

    def test_domain_is_str_subclass(self):
        assert isinstance(ControlDomain.ACCURACY, str)


# ---------------------------------------------------------------------------
# ART15Control
# ---------------------------------------------------------------------------

class TestART15Control:
    def _make(self, **kwargs) -> ART15Control:
        defaults = dict(
            control_id="TEST-001",
            domain=ControlDomain.ACCURACY,
            requirement="Test requirement.",
            measured_value=0.90,
            threshold=0.85,
            compliant=True,
            article_ref="ART-15(1)",
        )
        defaults.update(kwargs)
        return ART15Control(**defaults)

    def test_frozen(self):
        ctrl = self._make()
        with pytest.raises((AttributeError, TypeError)):
            ctrl.compliant = False  # type: ignore[misc]

    def test_to_dict_keys(self):
        ctrl = self._make()
        d = ctrl.to_dict()
        assert set(d.keys()) == {
            "control_id",
            "domain",
            "requirement",
            "measured_value",
            "threshold",
            "compliant",
            "article_ref",
            "lower_is_better",
        }

    def test_to_dict_domain_is_value(self):
        ctrl = self._make(domain=ControlDomain.CYBERSECURITY)
        assert ctrl.to_dict()["domain"] == "cybersecurity"

    def test_none_measured_value(self):
        ctrl = self._make(measured_value=None, compliant=False)
        assert ctrl.to_dict()["measured_value"] is None

    def test_none_threshold(self):
        ctrl = self._make(threshold=None)
        assert ctrl.to_dict()["threshold"] is None


# ---------------------------------------------------------------------------
# ART15ComplianceReport
# ---------------------------------------------------------------------------

class TestART15ComplianceReport:
    def _make_report(self, controls=None, overall=True) -> ART15ComplianceReport:
        if controls is None:
            controls = []
        return ART15ComplianceReport(
            system_id="sys-test",
            controls=controls,
            overall_compliant=overall,
            generated_at="2026-04-14T00:00:00+00:00",
        )

    def test_frozen(self):
        report = self._make_report()
        with pytest.raises((AttributeError, TypeError)):
            report.overall_compliant = False  # type: ignore[misc]

    def test_to_dict_keys(self):
        report = self._make_report()
        d = report.to_dict()
        assert set(d.keys()) == {
            "system_id",
            "controls",
            "overall_compliant",
            "generated_at",
        }

    def test_controls_by_domain_filters(self):
        acc = ART15Control(
            control_id="ACC-001",
            domain=ControlDomain.ACCURACY,
            requirement="r",
            measured_value=0.9,
            threshold=0.85,
            compliant=True,
            article_ref="ART-15(1)",
        )
        cyb = ART15Control(
            control_id="CYB-001",
            domain=ControlDomain.CYBERSECURITY,
            requirement="r",
            measured_value=None,
            threshold=None,
            compliant=True,
            article_ref="ART-15(3)",
        )
        report = self._make_report(controls=[acc, cyb])
        assert report.controls_by_domain(ControlDomain.ACCURACY) == [acc]
        assert report.controls_by_domain(ControlDomain.CYBERSECURITY) == [cyb]
        assert report.controls_by_domain(ControlDomain.ROBUSTNESS) == []

    def test_non_compliant_controls(self):
        compliant = ART15Control(
            control_id="X-001",
            domain=ControlDomain.RESILIENCE,
            requirement="r",
            measured_value=0.9,
            threshold=0.8,
            compliant=True,
            article_ref="ART-15(4)",
        )
        non_compliant = ART15Control(
            control_id="X-002",
            domain=ControlDomain.RESILIENCE,
            requirement="r",
            measured_value=0.5,
            threshold=0.8,
            compliant=False,
            article_ref="ART-15(4)",
        )
        report = self._make_report(controls=[compliant, non_compliant], overall=False)
        assert report.non_compliant_controls() == [non_compliant]


# ---------------------------------------------------------------------------
# _build_default_controls
# ---------------------------------------------------------------------------

class TestBuildDefaultControls:
    def test_all_domains_have_at_least_two_controls(self):
        controls = _build_default_controls()
        from collections import Counter
        counts = Counter(c.domain for c in controls)
        for domain in ControlDomain:
            assert counts[domain] >= 2, (
                f"Domain {domain} has only {counts[domain]} built-in control(s); "
                "at least 2 required."
            )

    def test_control_ids_are_unique(self):
        controls = _build_default_controls()
        ids = [c.control_id for c in controls]
        assert len(ids) == len(set(ids)), "Duplicate control_ids in built-in controls."

    def test_all_controls_start_non_compliant(self):
        """Built-in controls are not yet assessed — all must be non-compliant."""
        for ctrl in _build_default_controls():
            assert ctrl.compliant is False, (
                f"Control {ctrl.control_id} should start non-compliant."
            )

    def test_all_controls_start_with_no_measured_value(self):
        for ctrl in _build_default_controls():
            assert ctrl.measured_value is None, (
                f"Control {ctrl.control_id} should have no measured_value at init."
            )

    def test_article_refs_are_art15(self):
        for ctrl in _build_default_controls():
            assert ctrl.article_ref.startswith("ART-15"), (
                f"Control {ctrl.control_id} has unexpected article_ref: "
                f"{ctrl.article_ref}"
            )


# ---------------------------------------------------------------------------
# ART15Engine — built-in control loading
# ---------------------------------------------------------------------------

class TestART15EngineInit:
    def test_engine_loads_all_domains(self):
        engine = ART15Engine()
        controls = engine.list_controls()
        domains_present = {c.domain for c in controls}
        assert domains_present == set(ControlDomain)

    def test_engine_has_at_least_two_per_domain(self):
        from collections import Counter
        engine = ART15Engine()
        counts = Counter(c.domain for c in engine.list_controls())
        for domain in ControlDomain:
            assert counts[domain] >= 2

    def test_engine_controls_all_non_compliant_initially(self):
        engine = ART15Engine()
        for ctrl in engine.list_controls():
            assert ctrl.compliant is False


# ---------------------------------------------------------------------------
# ART15Engine — register_control
# ---------------------------------------------------------------------------

class TestART15EngineRegisterControl:
    def test_register_new_control(self):
        engine = ART15Engine()
        new_ctrl = ART15Control(
            control_id="CUSTOM-001",
            domain=ControlDomain.ACCURACY,
            requirement="Custom accuracy requirement.",
            measured_value=None,
            threshold=0.80,
            compliant=False,
            article_ref="ART-15(1)",
        )
        engine.register_control(new_ctrl)
        assert engine.get_control("CUSTOM-001") == new_ctrl

    def test_register_replaces_existing_control(self):
        engine = ART15Engine()
        updated = ART15Control(
            control_id="ACC-001",
            domain=ControlDomain.ACCURACY,
            requirement="Updated requirement.",
            measured_value=0.95,
            threshold=0.85,
            compliant=True,
            article_ref="ART-15(1)",
        )
        engine.register_control(updated)
        assert engine.get_control("ACC-001").requirement == "Updated requirement."
        assert engine.get_control("ACC-001").compliant is True


# ---------------------------------------------------------------------------
# ART15Engine — assess_control
# ---------------------------------------------------------------------------

class TestART15EngineAssessControl:
    def test_quantitative_passes_when_at_threshold(self):
        engine = ART15Engine()
        result = engine.assess_control("ACC-001", 0.85)
        assert result.compliant is True
        assert result.measured_value == 0.85

    def test_quantitative_passes_above_threshold(self):
        engine = ART15Engine()
        result = engine.assess_control("ACC-001", 0.99)
        assert result.compliant is True

    def test_quantitative_fails_below_threshold(self):
        engine = ART15Engine()
        result = engine.assess_control("ACC-001", 0.50)
        assert result.compliant is False

    def test_quantitative_updates_stored_control(self):
        engine = ART15Engine()
        engine.assess_control("ACC-001", 0.90)
        stored = engine.get_control("ACC-001")
        assert stored.measured_value == 0.90
        assert stored.compliant is True

    def test_qualitative_always_passes_with_any_value(self):
        """ACC-002 has threshold=None — any measured_value marks it compliant."""
        engine = ART15Engine()
        result = engine.assess_control("ACC-002", 1.0)
        assert result.compliant is True
        assert result.threshold is None

    def test_qualitative_zero_value_also_passes(self):
        engine = ART15Engine()
        result = engine.assess_control("ACC-002", 0.0)
        assert result.compliant is True

    def test_assess_unknown_control_raises_key_error(self):
        engine = ART15Engine()
        with pytest.raises(KeyError, match="NONEXISTENT"):
            engine.assess_control("NONEXISTENT", 0.5)

    def test_returned_control_is_frozen(self):
        engine = ART15Engine()
        result = engine.assess_control("ACC-001", 0.90)
        with pytest.raises((AttributeError, TypeError)):
            result.compliant = False  # type: ignore[misc]

    def test_bias_monitoring_quantitative_passes(self):
        """BIA-001 threshold=0.05 — measured 0.03 should pass."""
        engine = ART15Engine()
        result = engine.assess_control("BIA-001", 0.03)
        assert result.compliant is True

    def test_bias_monitoring_quantitative_fails(self):
        """BIA-001 threshold=0.05 — measured 0.08 should fail."""
        engine = ART15Engine()
        result = engine.assess_control("BIA-001", 0.08)
        assert result.compliant is False


# ---------------------------------------------------------------------------
# ART15Engine — generate_report
# ---------------------------------------------------------------------------

class TestART15EngineGenerateReport:
    def test_report_is_art15_compliance_report(self):
        engine = ART15Engine()
        report = engine.generate_report("test-system")
        assert isinstance(report, ART15ComplianceReport)

    def test_report_system_id(self):
        engine = ART15Engine()
        report = engine.generate_report("my-system-v1")
        assert report.system_id == "my-system-v1"

    def test_report_overall_non_compliant_by_default(self):
        """No controls have been assessed — all are non-compliant."""
        engine = ART15Engine()
        report = engine.generate_report("sys")
        assert report.overall_compliant is False

    def test_report_overall_compliant_when_all_pass(self):
        """Register a single qualitative control, assess it, verify overall=True."""
        engine = ART15Engine()
        # Register a single qualitative control and remove all others by
        # creating a fresh engine, then replacing all built-ins with one passing one.
        ctrl = ART15Control(
            control_id="ONLY-001",
            domain=ControlDomain.ACCURACY,
            requirement="Single control.",
            measured_value=None,
            threshold=None,
            compliant=True,  # pre-set as compliant
            article_ref="ART-15(1)",
        )
        # Build a minimal engine with just one control
        from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import ART15Engine as _E
        from unittest.mock import patch
        with patch(
            "runtime.compliance.eu_ai_act.art15_accuracy_robustness._build_default_controls",
            return_value=[ctrl],
        ):
            minimal_engine = _E()
        report = minimal_engine.generate_report("sys")
        assert report.overall_compliant is True

    def test_report_generated_at_is_utc_iso(self):
        engine = ART15Engine()
        report = engine.generate_report("sys")
        # Should be parseable as ISO 8601 UTC
        from datetime import datetime
        dt = datetime.fromisoformat(report.generated_at)
        assert dt.tzinfo is not None

    def test_report_contains_all_registered_controls(self):
        engine = ART15Engine()
        report = engine.generate_report("sys")
        engine_ids = {c.control_id for c in engine.list_controls()}
        report_ids = {c.control_id for c in report.controls}
        assert engine_ids == report_ids

    def test_report_is_snapshot(self):
        """Mutating engine after report generation does not affect previous report."""
        engine = ART15Engine()
        report_before = engine.generate_report("sys")
        engine.assess_control("ACC-001", 0.99)
        report_after = engine.generate_report("sys")
        before_ids_compliant = {
            c.control_id: c.compliant for c in report_before.controls
        }
        after_ids_compliant = {
            c.control_id: c.compliant for c in report_after.controls
        }
        assert before_ids_compliant["ACC-001"] is False
        assert after_ids_compliant["ACC-001"] is True

    def test_to_dict_round_trip(self):
        engine = ART15Engine()
        report = engine.generate_report("sys")
        d = report.to_dict()
        assert d["system_id"] == "sys"
        assert isinstance(d["controls"], list)
        assert isinstance(d["overall_compliant"], bool)
        assert isinstance(d["generated_at"], str)


# ---------------------------------------------------------------------------
# Thread-safety smoke test
# ---------------------------------------------------------------------------

class TestART15EngineThreadSafety:
    def test_concurrent_assess_does_not_raise(self):
        engine = ART15Engine()
        errors: list[Exception] = []

        def worker(value: float) -> None:
            try:
                engine.assess_control("ACC-001", value)
                engine.generate_report("sys")
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(0.8 + i * 0.01,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == [], f"Thread errors: {errors}"


# ---------------------------------------------------------------------------
# WQ-UNI-175: ControlViolationWriter Integration
# ---------------------------------------------------------------------------

class TestART15ControlViolationWriterIntegration:
    """WQ-UNI-175: ART-15 emits ControlViolationRecord when report is non-compliant."""

    def test_non_compliant_report_emits_violation(self) -> None:
        """generate_report with non-compliant controls calls control_writer.write with UCL-018."""
        from unittest.mock import MagicMock, patch
        from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
            ART15Engine,
            ART15Control,
            ControlDomain,
        )
        from src.protocols.runtime.compliance.control_violation_writer import ControlViolationRecord

        mock_writer = MagicMock()
        non_compliant = ART15Control(
            control_id="ACC-001",
            domain=ControlDomain.ACCURACY,
            requirement="Test requirement.",
            measured_value=0.50,
            threshold=0.85,
            compliant=False,
            article_ref="ART-15(1)",
        )
        with patch(
            "runtime.compliance.eu_ai_act.art15_accuracy_robustness._build_default_controls",
            return_value=[non_compliant],
        ):
            engine = ART15Engine(control_writer=mock_writer)

        report = engine.generate_report("test-system-001")

        assert report.overall_compliant is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        violation: ControlViolationRecord = call_args.kwargs["violation"]
        assert violation.control_id == "UCL-018"
        assert violation.rule_id == "art15-compliance-gap"
        assert violation.actor_id == "test-system-001"
        assert violation.violation_type == "art15_accuracy_violation"
        assert violation.blocked is False
        assert violation.consequence_owner == "Engineering"
        assert violation.accountable_role == "Architect"

    def test_all_compliant_report_does_not_emit_violation(self) -> None:
        """generate_report with all-compliant controls does NOT call control_writer.write."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
            ART15Engine,
            ART15Control,
            ControlDomain,
        )

        mock_writer = MagicMock()
        # Use patch to replace default controls with a single compliant control
        from unittest.mock import patch
        compliant = ART15Control(
            control_id="ACC-001",
            domain=ControlDomain.ACCURACY,
            requirement="Test requirement.",
            measured_value=0.95,
            threshold=0.85,
            compliant=True,
            article_ref="ART-15(1)",
        )
        with patch(
            "runtime.compliance.eu_ai_act.art15_accuracy_robustness._build_default_controls",
            return_value=[compliant],
        ):
            engine = ART15Engine(control_writer=mock_writer)

        report = engine.generate_report("compliant-system")

        assert report.overall_compliant is True
        mock_writer.write.assert_not_called()

    def test_violation_contains_correct_trace_context(self) -> None:
        """The emitted violation carries a trace_id and sequence from write()."""
        from unittest.mock import MagicMock
        from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
            ART15Engine,
            ART15Control,
            ControlDomain,
        )

        mock_writer = MagicMock()
        engine = ART15Engine(control_writer=mock_writer)
        engine.register_control(
            ART15Control(
                control_id="ACC-001",
                domain=ControlDomain.ACCURACY,
                requirement="Test.",
                measured_value=0.50,
                threshold=0.85,
                compliant=False,
                article_ref="ART-15(1)",
            )
        )

        engine.generate_report("trace-test-system")

        call_args = mock_writer.write.call_args
        violation = call_args.kwargs["violation"]
        trace_id = call_args.kwargs["trace_id"]
        turn_number = call_args.kwargs["turn_number"]
        sequence = call_args.kwargs["sequence"]

        assert trace_id.startswith("art15-violation-")
        assert turn_number == 1
        assert sequence == 1

    def test_no_writer_configured_does_not_raise(self) -> None:
        """Engine without control_writer does not raise when non-compliant."""
        from src.protocols.runtime.compliance.eu_ai_act.art15_accuracy_robustness import (
            ART15Engine,
            ART15Control,
            ControlDomain,
        )

        engine = ART15Engine(control_writer=None)
        engine.register_control(
            ART15Control(
                control_id="ACC-001",
                domain=ControlDomain.ACCURACY,
                requirement="Test.",
                measured_value=0.50,
                threshold=0.85,
                compliant=False,
                article_ref="ART-15(1)",
            )
        )

        # Must not raise
        report = engine.generate_report("no-writer-system")
        assert report.overall_compliant is False