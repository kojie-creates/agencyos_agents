# coding: utf-8
# WQ-UNI-3452
"""
Tests for the ProviderJurisdiction model, EU_MEMBER_STATES constant, and
Art113TransitionalDate enum.
"""

from datetime import date

import pytest

from src.protocols.runtime.compliance.eu_ai_act.provider_jurisdiction import (
    ProviderJurisdiction,
    EU_MEMBER_STATES,
    Art113TransitionalDate,
)


# ---------------------------------------------------------------------------
# EU_MEMBER_STATES
# ---------------------------------------------------------------------------

def test_eu_member_states_has_27_members():
    assert len(EU_MEMBER_STATES) == 27


def test_switzerland_not_in_eu_member_states():
    assert "CH" not in EU_MEMBER_STATES


def test_key_members_in_eu_member_states():
    assert "DE" in EU_MEMBER_STATES
    assert "FR" in EU_MEMBER_STATES
    assert "IE" in EU_MEMBER_STATES


# ---------------------------------------------------------------------------
# Art113TransitionalDate
# ---------------------------------------------------------------------------

def test_art113_annex_iii_high_risk_date():
    assert Art113TransitionalDate.ANNEX_III_HIGH_RISK.value == date(2027, 12, 2)


def test_art113_gpai_model_date():
    assert Art113TransitionalDate.GPAI_MODEL.value == date(2026, 8, 2)


# ---------------------------------------------------------------------------
# ProviderJurisdiction -- REQ-3452-002: construction and validation
# ---------------------------------------------------------------------------

def test_provider_jurisdiction_construction():
    pj = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("DE", "FR"),
    )
    assert pj.provider_domicile == "FR"
    assert pj.output_jurisdictions == ("DE", "FR")
    assert pj.eu_aia_deferral_date is None
    assert pj.extraterritoriality_triggered is False


def test_provider_jurisdiction_with_deferral_date():
    pj = ProviderJurisdiction(
        provider_domicile="IE",
        output_jurisdictions=("IE",),
        eu_aia_deferral_date=date(2027, 12, 2),
    )
    assert pj.eu_aia_deferral_date == date(2027, 12, 2)
    assert pj.extraterritoriality_triggered is False
    assert pj.documentation_burden_deferrable is True


def test_provider_jurisdiction_validation_empty_domicile():
    with pytest.raises(ValueError, match="provider_domicile"):
        ProviderJurisdiction(
            provider_domicile="",
            output_jurisdictions=("DE",),
        )


def test_provider_jurisdiction_validation_domicile_not_2_chars():
    with pytest.raises(ValueError, match="2-letter"):
        ProviderJurisdiction(
            provider_domicile="FRA",
            output_jurisdictions=("DE",),
        )


def test_provider_jurisdiction_validation_empty_output_jurisdictions():
    with pytest.raises(ValueError, match="output_jurisdictions"):
        ProviderJurisdiction(
            provider_domicile="FR",
            output_jurisdictions=(),
        )


def test_provider_jurisdiction_validation_bad_output_entry():
    with pytest.raises(ValueError, match="2-letter"):
        ProviderJurisdiction(
            provider_domicile="FR",
            output_jurisdictions=("DEU",),
        )


def test_provider_jurisdiction_validation_non_string_output():
    with pytest.raises(TypeError, match="strings"):
        ProviderJurisdiction(
            provider_domicile="FR",
            output_jurisdictions=(42,),  # type: ignore[arg-type]
        )


def test_domicile_is_stripped():
    pj = ProviderJurisdiction(
        provider_domicile="   DE  ",
        output_jurisdictions=("DE",),
    )
    assert pj.provider_domicile == "DE"


def test_output_jurisdictions_stripped():
    pj = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("  DE  ", "FR"),
    )
    assert pj.output_jurisdictions == ("DE", "FR")


# ---------------------------------------------------------------------------
# REQ-3452-003: extraterritoriality_triggered computation
# ---------------------------------------------------------------------------

def test_swiss_provider_eu_output_extraterritorial():
    """REQ-3452-015: Swiss provider + EU output -> extraterritoriality triggered."""
    pj = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("DE", "FR"),
    )
    assert pj.extraterritoriality_triggered is True


def test_eu_provider_eu_output_no_extraterritorial():
    """EU provider with EU output -> no extraterritoriality."""
    pj = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("DE", "FR"),
    )
    assert pj.extraterritoriality_triggered is False


def test_swiss_provider_non_eu_output_no_extraterritorial():
    """Swiss provider with non-EU output only -> no extraterritoriality (Art 2 scope)."""
    pj = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("US", "JP"),
    )
    assert pj.extraterritoriality_triggered is False


def test_us_provider_eu_only_output_extraterritorial():
    """US provider with only EU output -> extraterritoriality triggered."""
    pj = ProviderJurisdiction(
        provider_domicile="US",
        output_jurisdictions=("DE", "FR"),
    )
    assert pj.extraterritoriality_triggered is True


