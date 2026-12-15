"""Export label preservation test — WQ-UNI-3369 REQ-3369-4.

Asserts that every canonical epistemic state has a text label that
survives the export-rendering helper. PDF, deck, and receipt renderers
MUST call ``render_epistemic_label_for_export`` (or read
``all_epistemic_export_labels``) so the label appears as text in the
output.
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.evf.compliance_artifact.generator import (
    all_epistemic_export_labels,
    render_epistemic_label_for_export,
)
from src.protocols.runtime.governance.uncertainty.states import EpistemicState

EXPECTED_LABELS = {
    "verified": "Verified",
    "inferred": "Inferred",
    "unknown": "Unknown",
    "missing": "Missing",
    "stale": "Stale",
    "disputed": "Disputed",
    "partial": "Partial",
    "model-derived": "Model-derived",
    "discourse-derived": "Discourse-derived",
    "unsupported": "Unsupported",
}


def test_all_states_have_export_labels() -> None:
    assert all_epistemic_export_labels() == EXPECTED_LABELS


@pytest.mark.parametrize("state", list(EpistemicState))
def test_render_label_returns_text(state: EpistemicState) -> None:
    rendered = render_epistemic_label_for_export(state)
    assert isinstance(rendered, str)
    assert rendered == EXPECTED_LABELS[state.value]
    assert rendered.strip() != ""


def test_render_label_accepts_string_value() -> None:
    assert render_epistemic_label_for_export("disputed") == "Disputed"


def test_render_label_rejects_unknown_string() -> None:
    with pytest.raises(ValueError):
        render_epistemic_label_for_export("not-a-state")
