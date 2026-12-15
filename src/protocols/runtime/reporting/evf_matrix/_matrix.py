"""MatrixRenderer — concrete EVF matrix renderer (WQ-UNI-500).

Consumes EVFResult, produces auditor-facing PDF with article-obligation
table sorted by article then system_index.
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

# Domain-to-article mapping: domain_key -> article_ref stub
_DOMAIN_ARTICLE_MAP: dict[str, str] = {
    "execution_boundary_ownership": "Art. 9",
    "incentive_alignment": "Art. 10",
    "adoption_pathway": "Art. 11",
    "system_complexity": "Art. 12",
    "evidence_quality": "Art. 13",
    "adversarial_robustness": "Art. 14",
    "drift_and_continuous_validity": "Art. 15",
    "gate_integrity_under_pressure": "Art. 16",
    "legal_and_liability_exposure": "Art. 17",
    "navigation_architecture": "Art. 18",
    "tdg": "Art. 19",
    "tdo": "Art. 20",
    "lca": "Art. 21",
    "pdt": "Art. 22",
    "trc": "Art. 23",
    "ail": "Art. 24",
    "fria": "Art. 25",
}


class MatrixRenderer(MatrixRendererBase):
    """EVF Matrix renderer — auditor-facing obligation table PDF.

    Maps each DomainResult in EVFResult to matrix rows. Table sorted
    by article_ref then system_index. Produces PDF via chrome module.
    """

    DOC_TYPE = DocType.MATRIX

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Map EVFResult domain_results -> MatrixRow entries.

        Each DomainResult question becomes a row. Risk signal maps
        to status. Evidence ref is truncated answer text.
        """
        rows: list[MatrixRow] = []

        for dr in result.domain_results:
            article_ref = _DOMAIN_ARTICLE_MAP.get(
                dr.domain_key, f"Art. {dr.domain_id}"
            )

            # Build one row per answered question
            for q_id, answer in dr.question_answers.items():
                rows.append(
                    MatrixRow(
                        article_ref=article_ref,
                        article_title=dr.domain_label,
                        system_index=0,  # org-wide; per-system handled by inheritors
                        obligation=q_id,
                        status=dr.risk_signal.value,
                        evidence_ref=answer[:80] if answer else "",
                    )
                )

        return tuple(rows)
