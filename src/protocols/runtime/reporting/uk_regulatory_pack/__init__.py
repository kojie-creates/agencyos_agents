"""UkRegulatoryPackRenderer — UK regulatory pack PDF (WQ-UNI-507).

Inherits MatrixRendererBase. Consumes EVFResult, produces a UK
regulatory pack table (SMCR / FCA / PRA / UK GDPR / ICO clauses).
DocType: UK_REGULATORY_PACK.

Architect Decision (resolved within ticket)
-------------------------------------------
Per WQ-UNI-507 architect design, sibling renderer to AnnexIVRenderer
under the matrix base. Clause map is the structural contract.
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

# Domain-to-UK-regulatory-clause mapping.
_UK_DOMAIN_CLAUSE_MAP: dict[str, str] = {
    "execution_boundary_ownership": "SMCR SMF 1",
    "incentive_alignment": "FCA SYSC 4",
    "adoption_pathway": "FCA SYSC 6",
    "system_complexity": "FCA SYSC 7",
    "evidence_quality": "FCA SYSC 9",
    "adversarial_robustness": "PRA SS1/23",
    "drift_and_continuous_validity": "PRA SS1/23 §4",
    "gate_integrity_under_pressure": "FCA SYSC 10",
    "legal_and_liability_exposure": "FCA PRIN 1",
    "navigation_architecture": "FCA SYSC 3",
    "tdg": "UK GDPR Art 5",
    "tdo": "UK GDPR Art 24",
    "lca": "UK GDPR Art 25",
    "pdt": "UK GDPR Art 30",
    "trc": "UK GDPR Art 32",
    "ail": "UK GDPR Art 22",
    "fria": "ICO AI Risk Toolkit",
}


class UkRegulatoryPackRenderer(MatrixRendererBase):
    """UK regulatory pack renderer.

    Maps EVF domain results to UK regulatory clause table rows
    (SMCR / FCA / PRA / UK GDPR / ICO).
    """

    DOC_TYPE = DocType.UK_REGULATORY_PACK

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Map EVFResult domain_results to MatrixRow entries."""
        rows: list[MatrixRow] = []

        for dr in result.domain_results:
            article_ref = _UK_DOMAIN_CLAUSE_MAP.get(
                dr.domain_key, f"UK §{dr.domain_id}"
            )

            for q_id, answer in dr.question_answers.items():
                rows.append(
                    MatrixRow(
                        article_ref=article_ref,
                        article_title=dr.domain_label,
                        system_index=0,
                        obligation=q_id,
                        status=dr.risk_signal.value,
                        evidence_ref=answer[:80] if answer else "",
                    )
                )

        return tuple(rows)


__all__ = ["UkRegulatoryPackRenderer"]
