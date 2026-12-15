import unittest
from audit.schema import (
    WorkflowAuditInput, WorkflowStep,
    InputSource, VerificationMethod, HandoffType,
)
from audit.gap_taxonomy import GAP_TAXONOMY
from audit.runner import run_audit

SAMPLE_WORKFLOW = WorkflowAuditInput(
    workflow_name="Client Onboarding Risk Review",
    description="Five-step workflow to assess new client risk before approval.",
    steps=[
        WorkflowStep(
            step_id="step_1",
            step_name="Collect Client Data",
            input_source=InputSource.HUMAN_PROVIDED,
            input_fields=["client_name", "industry", "revenue"],
            transformation="Sales representative fills out intake form.",
            output_fields=["intake_form"],
            output_consumer="step_2",
            verification_method=VerificationMethod.NONE,
            handoff_type=HandoffType.MANUAL,
            authority_binding=None,
        ),
        WorkflowStep(
            step_id="step_2",
            step_name="Screen Against Watchlist",
            input_source=InputSource.PRIOR_STEP,
            input_fields=["intake_form"],
            transformation="Compliance officer checks name against watchlist manually.",
            output_fields=["screen_result"],
            output_consumer="step_3",
            verification_method=VerificationMethod.HUMAN_REVIEW,
            handoff_type=HandoffType.IMPLICIT,
            authority_binding=None,
        ),
        WorkflowStep(
            step_id="step_3",
            step_name="Calculate Risk Score",
            input_source=InputSource.UNKNOWN,
            input_fields=[],
            transformation="",
            output_fields=["risk_score"],
            output_consumer="step_4",
            verification_method=VerificationMethod.UNKNOWN,
            handoff_type=HandoffType.UNKNOWN,
            authority_binding=None,
        ),
        WorkflowStep(
            step_id="step_4",
            step_name="Manager Approval",
            input_source=InputSource.PRIOR_STEP,
            input_fields=["risk_score"],
            transformation="Manager reviews risk score and approves or rejects.",
            output_fields=["approval_decision"],
            output_consumer="step_5",
            verification_method=VerificationMethod.HUMAN_REVIEW,
            handoff_type=HandoffType.MANUAL,
            authority_binding="regional_manager",
        ),
        WorkflowStep(
            step_id="step_5",
            step_name="Notify Client",
            input_source=InputSource.PRIOR_STEP,
            input_fields=["approval_decision"],
            transformation="System sends automated decision email to client.",
            output_fields=["notification_sent"],
            output_consumer="none",
            verification_method=VerificationMethod.AUTOMATED_CHECK,
            handoff_type=HandoffType.NONE,
            authority_binding="notification_system",
        ),
    ],
)


class TestAuditEndToEnd(unittest.TestCase):

    def setUp(self):
        self.report = run_audit(SAMPLE_WORKFLOW)

    def test_sample_workflow_produces_gaps(self):
        self.assertGreater(self.report.gaps_found, 0)
        step3 = next(r for r in self.report.step_reports if r.step_id == "step_3")
        self.assertGreaterEqual(len(step3.gaps_found), 3)
        step5 = next(r for r in self.report.step_reports if r.step_id == "step_5")
        self.assertTrue(step5.clean)

    def test_gap_labels_are_valid(self):
        for sr in self.report.step_reports:
            for gap in sr.gaps_found:
                self.assertIn(gap.gap_label, GAP_TAXONOMY)

    def test_report_fields_present(self):
        r = self.report
        self.assertIsInstance(r.workflow_name, str)
        self.assertTrue(r.workflow_name)
        self.assertIsInstance(r.assessed_at, str)
        self.assertTrue(r.assessed_at.endswith("Z"))
        self.assertIsInstance(r.total_steps, int)
        self.assertEqual(r.total_steps, 5)
        self.assertIsInstance(r.gaps_found, int)
        self.assertIsInstance(r.gap_summary, list)
        self.assertIsInstance(r.step_reports, list)
        self.assertIsInstance(r.recommendations, list)
        self.assertIsInstance(r.authority_flow_diagram, str)
        self.assertIsInstance(r.clean, bool)

    def test_mermaid_output_valid(self):
        diagram = self.report.authority_flow_diagram
        self.assertTrue(diagram.startswith("flowchart LR"))
        self.assertIn("classDef gapped", diagram)
        self.assertIn("-..->" , diagram)

    def test_authority_graph_edges(self):
        from audit.authority_chain import build_authority_graph
        graph = build_authority_graph(SAMPLE_WORKFLOW)
        # 4 edges: step_1->step_2, step_2->step_3, step_3->step_4, step_4->step_5
        # step_5 consumer is "none" which is treated as a sink
        self.assertGreaterEqual(len(graph.edges), 4)
        self.assertGreater(len(graph.unverified_handoffs), 0)


if __name__ == "__main__":
    unittest.main()
