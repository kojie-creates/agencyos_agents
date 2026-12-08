# coding: utf-8
# WQ-UNI-3452
"""
Provider jurisdiction model for EU AI Act Article 2 extraterritoriality.

Captures provider domicile, output jurisdictions, and Article 113 transitional
deferral dates per Regulation (EU) 2024/1689. Encodes the extraterritoriality
computation rule and the Q1 precedence rule (WQ-UNI-3447): extraterritorial
providers are NOT eligible for documentation burden deferral regardless of
Art 113 transitional dates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# EU Member States -- ISO 3166-1 alpha-2 codes (27 members)
# ---------------------------------------------------------------------------

EU_MEMBER_STATES: frozenset[str] = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ",
    "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU",
    "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE",
})


# ---------------------------------------------------------------------------
# Art 113 Transitional Date Reference Enum
# ---------------------------------------------------------------------------

class Art113TransitionalDate(Enum):
    """
    Canonical transitional dates per Regulation (EU) 2024/1689 Article 113.

    These are reference constants. The ProviderJurisdiction dataclass accepts
    any date for eu_aia_deferral_date -- this enum serves as canonical
    documentation of the known transitional dates.
    """
    ANNEX_III_HIGH_RISK = date(2027, 12, 2)
    GPAI_MODEL = date(2026, 8, 2)


# ---------------------------------------------------------------------------
# Provider Jurisdiction -- frozen dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProviderJurisdiction:
    """
    Provider jurisdiction model for EU AI Act Article 2 extraterritoriality.

    Captures the provider's legal domicile, the output jurisdictions where
    the AI system output is placed on the market or put into service, and
    an optional Article 113 transitional deferral date.

    Attributes:
        provider_domicile:  2-letter ISO 3166-1 alpha-2 code of provider's
                            legal domicile.
        output_jurisdictions: Tuple of 2-letter ISO 3166-1 alpha-2 codes
                            where the AI system output is deployed.
        eu_aia_deferral_date: Optional Article 113 transitional date.
        extraterritoriality_triggered: Computed in __post_init__ -- True when
                            provider_domicile differs from ALL output_jurisdictions
                            AND at least one output_jurisdictions is an EU member
                            state (Article 2(1)(c)-(d)).
    """

    provider_domicile: str
    output_jurisdictions: tuple[str, ...]
    eu_aia_deferral_date: Optional[date] = field(default=None)
    extraterritoriality_triggered: bool = field(default=False)

    def __post_init__(self) -> None:
        # Validate provider_domicile
        if not self.provider_domicile or not self.provider_domicile.strip():
            raise ValueError("provider_domicile is required and must be non-empty")
        domicile = self.provider_domicile.strip()
        if len(domicile) != 2:
            raise ValueError(
                f"provider_domicile must be a 2-letter ISO 3166-1 alpha-2 code, "
                f"got {self.provider_domicile!r}"
            )
        object.__setattr__(self, "provider_domicile", domicile)

        # Validate output_jurisdictions
        if not self.output_jurisdictions:
            raise ValueError("output_jurisdictions must be non-empty")
        cleaned: list[str] = []
        for j in self.output_jurisdictions:
            if not isinstance(j, str):
                raise TypeError(
                    f"output_jurisdictions entries must be strings, got {type(j).__name__}"
                )
            if not j.strip() or len(j.strip()) != 2:
                raise ValueError(
                    f"output_jurisdictions entries must be 2-letter ISO 3166-1 alpha-2 "
                    f"codes, got {j!r}"
                )
            cleaned.append(j.strip())
        object.__setattr__(self, "output_jurisdictions", tuple(cleaned))

        # Validate eu_aia_deferral_date
        if self.eu_aia_deferral_date is not None:
            if not isinstance(self.eu_aia_deferral_date, date):
                raise TypeError(
                    f"eu_aia_deferral_date must be a date, "
                    f"got {type(self.eu_aia_deferral_date).__name__}"
                )

        # Compute extraterritoriality_triggered
        extraterritoriality = (
            self.provider_domicile not in self.output_jurisdictions
            and any(j in EU_MEMBER_STATES for j in self.output_jurisdictions)
        )
        object.__setattr__(
            self, "extraterritoriality_triggered", extraterritoriality
        )

    @property
    def documentation_burden_deferrable(self) -> bool:
        """
        Whether documentation obligations can be deferred.

        Q1 precedence (WQ-UNI-3447): extraterritorial providers never get
        deferral, because their placement-on-market date binds documentation
        obligations immediately regardless of Article 113 transitional dates.

        When extraterritoriality is not triggered, deferral is available only
        if eu_aia_deferral_date is set AND is in the future.
        """
        if self.extraterritoriality_triggered:
            return False
        if self.eu_aia_deferral_date is None:
            return False
        return date.today() < self.eu_aia_deferral_date

    def to_dict(self) -> dict:
        """Serialize to a plain dict for JSON/document pipelines."""
        result: dict = {
            "provider_domicile": self.provider_domicile,
            "output_jurisdictions": list(self.output_jurisdictions),
            "extraterritoriality_triggered": self.extraterritoriality_triggered,
            "documentation_burden_deferrable": self.documentation_burden_deferrable,
        }
        if self.eu_aia_deferral_date is not None:
            result["eu_aia_deferral_date"] = self.eu_aia_deferral_date.isoformat()
        else:
            result["eu_aia_deferral_date"] = None
        return result

    @classmethod
    def from_dict(cls, data: dict) -> ProviderJurisdiction:
        """Deserialize from a plain dict (round-trip compatible with to_dict)."""
        deferral_date: Optional[date] = None
        raw_date = data.get("eu_aia_deferral_date")
        if raw_date is not None:
            if isinstance(raw_date, date):
                deferral_date = raw_date
            elif isinstance(raw_date, str):
                deferral_date = date.fromisoformat(raw_date)

        return cls(
            provider_domicile=data["provider_domicile"],
            output_jurisdictions=tuple(data["output_jurisdictions"]),
            eu_aia_deferral_date=deferral_date,
        )
