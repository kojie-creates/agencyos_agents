"""
GDPR Art 5 Domain Completion Engine — WQ-UNI-365.

Subclass of EVFDomainCompletionEngine for Art 5 EVF domains.

Maps Art 5 principles to EVF v2 10-domain taxonomy:
  Lawfulness           -> legal_and_liability_exposure
  Purpose Limitation   -> execution_boundary_ownership
  Data Minimisation    -> system_complexity
  Storage Limitation   -> drift_and_continuous_validity
  Accuracy             -> evidence_quality
  Integrity           -> adversarial_robustness
  Accountability       -> gate_integrity_under_pressure

For each domain, assesses whether all required principle fields are
present and valid before marking the domain complete.

This mirrors the EVFDomainCompletionEngine from WQ-UNI-124 but is scoped
to Art5PrinciplesSchema domains.

Depends on: WQ-UNI-124 (runtime/evf/domain_completion.py)
"""

from __future__ import annotations

from typing import Any

from src.protocols.runtime.evf.schema import EVFDomain
from src.protocols.runtime.evf.domain_completion import DomainCompletion, EVFDomainCompletionEngine
from src.protocols.runtime.compliance.gdpr.art5.schema import Art5PrinciplesSchema


class Art5DomainCompletionEngine(EVFDomainCompletionEngine):
    """
    Domain completion assessor for Art 5 EVF schema.

    Art 5 maps 7 principles to 6 EVF domains (storage_limitation and
    accountability share domain coverage through separate field sets).
    """

    # Art 5 principle -> EVF domain mapping
    PRINCIPLE_TO_DOMAINS: dict[str, list[EVFDomain]] = {
        "lawfulness":          [EVFDomain.legal_and_liability_exposure],
        "purpose_limitation":  [EVFDomain.execution_boundary_ownership],
        "data_minimisation":   [EVFDomain.system_complexity],
        "storage_limitation":  [EVFDomain.drift_and_continuous_validity],
        "accuracy":            [EVFDomain.evidence_quality],
        "integrity":           [EVFDomain.adversarial_robustness],
        "accountability":     [EVFDomain.gate_integrity_under_pressure],
    }

    def assess_art5_principle(
        self,
        principle_id: str,
        principle_results: dict,
    ) -> DomainCompletion | None:
        """
        Assess domain completion for a single Art 5 principle.

        Parameters
        ----------
        principle_id:
            One of the 7 Art 5 principle IDs.
        principle_results:
            dict mapping principle_id -> PrincipleResult, extracted from
            Art5AssessmentResult.attestation.principle_results.

        Returns
        -------
        DomainCompletion or None if the principle is not mapped.
        """
        domains = self.PRINCIPLE_TO_DOMAINS.get(principle_id)
        if not domains:
            return None

        # For Art 5, each principle maps to one primary domain
        domain = domains[0]
        return self.assess_domain_for_art5(domain, principle_results)

    def assess_domain_for_art5(
        self,
        domain: EVFDomain,
        principle_results: dict,
    ) -> DomainCompletion:
        """
        Assess completion for a domain using Art 5 principle results.

        A domain is complete when its corresponding principle has PASSED
        (or is INCONCLUSIVE, which does not fail the composite).
        A domain is NOT complete when the principle FAILED.

        This replaces the field-presence heuristic used by the base
        EVFDomainCompletionEngine — Art 5 domain completion is determined
        by the principle validator outcome, not by raw field presence.
        """
        # Reverse-map: domain -> principle_id
        principle_id = None
        for pid, domains in self.PRINCIPLE_TO_DOMAINS.items():
            if domain in domains:
                principle_id = pid
                break

        if principle_id is None:
            # Unmapped domain — treat as complete (trivially satisfied)
            return DomainCompletion(
                domain=domain,
                required_fields=1,
                completed_fields=1,
                completion_pct=100.0,
                complete=True,
            )

        result = principle_results.get(principle_id)
        if result is None:
            # No result means incomplete
            return DomainCompletion(
                domain=domain,
                required_fields=1,
                completed_fields=0,
                completion_pct=0.0,
                complete=False,
            )

        # PASSED or INCONCLUSIVE both count as domain complete for Art 5
        # FAILED means the domain is not complete
        passed = result.status.value in ("passed", "inconclusive")
        completed = 1 if passed else 0

        return DomainCompletion(
            domain=domain,
            required_fields=1,
            completed_fields=completed,
            completion_pct=100.0 if passed else 0.0,
            complete=passed,
        )

    def assess_all_art5(
        self,
        principle_results: dict,
    ) -> list[DomainCompletion]:
        """
        Assess completion for all Art 5 principle domains.

        Returns one DomainCompletion per mapped principle (7 total).

        Parameters
        ----------
        principle_results:
            dict mapping principle_id -> PrincipleResult, extracted from
            Art5AssessmentResult.attestation.principle_results.
        """
        completions = []
        for principle_id in self.PRINCIPLE_TO_DOMAINS:
            completion = self.assess_art5_principle(principle_id, principle_results)
            if completion is not None:
                completions.append(completion)
        return completions