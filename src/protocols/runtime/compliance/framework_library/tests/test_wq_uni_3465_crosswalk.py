"""Tests for the NIST AI RMF crosswalk (WQ-UNI-3465)."""

import pytest

from src.protocols.runtime.compliance.framework_library.nist_ai_rmf_crosswalk import (
    CrosswalkEntry,
    get_crosswalk_for_nist,
    get_nist_subcategories_for_framework,
    list_all_crosswalks,
)


def test_table_has_at_least_20_entries():
    assert len(list_all_crosswalks()) >= 20


def test_get_crosswalk_for_nist_known_subcategory():
    entry = get_crosswalk_for_nist("Gv6.1")
    assert entry is not None
    assert isinstance(entry, CrosswalkEntry)


def test_get_crosswalk_for_nist_unknown_returns_none():
    assert get_crosswalk_for_nist("Zz9.9") is None


def test_reverse_lookup_eu_ai_act_art_25():
    result = get_nist_subcategories_for_framework("eu_ai_act", "Art_25")
    assert "Gv6.1" in result


def test_reverse_lookup_soc2_cc7_4():
    result = get_nist_subcategories_for_framework("soc2", "CC7.4")
    assert "Mn4.3" in result
    assert "Mn4.1" in result


def test_reverse_lookup_gdpr_art_22():
    result = get_nist_subcategories_for_framework("gdpr", "Art_22")
    assert "Me2.11" in result


def test_reverse_lookup_unknown_framework_raises():
    with pytest.raises(ValueError):
        get_nist_subcategories_for_framework("xyz", "x")


def test_entry_gv6_1_correctness():
    entry = get_crosswalk_for_nist("Gv6.1")
    assert entry is not None
    assert entry.eu_ai_act_articles == ("Art_25", "Art_25(4)")
    assert entry.soc2_tsc_criteria == ("CC9.2",)
    assert entry.gdpr_articles == ("Art_28",)


def test_entry_me2_10_privacy_full_coverage():
    entry = get_crosswalk_for_nist("Me2.10")
    assert entry is not None
    expected = {"P1.1", "P2.1", "P3.1", "P4.1", "P5.1", "P6.1", "P7.1", "P8.1"}
    assert expected.issubset(set(entry.soc2_tsc_criteria))


def test_entry_me2_11_fairness_correctness():
    entry = get_crosswalk_for_nist("Me2.11")
    assert entry is not None
    assert entry.eu_ai_act_articles == ("Art_10(2)(g)",)
    assert entry.gdpr_articles == ("Art_22",)
