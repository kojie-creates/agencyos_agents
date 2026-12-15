# coding: utf-8
"""
runtime/compliance/singapore/schema.py -- WQ-UNI-3068

Singapore Regulatory Layer Schema Definitions.

Three regulatory instruments covered:
  1. PDPA — Personal Data Protection Act 2012 (including 2020/2021 amendments)
  2. MAS AI Governance — Monetary Authority of Singapore FEAT principles
     (Fairness, Ethics, Accountability, Transparency) and Veritas framework
  3. AI Verify — Singapore's AI testing framework (IMDA / PDPC)

Key Singapore-specific design constraints:
    - PDPA consent uses "deemed consent" (wider than GDPR explicit consent)
    - PDPA data breach notification deadline: 72 hours (NOT 30-day like Australia)
    - MAS AI Governance only applies to financial services sector
    - AI Verify is VOLUNTARY (advisory) unless made mandatory by sector regulation

This module is ADDITIVE — it does NOT modify EU AI Act, UK, Brazil, or other schemas.
All outputs are comparative/compliance overlay only.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple


# ---------------------------------------------------------------------------
# Singapore Regulatory Framework Enum
# ---------------------------------------------------------------------------


class SingaporeRegulatoryFramework(str, enum.Enum):
    """
    Enumeration of Singapore regulatory frameworks covered by this layer.

    Values:
        PDPA      — Personal Data Protection Act 2012
        MAS_AI    — MAS FEAT Principles + Veritas framework
        AI_VERIFY — AI Verify testing framework
    """
    PDPA = "PDPA"
    MAS_AI = "MAS_AI"
    AI_VERIFY = "AI_VERIFY"


# ---------------------------------------------------------------------------
# Singapore Regulatory Failure Types
# ---------------------------------------------------------------------------

SINGAPORE_FAILURE_TYPES: tuple[str, ...] = (
    "SG_PDPA_CONSENT_VIOLATION",
    "SG_PDPA_PURPOSE_LIMIT_VIOLATION",
    "SG_PDPA_NOTIFICATION_VIOLATION",
    "SG_PDPA_ACCESS_CORRECTION_VIOLATION",
    "SG_PDPA_DATA_BREACH_LATE",
    "SG_MAS_AI_GOVERNANCE_GAP",
    "SG_MAS_AI_EXPLAINABILITY_GAP",
    "SG_MAS_AI_FAIRNESS_GAP",
    "SG_MAS_AI_ACCOUNTABILITY_GAP",
    "SG_AI_VERIFY_TEST_FAILURE",
)


# ---------------------------------------------------------------------------
# PDPA Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PDPAComplianceRecord:
    """
    PDPA Compliance Record for an AI system or data processing activity.

    Covers core PDPA obligations:
      - consent_obligations: Nature of consent basis — "deemed", "explicit",
        "implied", "opt_out". PDPA recognises deemed consent where a reasonable
        person would expect collection/use (wider than GDPR explicit consent).
      - purpose_limitation: Whether purpose was notified and limited to what
        a reasonable person would consider appropriate (Part IV, Sections 18–20).
      - notification_obligations: Whether collection/use/retention was notified
        to individual (Part IV, Section 20).
      - access_correction_rights: Whether individual access and correction
        rights are provided (Part V, Sections 21–22).
      - data_breach_notification: Whether breach notification was made within
        72 hours (Part VIA, Section 26C).
      - data_portability: Whether data portability obligation is met
        (Part V, Section 23 — introduced in 2020 amendments).
      - transfer_restrictions: Whether cross-border transfer meets
        PDPA requirements (Part IX, Sections 26–29).

    Fields:
        entity_id:                  Entity identifier (organisation or system)
        consent_obligations:        Consent basis: "deemed" | "explicit" | "implied" | "opt_out"
        purpose_limitation:         Whether purpose is limited and notified
        notification_obligations:   Whether collection/use notified
        access_correction_rights:   Whether access and correction rights provided
        data_breach_notification:   Whether breach notified within 72-hour deadline
        data_portability:           Whether data portability is provided
        transfer_restrictions:      Whether cross-border transfers comply
    """
    entity_id: str
    consent_obligations: str
    purpose_limitation: bool
    notification_obligations: bool
    access_correction_rights: bool
    data_breach_notification: bool
    data_portability: bool
    transfer_restrictions: bool

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_consent = frozenset({"deemed", "explicit", "implied", "opt_out"})
        if self.consent_obligations not in valid_consent:
            raise ValueError(
                f"consent_obligations must be one of {valid_consent}, "
                f"got '{self.consent_obligations}'"
            )


@dataclass(frozen=True)
class PDPABreachRecord:
    """
    PDPA Data Breach Notification Record.

    Per Part VIA, Section 26C: notifiable data breaches must be reported
    to PDPC within 72 hours of assessment that a breach is notifiable.

    Fields:
        breach_id:              Unique breach identifier
        entity_id:              Entity experiencing the breach
        breach_description:     Description of the breach
        discovered_at:          ISO8601 UTC when breach was discovered
        notified_at:            ISO8601 UTC when PDPC was notified (or None)
        within_72_hours:        Whether notification was within 72-hour deadline
        affected_individuals:   Estimated number of affected individuals
        remedial_actions:       Actions taken to contain/mitigate breach
    """
    breach_id: str
    entity_id: str
    breach_description: str
    discovered_at: str
    notified_at: Optional[str]
    within_72_hours: bool
    affected_individuals: int
    remedial_actions: Tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate field invariants."""
        if self.affected_individuals < 0:
            raise ValueError(
                f"affected_individuals must be >= 0, got '{self.affected_individuals}'"
            )


