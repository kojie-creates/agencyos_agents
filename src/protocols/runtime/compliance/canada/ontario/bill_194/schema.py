"""
Ontario Bill 194 — Applicability Context Schema.

WQ-UNI-2968
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OntarioApplicabilityContext:
    """
    Applicability context for Ontario Bill 194 evaluation.

    Fields:
        institution_type — "fippa_institution" | "municipality" | "school_board" | "cas"
        jurisdiction     — always "CA-ON"
        framework_id     — always "BILL_194"
    """

    institution_type: str  # "fippa_institution" | "municipality" | "school_board" | "cas"
    jurisdiction: str = "CA-ON"
    framework_id: str = "BILL_194"
