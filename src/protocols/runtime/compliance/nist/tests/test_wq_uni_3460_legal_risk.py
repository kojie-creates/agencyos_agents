"""
WQ-UNI-3460 — Tests for NIST AI RMF M4.1 Legal-Risk Mapping Module.

Architect design: team/handoffs/WQ-UNI-3460_architect_design.md
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from src.protocols.runtime.compliance.nist.ai_rmf_legal_risk import (
    FRAMEWORK_ID,
    NIST_AI_RMF_FUNCTION,
    NIST_AI_RMF_SUBCATEGORY,
    ControlReference,
    LegalRiskMapping,
    clear_registry,
    crosswalk_provider,
    evaluate_inventory_coverage,
    get_mappings_for_system,
    register_legal_risk_mapping,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ref() -> ControlReference:
    return ControlReference(
        framework_id="EU_AI_ACT",
        control_id="Art_25",
        source_module_path="runtime/compliance/eu_ai_act/annex_iii.py",
    )


class FakeControlViolationWriter:
    """Captures write() calls for assertion."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def write(self, *, violation, trace_id, turn_number, sequence) -> None:
        self.calls.append(
            {
                "violation": violation,
                "trace_id": trace_id,
                "turn_number": turn_number,
                "sequence": sequence,
            }
        )


class TestControlReference(unittest.TestCase):
    def setUp(self) -> None:
        clear_registry()

    def tearDown(self) -> None:
        clear_registry()

    def test_control_reference_valid_construction(self) -> None:
        """REQ-3460-001."""
        ref = ControlReference(
            framework_id="GDPR",
            control_id="Art_22",
            source_module_path="runtime/compliance/gdpr/article_22.py",
        )
        self.assertEqual(ref.framework_id, "GDPR")
        self.assertEqual(ref.control_id, "Art_22")
        # frozen — must reject mutation
        with self.assertRaises(Exception):
            ref.control_id = "Art_5"  # type: ignore[misc]

    def test_control_reference_invalid_framework_id_raises(self) -> None:
        """REQ-3460-001."""
        with self.assertRaises(ValueError):
            ControlReference(
                framework_id="BOGUS",
                control_id="X",
                source_module_path="runtime/compliance/gdpr/x.py",
            )
        with self.assertRaises(ValueError):
            ControlReference(
                framework_id="GDPR",
                control_id="Art_22",
                source_module_path="some/other/path.py",
            )
        with self.assertRaises(ValueError):
            ControlReference(
                framework_id="",
                control_id="X",
                source_module_path="runtime/compliance/gdpr/x.py",
            )
        with self.assertRaises(ValueError):
            ControlReference(
                framework_id="GDPR",
                control_id="",
                source_module_path="runtime/compliance/gdpr/x.py",
            )
        # empty source_module_path
        with self.assertRaises(ValueError):
            ControlReference(
                framework_id="GDPR",
                control_id="Art_22",
                source_module_path="",
            )


class TestLegalRiskMapping(unittest.TestCase):
    def setUp(self) -> None:
        clear_registry()

    def tearDown(self) -> None:
        clear_registry()

    def test_legal_risk_mapping_valid_construction(self) -> None:
        """REQ-3460-002, REQ-3460-005."""
        m = LegalRiskMapping(
            system_id="sys_A",
            jurisdiction="EU",
            statutes=("EU AI Act",),
            regulations=(),
            mapped_controls=(_ref(),),
            assessed_at=_now(),
            assessor="architect@obexgate",
        )
        self.assertEqual(m.system_id, "sys_A")
        self.assertEqual(m.jurisdiction, "EU")
        self.assertEqual(m.statutes, ("EU AI Act",))
        self.assertEqual(len(m.mapped_controls), 1)

    def test_legal_risk_mapping_validation_rejects(self) -> None:
        """REQ-3460-005."""
        # no statute + no regulation
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="EU",
                statutes=(),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at=_now(),
                assessor="actor",
            )
        # empty mapped_controls
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="EU",
                statutes=("S",),
                regulations=(),
                mapped_controls=(),
                assessed_at=_now(),
                assessor="actor",
            )
        # bad jurisdiction (USA — three letters)
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="USA",
                statutes=("S",),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at=_now(),
                assessor="actor",
            )
        # bad ISO date
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="EU",
                statutes=("S",),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at="not-a-date",
                assessor="actor",
            )
        # empty system_id
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="",
                jurisdiction="EU",
                statutes=("S",),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at=_now(),
                assessor="actor",
            )
        # empty assessor
        with self.assertRaises(ValueError):
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="EU",
                statutes=("S",),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at=_now(),
                assessor="",
            )


