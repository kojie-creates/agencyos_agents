import unittest
from unittest.mock import patch
from audit.schema import (
    WorkflowAuditInput, WorkflowStep,
    InputSource, VerificationMethod, HandoffType,
)
from monitor.runner import submit
from monitor.schema import PlanTier

CLEAN_WORKFLOW = WorkflowAuditInput(
    workflow_name="regression_test_workflow",
    description="Test workflow for regression detection.",
    steps=[
        WorkflowStep(
            step_id="step_1",
            step_name="Clean Step",
            input_source=InputSource.SYSTEM_GENERATED,
            input_fields=["data"],
            transformation="Process data deterministically.",
            output_fields=["result"],
            output_consumer="none",
            verification_method=VerificationMethod.AUTOMATED_CHECK,
            handoff_type=HandoffType.DOCUMENTED,
            authority_binding="system",
        )
    ],
)

REGRESSED_WORKFLOW = WorkflowAuditInput(
    workflow_name="regression_test_workflow",  # same name — same baseline key
    description="Test workflow after regression.",
    steps=[
        WorkflowStep(
            step_id="step_1",
            step_name="Degraded Step",
            input_source=InputSource.UNKNOWN,        # triggers No Provenance + Stale Inputs
            input_fields=[],                          # triggers No Execution Boundary
            transformation="",                        # triggers No Execution Boundary
            output_fields=["result"],
            output_consumer="none",
            verification_method=VerificationMethod.NONE,  # triggers Manual-Only Verification
            handoff_type=HandoffType.UNKNOWN,         # triggers Assumed Authority
            authority_binding=None,
        )
    ],
)


def _make_free_org(monkeypatch_orgs_path=None):
    """Create a FREE org and return (org, raw_key, org_id)."""
    import monitor.org as org_module
    org, raw_key = org_module.create_org("test-org")
    return org, raw_key


def _make_paid_org():
    """Create a PAID org and return org."""
    import monitor.org as org_module
    org, _ = org_module.create_org("paid-org")
    org = org_module.set_plan(org.org_id, PlanTier.PRO)
    return org


class TestMonitorEndToEnd(unittest.TestCase):

    def setUp(self):
        import os, json
        import monitor.baseline as bl_module
        import monitor.subscription as sub_module
        import monitor.org as org_module

        for path in (bl_module._BASELINE_PATH, sub_module._SUBSCRIPTIONS_PATH, org_module._ORGS_PATH):
            if os.path.exists(path):
                with open(path, "w") as f:
                    json.dump({}, f)

    def test_first_submission_no_regression(self):
        org, _ = _make_free_org()
        result = submit(CLEAN_WORKFLOW, org_id=org.org_id)
        self.assertFalse(result.regression.regressed)
        self.assertFalse(result.alert_dispatched)

    def test_regression_detected_on_second_submission(self):
        org, _ = _make_free_org()
        submit(CLEAN_WORKFLOW, org_id=org.org_id)
        result = submit(REGRESSED_WORKFLOW, org_id=org.org_id)
        self.assertTrue(result.regression.regressed)
        self.assertGreater(len(result.regression.new_gaps), 0)
        self.assertGreater(result.regression.weight_delta, 0)

    def test_webhook_dispatched_on_paid_regression(self):
        org = _make_paid_org()
        submit(CLEAN_WORKFLOW, webhook_url="http://example.com/hook", org_id=org.org_id)
        with patch("monitor.webhook.dispatch", return_value=True) as mock_dispatch:
            result = submit(
                REGRESSED_WORKFLOW,
                webhook_url="http://example.com/hook",
                org_id=org.org_id,
            )
        self.assertTrue(result.regression.regressed)
        self.assertTrue(result.alert_dispatched)
        mock_dispatch.assert_called_once()
        payload = mock_dispatch.call_args[0][0]
        self.assertEqual(payload.workflow_name, "regression_test_workflow")
        self.assertIn(payload.gap_label, result.regression.new_gaps)
        self.assertGreater(payload.gap_weight, 0)

    def test_free_tier_no_webhook_on_regression(self):
        org, _ = _make_free_org()
        submit(CLEAN_WORKFLOW, org_id=org.org_id)
        with patch("monitor.webhook.dispatch") as mock_dispatch:
            result = submit(REGRESSED_WORKFLOW, org_id=org.org_id)
        self.assertTrue(result.regression.regressed)
        self.assertFalse(result.alert_dispatched)
        mock_dispatch.assert_not_called()

    def test_report_summary_present(self):
        org, _ = _make_free_org()
        result = submit(CLEAN_WORKFLOW, org_id=org.org_id)
        self.assertIsInstance(result.report_summary, str)
        self.assertGreater(len(result.report_summary), 0)


if __name__ == "__main__":
    unittest.main()
