"""Dimension + FlipDirection taxonomies for counterfactual review (WQ-UNI-3292).

REQ 3292-R1: ``Dimension`` is a 6-member str enum in declaration order.
REQ 3292-R2: ``FlipDirection`` is a 4-member str enum.
"""
from __future__ import annotations

from enum import Enum


class Dimension(str, Enum):
    """Six governance dimensions over which a counterfactual is evaluated.

    Declaration order is the canonical iteration order used by
    ``ExplanationReceipt.counterfactuals``.
    """

    evidence = "evidence"
    consent = "consent"
    authority = "authority"
    policy = "policy"
    jurisdiction = "jurisdiction"
    layer_state = "layer_state"


class FlipDirection(str, Enum):
    """Direction of the counterfactual outcome change on a given dimension."""

    would_have_admitted = "would_have_admitted"
    would_have_blocked = "would_have_blocked"
    no_flip = "no_flip"
    unknowable = "unknowable"
