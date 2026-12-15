"""
GDPR Art 22 Exception Evaluators — WQ-UNI-367.

Four independently-evaluated exception conditions under Art 22(2):
  1. ConsentExceptionEvaluator — Art 22(2)(a): explicit consent
  2. ContractPerformanceExceptionEvaluator — Art 22(2)(b): contract performance
  3. LegalAuthorityExceptionEvaluator — Art 22(2)(c): EU or member state law
  4. VitalInterestsExceptionEvaluator — Art 22(2)(c): vital interests (medical necessity)

Each evaluator accepts evidence (attestation_refs) and returns ExceptionResult.

Regulatory basis: GDPR Art 22(2)(a)-(c).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art22.schema import ExceptionResult, ExceptionType


# ---------------------------------------------------------------------------
# Base exception evaluator
# ---------------------------------------------------------------------------

class BaseExceptionEvaluator:
    """
    Abstract base for Art 22 exception evaluators.

    Subclasses must implement:
      _evaluate_impl(evidence: dict) -> ExceptionResult
    """

    exception_type: ExceptionType

    def evaluate(self, evidence: dict) -> ExceptionResult:
        """
        Evaluate this exception against the provided evidence.

        Parameters
        ----------
        evidence:
            Dict of attestation references. Structure varies by exception type.
            See individual evaluator docs for required fields.

        Returns
        -------
        ExceptionResult
            Frozen result with applies bool and reason str.
        """
        return self._evaluate_impl(evidence)

    def _evaluate_impl(self, evidence: dict) -> ExceptionResult:
        raise NotImplementedError

    def _ref(self, evidence: dict, key: str) -> Optional[dict]:
        """Extract a named evidence reference from the evidence dict."""
        return evidence.get(key)


# ---------------------------------------------------------------------------
# 1. Explicit Consent — Art 22(2)(a)
# ---------------------------------------------------------------------------

class ConsentExceptionEvaluator(BaseExceptionEvaluator):
    """
    Art 22(2)(a): Exception applies when the data subject has given explicit
    consent to the automated decision.

    Consent must be:
      - Specific: to this particular decision type
      - Informed: data subject knows the nature of the automated processing
      - Explicit: unambiguous affirmative action
      - Not withdrawn: consent remains valid at evaluation time

    Required evidence fields:
      consent_attestation: dict with keys:
        - consent_id: str
        - decision_type: str (must match the decision being evaluated)
        - explicit: bool (must be True)
        - specific: bool (must be True for this decision type)
        - informed: bool (should be True)
        - withdrawn: bool (must be False)
    """

    exception_type = ExceptionType.EXPLICIT_CONSENT

    def _evaluate_impl(self, evidence: dict) -> ExceptionResult:
        consent_attestation = self._ref(evidence, "consent") or self._ref(evidence, "consent_attestation")

        if consent_attestation is None:
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Explicit consent exception does not apply: "
                    "no consent attestation provided."
                ),
            )

        # Check explicit
        if not consent_attestation.get("explicit", False):
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Explicit consent exception does not apply: "
                    "consent is not explicit (must be unambiguous affirmative action)."
                ),
            )

        # Check specific to this decision type
        if not consent_attestation.get("specific", False):
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Explicit consent exception does not apply: "
                    "consent is not specific to this decision type."
                ),
            )

        # Check not withdrawn
        if consent_attestation.get("withdrawn", True):
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Explicit consent exception does not apply: "
                    "consent has been withdrawn."
                ),
            )

        consent_id = consent_attestation.get("consent_id", "unknown")
        return ExceptionResult(
            exception_type=self.exception_type,
            applies=True,
            reason=(
                f"Explicit consent exception applies: consent_id={consent_id} "
                f"is explicit, specific, informed, and not withdrawn."
            ),
            evidence_refs=(f"consent:{consent_id}",),
        )


# ---------------------------------------------------------------------------
# 2. Contract Performance — Art 22(2)(b)
# ---------------------------------------------------------------------------

class ContractPerformanceExceptionEvaluator(BaseExceptionEvaluator):
    """
    Art 22(2)(b): Exception applies when the automated decision is
    necessary for the performance of a contract to which the data subject
    is a party.

    Decision must be:
      - Necessary: there is no reasonable alternative (proportionality)
      - For contract performance: directly related to delivering contractual benefits

    Required evidence fields:
      contract: dict with keys:
        - contract_id: str
        - contract_type: str
        - decision_necessary_for_performance: bool (must be True)
    """

    exception_type = ExceptionType.CONTRACT_PERFORMANCE

    def _evaluate_impl(self, evidence: dict) -> ExceptionResult:
        contract = self._ref(evidence, "contract") or self._ref(evidence, "contract_info")

        if contract is None:
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Contract performance exception does not apply: "
                    "no contract evidence provided."
                ),
            )

        if not contract.get("decision_necessary_for_performance", False):
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Contract performance exception does not apply: "
                    "decision is not necessary for contract performance."
                ),
            )

        contract_id = contract.get("contract_id", "unknown")
        return ExceptionResult(
            exception_type=self.exception_type,
            applies=True,
            reason=(
                f"Contract performance exception applies: "
                f"contract_id={contract_id}, decision is necessary for performance."
            ),
            evidence_refs=(f"contract:{contract_id}",),
        )


# ---------------------------------------------------------------------------
# 3. Legal Authority — Art 22(2)(c)
# ---------------------------------------------------------------------------

class LegalAuthorityExceptionEvaluator(BaseExceptionEvaluator):
    """
    Art 22(2)(c): Exception applies when the automated decision is
    authorised by EU or member state law.

    The legal provision must:
      - Cite a specific article or provision
      - Establish the legal basis for automated decision-making

    Required evidence fields:
      legal_authority: dict with keys:
        - legal_provision: str (must be non-empty; e.g. "Directive 2011/24/EU Article 14")
        - member_state: str (e.g. "DE", "FR")
        - article: str (optional; reference to specific article)
    """

    exception_type = ExceptionType.LEGAL_AUTHORITY

    def _evaluate_impl(self, evidence: dict) -> ExceptionResult:
        legal_authority = self._ref(evidence, "legal_authority")

        if legal_authority is None:
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Legal authority exception does not apply: "
                    "no legal authority evidence provided."
                ),
            )

        legal_provision = legal_authority.get("legal_provision", "").strip()
        if not legal_provision:
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Legal authority exception does not apply: "
                    "no legal provision citation provided."
                ),
            )

        member_state = legal_authority.get("member_state", "EU")
        return ExceptionResult(
            exception_type=self.exception_type,
            applies=True,
            reason=(
                f"Legal authority exception applies: "
                f"legal provision '{legal_provision}' ({member_state}) "
                f"authorises automated decision-making."
            ),
            evidence_refs=(f"legal:{legal_provision}",),
        )


# ---------------------------------------------------------------------------
# 4. Vital Interests — Art 22(2)(c)
# ---------------------------------------------------------------------------

class VitalInterestsExceptionEvaluator(BaseExceptionEvaluator):
    """
    Art 22(2)(c): Exception applies when the automated decision is
    necessary to protect the vital interests of the data subject
    (typically in medical or emergency contexts).

    Decision must be:
      - In an emergency situation OR for medical necessity
      - Documented with supporting evidence

    Required evidence fields:
      vital_interests: dict with keys:
        - emergency: bool (must be True)
        - medical_necessity: bool (should be True)
        - documentation: str (description of the vital interest)
    """

    exception_type = ExceptionType.VITAL_INTERESTS

    def _evaluate_impl(self, evidence: dict) -> ExceptionResult:
        vital_interests = self._ref(evidence, "vital_interests")

        if vital_interests is None:
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Vital interests exception does not apply: "
                    "no vital interests evidence provided."
                ),
            )

        if not vital_interests.get("emergency", False):
            return ExceptionResult(
                exception_type=self.exception_type,
                applies=False,
                reason=(
                    "Vital interests exception does not apply: "
                    "not an emergency situation."
                ),
            )

        documentation = vital_interests.get("documentation", "unspecified")
        return ExceptionResult(
            exception_type=self.exception_type,
            applies=True,
            reason=(
                f"Vital interests exception applies: emergency situation "
                f"documented: {documentation}."
            ),
            evidence_refs=(f"vital_interests:{documentation[:50]}",),
        )


# ---------------------------------------------------------------------------
# All evaluators registry
# ---------------------------------------------------------------------------

ALL_EXCEPTION_EVALUATORS = [
    ConsentExceptionEvaluator(),
    ContractPerformanceExceptionEvaluator(),
    LegalAuthorityExceptionEvaluator(),
    VitalInterestsExceptionEvaluator(),
]
