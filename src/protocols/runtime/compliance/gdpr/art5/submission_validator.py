"""
GDPR Art 5 Submission Validator — WQ-UNI-365.

EVFSubmissionEngine-compatible submission validator for Art 5.

Wraps Art5PrinciplesEngine to conform to the EVFSubmissionEngine interface
so that Art 5 can be used within the broader EVF pipeline alongside other
compliance instruments (e.g. Art 22, Art 25 which consume Art 5's output).

The submission_validator module is the integration point with EVFSubmissionEngine
and EVFSubmissionValidator. It accepts EVF field data, runs the Art 5 assessment,
and returns an EVFSubmissionResult-compatible result.

Usage:
  validator = Art5SubmissionValidator()
  result = validator.validate_submission(
      submission=EVFSubmission(...),
      schema=Art5PrinciplesSchema,
  )

Depends on:
  - WQ-UNI-125 (runtime/evf/submission_validator.py)
  - WQ-UNI-124 (runtime/evf/domain_completion.py)
  - WQ-UNI-365 (runtime/compliance/gdpr/art5/engine.py)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from src.protocols.runtime.evf.submission_validator import EVFSubmission, EVFSubmissionResult
from src.protocols.runtime.evf.schema import EVFSchema
from src.protocols.runtime.evf.domain_completion import DomainCompletion
from src.protocols.runtime.compliance.gdpr.art5.domain_completion import (
    Art5DomainCompletionEngine,
)
from src.protocols.runtime.compliance.gdpr.art5.engine import Art5PrinciplesEngine, Art5AssessmentResult
from src.protocols.runtime.compliance.gdpr.art5.schema import Art5PrinciplesSchema as Art5Schema


@dataclass(frozen=True)
class Art5ValidationResult:
    """
    Result of validating an Art 5 submission.

    Equivalent in shape to EVFSubmissionResult for compatibility with
    the EVF pipeline, but scoped to Art 5 assessment.
    """
    submission_id: str
    valid: bool
    art5_result: Art5AssessmentResult
    domain_completions: list[DomainCompletion]
    ready_for_review: bool
    submitted_at: str


class Art5SubmissionValidator:
    """
    EVFSubmissionEngine-compatible validator for GDPR Art 5.

    Accepts EVF submissions targeting the gdpr-art5-v1 schema and returns
    an Art5ValidationResult. Can be used standalone or plugged into the
    EVF pipeline via EVFSubmissionEngine.

    Usage:
      validator = Art5SubmissionValidator()
      result = validator.validate_submission(
          submission=EVFSubmission(...),
          schema=Art5Schema,
      )
    """

    def __init__(
        self,
        attestation_store_path: str | None = None,
        persist: bool = True,
    ) -> None:
        """
        Initialise the Art 5 submission validator.

        Parameters
        ----------
        attestation_store_path:
            Path to the attestation store. Passed to Art5PrinciplesEngine.
        persist:
            Whether to persist attestations. Passed to Art5PrinciplesEngine.
        """
        self._engine = Art5PrinciplesEngine(
            attestation_store_path=attestation_store_path,
            persist=persist,
        )
        self._completion_engine = Art5DomainCompletionEngineWrapper()

    def validate_submission(
        self,
        submission: EVFSubmission,
        schema: EVFSchema,
    ) -> Art5ValidationResult:
        """
        Validate an EVF submission against the Art 5 schema.

        Parameters
        ----------
        submission:
            The EVFSubmission to validate.
        schema:
            The EVFSchema (must be gdpr-art5-v1).

        Returns
        -------
        Art5ValidationResult
            Contains the Art5AssessmentResult and domain completions.
        """
        # Run Art 5 assessment
        art5_result = self._engine.run_assessment(
            processing_activity=dict(submission.data),
            submission_id=submission.submission_id,
        )

        # Assess domain completion using principle results from the attestation
        domain_completions = self._completion_engine.assess_all(
            schema, art5_result.attestation.principle_results
        )

        all_domains_complete = all(dc.complete for dc in domain_completions)
        valid = art5_result.attestation.composite_pass

        ready_for_review = valid and all_domains_complete

        return Art5ValidationResult(
            submission_id=submission.submission_id,
            valid=valid,
            art5_result=art5_result,
            domain_completions=domain_completions,
            ready_for_review=ready_for_review,
            submitted_at=submission.submitted_at,
        )

    def submit_and_validate(
        self,
        schema: EVFSchema,
        submitted_by: str,
        data: dict,
    ) -> Art5ValidationResult:
        """
        Submit and validate in one call.

        Creates a new EVFSubmission and immediately validates it against
        the Art 5 schema.

        Raises ValueError if submitted_by is blank.
        """
        import uuid
        from datetime import datetime, timezone

        if not submitted_by or not submitted_by.strip():
            raise ValueError("submitted_by must not be blank")

        submission = EVFSubmission(
            submission_id=str(uuid.uuid4()),
            schema_id=schema.schema_id,
            submitted_by=submitted_by,
            data=dict(data),
            submitted_at=datetime.now(timezone.utc).isoformat(),
        )
        return self.validate_submission(submission, schema)


class Art5DomainCompletionEngineWrapper:
    """
    Thin wrapper around Art5DomainCompletionEngine.

    Provides the assess_all() method expected by Art5SubmissionValidator,
    accepting principle_results extracted from the attestation.
    """

    def __init__(self) -> None:
        self._engine = Art5DomainCompletionEngine()

    def assess_all(
        self,
        schema: EVFSchema,
        principle_results: dict,
    ) -> list[DomainCompletion]:
        """
        Assess completion for all Art 5 principle domains.

        Parameters
        ----------
        schema:
            The EVFSchema (Art5PrinciplesSchema).
        principle_results:
            dict mapping principle_id -> PrincipleResult, extracted from
            Art5AssessmentResult.attestation.principle_results.

        Returns
        -------
        list[DomainCompletion]
            One per Art 5 principle domain.
        """
        return self._engine.assess_all_art5(principle_results)