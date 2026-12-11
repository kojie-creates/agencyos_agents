"""
GDPR Art 25 Default Settings Verifier — WQ-UNI-368.

Verifies that implemented default privacy settings match the contractual
guarantees in the Privacy-by-Design Schedule.

GDPR Art 25(2): "data protection by default" — by default, only personal data
which are necessary for each specific purpose are processed. This is enforced
as a contractual clause in the service agreement.

Reference: GDPR Art 25(2); WP29 Guidelines on DPIA (WP248rev1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from src.protocols.runtime.compliance.gdpr.art25.schema import (
    DefaultSettingsGuarantee as DefaultSettingsGuaranteeSchema,
)


# ---------------------------------------------------------------------------
# Privacy-by-Design Schedule
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PrivacyByDesignSchedule:
    """
    Privacy-by-Design Schedule listing all default settings guarantees.

    This schedule is a contractual document that forms part of the
    service agreement. OBEXGATE verifies that implemented settings
    match the contractual values at each design checkpoint.

    Fields:
        processing_activity_id: Processing activity this schedule applies to.
        version:               Schedule version identifier.
        guarantees:            List of default settings guarantees.
    """
    processing_activity_id: str
    version: str
    guarantees: Tuple[DefaultSettingsGuaranteeSchema, ...]

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "version": self.version,
            "guarantees": [g.to_dict() for g in self.guarantees],
        }


# ---------------------------------------------------------------------------
# Mismatch record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DefaultSettingsMismatch:
    """
    A default settings mismatch between contractual value and implemented value.

    Fields:
        setting_name:        Which setting is mismatched.
        contractual_value:  Contractual (required) value.
        implemented_value:  Actual implemented value.
        severity:           "critical" | "major" | "minor"
    """
    setting_name: str
    contractual_value: str
    implemented_value: str
    severity: str = "major"

    def to_dict(self) -> dict:
        return {
            "setting_name": self.setting_name,
            "contractual_value": self.contractual_value,
            "implemented_value": self.implemented_value,
            "severity": self.severity,
        }


# ---------------------------------------------------------------------------
# Comparison result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DefaultSettingsComparison:
    """
    Result of comparing implemented settings against Privacy-by-Design Schedule.

    Fields:
        processing_activity_id: Processing activity identifier.
        all_matched:           True only when all guarantees are compliant.
        mismatches:            List of mismatched settings.
        verified_guarantees:    Settings that verified as compliant.
    """
    processing_activity_id: str
    all_matched: bool
    mismatches: Tuple[DefaultSettingsMismatch, ...]
    verified_guarantees: Tuple[str, ...]

    def to_dict(self) -> dict:
        return {
            "processing_activity_id": self.processing_activity_id,
            "all_matched": self.all_matched,
            "mismatches": [m.to_dict() for m in self.mismatches],
            "verified_guarantees": list(self.verified_guarantees),
        }


# ---------------------------------------------------------------------------
# DefaultSettingsVerifier
# ---------------------------------------------------------------------------

class DefaultSettingsVerifier:
    """
    Verifies implemented default privacy settings against the Privacy-by-Design Schedule.

    Per GDPR Art 25(2), default settings are enforced as contractual guarantees.
    This verifier compares implemented values against contractual values and
    reports any mismatches as contractual breaches.

    Usage::

        verifier = DefaultSettingsVerifier()
        comparison = verifier.verify(schedule)
        if not comparison.all_matched:
            # Contractual breach — trigger remediation
            pass
    """

    def verify(
        self,
        schedule: PrivacyByDesignSchedule,
    ) -> DefaultSettingsComparison:
        """
        Verify all guarantees in a Privacy-by-Design Schedule.

        Parameters
        ----------
        schedule:
            Privacy-by-Design Schedule with all default settings guarantees.

        Returns
        -------
        DefaultSettingsComparison
            All mismatches and verified guarantees.
        """
        mismatches: List[DefaultSettingsMismatch] = []
        verified: List[str] = []

        for guarantee in schedule.guarantees:
            if guarantee.is_compliant():
                verified.append(guarantee.setting_name)
            else:
                # Determine severity based on whether it's verified at all
                if not guarantee.verified:
                    severity = "critical"  # unverifiable = total breach
                elif guarantee.contractual_value != guarantee.implemented_value:
                    severity = "major"    # value mismatch
                else:
                    severity = "minor"

                mismatches.append(DefaultSettingsMismatch(
                    setting_name=guarantee.setting_name,
                    contractual_value=guarantee.contractual_value,
                    implemented_value=guarantee.implemented_value,
                    severity=severity,
                ))

        return DefaultSettingsComparison(
            processing_activity_id=schedule.processing_activity_id,
            all_matched=len(mismatches) == 0,
            mismatches=tuple(mismatches),
            verified_guarantees=tuple(verified),
        )

    def verify_guarantee(
        self,
        guarantee: DefaultSettingsGuaranteeSchema,
    ) -> bool:
        """
        Verify a single default settings guarantee.

        Returns True if the guarantee is compliant (verified AND values match).
        """
        return guarantee.is_compliant()
