"""Matrix renderer data models — WQ-UNI-500."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MatrixRow:
    """Single row in article-obligation table.

    article_ref:    Article reference (e.g. "Art. 9").
    article_title:  Human-readable article title.
    system_index:   1-based system index (0 for org-wide).
    obligation:     Obligation description or question ID.
    status:         Compliance status string.
    evidence_ref:   Reference to supporting evidence.
    """
    article_ref: str
    article_title: str
    system_index: int
    obligation: str
    status: str
    evidence_ref: str


@dataclass(frozen=True)
class TableSpec:
    """Describes structure of matrix table.

    title:    Table caption / heading.
    columns:  Column header labels in display order.
    rows:     Data rows sorted by article then system_index.
    """
    title: str
    columns: tuple[str, ...]
    rows: tuple[MatrixRow, ...]
