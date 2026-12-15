"""
WQ-UNI-454 — UK DUAA Section 80 Safeguards (Art 22C).

Implements the four mandatory safeguards under Article 22C for automated
decision-making within scope of the DUAA framework.

References:
    - Art 22C(1)(a): right to information about the decision
    - Art 22C(1)(b): right to make representations
    - Art 22C(1)(c): right to human intervention
    - Art 22C(1)(d): right to contest the decision
"""

from __future__ import annotations

from typing import Union

from src.protocols.runtime.compliance.gdpr.art13.engine import (
    Art13TransparencyPackage,
    Art13Record,
    Art13Element,
)
from src.protocols.runtime.compliance.gdpr.art14.engine import (
    Art14TransparencyPackage,
    Art14Record,
    Art14Element,
)
from src.protocols.runtime.compliance.uk.duaa.schema import (
    SafeguardAssessment,
    SafeguardStatus,
    SafeguardType,
)

NoticeReference = Union[Art13TransparencyPackage, Art14TransparencyPackage, None]


def assess_safeguards(
    *,
    information_provided: bool = False,
    representations_enabled: bool = False,
    human_intervention_available: bool = False,
    contest_mechanism_enabled: bool = False,
    information_details: str = "",
    representations_details: str = "",
    human_intervention_details: str = "",
    contest_details: str = "",
    notice_reference: NoticeReference = None,
) -> tuple[SafeguardAssessment, ...]:
    """
    Assess all four mandatory Art 22C safeguards.

    Each safeguard is evaluated independently. The caller provides whether each
    safeguard is implemented and optional supporting details.

    Args:
        information_provided: Whether information about the decision is provided.
        representations_enabled: Whether data subjects can make representations.
        human_intervention_available: Whether human intervention is available.
        contest_mechanism_enabled: Whether a contest mechanism is in place.
        information_details: Details of the information provision.
        representations_details: Details of the representations process.
        human_intervention_details: Details of the human intervention process.
        contest_details: Details of the contest mechanism.
        notice_reference: Optional Art13TransparencyPackage or Art14TransparencyPackage
            to cross-reference for Art 22C(1)(a) information assessment. When provided,
            the information safeguard is resolved from notice content rather than the
            information_provided boolean.

    Returns:
        Tuple of four SafeguardAssessment records, one per safeguard type.
    """
    return (
        _assess_information_from_notice(notice_reference, information_details)
        if notice_reference is not None
        else _assess_single(
            SafeguardType.information,
            information_provided,
            information_details,
            "Right to information about the decision (Art 22C(1)(a))",
        ),
        _assess_single(
            SafeguardType.representations,
            representations_enabled,
            representations_details,
            "Right to make representations (Art 22C(1)(b))",
        ),
        _assess_single(
            SafeguardType.human_intervention,
            human_intervention_available,
            human_intervention_details,
            "Right to human intervention (Art 22C(1)(c))",
        ),
        _assess_single(
            SafeguardType.contest,
            contest_mechanism_enabled,
            contest_details,
            "Right to contest the decision (Art 22C(1)(d))",
        ),
    )


def check_safeguards_complete(
    assessments: tuple[SafeguardAssessment, ...],
) -> bool:
    """
    Check that all mandatory safeguards are implemented.

    Returns:
        True if every safeguard has status 'implemented'.
    """
    if not assessments:
        return False
    return all(a.status == SafeguardStatus.implemented for a in assessments)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _assess_single(
    safeguard_type: SafeguardType,
    implemented: bool,
    details: str,
    default_description: str,
) -> SafeguardAssessment:
    """Assess a single safeguard and return a SafeguardAssessment record."""
    if implemented:
        status = SafeguardStatus.implemented
    elif details:
        status = SafeguardStatus.partial
    else:
        status = SafeguardStatus.missing

    description = details or default_description
    return SafeguardAssessment(
        safeguard_type=safeguard_type,
        status=status,
        details=description,
    )


# ---------------------------------------------------------------------------
# Art 22C indicator detection helpers
# ---------------------------------------------------------------------------

_ART22C_INDICATORS = {
    "significance": ["significance", "significant", "impact on", "affects the"],
    "logic": ["logic", "reasoning", "how the decision", "decision process", "algorithm"],
    "envisaged_consequences": ["consequences", "envisaged", "outcome", "result for", "may affect"],
}


def _detect_art22c_indicators(description: str) -> dict[str, bool]:
    """
    Check whether each Art 22C sub-element indicator is present in the description.

    Returns a dict mapping sub-element names to booleans. A sub-element is
    considered present if any of its indicator terms appear (case-insensitive
    substring match).
    """
    desc_lower = description.lower()
    return {
        name: any(term.lower() in desc_lower for term in terms)
        for name, terms in _ART22C_INDICATORS.items()
    }


def _art22c_all_present(indicators: dict[str, bool]) -> bool:
    """Return True if all three Art 22C sub-elements are indicated."""
    return all(indicators.values())


def _art22c_missing_names(indicators: dict[str, bool]) -> str:
    """Return a comma-joined string of missing sub-element names."""
    missing = [name for name, present in indicators.items() if not present]
    return ", ".join(missing)


def _find_adm_record(
    notice: Art13TransparencyPackage | Art14TransparencyPackage,
) -> Art13Record | Art14Record | None:
    """
    Find the AUTOMATED_DECISION_MAKING record in a transparency package.

    Handles both Art13 and Art14 packages by iterating records directly
    and matching on element name string.
    """
    for record in notice.records:
        if record.element.value == "automated_decision_making":
            return record
    return None


def _assess_information_from_notice(
    notice: Art13TransparencyPackage | Art14TransparencyPackage,
    details: str,
) -> SafeguardAssessment:
    """
    Assess the information safeguard by cross-referencing a transparency notice.

    Resolves the ADM element from the notice package. When ADM is provided,
    checks for Art 22C-specific sub-element indicators (significance, logic,
    envisaged consequences) in the record description.
    """
    adm_record = _find_adm_record(notice)

    if adm_record is None or not adm_record.provided:
        return SafeguardAssessment(
            safeguard_type=SafeguardType.information,
            status=SafeguardStatus.missing,
            details=details or "No automated decision-making information in transparency notice",
        )

    art22c_indicators = _detect_art22c_indicators(adm_record.description)

    if _art22c_all_present(art22c_indicators):
        return SafeguardAssessment(
            safeguard_type=SafeguardType.information,
            status=SafeguardStatus.implemented,
            details=details or adm_record.description,
            evidence_ref=f"notice:{notice.system_id}:adm_provided:art22c_complete",
        )
    else:
        missing = _art22c_missing_names(art22c_indicators)
        return SafeguardAssessment(
            safeguard_type=SafeguardType.information,
            status=SafeguardStatus.partial,
            details=details or f"ADM element provided but Art 22C sub-elements missing: {missing}",
            evidence_ref=f"notice:{notice.system_id}:adm_provided:art22c_partial",
        )
