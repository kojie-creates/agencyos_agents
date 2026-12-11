"""SOC2Renderer — SOC 2 Trust Service Criteria mapping PDF (WQ-UNI-508).

Inherits MatrixRendererBase. Consumes EVFResult, produces SOC 2 controls
mapping table. DocType: SOC2.

Architect Decision (resolved within ticket)
-------------------------------------------
Per WQ-UNI-508 architect design, sibling renderer pattern (mirrors
runtime/reporting/annex_iv/). Maps EVF domain_key to TSC criterion in
article_ref slot of MatrixRow. Backend dispatch (pdfshift / gotenberg)
is inherited transparently from chrome.build_pdf.
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

# Domain-to-TSC criterion mapping (renderer-local; intentionally simpler
# than the bidirectional map in runtime/compliance/invariant/soc2_tsc_mapper.py)
_DOMAIN_TSC_MAP: dict[str, str] = {
    "execution_boundary_ownership": "CC1.1",
    "incentive_alignment": "CC1.2",
    "adoption_pathway": "CC2.1",
    "system_complexity": "CC3.1",
    "evidence_quality": "CC4.1",
    "adversarial_robustness": "CC7.1",
    "drift_and_continuous_validity": "CC7.2",
    "gate_integrity_under_pressure": "CC6.1",
    "legal_and_liability_exposure": "CC2.2",
    "navigation_architecture": "CC5.1",
    "tdg": "PI1.1",
    "tdo": "PI1.2",
    "lca": "A1.1",
    "pdt": "PI1.3",
    "trc": "C1.1",
    "ail": "C1.2",
    "fria": "P1.1",
}


class SOC2Renderer(MatrixRendererBase):
    """SOC 2 Trust Service Criteria mapping renderer.

    Maps EVF domain results to TSC criterion table rows, sorted by
    article_ref (TSC criterion) then system_index.
    """

    DOC_TYPE = DocType.SOC2

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Map EVFResult domain_results to MatrixRow entries.

        Each DomainResult question becomes a row whose article_ref is the
        mapped TSC criterion (e.g. "CC6.1"). Unknown domain_key falls
        back to f"TSC-{dr.domain_id}".
        """
        rows: list[MatrixRow] = []

        for dr in result.domain_results:
            article_ref = _DOMAIN_TSC_MAP.get(
                dr.domain_key, f"TSC-{dr.domain_id}"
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
