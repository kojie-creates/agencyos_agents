"""
Drift-detection contract test for the Python mirror of useEvfSession.ts.

Per WQ-UNI-3025 architect handoff §2.1: at test time, read the TS source as
text and assert every literal string in the Python DOMAIN_META mirror appears
there. If TS source diverges, this test fails fast with a clear message.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.evf._evf_domain_meta import DOMAIN_META, DOMAINS

REPO_ROOT = Path(__file__).resolve().parents[2]
TS_SOURCE = REPO_ROOT / "dashboard" / "src" / "components" / "evf_intake" / "useEvfSession.ts"


@pytest.fixture(scope="module")
def ts_text() -> str:
    assert TS_SOURCE.exists(), f"TS source not found at {TS_SOURCE}"
    return TS_SOURCE.read_text(encoding="utf-8")


def test_every_domain_literal_present_in_ts(ts_text: str) -> None:
    for d in DOMAINS:
        assert f"'{d}'" in ts_text, f"drift detected: domain literal {d!r} not in TS source"


def test_every_field_id_present_in_ts(ts_text: str) -> None:
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        for q in meta["questions"]:
            assert f"'{q}'" in ts_text, (
                f"drift detected: field_id {q!r} (domain={d}) not in TS source"
            )


def test_every_notes_field_present_in_ts(ts_text: str) -> None:
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        nf = meta["notesField"]
        assert f"'{nf}'" in ts_text, (
            f"drift detected: notesField {nf!r} (domain={d}) not in TS source"
        )


def test_every_risk_signal_field_present_in_ts(ts_text: str) -> None:
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        rs = meta["riskSignalField"]
        assert f"'{rs}'" in ts_text, (
            f"drift detected: riskSignalField {rs!r} (domain={d}) not in TS source"
        )


def test_every_label_present_in_ts(ts_text: str) -> None:
    for d in DOMAINS:
        meta = DOMAIN_META[d]
        label = meta["label"]
        assert f"'{label}'" in ts_text, (
            f"drift detected: label {label!r} (domain={d}) not in TS source"
        )
