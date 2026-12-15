"""
GDPR Art 17(3) Refusal Grounds Evaluators — WQ-UNI-366.

Five independent refusal ground evaluators:
  1. Freedom of expression — journalistic purposes
  2. Legal obligation — EU/national law requirement
  3. Public interest — official authority
  4. Public health — public health authority mandate
  5. Archiving/research/statistics — public interest research

Each evaluator follows the same interface:
  evaluate(evidence: dict) -> GroundEvaluationResult

Regulatory basis: GDPR Art 17(3)(a)–(e)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.protocols.runtime.compliance.gdpr.art17.schema import RefusalGround, GroundEvaluationResult


# ---------------------------------------------------------------------------
# Base evaluator interface
# ---------------------------------------------------------------------------

class RefusalGroundEvaluator:
    """
    Base class for Art 17(3) refusal ground evaluators.

    Subclasses must implement:
      _evaluate_specific(evidence: dict) -> tuple[bool, str, list[str]]
        Returns (applies: bool, reason: str, supporting_evidence: list[str]).
    """

    ground: RefusalGround

    def evaluate(self, evidence: dict) -> GroundEvaluationResult:
        """
        Evaluate refusal grounds against provided evidence.

        Parameters
        ----------
        evidence:
            Arbitrary dict of evidence fields. Specific evaluators
            document which fields they require.

        Returns
        -------
        GroundEvaluationResult
        """
        applies, reason, supporting_evidence = self._evaluate_specific(evidence)
        return GroundEvaluationResult(
            ground=self.ground,
            applies=applies,
            reason=reason,
            supporting_evidence=tuple(supporting_evidence),
        )

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Ground 1: Freedom of expression (Art 17(3)(a))
# ---------------------------------------------------------------------------

class FreedomOfExpressionEvaluator(RefusalGroundEvaluator):
    """
    Art 17(3)(a) — processing for journalistic purposes.

    Evidence required:
      is_journalist: bool — subject is a journalist/media professional
      public_interest_justification: str | None — why public interest applies
    """

    ground = RefusalGround.FREEDOM_OF_EXPRESSION

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        is_journalist = evidence.get("is_journalist", False)
        public_interest = evidence.get("public_interest_justification")

        supporting_evidence: list[str] = []

        if is_journalist:
            supporting_evidence.append("Subject holds press/media professional status")
        if public_interest:
            supporting_evidence.append(f"Public interest justification: {public_interest}")

        if not is_journalist:
            return (
                False,
                "Freedom of expression ground does not apply: subject is not a journalist or media professional",
                supporting_evidence,
            )

        if not public_interest:
            return (
                False,
                "Freedom of expression ground does not apply: no public interest justification provided",
                supporting_evidence,
            )

        return (
            True,
            f"Freedom of expression ground applies: journalistic purpose with public interest justification ({public_interest})",
            supporting_evidence,
        )


# ---------------------------------------------------------------------------
# Ground 2: Legal obligation (Art 17(3)(b))
# ---------------------------------------------------------------------------

class LegalObligationEvaluator(RefusalGroundEvaluator):
    """
    Art 17(3)(b) — processing required by EU or Member State law.

    Evidence required:
      legal_provision_cited: str | None — specific legal provision citation
      is_eu_or_national_law: bool — law is EU or national law
    """

    ground = RefusalGround.LEGAL_OBLIGATION

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        legal_provision = evidence.get("legal_provision_cited")
        is_eu_or_national = evidence.get("is_eu_or_national_law", False)

        supporting_evidence: list[str] = []

        if legal_provision:
            supporting_evidence.append(f"Legal provision cited: {legal_provision}")
        if is_eu_or_national:
            supporting_evidence.append("Law is EU or national legislation")

        if not legal_provision:
            return (
                False,
                "Legal obligation ground does not apply: no specific legal provision cited",
                supporting_evidence,
            )

        if not is_eu_or_national:
            return (
                False,
                "Legal obligation ground does not apply: cited law is not EU or national law",
                supporting_evidence,
            )

        return (
            True,
            f"Legal obligation ground applies: processing required by {legal_provision}",
            supporting_evidence,
        )


# ---------------------------------------------------------------------------
# Ground 3: Public interest (Art 17(3)(c))
# ---------------------------------------------------------------------------

class PublicInterestEvaluator(RefusalGroundEvaluator):
    """
    Art 17(3)(c) — processing necessary for performance of official authority.

    Evidence required:
      official_authority_designation: str | None — designation as official authority
      legal_basis: str | None — legal basis for official authority
    """

    ground = RefusalGround.PUBLIC_INTEREST

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        authority = evidence.get("official_authority_designation")
        legal_basis = evidence.get("legal_basis")

        supporting_evidence: list[str] = []

        if authority:
            supporting_evidence.append(f"Official authority designation: {authority}")
        if legal_basis:
            supporting_evidence.append(f"Legal basis: {legal_basis}")

        if not authority:
            return (
                False,
                "Public interest ground does not apply: no official authority designation provided",
                supporting_evidence,
            )

        if not legal_basis:
            return (
                False,
                "Public interest ground does not apply: no legal basis for official authority provided",
                supporting_evidence,
            )

        return (
            True,
            f"Public interest ground applies: {authority} with legal basis {legal_basis}",
            supporting_evidence,
        )


# ---------------------------------------------------------------------------
# Ground 4: Public health (Art 17(3)(d))
# ---------------------------------------------------------------------------

class PublicHealthEvaluator(RefusalGroundEvaluator):
    """
    Art 17(3)(d) — processing necessary for public health purposes.

    Evidence required:
      public_health_authority_mandate: str | None — mandate from public health authority
      public_interest_test: str | None — public interest test result
    """

    ground = RefusalGround.PUBLIC_HEALTH

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        mandate = evidence.get("public_health_authority_mandate")
        interest_test = evidence.get("public_interest_test")

        supporting_evidence: list[str] = []

        if mandate:
            supporting_evidence.append(f"Public health authority mandate: {mandate}")
        if interest_test:
            supporting_evidence.append(f"Public interest test: {interest_test}")

        if not mandate:
            return (
                False,
                "Public health ground does not apply: no public health authority mandate provided",
                supporting_evidence,
            )

        if not interest_test:
            return (
                False,
                "Public health ground does not apply: public interest test not satisfied",
                supporting_evidence,
            )

        return (
            True,
            f"Public health ground applies: {mandate} with public interest test ({interest_test})",
            supporting_evidence,
        )


# ---------------------------------------------------------------------------
# Ground 5: Archiving/research/statistics (Art 17(3)(e))
# ---------------------------------------------------------------------------

class ArchivingResearchEvaluator(RefusalGroundEvaluator):
    """
    Art 17(3)(e) — processing for archiving, research, or statistics in public interest.

    Evidence required:
      research_institution_status: str | None — research institution designation
      public_interest_test: str | None — public interest test result
    """

    ground = RefusalGround.ARCHIVING_RESEARCH

    def _evaluate_specific(self, evidence: dict) -> tuple[bool, str, list[str]]:
        institution = evidence.get("research_institution_status")
        interest_test = evidence.get("public_interest_test")

        supporting_evidence: list[str] = []

        if institution:
            supporting_evidence.append(f"Research institution status: {institution}")
        if interest_test:
            supporting_evidence.append(f"Public interest test: {interest_test}")

        if not institution:
            return (
                False,
                "Archiving/research/statistics ground does not apply: no research institution status provided",
                supporting_evidence,
            )

        if not interest_test:
            return (
                False,
                "Archiving/research/statistics ground does not apply: public interest test not satisfied",
                supporting_evidence,
            )

        return (
            True,
            f"Archiving/research/statistics ground applies: {institution} with public interest test ({interest_test})",
            supporting_evidence,
        )


# ---------------------------------------------------------------------------
# All-grounds evaluator
# ---------------------------------------------------------------------------

ALL_GROUND_EVALUATORS: dict[RefusalGround, RefusalGroundEvaluator] = {
    RefusalGround.FREEDOM_OF_EXPRESSION: FreedomOfExpressionEvaluator(),
    RefusalGround.LEGAL_OBLIGATION: LegalObligationEvaluator(),
    RefusalGround.PUBLIC_INTEREST: PublicInterestEvaluator(),
    RefusalGround.PUBLIC_HEALTH: PublicHealthEvaluator(),
    RefusalGround.ARCHIVING_RESEARCH: ArchivingResearchEvaluator(),
}


def evaluate_all_grounds(evidence_per_ground: dict[RefusalGround, dict]) -> dict[RefusalGround, GroundEvaluationResult]:
    """
    Evaluate all five refusal grounds against provided evidence.

    Parameters
    ----------
    evidence_per_ground:
        Dict mapping each RefusalGround to its evidence dict.

    Returns
    -------
    dict mapping each RefusalGround to its GroundEvaluationResult.
    """
    results: dict[RefusalGround, GroundEvaluationResult] = {}
    for ground, evaluator in ALL_GROUND_EVALUATORS.items():
        evidence = evidence_per_ground.get(ground, {})
        results[ground] = evaluator.evaluate(evidence)
    return results
