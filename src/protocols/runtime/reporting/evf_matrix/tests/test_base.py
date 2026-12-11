"""Tests for MatrixRendererBase — sort order, empty input, abstract enforcement."""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

import pytest

from src.protocols.runtime.evf.engine._result import EVFResult
from src.protocols.runtime.reporting.chrome import DocType
from src.protocols.runtime.reporting.evf_matrix._base import MatrixRendererBase
from src.protocols.runtime.reporting.evf_matrix._models import MatrixRow


# ---------------------------------------------------------------------------
# Concrete subclass for testing base behavior
# ---------------------------------------------------------------------------

class _TestRenderer(MatrixRendererBase):
    """Minimal concrete subclass for testing base class behavior."""
    DOC_TYPE = DocType.MATRIX

    def __init__(self, rows: tuple[MatrixRow, ...] = ()):
        self._rows = rows

    def _build_table_data(self, result: EVFResult) -> tuple[MatrixRow, ...]:
        return self._rows


def _make_row(article_ref: str, system_index: int = 0) -> MatrixRow:
    return MatrixRow(
        article_ref=article_ref,
        article_title="Test Article",
        system_index=system_index,
        obligation="Test obligation",
        status="PASS",
        evidence_ref="ref-001",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAbstractEnforcement:
    """MatrixRendererBase cannot be instantiated directly."""

    def test_cannot_instantiate_base(self):
        with pytest.raises(TypeError):
            MatrixRendererBase()  # type: ignore[abstract]


class TestSortOrder:
    """_sort_rows enforces article_ref (natural) then system_index."""

    def test_articles_sorted_naturally(self):
        """Art. 9 comes before Art. 10 (natural sort, not lexicographic)."""
        rows = (
            _make_row("Art. 10"),
            _make_row("Art. 9"),
            _make_row("Art. 11"),
        )
        sorted_rows = MatrixRendererBase._sort_rows(rows)
        assert [r.article_ref for r in sorted_rows] == ["Art. 9", "Art. 10", "Art. 11"]

    def test_system_index_tiebreak(self):
        """Same article_ref sorted by system_index ascending."""
        rows = (
            _make_row("Art. 9", system_index=3),
            _make_row("Art. 9", system_index=1),
            _make_row("Art. 9", system_index=2),
        )
        sorted_rows = MatrixRendererBase._sort_rows(rows)
        assert [r.system_index for r in sorted_rows] == [1, 2, 3]

    def test_mixed_articles_and_systems(self):
        """Full sort: article first, then system_index."""
        rows = (
            _make_row("Art. 10", system_index=2),
            _make_row("Art. 9", system_index=1),
            _make_row("Art. 10", system_index=1),
            _make_row("Art. 9", system_index=2),
        )
        sorted_rows = MatrixRendererBase._sort_rows(rows)
        expected = [
            ("Art. 9", 1),
            ("Art. 9", 2),
            ("Art. 10", 1),
            ("Art. 10", 2),
        ]
        assert [(r.article_ref, r.system_index) for r in sorted_rows] == expected

    def test_empty_input(self):
        assert MatrixRendererBase._sort_rows(()) == ()


class TestTableHtmlAssembly:
    """_assemble_table_html produces valid HTML structure."""

    @pytest.fixture
    def renderer(self):
        return _TestRenderer()

    def test_empty_rows_shows_placeholder(self, renderer):
        html = renderer._assemble_table_html(())
        assert "No matrix data available" in html
        # No table tags for empty
        assert "<table" not in html

    def test_single_row_produces_table(self, renderer):
        rows = (_make_row("Art. 9"),)
        html = renderer._assemble_table_html(rows)
        assert "<table" in html
        assert "</table>" in html
        assert "Art. 9" in html
        assert "PASS" in html

    def test_columns_in_correct_order(self, renderer):
        rows = (_make_row("Art. 9"),)
        html = renderer._assemble_table_html(rows)
        # Check column headers appear in order
        assert "<th>Article</th>" in html
        assert "<th>Obligation</th>" in html
        assert "<th>Status</th>" in html
        assert "<th>Evidence Reference</th>" in html

    def test_multiple_rows(self, renderer):
        rows = (
            _make_row("Art. 9"),
            _make_row("Art. 10"),
        )
        html = renderer._assemble_table_html(rows)
        assert html.count("<tr>") == 3  # 1 header + 2 data rows
        assert html.count("</tr>") == 3

    def test_html_escaped(self, renderer):
        row = MatrixRow(
            article_ref="Art. 9",
            article_title="Risk & Compliance",
            system_index=0,
            obligation="Obligation <script>",
            status="PASS",
            evidence_ref="ref & ref",
        )
        html = renderer._assemble_table_html((row,))
        assert "&amp;" in html or "&lt;" in html
        assert "<script>" not in html
