# WQ-UNI-009
"""
WQ-UNI-009 — Third-Party Risk & Vendor Dependency Mapping: Assessor.

VendorRiskAssessor evaluates vendor risk scores based on tier, compliance
coverage, and context signals.

Design:
    - assess: Produces a VendorRiskAssessment for a given vendor_id and context.
    - get_high_risk_vendors: Returns all vendors whose last assessment yielded
        a risk_score >= HIGH_RISK_THRESHOLD (7.0).

Risk Scoring Model:
    Base score by tier:
        CRITICAL  → 8.0
        HIGH      → 6.0
        MEDIUM    → 4.0
        LOW       → 2.0
    Modifiers (applied on top of base score):
        - No compliance frameworks declared: +1.5
        - context["incident_reported"] == True: +1.0
        - context["data_access"] == True: +0.5
        - context["soc2_certified"] == True: -0.5
    Final score is clamped to [0.0, 10.0].

Admissibility:
    - Unknown vendor_id raises KeyError (propagated from VendorRegistry).
    - Assessment results are stored internally and available via
        get_high_risk_vendors without requiring re-assessment.
    - Outputs are deterministic for identical inputs.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .registry import VendorRegistry
from .schema import VendorRecord, VendorRiskAssessment, VendorTier

# Risk score threshold above which a vendor is considered "high risk"
HIGH_RISK_THRESHOLD = 7.0

# Base risk scores by tier
_TIER_BASE_SCORES: dict[VendorTier, float] = {
    VendorTier.CRITICAL: 8.0,
    VendorTier.HIGH: 6.0,
    VendorTier.MEDIUM: 4.0,
    VendorTier.LOW: 2.0,
}


def _compute_risk_score(record: VendorRecord, context: dict) -> tuple[float, list[str]]:
    """Compute risk score and findings for a vendor.

    Args:
        record: VendorRecord for the vendor being assessed.
        context: Dict of contextual signals. Recognized keys:
            - "incident_reported" (bool): Whether an active incident is known.
            - "data_access" (bool): Whether vendor has access to sensitive data.
            - "soc2_certified" (bool): Whether vendor holds active SOC2 cert.

    Returns:
        Tuple of (risk_score, findings) where findings is a list of strings.
    """
    score = _TIER_BASE_SCORES[record.tier]
    findings: list[str] = []

    findings.append(
        f"Base score {score:.1f} assigned for tier '{record.tier.value}'"
    )

    if not record.compliance_frameworks:
        score += 1.5
        findings.append(
            "No compliance frameworks declared: +1.5 (elevated risk due to "
            "absence of third-party certification)"
        )

    if context.get("incident_reported") is True:
        score += 1.0
        findings.append(
            "Active incident reported for this vendor: +1.0"
        )

    if context.get("data_access") is True:
        score += 0.5
        findings.append(
            "Vendor has access to sensitive data: +0.5"
        )

    if context.get("soc2_certified") is True:
        score -= 0.5
        findings.append(
            "Vendor holds active SOC2 certification: -0.5"
        )

    # Clamp to valid range
    score = round(max(0.0, min(10.0, score)), 2)
    return score, findings


class VendorRiskAssessor:
    """Assess and track risk scores for vendors in a VendorRegistry.

    Usage:
        assessor = VendorRiskAssessor(registry)
        assessment = assessor.assess("acme-corp", context={"incident_reported": True})
        high_risk = assessor.get_high_risk_vendors()
    """

    def __init__(self, registry: VendorRegistry) -> None:
        """
        Args:
            registry: VendorRegistry providing vendor records for assessment.
        """
        if not isinstance(registry, VendorRegistry):
            raise TypeError(
                f"registry must be a VendorRegistry, got {type(registry).__name__}"
            )
        self._registry = registry
        self._assessments: dict[str, VendorRiskAssessment] = {}

    def assess(self, vendor_id: str, context: dict | None = None) -> VendorRiskAssessment:
        """Produce a VendorRiskAssessment for the given vendor.

        Fetches the VendorRecord from the registry, computes a risk score
        based on tier and context signals, and stores the result internally
        for subsequent get_high_risk_vendors() calls.

        Args:
            vendor_id: Unique identifier of the vendor to assess.
            context: Optional dict of contextual signals (see module docstring
                for recognized keys). Defaults to empty dict.

        Returns:
            VendorRiskAssessment with risk_score, findings, and assessed_at.

        Raises:
            KeyError: If vendor_id is not registered in the registry.
        """
        if context is None:
            context = {}

        record = self._registry.get_vendor(vendor_id)
        assessed_at = datetime.now(timezone.utc).isoformat()

        risk_score, findings = _compute_risk_score(record, context)

        assessment = VendorRiskAssessment(
            vendor_id=vendor_id,
            risk_score=risk_score,
            findings=findings,
            assessed_at=assessed_at,
        )
        self._assessments[vendor_id] = assessment
        return assessment

    def get_high_risk_vendors(self) -> list[VendorRecord]:
        """Return all vendors whose last assessment exceeded the high-risk threshold.

        Returns:
            List of VendorRecord instances with risk_score >= HIGH_RISK_THRESHOLD
            (7.0), sorted deterministically by vendor_id.

        Note:
            Only vendors that have been assessed via assess() are considered.
            Unassessed vendors are never returned.
        """
        high_risk_ids = [
            vendor_id
            for vendor_id, assessment in self._assessments.items()
            if assessment.risk_score >= HIGH_RISK_THRESHOLD
        ]
        records = [self._registry.get_vendor(vid) for vid in sorted(high_risk_ids)]
        return records
