"""MatrixRendererBase — abstract base for all matrix-family PDF renderers.

Subclasses override _build_table_data() to convert domain-specific
EVFResult data into sorted MatrixRow tuples. Base handles sorting
(article_ref, then system_index), HTML assembly, and build_pdf pipeline.

Usage::

    class MyRenderer(MatrixRendererBase):
        DOC_TYPE = DocType.ANNEX_IV

        def _build_table_data(self, result):
            ...
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from html import escape
from typing import ClassVar

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import ChromeContext, DocType, build_pdf
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow


def _natural_sort_key(article_ref: str) -> str:
    """Zero-pad embedded digits for natural sort (Art. 9 < Art. 10)."""
    def _pad(m: re.Match) -> str:
        return f"{int(m.group()):04d}"
    return re.sub(r"\d+", _pad, article_ref)


class MatrixRendererBase(ABC):
    """Abstract base for matrix-family PDF renderers.

    ClassVars
    ---------
    DOC_TYPE:
        DocType enum member identifying this document family.

    Subclasses must implement _build_table_data().
    """

    DOC_TYPE: ClassVar[DocType] = DocType.MATRIX

    _COLUMNS: tuple[str, ...] = (
        "Article",
        "Obligation",
        "Status",
        "Evidence Reference",
    )

    # ------------------------------------------------------------------
    # Subclass contract
    # ------------------------------------------------------------------

    @abstractmethod
    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        """Convert EVFResult to sorted MatrixRow tuples.

        Each DomainResult becomes one or more rows based on
        its question_answers. Risk signal maps to status.
        """
        ...

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def render(self, result: EVFResult, context: ChromeContext) -> bytes:
        """Build HTML table, assemble with chrome partials, render PDF.

        Parameters
        ----------
        result:
            EVF computation result containing domain_results.
        context:
            ChromeContext with metadata (title, practitioner, etc.).

        Returns
        -------
        Raw PDF bytes from configured backend.
        """
        rows = self._build_table_data(result)
        sorted_rows = self._sort_rows(rows)
        table_html = self._assemble_table_html(sorted_rows)
        return build_pdf(context, body_html=table_html)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _sort_rows(rows: tuple[MatrixRow, ...]) -> tuple[MatrixRow, ...]:
        """Sort rows by article_ref (natural) then system_index."""
        return tuple(
            sorted(
                rows,
                key=lambda r: (_natural_sort_key(r.article_ref), r.system_index),
            )
        )

    def _assemble_table_html(self, rows: tuple[MatrixRow, ...]) -> str:
        """Build HTML table string from sorted rows."""
        if not rows:
            return "<p>No matrix data available.</p>"

        parts: list[str] = ['<table class="matrix-table">']

        # Header
        parts.append("<thead><tr>")
        for col in self._COLUMNS:
            parts.append(f"<th>{escape(col)}</th>")
        parts.append("</tr></thead>")

        # Body
        parts.append("<tbody>")
        for row in rows:
            parts.append("<tr>")
            parts.append(f"<td>{escape(row.article_ref)}</td>")
            parts.append(f"<td>{escape(row.obligation)}</td>")
            parts.append(f"<td>{escape(row.status)}</td>")
            parts.append(f"<td>{escape(row.evidence_ref)}</td>")
            parts.append("</tr>")
        parts.append("</tbody>")

        parts.append("</table>")
        return "\n".join(parts)
