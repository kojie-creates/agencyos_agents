"""Tests for cluster 5a assessment store."""
from __future__ import annotations

import json
import pytest

from src.protocols.runtime.governance.intelligence.envelope import GovernedActionAssessment
from src.protocols.runtime.governance.intelligence.store import AssessmentStore, get_default_store


def _a(action_id: str, assessed_at: str, sev: str = "low") -> GovernedActionAssessment:
    return GovernedActionAssessment(
        action_id=action_id,
        assessed_at=assessed_at,
        situation={"s": 1},
        consequence={"c": 1},
        uncertainty={"u": 1},
        conflict=None,
        anomaly=None,
        summary_severity=sev,
    )


def test_append_creates_file(tmp_path):
    store = AssessmentStore(tmp_path / "out.jsonl")
    store.append(_a("a1", "2026-05-17T12:00:00Z"))
    assert store.path.exists()
    line = store.path.read_text(encoding="utf-8").strip()
    rec = json.loads(line)
    assert rec["action_id"] == "a1"


def test_get_latest_returns_most_recent(tmp_path):
    store = AssessmentStore(tmp_path / "out.jsonl")
    store.append(_a("a1", "2026-05-17T12:00:00Z", sev="low"))
    store.append(_a("a1", "2026-05-17T12:05:00Z", sev="elevated"))
    store.append(_a("a2", "2026-05-17T12:02:00Z", sev="moderate"))
    latest = store.get_latest("a1")
    assert latest is not None
    assert latest.summary_severity == "elevated"


def test_get_latest_unknown_action_returns_none(tmp_path):
    store = AssessmentStore(tmp_path / "out.jsonl")
    assert store.get_latest("missing") is None


def test_get_latest_when_file_absent(tmp_path):
    store = AssessmentStore(tmp_path / "never.jsonl")
    assert store.get_latest("missing") is None


def test_iter_since_filters_inclusive(tmp_path):
    store = AssessmentStore(tmp_path / "out.jsonl")
    store.append(_a("a1", "2026-05-17T12:00:00Z"))
    store.append(_a("a2", "2026-05-17T12:05:00Z"))
    store.append(_a("a3", "2026-05-17T12:10:00Z"))
    recs = list(store.iter_since("2026-05-17T12:05:00Z"))
    ids = {r.action_id for r in recs}
    assert ids == {"a2", "a3"}


def test_iter_since_skips_blank_lines(tmp_path):
    path = tmp_path / "out.jsonl"
    store = AssessmentStore(path)
    store.append(_a("a1", "2026-05-17T12:00:00Z"))
    with path.open("a", encoding="utf-8") as f:
        f.write("\n   \n")
    store.append(_a("a2", "2026-05-17T12:01:00Z"))
    recs = list(store.iter_since("2026-05-17T00:00:00Z"))
    assert {r.action_id for r in recs} == {"a1", "a2"}


def test_default_store_uses_default_path():
    s = get_default_store()
    assert str(s.path).endswith("assessments.jsonl")
