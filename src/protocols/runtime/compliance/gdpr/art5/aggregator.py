"""
GDPR Art 5 Principles Aggregator — WQ-UNI-365.

Composes 7 independent principle results into an Art5Attestation.

Composite rules:
  - composite_pass: True iff all non-INCONCLUSIVE principles are PASSED.
    INCONCLUSIVE does not fail the composite — it signals evidence gaps
    that should be resolved but do not block attestation.
  - legitimacy_basis: True iff lawfulness == PASSED AND purpose_limitation == PASSED.
    This is the flag consumed by Art 22 and Art 25 as an UnblockingCondition.
  - accountability_logged: True iff accountability == PASSED.

Window calculation:
  - Validity window ends 1 year from assessment (configurable via window_days).

Attestation persistence:
  - attestation_id is a new UUID per aggregation call.
  - assessed_at is set to current UTC time.
  - window_end = assessed_at + window_days (default 365 days).
  - control_id = "art5_legitimacy_basis" for ATTESTATION_EXISTS condition lookups.
  - system_id = processing_activity_id for ATTESTATION_EXISTS condition lookups.

Regulatory basis:
  - GDPR Art 5(2) — accountability: the controller shall be responsible for
    and be able to demonstrate compliance with paragraph 1.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art5.schema import (
    Art5Attestation,
    PrincipleResult,
    PrincipleStatus,
)


# ---------------------------------------------------------------------------
# Default validity window (365 days = 1 year)
# ---------------------------------------------------------------------------

_DEFAULT_WINDOW_DAYS = 365


# ---------------------------------------------------------------------------
# Art5PrinciplesAggregator
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AggregationResult:
    """Result of running Art5PrinciplesAggregator.aggregate()."""
    attestation: Art5Attestation
    composite_pass: bool
    legitimacy_basis: bool
    accountability_logged: bool


class Art5PrinciplesAggregator:
    """
    Aggregates 7 independent principle results into a composite Art5Attestation.

    Usage:
      aggregator = Art5PrinciplesAggregator()
      attestation = aggregator.aggregate(
          processing_activity_id="pa-001",
          principle_results={
              "lawfulness": lawfulness_result,
              "purpose_limitation": purpose_result,
              ...
          },
      )
    """

    def __init__(self, window_days: int = _DEFAULT_WINDOW_DAYS) -> None:
        """
        Initialise the aggregator.

        Parameters
        ----------
        window_days:
            Number of days the attestation is valid. Defaults to 365.
        """
        self._window_days = window_days

    def aggregate(
        self,
        processing_activity_id: str,
        principle_results: dict[str, PrincipleResult],
        assessed_at: Optional[str] = None,
    ) -> Art5Attestation:
        """
        Aggregate 7 principle results into an Art5Attestation.

        Parameters
        ----------
        processing_activity_id:
            Identifier of the processing activity being attested.
        principle_results:
            dict mapping principle_id -> PrincipleResult for all 7 principles.
        assessed_at:
            ISO8601 UTC timestamp of assessment. Defaults to now.

        Returns
        -------
        Art5Attestation
            Frozen attestation artifact. Suitable for persistence to the
            attestation store and for passing to downstream Article engines.
        """
        if assessed_at is None:
            assessed_at = datetime.now(timezone.utc).isoformat()

        # Calculate window_end
        assessed_dt = datetime.fromisoformat(assessed_at)
        window_end_dt = assessed_dt + timedelta(days=self._window_days)
        window_end = window_end_dt.isoformat()

        # Compute composite_pass: all non-inconclusive must be passed
        composite_pass = self._compute_composite_pass(principle_results)

        # Compute legitimacy_basis: lawfulness AND purpose_limitation both PASSED
        legitimacy_basis = self._compute_legitimacy_basis(principle_results)

        # Compute accountability_logged
        accountability_logged = self._compute_accountability_logged(principle_results)

        return Art5Attestation(
            attestation_id=str(uuid.uuid4()),
            processing_activity_id=processing_activity_id,
            principle_results=principle_results,
            composite_pass=composite_pass,
            legitimacy_basis=legitimacy_basis,
            accountability_logged=accountability_logged,
            assessed_at=assessed_at,
            window_end=window_end,
        )

    def _compute_composite_pass(self, results: dict[str, PrincipleResult]) -> bool:
        """Return True iff all non-INCONCLUSIVE principles are PASSED."""
        for result in results.values():
            if result.status == PrincipleStatus.FAILED:
                return False
        return True

    def _compute_legitimacy_basis(self, results: dict[str, PrincipleResult]) -> bool:
        """Return True iff lawfulness AND purpose_limitation both PASSED."""
        lawfulness = results.get("lawfulness")
        purpose = results.get("purpose_limitation")
        if lawfulness is None or purpose is None:
            return False
        return (
            lawfulness.status == PrincipleStatus.PASSED
            and purpose.status == PrincipleStatus.PASSED
        )

    def _compute_accountability_logged(self, results: dict[str, PrincipleResult]) -> bool:
        """Return True iff accountability principle PASSED."""
        accountability = results.get("accountability")
        if accountability is None:
            return False
        return accountability.status == PrincipleStatus.PASSED