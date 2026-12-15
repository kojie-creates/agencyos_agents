"""
GDPR Art 25 Technical and Organisational Measures (TOMs) — WQ-UNI-368.

Evaluates technical and organisational measures against DPIA risk assessments.

GDPR Recital 78: "the controller shall implement appropriate technical and
organisational measures for ensuring that, by default, only personal data
which are necessary for each specific purpose of the processing are processed."

TOMs must:
  1. Address one or more risks identified in the DPIAAttestation
  2. Have an implementation evidence_ref
  3. Be verified at Cp2 by the OBEXGATE verification engine

Reference: GDPR Art 25, Recital 78; WP29 DPIA Guidelines (WP248rev1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from src.protocols.runtime.compliance.gdpr.art25.schema import (
    TechnicalMeasure,
    OrganisationalMeasure,
    TOMVerificationResult,
)


# ---------------------------------------------------------------------------
# Measure Validators
# ---------------------------------------------------------------------------

class TechnicalMeasureValidator:
    """
    Validates a single technical measure against DPIA risk assessments.

    A technical measure is valid (passes verification) if and only if it:
      1. Has at least one risk_id reference
      2. That risk_id corresponds to a risk in the DPIA risk assessments
      3. Has an evidence_ref

    Usage::

        validator = TechnicalMeasureValidator()
        result = validator.validate(measure, dpia_risk_assessments)
    """

    def validate(
        self,
        measure: TechnicalMeasure,
        dpia_risk_assessments: list,
    ) -> TOMVerificationResult:
        """
        Validate a technical measure against DPIA risks.

        Parameters
        ----------
        measure:
            The technical measure to validate.
        dpia_risk_assessments:
            List of DPIA RiskAssessment objects.

        Returns
        -------
        TOMVerificationResult
        """
        risk_ids_in_dpia = {r.risk_id for r in dpia_risk_assessments}

        if not measure.risk_ids:
            return TOMVerificationResult(
                measure_id=measure.measure_id,
                measure_type="technical",
                passed=False,
                addressed_risk_ids=(),
                reason=(
                    "Technical measure has no DPIA risk references — "
                    "it must address at least one identified risk from the DPIA"
                ),
            )

        addressed = [rid for rid in measure.risk_ids if rid in risk_ids_in_dpia]

        if not addressed:
            return TOMVerificationResult(
                measure_id=measure.measure_id,
                measure_type="technical",
                passed=False,
                addressed_risk_ids=(),
                reason=(
                    f"Technical measure references risk_id(s) {list(measure.risk_ids)} "
                    f"that are not in the DPIA risk assessment — measure must "
                    f"address DPIA-identified risks only"
                ),
            )

        if not measure.evidence_ref:
            return TOMVerificationResult(
                measure_id=measure.measure_id,
                measure_type="technical",
                passed=False,
                addressed_risk_ids=tuple(addressed),
                reason="Technical measure has no evidence reference",
            )

        return TOMVerificationResult(
            measure_id=measure.measure_id,
            measure_type="technical",
            passed=True,
            addressed_risk_ids=tuple(addressed),
            reason=(
                f"Technical measure addresses DPIA risk(s): {', '.join(addressed)}"
            ),
        )


class OrganisationalMeasureValidator:
    """
    Validates a single organisational measure.

    An organisational measure is valid if it:
      1. Has a description
      2. Has an owner
      3. Has an evidence_ref
      4. Has a verification_method

    Usage::

        validator = OrganisationalMeasureValidator()
        result = validator.validate(measure)
    """

    def validate(self, measure: OrganisationalMeasure) -> TOMVerificationResult:
        """
        Validate an organisational measure.

        Parameters
        ----------
        measure:
            The organisational measure to validate.

        Returns
        -------
        TOMVerificationResult
        """
        failures: List[str] = []

        if not measure.description:
            failures.append("missing description")
        if not measure.owner:
            failures.append("missing owner")
        if not measure.evidence_ref:
            failures.append("missing evidence_ref")
        if not measure.verification_method:
            failures.append("missing verification_method")

        if failures:
            return TOMVerificationResult(
                measure_id=measure.measure_id,
                measure_type="organisational",
                passed=False,
                addressed_risk_ids=(),
                reason=f"Organisational measure validation failed: {', '.join(failures)}",
            )

        return TOMVerificationResult(
            measure_id=measure.measure_id,
            measure_type="organisational",
            passed=True,
            addressed_risk_ids=(),
            reason="Organisational measure validation passed",
        )


# ---------------------------------------------------------------------------
# TOM Verifier (aggregate)
# ---------------------------------------------------------------------------

class TOMVerifier:
    """
    Verifies all technical and organisational measures for a checkpoint.

    Aggregates the individual measure validators and returns a summary.

    Usage::

        verifier = TOMVerifier()
        result = verifier.verify_all(technical_measures, organisational_measures, dpia_risks)
    """

    def __init__(self) -> None:
        self._technical_validator = TechnicalMeasureValidator()
        self._organisational_validator = OrganisationalMeasureValidator()

    def verify_all(
        self,
        technical_measures: List["TechnicalMeasure"],
        organisational_measures: List["OrganisationalMeasure"],
        dpia_risk_assessments: Optional[List[dict]] = None,
    ) -> dict:
        """
        Verify all measures and return a summary dict.

        Parameters
        ----------
        technical_measures:
            List of technical measures.
        organisational_measures:
            List of organisational measures.
        dpia_risk_assessments:
            DPIA risk assessments for cross-reference with technical measures.

        Returns
        -------
        dict
            {
                "all_technical_verified": bool,
                "all_organisational_verified": bool,
                "technical_results": [TOMVerificationResult],
                "organisational_results": [TOMVerificationResult],
            }
        """
        if dpia_risk_assessments is None:
            dpia_risk_assessments = []

        tech_results: List[TOMVerificationResult] = []
        for tm in technical_measures:
            result = self._technical_validator.validate(tm, dpia_risk_assessments)
            tech_results.append(result)

        org_results: List[TOMVerificationResult] = []
        for om in organisational_measures:
            result = self._organisational_validator.validate(om)
            org_results.append(result)

        all_tech_verified = all(r.passed for r in tech_results)
        all_org_verified = all(r.passed for r in org_results)

        return {
            "all_technical_verified": all_tech_verified,
            "all_organisational_verified": all_org_verified,
            "technical_results": tech_results,
            "organisational_results": org_results,
        }
