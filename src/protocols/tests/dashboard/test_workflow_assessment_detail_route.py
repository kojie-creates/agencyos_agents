from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import dashboard.server as ds
from src.protocols.runtime.workflow import WorkflowEvaluation, WorkflowRecord


class _Store:
    def __init__(self, records):
        self.records = records

    def list_by_workflow(self, workflow_name: str, org_id: str):
        return [
            record
            for record in self.records
            if record.workflow_name == workflow_name and record.org_id == org_id
        ]


def test_workflow_assessment_detail_merges_baseline_and_original_form(tmp_path, monkeypatch):
    baselines = tmp_path / "baselines.json"
    monkeypatch.setattr(ds, "BASELINES_PATH", baselines)
    baselines.write_text(
        json.dumps(
            {
                "org-1::customer-credit-decision": {
                    "gap_labels": ["No Provenance"],
                    "total_weight": 30,
                    "assessed_at": "2026-05-12T10:00:00+00:00",
                    "owner_id": "owner-1",
                    "default_approver_ids": ["manager-1"],
                    "assigned_at": "2026-05-12T11:00:00+00:00",
                    "assigned_by": "admin-1",
                    "step_findings": [
                        {
                            "step_id": "step-1",
                            "step_name": "Eligibility check",
                            "gap_label": "No Provenance",
                            "rule_id": "GOV-001",
                            "reason": "No source record",
                        }
                    ],
                }
            }
        ),
        encoding="utf-8",
    )
    record = WorkflowRecord(
        record_id="rec-1",
        workflow_name="customer-credit-decision",
        description="original form",
        submitted_steps=[
            {
                "step_id": "step-1",
                "step_name": "Eligibility check",
                "input_source": "crm",
                "input_fields": ["income"],
                "transformation": "score",
                "output_fields": ["decision"],
                "output_consumer": "underwriter",
                "verification_method": "manual_review",
                "handoff_type": "human",
                "authority_binding": "credit-policy",
            }
        ],
        raw_submission={"workflow_name": "customer-credit-decision"},
        org_id="org-1",
        submitted_at="2026-05-12T09:00:00+00:00",
        upload_id="upload-1",
        object_key="uploads/workflow.pdf",
        parse_status="parsed",
        evaluation=WorkflowEvaluation(
            gaps_found=1,
            gap_labels=["No Provenance"],
            rule_ids=["GOV-001"],
            total_weight=30,
            assessed_at="2026-05-12T10:00:00+00:00",
        ),
    )

    detail = ds._build_workflow_assessment_detail(
        "org-1",
        "customer-credit-decision",
        store=_Store([record]),
    )

    assert detail["workflow_name"] == "customer-credit-decision"
    assert detail["gap_labels"] == ["No Provenance"]
    assert detail["total_weight"] == 30
    assert detail["owner_id"] == "owner-1"
    assert detail["default_approver_ids"] == ["manager-1"]
    assert detail["step_findings"][0]["rule_id"] == "GOV-001"
    assert detail["steps"][0]["step_name"] == "Eligibility check"
    assert detail["steps"][0]["input_fields"] == ["income"]
    assert detail["upload_id"] == "upload-1"
    assert detail["object_key"] == "uploads/workflow.pdf"
    assert detail["parse_status"] == "parsed"


def test_workflow_assessment_detail_returns_none_when_not_found(tmp_path, monkeypatch):
    baselines = tmp_path / "baselines.json"
    monkeypatch.setattr(ds, "BASELINES_PATH", baselines)
    baselines.write_text("{}", encoding="utf-8")

    detail = ds._build_workflow_assessment_detail("org-1", "missing", store=_Store([]))

    assert detail is None
