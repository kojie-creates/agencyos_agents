"""ACRRenderer — Algorithmic Compliance Report PDF (WQ-UNI-509).

Inherits MatrixRendererBase. Consumes EVFResult v2.1, produces an
algorithmic compliance report for regulatory filing. DocType: ACR.

Article namespace ``"ACR §<n>"`` differentiates this renderer from
Matrix (auditor obligation map) and Annex IV (deployer technical doc).
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

# Domain-to-article mapping: algorithmic compliance / regulatory filing namespace.
_DOMAIN_ARTICLE_MAP: dict[str, str] = {
    "execution_boundary_ownership": "ACR §1",
    "incentive_alignment": "ACR §2",
    "adoption_pathway": "ACR §3",
    "system_complexity": "ACR §4",
    "evidence_quality": "ACR §5",
    "adversarial_robustness": "ACR §6",
    "drift_and_continuous_validity": "ACR §7",
    "gate_integrity_under_pressure": "ACR §8",
    "legal_and_liability_exposure": "ACR §9",
    "navigation_architecture": "ACR §10",
    "tdg": "ACR §11",
    "tdo": "ACR §12",
    "lca": "ACR §13",
    "pdt": "ACR §14",
    "trc": "ACR §15",
    "ail": "ACR §16",
    "fria": "ACR §17",
}


class ACRRenderer(MatrixRendererBase):
    """Algorithmic Compliance Report renderer.

    Maps EVF domain results to algorithmic compliance table rows
    using the ``"ACR §N"`` article namespace.
    """

    DOC_TYPE = DocType.ACR

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Map EVFResult domain_results to MatrixRow entries.

        Each DomainResult question becomes a row. Unknown domain keys
        fall back to ``f"ACR §{dr.domain_id}"``.
        """
        rows: list[MatrixRow] = []

        for dr in result.domain_results:
            article_ref = _DOMAIN_ARTICLE_MAP.get(
                dr.domain_key, f"ACR §{dr.domain_id}"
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


__all__ = ["ACRRenderer"]
