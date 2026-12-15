"""
Pre-Dispatch EVF Gate — Brief input shape (WQ-UNI-295.2 §1.3).

A ``Brief`` is the unit submitted to ``evaluate_brief``. Section / term
predicates read ``markdown_text``; field / numeric predicates read
``structured_fields``. Attestation fields are **not** parsed out of
``markdown_text``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Literal

Role = Literal["product_steward", "architect"]


@dataclass(frozen=True)
class Brief:
    """Immutable dispatch-time brief submitted to the gate."""

    brief_id: str
    ticket_id: str
    authored_by_role: Role
    authored_at: str
    markdown_text: str
    structured_fields: Dict[str, Any] = field(default_factory=dict)
