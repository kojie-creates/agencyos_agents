"""Tests for the per-framework article registry (WQ-VIO-101 §3)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.reporting.remediation.article_registry import (
    EU_AI_ACT_REGISTRY,
    FRAMEWORK_REGISTRIES,
    GDPR_REGISTRY,
    ISO42001_REGISTRY,
    NIS2_REGISTRY,
    SOC2_REGISTRY,
    UK_SMCR_REGISTRY,
    get_article_info,
)


class TestGetArticleInfo:
    """Core lookup function for article severity and deadlines."""

    def test_returns_dict_for_known_article(self) -> None:
        info = get_article_info("EU AI Act", "Art. 14")
        assert info is not None
        assert isinstance(info, dict)

    def test_returns_none_for_unknown_framework(self) -> None:
        info = get_article_info("NonExistent Framework", "Art. 1")
        assert info is None

    def test_returns_none_for_unknown_article(self) -> None:
        info = get_article_info("EU AI Act", "Art. 999")
        assert info is None

    def test_returns_none_for_empty_article_ref(self) -> None:
        info = get_article_info("GDPR", "")
        assert info is None


class TestEuAiAct:
    """EU AI Act registry (schema §3.1)."""

    def test_art_14_high_severity(self) -> None:
        info = get_article_info("EU AI Act", "Art. 14")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_art_14_notify_15_days(self) -> None:
        info = get_article_info("EU AI Act", "Art. 14")
        assert info is not None
        assert "15 days" in info["notify_regulator_within"]

    def test_art_11_low_severity(self) -> None:
        info = get_article_info("EU AI Act", "Art. 11")
        assert info is not None
        assert info["severity"] == "LOW"

    def test_art_9_medium_severity(self) -> None:
        info = get_article_info("EU AI Act", "Art. 9")
        assert info is not None
        assert info["severity"] == "MEDIUM"

    def test_art_73_high_severity_fatality_2_days(self) -> None:
        info = get_article_info("EU AI Act", "Art. 73")
        assert info is not None
        assert info["severity"] == "HIGH"
        assert "2 days" in info["notify_regulator_within"]

    def test_registry_has_all_expected_articles(self) -> None:
        expected = {"Art. 14", "Art. 15", "Art. 9", "Art. 10", "Art. 11",
                    "Art. 12", "Art. 13", "Art. 16", "Art. 26", "Art. 27",
                    "Art. 50", "Art. 72", "Art. 73"}
        actual = set(EU_AI_ACT_REGISTRY.keys())
        assert actual == expected, f"Missing: {expected - actual}"


class TestGDPR:
    """GDPR registry (schema §3.2)."""

    def test_art_33_high_severity(self) -> None:
        info = get_article_info("GDPR", "Art. 33")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_art_33_72_hour_notify(self) -> None:
        info = get_article_info("GDPR", "Art. 33")
        assert info is not None
        assert "72 hours" in info["notify_regulator_within"]

    def test_art_5_high_severity(self) -> None:
        info = get_article_info("GDPR", "Art. 5")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_art_25_medium_severity(self) -> None:
        info = get_article_info("GDPR", "Art. 25")
        assert info is not None
        assert info["severity"] == "MEDIUM"

    def test_registry_has_all_expected_articles(self) -> None:
        expected = {"Art. 5", "Art. 22", "Art. 25", "Art. 32",
                    "Art. 33", "Art. 34", "Art. 35"}
        actual = set(GDPR_REGISTRY.keys())
        assert actual == expected, f"Missing: {expected - actual}"


class TestNIS2:
    """NIS2 registry (schema §3.3)."""

    def test_art_23_high_severity(self) -> None:
        info = get_article_info("NIS2", "Art. 23")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_art_23_24h_early_warning(self) -> None:
        info = get_article_info("NIS2", "Art. 23")
        assert info is not None
        assert "24h early warning" in info["notify_regulator_within"]

    def test_registry_has_one_entry(self) -> None:
        assert len(NIS2_REGISTRY) == 1


class TestSOC2:
    """SOC 2 registry (schema §3.4)."""

    def test_cc7_4_high_severity(self) -> None:
        info = get_article_info("SOC 2", "CC7.4")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_cc7_4_30_day_correct_by(self) -> None:
        info = get_article_info("SOC 2", "CC7.4")
        assert info is not None
        assert info["correct_by"] == "30 days"

    def test_registry_has_one_entry(self) -> None:
        assert len(SOC2_REGISTRY) >= 1


class TestUKSMCR:
    """UK SMCR / FCA / PRA registry (schema §3.5)."""

    def test_sysc_4_1_high_severity(self) -> None:
        info = get_article_info("UK SMCR", "SYSC 4.1")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_sysc_4_1_30_day_correct_by(self) -> None:
        info = get_article_info("UK SMCR", "SYSC 4.1")
        assert info is not None
        assert info["correct_by"] == "30 days"

    def test_smcr_smf_high(self) -> None:
        info = get_article_info("UK SMCR", "SMCR SMF")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_registry_has_all_expected_entries(self) -> None:
        expected = {"SYSC 4.1", "SMCR SMF", "UK GDPR Art. 22"}
        actual = set(UK_SMCR_REGISTRY.keys())
        assert actual == expected


class TestISO42001:
    """ISO 42001 registry (schema §3.6)."""

    def test_section_6_1_medium_severity(self) -> None:
        info = get_article_info("ISO 42001", "6.1")
        assert info is not None
        assert info["severity"] == "MEDIUM"

    def test_section_8_1_high_severity(self) -> None:
        info = get_article_info("ISO 42001", "8.1")
        assert info is not None
        assert info["severity"] == "HIGH"

    def test_section_8_1_30_day_correct_by(self) -> None:
        info = get_article_info("ISO 42001", "8.1")
        assert info is not None
        assert info["correct_by"] == "30 days"

    def test_registry_has_all_expected_sections(self) -> None:
        expected = {"6.1", "6.2", "8.1", "10"}
        actual = set(ISO42001_REGISTRY.keys())
        assert actual == expected


class TestFrameworkRegistries:
    """Top-level FRAMEWORK_REGISTRIES must contain every framework."""

    def test_all_frameworks_have_at_least_one_entry(self) -> None:
        for name, registry in FRAMEWORK_REGISTRIES.items():
            assert len(registry) >= 1, f"{name} has zero entries"

    def test_framework_count(self) -> None:
        assert len(FRAMEWORK_REGISTRIES) >= 6

    def test_each_entry_has_required_keys(self) -> None:
        required_keys = {"obligation", "severity", "notify_regulator_within", "correct_by"}
        for framework_name, registry in FRAMEWORK_REGISTRIES.items():
            for article_ref, entry in registry.items():
                missing = required_keys - set(entry.keys())
                assert not missing, (
                    f"{framework_name}/{article_ref} missing keys: {missing}"
                )