# ---------------------------------------------------------------------------
# REQ-3452-004: documentation_burden_deferrable (Q1 precedence)
# ---------------------------------------------------------------------------

def test_extraterritorial_provider_no_deferral_regardless_of_date():
    """Q1 precedence: extraterritorial providers never get deferral."""
    pj = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("DE", "FR"),
        eu_aia_deferral_date=date(2027, 12, 2),
    )
    assert pj.extraterritoriality_triggered is True
    assert pj.documentation_burden_deferrable is False


def test_eu_provider_no_deferral_without_date():
    """EU provider without a deferral date -> not deferrable."""
    pj = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("DE", "FR"),
    )
    assert pj.extraterritoriality_triggered is False
    assert pj.documentation_burden_deferrable is False


def test_eu_provider_deferral_applies_when_date_in_future():
    """EU provider with deferral date in the future -> deferrable."""
    pj = ProviderJurisdiction(
        provider_domicile="IE",
        output_jurisdictions=("IE",),
        eu_aia_deferral_date=date(2027, 12, 2),
    )
    assert pj.extraterritoriality_triggered is False
    assert pj.documentation_burden_deferrable is True


def test_eu_provider_deferral_expired_when_date_past():
    """EU provider with deferral date in the past -> not deferrable."""
    pj = ProviderJurisdiction(
        provider_domicile="IE",
        output_jurisdictions=("IE",),
        eu_aia_deferral_date=date(2020, 1, 1),
    )
    assert pj.extraterritoriality_triggered is False
    assert pj.documentation_burden_deferrable is False


# ---------------------------------------------------------------------------
# REQ-3452-013: round-trip serialization
# ---------------------------------------------------------------------------

def test_provider_jurisdiction_round_trip():
    original = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("DE", "FR", "IT"),
        eu_aia_deferral_date=date(2027, 12, 2),
    )
    restored = ProviderJurisdiction.from_dict(original.to_dict())
    assert restored == original
    assert restored.extraterritoriality_triggered == original.extraterritoriality_triggered
    assert restored.documentation_burden_deferrable == original.documentation_burden_deferrable


def test_provider_jurisdiction_round_trip_without_deferral_date():
    original = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("FR", "DE"),
    )
    restored = ProviderJurisdiction.from_dict(original.to_dict())
    assert restored == original
    assert restored.eu_aia_deferral_date is None


def test_to_dict_includes_extraterritoriality_flag():
    pj = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("DE",),
    )
    d = pj.to_dict()
    assert d["extraterritoriality_triggered"] is True
    assert d["documentation_burden_deferrable"] is False
    assert d["provider_domicile"] == "CH"
    assert d["output_jurisdictions"] == ["DE"]
    assert d["eu_aia_deferral_date"] is None


def test_from_dict_with_string_date():
    d = {
        "provider_domicile": "US",
        "output_jurisdictions": ["DE", "FR"],
        "eu_aia_deferral_date": "2027-12-02",
    }
    pj = ProviderJurisdiction.from_dict(d)
    assert pj.eu_aia_deferral_date == date(2027, 12, 2)
    assert pj.extraterritoriality_triggered is True


def test_from_dict_with_date_object():
    d = {
        "provider_domicile": "FR",
        "output_jurisdictions": ["FR"],
        "eu_aia_deferral_date": date(2027, 12, 2),
    }
    pj = ProviderJurisdiction.from_dict(d)
    assert pj.eu_aia_deferral_date == date(2027, 12, 2)


# ---------------------------------------------------------------------------
# REQ-3452-015: Swiss provider + EU output integration test
# ---------------------------------------------------------------------------

def test_swiss_provider_eu_output_full_integration():
    """REQ-3452-015: Full integration test -- Swiss provider, EU output.
    extraterritoriality_triggered=True, documentation_burden_deferrable=False
    even with a future deferral date (Q1 precedence)."""
    pj = ProviderJurisdiction(
        provider_domicile="CH",
        output_jurisdictions=("DE", "FR"),
        eu_aia_deferral_date=Art113TransitionalDate.ANNEX_III_HIGH_RISK.value,
    )
    assert pj.extraterritoriality_triggered is True
    assert pj.documentation_burden_deferrable is False
    # Verify the enum date is correct
    assert pj.eu_aia_deferral_date == date(2027, 12, 2)


# ---------------------------------------------------------------------------
# Immutability (frozen dataclass)
# ---------------------------------------------------------------------------

def test_provider_jurisdiction_validation_non_date_deferral():
    with pytest.raises(TypeError, match="date"):
        ProviderJurisdiction(
            provider_domicile="FR",
            output_jurisdictions=("DE",),
            eu_aia_deferral_date="2027-12-02",  # type: ignore[arg-type]
        )


def test_provider_jurisdiction_is_immutable():
    pj = ProviderJurisdiction(
        provider_domicile="FR",
        output_jurisdictions=("DE",),
    )
    with pytest.raises(Exception):
        pj.provider_domicile = "DE"  # type: ignore[misc]