class TestRegistry(unittest.TestCase):
    def setUp(self) -> None:
        clear_registry()

    def tearDown(self) -> None:
        clear_registry()

    def test_registry_register_and_lookup_last_write_wins(self) -> None:
        """REQ-3460-003, REQ-3460-004."""
        first = LegalRiskMapping(
            system_id="sys_A",
            jurisdiction="EU",
            statutes=("EU AI Act",),
            regulations=(),
            mapped_controls=(_ref(),),
            assessed_at=_now(),
            assessor="actor_1",
        )
        second = LegalRiskMapping(
            system_id="sys_A",
            jurisdiction="EU",
            statutes=("EU AI Act v2",),
            regulations=(),
            mapped_controls=(_ref(),),
            assessed_at=_now(),
            assessor="actor_2",
        )
        register_legal_risk_mapping(first)
        register_legal_risk_mapping(second)
        results = get_mappings_for_system("sys_A")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].assessor, "actor_2")
        self.assertEqual(results[0].statutes, ("EU AI Act v2",))

        # Two different jurisdictions, same system → both returned, sorted
        uk_mapping = LegalRiskMapping(
            system_id="sys_A",
            jurisdiction="GB",
            statutes=("UK GDPR",),
            regulations=(),
            mapped_controls=(_ref(),),
            assessed_at=_now(),
            assessor="actor_uk",
        )
        register_legal_risk_mapping(uk_mapping)
        results = get_mappings_for_system("sys_A")
        self.assertEqual(len(results), 2)
        self.assertEqual([m.jurisdiction for m in results], ["EU", "GB"])

        # Unknown system → empty tuple
        self.assertEqual(get_mappings_for_system("sys_missing"), ())


class TestEvaluateInventoryCoverage(unittest.TestCase):
    def setUp(self) -> None:
        clear_registry()

    def tearDown(self) -> None:
        clear_registry()

    def test_evaluate_inventory_coverage_emits_missing_violation(self) -> None:
        """REQ-3460-006."""
        register_legal_risk_mapping(
            LegalRiskMapping(
                system_id="sys_A",
                jurisdiction="EU",
                statutes=("EU AI Act",),
                regulations=(),
                mapped_controls=(_ref(),),
                assessed_at=_now(),
                assessor="actor",
            )
        )
        writer = FakeControlViolationWriter()
        missing = evaluate_inventory_coverage(
            ["sys_A", "sys_B"], control_writer=writer
        )
        self.assertEqual(missing, ("sys_B",))
        self.assertEqual(len(writer.calls), 1)
        violation = writer.calls[0]["violation"]
        self.assertEqual(violation.violation_type, "nist_rmf_m4_1_missing_mapping")
        self.assertEqual(violation.actor_id, "sys_B")
        self.assertEqual(violation.control_id, "UCL-046")
        self.assertEqual(violation.rule_id, "nist-rmf-m4-1-missing-mapping")

        # Without writer → no emission, still returns missing
        missing2 = evaluate_inventory_coverage(["sys_B"])
        self.assertEqual(missing2, ("sys_B",))

    def test_evaluate_inventory_coverage_with_incident_engine(self) -> None:
        """REQ-3460-006 — incident engine branch."""
        writer = FakeControlViolationWriter()
        engine_calls: list = []

        class FakeEngine:
            def detect(self, **kwargs):
                engine_calls.append(kwargs)
                return None

        missing = evaluate_inventory_coverage(
            ["sys_X"], control_writer=writer, incident_engine=FakeEngine()
        )
        self.assertEqual(missing, ("sys_X",))
        self.assertEqual(len(writer.calls), 1)
        self.assertEqual(len(engine_calls), 1)


class TestNISTMappingLiteralAndCrosswalk(unittest.TestCase):
    def test_nist_mapping_literal_and_crosswalk_hook(self) -> None:
        """REQ-3460-007, REQ-3460-008."""
        self.assertEqual(NIST_AI_RMF_SUBCATEGORY, "M4.1")
        self.assertEqual(NIST_AI_RMF_FUNCTION, "MAP")
        self.assertEqual(FRAMEWORK_ID, "NIST-AI-RMF")
        self.assertIsNone(crosswalk_provider())


if __name__ == "__main__":
    unittest.main()
