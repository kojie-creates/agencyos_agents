"""
GDPR Art 5 Principles Validators — WQ-UNI-365.

Seven independent principle validators, each returning a PrincipleResult.

All validators accept a ProcessingActivity dict and return a PrincipleResult.
The ProcessingActivity dict is expected to contain at minimum:
  - processing_activity_id: str
  - lawful_basis: str (for LawfulnessValidator)
  - purpose: str (for PurposeLimitationValidator)
  - retention_days: int | None (for StorageLimitationValidator)
  - retention_policy: str (for StorageLimitationValidator)
  - data_minimisation_adequate: bool (for DataMinimisationValidator)
  - inaccurate_data_remediated: bool (for AccuracyValidator)
  - technical_security_measures: bool (for IntegrityValidator)
  - accountability_measure: str (for AccountabilityValidator)

Each validator:
  - Returns INCONCLUSIVE when required fields are absent from the activity dict
  - Emits breach events when a breach condition is detected
  - Is independently testable
  - Has a stable principle_id matching the Art 5 sub-principle name

Regulatory basis:
  - GDPR Art 5(1)(a) — lawfulness, fairness, transparency
  - GDPR Art 5(1)(b) — purpose limitation
  - GDPR Art 5(1)(c) — data minimisation
  - GDPR Art 5(1)(e) — storage limitation
  - GDPR Art 5(1)(d) — accuracy
  - GDPR Art 5(1)(f) — integrity and confidentiality
  - GDPR Art 5(2) — accountability
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.gdpr.art5.schema import (
    PrincipleResult,
    PrincipleStatus,
    RiskSignal,
)
from src.protocols.runtime.compliance.gdpr.art5.events import emit_storage_limitation_breach


# ---------------------------------------------------------------------------
# Retention policy limits (days)
# ---------------------------------------------------------------------------

_RETENTION_LIMITS: dict[str, int] = {
    "default_2yr": 730,
    "operational_1yr": 365,
    "contract_7yr": 2555,
    "legal_10yr": 3650,
    "marketing_30d": 30,
    "consent_withdraw": 30,
    "regulatory_eu": 1825,  # 5 years for EU regulatory compliance
    "health_7yr": 2555,
}


def _get_retention_limit(policy: str) -> int:
    """Return the retention limit in days for a named policy."""
    return _RETENTION_LIMITS.get(policy, 730)  # default 2 years


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------

class BaseArt5Validator:
    """Shared base for all Art 5 principle validators."""

    def __init__(self) -> None:
        self._breach_events: list = []

    @property
    def principle_id(self) -> str:
        raise NotImplementedError

    def validate(self, activity: dict) -> PrincipleResult:
        raise NotImplementedError

    def _inconclusive(self, detail: str) -> PrincipleResult:
        return PrincipleResult(
            principle_id=self.principle_id,
            status=PrincipleStatus.INCONCLUSIVE,
            risk_signal=RiskSignal.PARTIAL_UNCLEAR,
            detail=detail,
            breach_events=[],
        )

    def _passed(self, detail: str) -> PrincipleResult:
        return PrincipleResult(
            principle_id=self.principle_id,
            status=PrincipleStatus.PASSED,
            risk_signal=RiskSignal.NOT_PRESENT,
            detail=detail,
            breach_events=[],
        )

    def _failed(self, detail: str, breach_events: list | None = None) -> PrincipleResult:
        return PrincipleResult(
            principle_id=self.principle_id,
            status=PrincipleStatus.FAILED,
            risk_signal=RiskSignal.INDICATOR_PRESENT,
            detail=detail,
            breach_events=breach_events or [],
        )


# ---------------------------------------------------------------------------
# LawfulnessValidator — Art 5(1)(a)
# ---------------------------------------------------------------------------

class LawfulnessValidator(BaseArt5Validator):
    """
    Validates lawfulness of processing under GDPR Art 5(1)(a).

    Lawful bases accepted:
      - consent
      - contract
      - legal_obligation
      - vital_interest
      - public_task
      - legitimate_interest

    Returns FAILED for missing or unknown lawful_basis.
    Returns INCONCLUSIVE when no activity dict is provided.
    """

    VALID_BASES = {
        "consent",
        "contract",
        "legal_obligation",
        "vital_interest",
        "public_task",
        "legitimate_interest",
    }

    @property
    def principle_id(self) -> str:
        return "lawfulness"

    def validate(self, activity: dict) -> PrincipleResult:
        # Key absent entirely → inconclusive (we don't know, no data provided)
        if "lawful_basis" not in activity:
            return self._inconclusive(
                "No lawful_basis field in processing activity"
            )
        lawful_basis = activity["lawful_basis"]
        # Key present but empty string → explicit FAILED
        if lawful_basis == "":
            return self._failed(
                "No lawful_basis provided; processing cannot be deemed lawful under GDPR"
            )
        if lawful_basis not in self.VALID_BASES:
            return self._failed(
                f"Unknown lawful_basis: '{lawful_basis}'. "
                f"Must be one of: {', '.join(sorted(self.VALID_BASES))}"
            )
        return self._passed(f"Lawful basis '{lawful_basis}' is recognised under GDPR")


# ---------------------------------------------------------------------------
# PurposeLimitationValidator — Art 5(1)(b)
# ---------------------------------------------------------------------------

class PurposeLimitationValidator(BaseArt5Validator):
    """
    Validates purpose limitation under GDPR Art 5(1)(b).

    Accepted purposes (non-exhaustive):
      - service_delivery
      - billing
      - legal_compliance
      - fraud_prevention
      - security
      - research_anonymised

    Rejected purposes (examples):
      - marketing (without consent)
      - profiling (without legitimate interest + safeguards)

    Returns FAILED for unknown or blank purpose.
    Returns INCONCLUSIVE when no activity dict is provided.
    """

    VALID_PURPOSES = {
        "service_delivery",
        "billing",
        "legal_compliance",
        "fraud_prevention",
        "security",
        "research_anonymised",
        "employment",
        "contract_performance",
    }

    @property
    def principle_id(self) -> str:
        return "purpose_limitation"

    def validate(self, activity: dict) -> PrincipleResult:
        # Key absent entirely → inconclusive (we don't know, no data provided)
        if "purpose" not in activity:
            return self._inconclusive(
                "No purpose field in processing activity"
            )
        purpose = activity["purpose"]
        # Key present but empty string → explicit FAILED
        if purpose == "":
            return self._failed(
                "No purpose provided; purpose limitation cannot be verified under GDPR Art 5(1)(b)"
            )
        if purpose not in self.VALID_PURPOSES:
            return self._failed(
                f"Unknown purpose: '{purpose}'. "
                f"Purpose must be explicitly defined and compatible with original purpose."
            )
        return self._passed(f"Purpose '{purpose}' is defined and compatible with original purpose")


# ---------------------------------------------------------------------------
# DataMinimisationValidator — Art 5(1)(c)
# ---------------------------------------------------------------------------

class DataMinimisationValidator(BaseArt5Validator):
    """
    Validates data minimisation under GDPR Art 5(1)(c).

    Checks whether data minimisation practices are adequate — i.e. whether
    the data collected is no more than necessary for the stated purpose.

    Returns INCONCLUSIVE when field is absent; FAILED when inadequate; PASSED
    when adequate.
    """

    @property
    def principle_id(self) -> str:
        return "data_minimisation"

    def validate(self, activity: dict) -> PrincipleResult:
        adequate = activity.get("data_minimisation_adequate")
        if adequate is None:
            return self._inconclusive(
                "data_minimisation_adequate field not present in processing activity"
            )
        if not adequate:
            return self._failed(
                "Data minimisation inadequate: excess data collected beyond "
                "what is necessary for the stated purpose"
            )
        return self._passed("Data minimisation practices are adequate")


# ---------------------------------------------------------------------------
# StorageLimitationValidator — Art 5(1)(e)
# ---------------------------------------------------------------------------

class StorageLimitationValidator(BaseArt5Validator):
    """
    Validates storage limitation under GDPR Art 5(1)(e).

    Emits StorageLimitationBreach events to ImmutableEventLog when retention
    period exceeds the policy limit. These events trigger Art 17 (right to
    erasure) proactive erasure workflow.

    Policy limits are looked up from _RETENTION_LIMITS. If retention_days is
    None or retention_policy is blank, returns FAILED.

    Returns INCONCLUSIVE when no activity dict is provided.
    """

    @property
    def principle_id(self) -> str:
        return "storage_limitation"

    def validate(self, activity: dict) -> PrincipleResult:
        # Check key presence (not just truthiness)
        retention_days_key_present = "retention_days" in activity
        retention_policy_key_present = "retention_policy" in activity

        # Key present but empty/invalid → FAILED (explicit invalid value)
        if retention_policy_key_present and activity["retention_policy"] == "":
            return self._failed(
                "Retention policy is blank; storage limitation cannot be verified"
            )
        if retention_days_key_present and activity["retention_days"] is None:
            return self._failed(
                "Retention days is explicitly None; storage limitation cannot be verified"
            )

        has_retention_days = (
            retention_days_key_present
            and activity["retention_days"] is not None
        )
        has_retention_policy = (
            retention_policy_key_present
            and activity["retention_policy"] != ""
        )

        # Both absent → inconclusive (no data to assess)
        if not has_retention_days and not has_retention_policy:
            return self._inconclusive(
                "No valid retention_days or retention_policy in processing activity"
            )
        # Exactly one valid → FAILED (incomplete data)
        if not has_retention_days or not has_retention_policy:
            missing = (
                "retention_days" if not has_retention_days
                else "retention_policy"
            )
            return self._failed(
                f"Retention data incomplete: {missing} is missing or empty; "
                f"storage limitation cannot be verified"
            )

        retention_days = activity["retention_days"]
        retention_policy = activity["retention_policy"]

        limit = _get_retention_limit(retention_policy)

        if retention_days > limit:
            breach = emit_storage_limitation_breach(
                processing_activity_id=activity.get("processing_activity_id", "unknown"),
                retention_days=retention_days,
                policy_limit_days=limit,
            )
            return self._failed(
                f"Retention period of {retention_days} days exceeds "
                f"policy limit of {limit} days for policy '{retention_policy}'",
                breach_events=[breach],
            )

        return self._passed(
            f"Retention period of {retention_days} days is within "
            f"policy limit of {limit} days"
        )


# ---------------------------------------------------------------------------
# AccuracyValidator — Art 5(1)(d)
# ---------------------------------------------------------------------------

class AccuracyValidator(BaseArt5Validator):
    """
    Validates accuracy principle under GDPR Art 5(1)(d).

    Checks whether inaccurate personal data is remediated without undue delay.

    Returns INCONCLUSIVE when field is absent; FAILED when data is not
    remediated; PASSED when data is kept accurate and up to date.
    """

    @property
    def principle_id(self) -> str:
        return "accuracy"

    def validate(self, activity: dict) -> PrincipleResult:
        remediated = activity.get("inaccurate_data_remediated")
        if remediated is None:
            return self._inconclusive(
                "inaccurate_data_remediated field not present in processing activity"
            )
        if not remediated:
            return self._failed(
                "Inaccurate personal data has not been remediated without undue delay"
            )
        return self._passed("Inaccurate personal data is remediated without undue delay")


# ---------------------------------------------------------------------------
# IntegrityValidator — Art 5(1)(f)
# ---------------------------------------------------------------------------

class IntegrityValidator(BaseArt5Validator):
    """
    Validates integrity and confidentiality under GDPR Art 5(1)(f).

    Checks whether appropriate technical and organisational measures
    are in place to protect personal data.

    Returns INCONCLUSIVE when field is absent; FAILED when no measures are
    in place; PASSED when adequate measures exist.
    """

    @property
    def principle_id(self) -> str:
        return "integrity"

    def validate(self, activity: dict) -> PrincipleResult:
        measures = activity.get("technical_security_measures")
        if measures is None:
            return self._inconclusive(
                "technical_security_measures field not present in processing activity"
            )
        if not measures:
            return self._failed(
                "No adequate technical or organisational measures in place "
                "to ensure security of personal data"
            )
        return self._passed(
            "Appropriate technical and organisational security measures are in place"
        )


# ---------------------------------------------------------------------------
# AccountabilityValidator — Art 5(2)
# ---------------------------------------------------------------------------

class AccountabilityValidator(BaseArt5Validator):
    """
    Validates accountability principle under GDPR Art 5(2).

    Accountability requires the controller to demonstrate compliance with
    the other six principles. This validator checks for documented evidence
    of accountability governance.

    Accepted measures:
      - dpo_appointed
      - records_of_processing
      - privacy_impact_assessment
      - governance_committee
      - designated_privacy_role
      - regular_audit
      - compliance_program

    Returns INCONCLUSIVE when field is absent; FAILED when no accountability
    measure is present; PASSED when a recognised accountability measure exists.
    """

    VALID_MEASURES = {
        "dpo_appointed",
        "records_of_processing",
        "privacy_impact_assessment",
        "governance_committee",
        "designated_privacy_role",
        "regular_audit",
        "compliance_program",
    }

    @property
    def principle_id(self) -> str:
        return "accountability"

    def validate(self, activity: dict) -> PrincipleResult:
        # Key absent entirely → inconclusive (we don't know, no data provided)
        if "accountability_measure" not in activity:
            return self._inconclusive(
                "No accountability_measure field in processing activity"
            )
        measure = activity["accountability_measure"]
        # Key present but empty string → explicit FAILED
        if measure == "":
            return self._failed(
                "No accountability_measure provided; controller cannot demonstrate "
                "compliance with Art 5(2) accountability obligation"
            )
        if measure == "none" or measure not in self.VALID_MEASURES:
            return self._failed(
                f"Accountability measure '{measure}' is not a recognised "
                f"accountability instrument. Controller cannot demonstrate "
                f"compliance with Art 5(2)."
            )
        return self._passed(f"Accountability measure '{measure}' is documented and effective")