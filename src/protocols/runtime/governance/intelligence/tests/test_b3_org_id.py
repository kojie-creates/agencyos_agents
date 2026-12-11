"""WQ-INTEL-B3: org_id on GovernedActionAssessment + AssessmentStore.iter_by_org."""
from __future__ import annotations

from src.protocols.runtime.governance.intelligence.envelope import GovernedActionAssessment
from src.protocols.runtime.governance.intelligence.store import AssessmentStore


def _mk(action_id: str, *, org_id=None, assessed_at="2026-06-03T00:00:00Z"):
    return GovernedActionAssessment(
        action_id=action_id, assessed_at=assessed_at,
        situation={}, consequence={}, uncertainty={}, conflict=None, anomaly=None,
        summary_severity="none", org_id=org_id,
    )


def test_org_id_round_trips():
    a = _mk("a1", org_id="org-123")
    assert a.to_dict()["org_id"] == "org-123"
    assert GovernedActionAssessment.from_dict(a.to_dict()).org_id == "org-123"


def test_org_id_defaults_none_and_round_trips():
    a = _mk("a2")
    assert a.org_id is None and a.to_dict()["org_id"] is None
    assert GovernedActionAssessment.from_dict(a.to_dict()).org_id is None


def test_from_dict_back_compat_legacy_record_without_org_id():
    legacy = {
        "action_id": "old", "assessed_at": "2026-01-01T00:00:00Z",
        "situation": {}, "consequence": {}, "uncertainty": {},
        "conflict": None, "anomaly": None, "summary_severity": "low",
    }  # no org_id key
    rec = GovernedActionAssessment.from_dict(legacy)
    assert rec.org_id is None and rec.summary_severity == "low"


def test_store_iter_by_org_filters(tmp_path):
    store = AssessmentStore(tmp_path / "assessments.jsonl")
    store.append(_mk("x1", org_id="org-A"))
    store.append(_mk("x2", org_id="org-B"))
    store.append(_mk("x3", org_id="org-A"))
    store.append(_mk("x4"))  # un-tenanted (None bucket)

    a_ids = sorted(r.action_id for r in store.iter_by_org("org-A"))
    assert a_ids == ["x1", "x3"]
    b_ids = [r.action_id for r in store.iter_by_org("org-B")]
    assert b_ids == ["x2"]
    none_ids = [r.action_id for r in store.iter_by_org(None)]
    assert none_ids == ["x4"]
