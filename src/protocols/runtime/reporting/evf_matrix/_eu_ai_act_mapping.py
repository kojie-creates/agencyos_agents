"""EuAiActMappingRenderer — EU AI Act article coverage renderer (WQ-UNI-506).

Sibling of MatrixRenderer. Produces a single auditor-facing reference document
showing which EU AI Act articles are covered by EVF v2.1 domains, plus
organisational obligations per article. Articles in the static registry that
have no domain match emit a "NOT_MAPPED" row (honest gap surfacing).
"""
from __future__ import annotations

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._eu_ai_act_articles import EU_AI_ACT_ARTICLES
from src.protocols.runtime.reporting.evf_matrix._matrix import _DOMAIN_ARTICLE_MAP
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow

_NOT_MAPPED_STATUS = "NOT_MAPPED"


class EuAiActMappingRenderer(MatrixRendererBase):
    """EU AI Act article mapping renderer.

    For each registry article, emits one MatrixRow per EVF domain that maps to
    it (status = RiskSignal.value), or a single NOT_MAPPED row when no domain
    matches.
    """

    DOC_TYPE = DocType.EU_AI_ACT_MAPPING

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        rows: list[MatrixRow] = []

        for article_ref, (article_title, obligation) in EU_AI_ACT_ARTICLES.items():
            matches = [
                dr
                for dr in result.domain_results
                if _DOMAIN_ARTICLE_MAP.get(dr.domain_key, f"Art. {dr.domain_id}")
                == article_ref
            ]

            if matches:
                for dr in matches:
                    rows.append(
                        MatrixRow(
                            article_ref=article_ref,
                            article_title=article_title,
                            system_index=0,
                            obligation=obligation,
                            status=dr.risk_signal.value,
                            evidence_ref=dr.domain_key,
                        )
                    )
            else:
                rows.append(
                    MatrixRow(
                        article_ref=article_ref,
                        article_title=article_title,
                        system_index=0,
                        obligation=obligation,
                        status=_NOT_MAPPED_STATUS,
                        evidence_ref="",
                    )
                )

        return tuple(rows)
