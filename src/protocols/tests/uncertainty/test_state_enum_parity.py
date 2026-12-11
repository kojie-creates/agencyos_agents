"""Enum parity test — Python vs TypeScript epistemic states (WQ-UNI-3369)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.protocols.runtime.governance.uncertainty.states import (
    EPISTEMIC_STATE_LABELS,
    EpistemicState,
    all_state_values,
    label_for,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
TS_STATES_PATH = REPO_ROOT / "dashboard" / "src" / "lib" / "uncertainty" / "states.ts"


def _parse_ts_states(source: str) -> list[str]:
    """Extract the ordered list of states from the EPISTEMIC_STATES literal."""
    match = re.search(
        r"export const EPISTEMIC_STATES\s*=\s*\[(?P<body>.*?)\]\s*as const",
        source,
        re.DOTALL,
    )
    if not match:
        raise AssertionError("EPISTEMIC_STATES literal not found in states.ts")
    body = match.group("body")
    return re.findall(r"'([^']+)'", body)


def _parse_ts_labels(source: str) -> dict[str, str]:
    """Extract the EPISTEMIC_STATE_LABELS record into a dict."""
    match = re.search(
        r"EPISTEMIC_STATE_LABELS:\s*Record<EpistemicState,\s*string>\s*=\s*\{"
        r"(?P<body>.*?)\}",
        source,
        re.DOTALL,
    )
    if not match:
        raise AssertionError("EPISTEMIC_STATE_LABELS record not found in states.ts")
    body = match.group("body")
    pairs = re.findall(r"['\"]?([\w-]+)['\"]?\s*:\s*'([^']+)'", body)
    return dict(pairs)


@pytest.fixture(scope="module")
def ts_source() -> str:
    assert TS_STATES_PATH.exists(), f"missing TS mirror at {TS_STATES_PATH}"
    return TS_STATES_PATH.read_text(encoding="utf-8")


def test_state_order_matches(ts_source: str) -> None:
    py_states = all_state_values()
    ts_states = _parse_ts_states(ts_source)
    assert py_states == ts_states


def test_state_labels_match(ts_source: str) -> None:
    py_labels = {s.value: label for s, label in EPISTEMIC_STATE_LABELS.items()}
    ts_labels = _parse_ts_labels(ts_source)
    assert py_labels == ts_labels


def test_label_for_accepts_enum_and_string() -> None:
    assert label_for(EpistemicState.VERIFIED) == "Verified"
    assert label_for("model-derived") == "Model-derived"


def test_label_for_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        label_for("not-a-real-state")


def test_all_ten_states_present() -> None:
    assert len(list(EpistemicState)) == 10
