"""AnnexIVRenderer — deployer-summarised EU AI Act Annex IV PDF (WQ-UNI-505).

Inherits MatrixRendererBase. Consumes EVFResult, produces technical
documentation table from the deployer perspective. DocType: ANNEX_IV.

Architect Decision (resolved within ticket)
-------------------------------------------
Per WQ-UNI-500 architect design, sibling renderers inherit MatrixRendererBase.
Annex IV is a table-structured document — base class fit confirmed.
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

# Domain-to-article mapping: deployer-summarised technical documentation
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


class AnnexIVRenderer(MatrixRendererBase):
    """Annex IV technical documentation renderer (deployer perspective).

    Maps EVF domain results to technical documentation table rows,
    sorted by article_ref then system_index.
    """

    DOC_TYPE = DocType.ANNEX_IV

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Map EVFResult domain_results to MatrixRow entries.

        Each DomainResult question becomes a row with deployer-summarised
        perspective on technical documentation obligations.
        """
        rows: list[MatrixRow] = []

        for dr in result.domain_results:
            article_ref = _DOMAIN_ARTICLE_MAP.get(
                dr.domain_key, f"Annex IV §{dr.domain_id}"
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
