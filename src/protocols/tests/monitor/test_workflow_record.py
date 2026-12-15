"""Roundtrip tests for JSONFileWorkflowRecordStore.

Verifies that data survives the construct -> save -> get cycle and that
query methods return correct results.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

from audit.schema import (
    HandoffType,
    InputSource,
    VerificationMethod,
    WorkflowStep,
)
from src.protocols.runtime.workflow.record import WorkflowEvaluation, WorkflowRecord
from src.protocols.runtime.workflow.record_store import JSONFileWorkflowRecordStore


class TestJSONFileWorkflowRecordStore(unittest.TestCase):
    """Roundtrip tests for JSONFileWorkflowRecordStore."""

    def setup_method(self, method: unittest.TestCase) -> None:
        self._tmpdir = Path(tempfile.mkdtemp())
        self._path = self._tmpdir / "workflow_records.json"
        self.store = JSONFileWorkflowRecordStore(path=self._path)

    def teardown_method(self, method: unittest.TestCase) -> None:
        shutil.rmtree(str(self._tmpdir), ignore_errors=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_step(step_id: str, **overrides) -> WorkflowStep:
        defaults = dict(
            step_id=step_id,
            step_name="Step",
            input_source=InputSource.HUMAN_PROVIDED,
            input_fields=["in"],
            transformation="process",
            output_fields=["out"],
            output_consumer="consumer",
            verification_method=VerificationMethod.AUTOMATED_CHECK,
            handoff_type=HandoffType.DOCUMENTED,
            authority_binding=None,
        )
        defaults.update(overrides)
        return WorkflowStep(**defaults)

    # ------------------------------------------------------------------
    # test_save_and_get_manual_submission
    # ------------------------------------------------------------------

    def test_save_and_get_manual_submission(self) -> None:
        """Save a record with 2 WorkflowSteps and retrieve it.

        Assert all scalar fields plus step details survive the
        serialisation roundtrip.
        """
        step1 = self._make_step(
            "s1",
            step_name="Data Collection",
            input_source=InputSource.HUMAN_PROVIDED,
            input_fields=["field_a", "field_b"],
            transformation="collect_and_validate",
            output_fields=["validated_a", "validated_b"],
            output_consumer="downstream_service",
            verification_method=VerificationMethod.HUMAN_REVIEW,
            handoff_type=HandoffType.MANUAL,
            authority_binding="role:data_steward",
        )
        step2 = self._make_step(
            "s2",
            step_name="Automated Processing",
            input_source=InputSource.PRIOR_STEP,
            input_fields=["validated_a"],
            transformation="transform_to_output",
            output_fields=["result_x"],
            output_consumer="reporting",
            verification_method=VerificationMethod.CROSS_REFERENCE,
            handoff_type=HandoffType.AUTOMATED,
            authority_binding=None,
        )
        record = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="Test Workflow",
            description="A test workflow description",
            submitted_steps=[step1, step2],
            org_id="org-123",
            submitted_at=datetime.now(timezone.utc).isoformat(),
            submitted_by="user-456",
            session_id="session-789",
        )

        saved_id = self.store.save(record)
        loaded = self.store.get(saved_id)

        # --- record-level scalars ---
        assert loaded is not None
        assert loaded.record_id == record.record_id
        assert loaded.workflow_name == "Test Workflow"
        assert loaded.description == "A test workflow description"
        assert loaded.org_id == "org-123"
        assert loaded.submitted_by == "user-456"
        assert loaded.session_id == "session-789"
        assert loaded.source == "monitor"
        assert loaded.evaluation is None
        # Upload fields should be None for a manual submission
        assert loaded.upload_id is None
        assert loaded.object_key is None
        assert loaded.parse_status is None

        # --- step details (steps are stored as plain dicts) ---
        assert len(loaded.submitted_steps) == 2
        s1 = loaded.submitted_steps[0]
        assert s1["step_id"] == "s1"
        assert s1["step_name"] == "Data Collection"
        assert s1["input_source"] == "human_provided"
        assert s1["input_fields"] == ["field_a", "field_b"]
        assert s1["transformation"] == "collect_and_validate"
        assert s1["output_fields"] == ["validated_a", "validated_b"]
        assert s1["output_consumer"] == "downstream_service"
        assert s1["verification_method"] == "human_review"
        assert s1["handoff_type"] == "manual"
        assert s1["authority_binding"] == "role:data_steward"

        s2 = loaded.submitted_steps[1]
        assert s2["step_id"] == "s2"
        assert s2["step_name"] == "Automated Processing"
        assert s2["input_source"] == "prior_step"
        assert s2["input_fields"] == ["validated_a"]
        assert s2["transformation"] == "transform_to_output"
        assert s2["output_fields"] == ["result_x"]
        assert s2["output_consumer"] == "reporting"
        assert s2["verification_method"] == "cross_reference"
        assert s2["handoff_type"] == "automated"
        assert s2["authority_binding"] is None

    # ------------------------------------------------------------------
    # test_save_and_get_upload_submission
    # ------------------------------------------------------------------

    def test_save_and_get_upload_submission(self) -> None:
        """Save a record with upload metadata and retrieve it.

        Assert upload_id, object_key, session_id, parse_status, and
        unmapped_fields are preserved through the roundtrip.
        """
        record = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="Upload Workflow",
            description="Submission via file upload",
            submitted_steps=[],
            org_id="org-upload",
            submitted_at=datetime.now(timezone.utc).isoformat(),
            submitted_by="uploader-99",
            session_id="upload-session-001",
            upload_id="upl-001",
            object_key="uploads/workflow_a.docx",
            parse_status="partial",
            parse_error=None,
            unmapped_fields=["custom_field_x", "legacy_field_y"],
        )

        saved_id = self.store.save(record)
        loaded = self.store.get(saved_id)

        assert loaded is not None
        assert loaded.upload_id == "upl-001"
        assert loaded.object_key == "uploads/workflow_a.docx"
        assert loaded.session_id == "upload-session-001"
        assert loaded.parse_status == "partial"
        assert loaded.parse_error is None
        assert loaded.unmapped_fields == ["custom_field_x", "legacy_field_y"]
        # Manual-submission fields should be absent
        assert loaded.submitted_by == "uploader-99"
        assert loaded.org_id == "org-upload"

    # ------------------------------------------------------------------
    # test_update_evaluation
    # ------------------------------------------------------------------

    def test_update_evaluation(self) -> None:
        """Save a record, attach an evaluation, then retrieve and verify.

        Assert gaps_found, gap_labels, rule_ids, total_weight, regression,
        and prior_record_id are all correctly stored.
        """
        record = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="Evaluation Workflow",
            description="Evaluation roundtrip test",
        )
        self.store.save(record)

        evaluation = WorkflowEvaluation(
            gaps_found=3,
            gap_labels=["gap_a", "gap_b", "gap_c"],
            rule_ids=["rule-001", "rule-042"],
            total_weight=0.85,
            regression=True,
            prior_record_id="prior-abc",
        )
        self.store.update_evaluation(record.record_id, evaluation)

        loaded = self.store.get(record.record_id)
        assert loaded is not None
        assert loaded.evaluation is not None
        ev = loaded.evaluation
        assert ev.gaps_found == 3
        assert ev.gap_labels == ["gap_a", "gap_b", "gap_c"]
        assert ev.rule_ids == ["rule-001", "rule-042"]
        assert ev.total_weight == 0.85
        assert ev.regression is True
        assert ev.prior_record_id == "prior-abc"
        # assessed_at is None when not provided
        assert ev.assessed_at is None

    # ------------------------------------------------------------------
    # test_list_by_org
    # ------------------------------------------------------------------

    def test_list_by_org(self) -> None:
        """Store multiple records for two orgs, then verify list_by_org
        returns the correct counts.
        """
        # Create 3 records for org-a
        ids_a: list[str] = []
        for i in range(3):
            rec = WorkflowRecord(
                record_id=uuid.uuid4().hex,
                workflow_name=f"wf-a-{i}",
                description=None,
                org_id="org-a",
                submitted_at=datetime.now(timezone.utc).isoformat(),
            )
            self.store.save(rec)
            ids_a.append(rec.record_id)

        # Create 1 record for org-b
        rec_b = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="wf-b",
            description=None,
            org_id="org-b",
            submitted_at=datetime.now(timezone.utc).isoformat(),
        )
        self.store.save(rec_b)

        org_a = self.store.list_by_org("org-a")
        org_b = self.store.list_by_org("org-b")
        org_c = self.store.list_by_org("org-nonexistent")

        assert len(org_a) == 3
        assert len(org_b) == 1
        assert len(org_c) == 0

        # Verify all returned records belong to the correct org
        for r in org_a:
            assert r.org_id == "org-a"
        assert org_b[0].org_id == "org-b"

    # ------------------------------------------------------------------
    # test_list_by_workflow
    # ------------------------------------------------------------------

    def test_list_by_workflow(self) -> None:
        """Store two versions of the same workflow for one org and verify
        list_by_workflow returns both, newest first.
        """
        earlier = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="shared-workflow",
            description="Version 1 (older)",
            org_id="org-a",
            submitted_at="2025-01-01T00:00:00",
        )
        later = WorkflowRecord(
            record_id=uuid.uuid4().hex,
            workflow_name="shared-workflow",
            description="Version 2 (newer)",
            org_id="org-a",
            submitted_at="2025-06-01T00:00:00",
        )
        # Save out of order to verify sorting
        self.store.save(later)
        self.store.save(earlier)

        versions = self.store.list_by_workflow("shared-workflow", "org-a")
        assert len(versions) == 2
        # Newest first
        assert versions[0].record_id == later.record_id
        assert versions[0].description == "Version 2 (newer)"
        assert versions[1].record_id == earlier.record_id
        assert versions[1].description == "Version 1 (older)"

        # Other org should get empty result for the same workflow name
        other_org = self.store.list_by_workflow("shared-workflow", "org-b")
        assert len(other_org) == 0
