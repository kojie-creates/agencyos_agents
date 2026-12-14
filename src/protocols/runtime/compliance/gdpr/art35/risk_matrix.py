"""
GDPR Art 35 DPIA Risk Matrix — WQ-UNI-369.

3×3 risk assessment matrix (ICO/CNIL aligned):
  Likelihood (1-3) × Severity (1-3) → Low/Medium/High/Critical

Reference: ICO CNIL joint guidance on DPIA risk matrix.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.gdpr.art35.schema import (
    Likelihood,
    Severity,
    RiskLevel,
    Risk,
    RiskAssessment,
    MitigationMeasure,
    MitigationVerificationStatus,
)


# ---------------------------------------------------------------------------
# Pure matrix computation
# ---------------------------------------------------------------------------

def compute_risk_level(likelihood: int | Likelihood, severity: int | Severity) -> RiskLevel:
    """
    Compute risk level from likelihood × severity matrix.

    Matrix:
        | L\\S | 1      | 2       | 3       |
        |-----|--------|---------|---------|
        | 1   | Low    | Low     | Medium  |
        | 2   | Low    | Medium  | High    |
        | 3   | Medium | High    | Critical|

    Parameters
    ----------
    likelihood : int (1-3) or Likelihood enum
    severity : int (1-3) or Severity enum

    Returns
    -------
    RiskLevel
        Computed risk level.

    Raises
    ------
    ValueError
        If likelihood or severity out of range 1-3.
    """
    l = int(likelihood.value) if isinstance(likelihood, Likelihood) else int(likelihood)
    s = int(severity.value) if isinstance(severity, Severity) else int(severity)

    if not (1 <= l <= 3):
        raise ValueError(f"likelihood must be 1-3, got {l}")
    if not (1 <= s <= 3):
        raise ValueError(f"severity must be 1-3, got {s}")

    # Row = likelihood, Column = severity
    matrix: tuple[tuple[RiskLevel, ...], ...] = (
        (RiskLevel.LOW,      RiskLevel.LOW,     RiskLevel.MEDIUM),
        (RiskLevel.LOW,      RiskLevel.MEDIUM,  RiskLevel.HIGH),
        (RiskLevel.MEDIUM,   RiskLevel.HIGH,    RiskLevel.CRITICAL),
    )

    return matrix[l - 1][s - 1]


def compute_residual_risk_level(
    initial: RiskLevel,
    mitigation_effectiveness: float,
) -> RiskLevel:
    """
    Compute residual risk after mitigation.

    Mitigation effectiveness is a 0.0-1.0 score representing how much
    the mitigation measure reduces the risk likelihood or severity.

    Reduction mapping:
        0.0-0.25 → no reduction
        0.25-0.50 → 1 level reduction
        0.50-0.75 → 2 level reduction
        0.75-1.0 → 3 level reduction (to Low)

    Parameters
    ----------
    initial : RiskLevel
        Initial risk level before mitigation.
    mitigation_effectiveness : float
        Effectiveness of mitigation measure(s) (0.0 to 1.0).

    Returns
    -------
    RiskLevel
        Residual risk level (may equal initial if no reduction).
    """
    if mitigation_effectiveness <= 0:
        return initial

    levels = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]
    try:
        initial_index = levels.index(initial)
    except ValueError:
        return initial

    # Map effectiveness to reduction in levels
    if mitigation_effectiveness < 0.30:
        reduction = 0
    elif mitigation_effectiveness < 0.60:
        reduction = 1
    elif mitigation_effectiveness < 0.90:
        reduction = 2
    else:
        reduction = 3

    residual_index = max(0, initial_index - reduction)
    return levels[residual_index]


# ---------------------------------------------------------------------------
# Risk Assessment Engine
# ---------------------------------------------------------------------------

class RiskAssessmentEngine:
    """
    Orchestrates risk assessment workflow.

    Usage::

        engine = RiskAssessmentEngine()

        # Stage 4: Initial assessment
        assessments = engine.assess_initial(risks)

        # Stage 6: Residual assessment after mitigation
        residual = engine.assess_residual(assessments, mitigations)
    """

    def assess_initial(self, risks: list[Risk]) -> list[RiskAssessment]:
        """
        Perform initial risk assessment (Stage 4).

        Assigns likelihood and severity to each risk (from the Risk, or
        from pre-assessed values if already set on the Risk object) and
        computes initial_risk_level via the matrix.

        Parameters
        ----------
        risks : list[Risk]
            Identified risks from Stage 3.

        Returns
        -------
        list[RiskAssessment]
            Assessments with likelihood, severity, and initial_risk_level.
        """
        assessments = []
        for risk in risks:
            likelihood = risk.likelihood if risk.likelihood else Likelihood.POSSIBLE  # default
            severity = risk.severity if risk.severity else Severity.CONSIDERABLE  # default

            initial_level = compute_risk_level(likelihood, severity)

            assessment = RiskAssessment(
                risk_id=risk.risk_id,
                description=risk.description,
                affected_data_subjects=risk.affected_data_subjects,
                likelihood=likelihood,
                severity=severity,
                initial_risk_level=initial_level,
            )
            assessments.append(assessment)

        return assessments

    def assess_residual(
        self,
        initial_assessments: list[RiskAssessment],
        mitigation_measures: list[MitigationMeasure],
    ) -> list[RiskAssessment]:
        """
        Re-evaluate risks after mitigation measures (Stage 6).

        For each risk, looks up any linked mitigation measures and computes
        residual_risk_level. Unmitigated risks retain their initial level.

        Parameters
        ----------
        initial_assessments : list[RiskAssessment]
            Initial assessments from Stage 4.
        mitigation_measures : list[MitigationMeasure]
            Defined mitigation measures from Stage 5. May be None or empty.

        Returns
        -------
        list[RiskAssessment]
            Updated assessments with residual_risk_level populated.
        """
        # Handle None or empty mitigation measures
        if not mitigation_measures:
            return initial_assessments

        # Build lookup: risk_id -> list of mitigation measures
        measures_by_risk: dict[str, list[MitigationMeasure]] = {}
        for mm in mitigation_measures:
            for rid in mm.risk_ids:
                if rid not in measures_by_risk:
                    measures_by_risk[rid] = []
                measures_by_risk[rid].append(mm)

        residual_assessments = []
        for assessment in initial_assessments:
            measures = measures_by_risk.get(assessment.risk_id, [])

            if not measures:
                # No mitigation — residual equals initial
                residual_assessments.append(assessment)
                continue

            # Compute average effectiveness across all measures for this risk
            effectiveness_scores = []
            for mm in measures:
                # Verified measures get full credit; unverified get partial
                if mm.verification_status == MitigationVerificationStatus.VERIFIED:
                    effectiveness_scores.append(0.8)  # high confidence
                elif mm.verification_status == MitigationVerificationStatus.IN_PROGRESS:
                    effectiveness_scores.append(0.5)
                else:
                    effectiveness_scores.append(0.3)  # unverified

            avg_effectiveness = sum(effectiveness_scores) / len(effectiveness_scores)
            residual_level = compute_residual_risk_level(
                assessment.initial_risk_level,
                avg_effectiveness,
            )

            # Update with residual level and linked measure IDs
            residual_assessments.append(
                RiskAssessment(
                    risk_id=assessment.risk_id,
                    description=assessment.description,
                    affected_data_subjects=assessment.affected_data_subjects,
                    likelihood=assessment.likelihood,
                    severity=assessment.severity,
                    initial_risk_level=assessment.initial_risk_level,
                    residual_risk_level=residual_level,
                    mitigation_measure_ids=tuple(mm.measure_id for mm in measures),
                )
            )

        return residual_assessments