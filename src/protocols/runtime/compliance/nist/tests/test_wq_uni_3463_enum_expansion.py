"""
WQ-UNI-3463 — NIST AI RMF Subcategory Enum Expansion Tests.

Verifies:
- Each function enum has the expected NIST AI RMF 1.0 subcategory member count.
- Legacy collapsed names resolve at MODULE scope with a DeprecationWarning.
- Engines accept new subcategory members in records and report missing correctly.
- per_element_violation_type helper produces canonical strings.
- All 72 NIST AI RMF subcategory values are unique across the four enums.
"""

from __future__ import annotations

import warnings

import pytest

from src.protocols.runtime.compliance.nist import (
    ai_rmf_govern,
    ai_rmf_map,
    ai_rmf_measure,
    ai_rmf_manage,
)
from src.protocols.runtime.compliance.nist.ai_rmf_govern import (
    AIRMFSGovernEngine,
    GovernElement,
    GovernRecord,
)
from src.protocols.runtime.compliance.nist.ai_rmf_map import (
    AIRMFSMapEngine,
    MapElement,
    MapRecord,
)
from src.protocols.runtime.compliance.nist.ai_rmf_measure import (
    AIRMFSMeasureEngine,
    MeasureElement,
    MeasureRecord,
)
from src.protocols.runtime.compliance.nist.ai_rmf_manage import (
    AIRMFSManageEngine,
    ManageElement,
    ManageRecord,
    per_element_violation_type as manage_per_element_violation_type,
)


# ---------------------------------------------------------------------------
# GOVERN
# ---------------------------------------------------------------------------


class TestGovernEnumExpansion:
    def test_govern_enum_has_19_members(self):
        members = list(GovernElement)
        assert len(members) == 19
        expected_values = {
            "G1.1", "G1.2", "G1.3", "G1.4", "G1.5", "G1.6", "G1.7",
            "G2.1", "G2.2", "G2.3",
            "G3.1", "G3.2",
            "G4.1", "G4.2", "G4.3",
            "G5.1", "G5.2",
            "G6.1", "G6.2",
        }
        assert {e.value for e in members} == expected_values

    def test_govern_legacy_alias_emits_deprecation_warning(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            resolved = ai_rmf_govern.AI_POLICY
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        assert len(deprecations) == 1
        assert resolved is GovernElement.GOVERN_1_1

    def test_govern_engine_accepts_new_member(self):
        engine = AIRMFSGovernEngine()
        engine.add_record(
            GovernRecord(
                element=GovernElement.GOVERN_3_2,
                description="risk mgmt processes integrated",
                provided=True,
                article_ref="Govern-3.2",
            )
        )
        missing = engine.missing_elements()
        assert GovernElement.GOVERN_3_2 not in missing
        assert len(missing) == 18


# ---------------------------------------------------------------------------
# MAP
# ---------------------------------------------------------------------------


class TestMapEnumExpansion:
    def test_map_enum_has_18_members(self):
        members = list(MapElement)
        assert len(members) == 18
        expected_values = {
            "M1.1", "M1.2", "M1.3", "M1.4", "M1.5", "M1.6",
            "M2.1", "M2.2", "M2.3",
            "M3.1", "M3.2", "M3.3", "M3.4", "M3.5",
            "M4.1", "M4.2",
            "M5.1", "M5.2",
        }
        assert {e.value for e in members} == expected_values

    def test_map_legacy_alias_deprecation(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            resolved = ai_rmf_map.CONTEXT_ESTABLISHMENT
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        assert len(deprecations) == 1
        assert resolved is MapElement.MAP_1_1

    def test_map_engine_accepts_new_member(self):
        engine = AIRMFSMapEngine()
        engine.add_record(
            MapRecord(
                element=MapElement.MAP_5_2,
                description="benefits vs costs assessed",
                provided=True,
                article_ref="Map-5.2",
            )
        )
        missing = engine.missing_elements()
        assert MapElement.MAP_5_2 not in missing
        assert len(missing) == 17


# ---------------------------------------------------------------------------
# MEASURE
# ---------------------------------------------------------------------------


class TestMeasureEnumExpansion:
    def test_measure_enum_has_22_members(self):
        members = list(MeasureElement)
        assert len(members) == 22
        expected_values = {
            "Me1.1", "Me1.2", "Me1.3",
            "Me2.1", "Me2.2", "Me2.3", "Me2.4", "Me2.5", "Me2.6", "Me2.7",
            "Me2.8", "Me2.9", "Me2.10", "Me2.11", "Me2.12", "Me2.13",
            "Me3.1", "Me3.2", "Me3.3",
            "Me4.1", "Me4.2", "Me4.3",
        }
        assert {e.value for e in members} == expected_values

    def test_measure_legacy_alias_deprecation(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            resolved = ai_rmf_measure.RISK_ANALYSIS
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        assert len(deprecations) == 1
        assert resolved is MeasureElement.MEASURE_2_1

    def test_measure_engine_accepts_new_member(self):
        engine = AIRMFSMeasureEngine()
        engine.add_record(
            MeasureRecord(
                element=MeasureElement.MEASURE_2_11,
                description="fairness evaluations documented",
                provided=True,
                article_ref="Measure-2.11",
            )
        )
        missing = engine.missing_elements()
        assert MeasureElement.MEASURE_2_11 not in missing
        assert len(missing) == 21


# ---------------------------------------------------------------------------
# MANAGE
# ---------------------------------------------------------------------------


class TestManageEnumExpansion:
    def test_manage_enum_has_13_members(self):
        members = list(ManageElement)
        assert len(members) == 13
        expected_values = {
            "Mn1.1", "Mn1.2", "Mn1.3", "Mn1.4",
            "Mn2.1", "Mn2.2", "Mn2.3", "Mn2.4",
            "Mn3.1", "Mn3.2",
            "Mn4.1", "Mn4.2", "Mn4.3",
        }
        assert {e.value for e in members} == expected_values

    def test_manage_legacy_alias_deprecation(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            resolved = ai_rmf_manage.RISK_RESPONSE
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        assert len(deprecations) == 1
        assert resolved is ManageElement.MANAGE_1_3

    def test_manage_per_element_violation_type_helper(self):
        assert (
            manage_per_element_violation_type(ManageElement.MANAGE_4_3)
            == "nist_ai_rmf_manage_mn4_3_violation"
        )


# ---------------------------------------------------------------------------
# Cross-enum uniqueness (optional 13th case per design §8.5)
# ---------------------------------------------------------------------------


def test_all_72_member_values_unique():
    all_values = (
        [e.value for e in GovernElement]
        + [e.value for e in MapElement]
        + [e.value for e in MeasureElement]
        + [e.value for e in ManageElement]
    )
    assert len(all_values) == 72
    assert len(set(all_values)) == 72


# ---------------------------------------------------------------------------
# Unknown attribute access still raises AttributeError (covers __getattr__ raise)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "module",
    [ai_rmf_govern, ai_rmf_map, ai_rmf_measure, ai_rmf_manage],
)
def test_unknown_attribute_raises(module):
    with pytest.raises(AttributeError):
        _ = module.DOES_NOT_EXIST