# ---------------------------------------------------------------------------
# MAS AI Governance Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MASGovernanceRecord:
    """
    MAS AI Governance Record for a financial services AI system.

    Maps to MAS FEAT principles and Veritas framework:
      - Fairness: Models should not produce biased outcomes against protected groups
      - Explainability: AI decisions should be explainable to stakeholders
      - Accountability: Clear ownership and accountability for AI systems
      - Governance framework reference: Documented governance framework
      - Model risk alignment: Alignment with MAS model risk management guidelines

    MAS guidelines ONLY apply to financial services sector entities.

    Fields:
        entity_id:                  Entity identifier
        fairness_assessment:        AI fairness assessment result
        explainability_assessment:  AI explainability assessment result
        accountability_assessment:  AI accountability assessment result
        governance_framework_ref:   Reference to documented governance framework
        model_risk_alignment:       Alignment with MAS model risk guidelines
    """
    entity_id: str
    fairness_assessment: str
    explainability_assessment: str
    accountability_assessment: str
    governance_framework_ref: str
    model_risk_alignment: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_fairness = frozenset({"compliant", "partially_compliant", "non_compliant", "not_assessed"})
        if self.fairness_assessment not in valid_fairness:
            raise ValueError(
                f"fairness_assessment must be one of {valid_fairness}, "
                f"got '{self.fairness_assessment}'"
            )

        valid_explainability = frozenset({"compliant", "partially_compliant", "non_compliant", "not_assessed"})
        if self.explainability_assessment not in valid_explainability:
            raise ValueError(
                f"explainability_assessment must be one of {valid_explainability}, "
                f"got '{self.explainability_assessment}'"
            )

        valid_accountability = frozenset({"compliant", "partially_compliant", "non_compliant", "not_assessed"})
        if self.accountability_assessment not in valid_accountability:
            raise ValueError(
                f"accountability_assessment must be one of {valid_accountability}, "
                f"got '{self.accountability_assessment}'"
            )


# ---------------------------------------------------------------------------
# AI Verify Schema Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIVerifyTestResult:
    """
    AI Verify Test Result.

    AI Verify is Singapore's AI testing framework covering five dimensions:
      - fairness: Absence of bias against protected groups
      - explainability: Ability to explain AI model decisions
      - robustness: Model resilience to adversarial inputs and edge cases
      - transparency: Disclosure of AI system use and limitations
      - accountability: Clear ownership and governance structures

    Fields:
        test_id:       Unique test identifier
        test_categories: Map of dimension name to bool (True = passed)
        test_date:     ISO8601 UTC date of test
        version:       AI Verify framework version (e.g. "2.0")
    """
    test_id: str
    test_categories: Dict[str, bool]
    test_date: str
    version: str

    def __post_init__(self) -> None:
        """Validate field invariants."""
        valid_categories = frozenset({
            "fairness", "explainability", "robustness",
            "transparency", "accountability",
        })
        for cat in self.test_categories:
            if cat not in valid_categories:
                raise ValueError(
                    f"test_categories key '{cat}' is not valid. "
                    f"Must be one of {valid_categories}"
                )

        if not self.test_categories:
            raise ValueError("test_categories must contain at least one dimension")
