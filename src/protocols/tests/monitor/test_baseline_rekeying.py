import unittest, json, os
from monitor.baseline import load_baseline, save_baseline, BaselineRecord
from monitor.runner import submit
from audit.schema import (WorkflowAuditInput, WorkflowStep,
    InputSource, VerificationMethod, HandoffType)

WORKFLOW_A = WorkflowAuditInput(
    workflow_name="shared_name",
    description="Org A version",
    steps=[WorkflowStep(
        step_id="s1", step_name="Step", input_source=InputSource.SYSTEM_GENERATED,
        input_fields=["x"], transformation="do thing", output_fields=["y"],
        output_consumer="none", verification_method=VerificationMethod.AUTOMATED_CHECK,
        handoff_type=HandoffType.DOCUMENTED, authority_binding="system"
    )]
)
WORKFLOW_B = WorkflowAuditInput(
    workflow_name="shared_name",  # same name, different org
    description="Org B version",
    steps=[WorkflowStep(
        step_id="s1", step_name="Step", input_source=InputSource.UNKNOWN,
        input_fields=[], transformation="", output_fields=["y"],
        output_consumer="none", verification_method=VerificationMethod.NONE,
        handoff_type=HandoffType.UNKNOWN, authority_binding=None
    )]
)

class TestBaselineRekeying(unittest.TestCase):
    def setUp(self):
        import monitor.baseline as bl_module
        import monitor.subscription as sub_module
        import monitor.org as org_module
        from monitor.schema import Organization, PlanTier

        os.makedirs(os.path.dirname(bl_module._BASELINE_PATH), exist_ok=True)
        with open(bl_module._BASELINE_PATH, "w") as f:
            json.dump({}, f)
        if os.path.exists(sub_module._SUBSCRIPTIONS_PATH):
            with open(sub_module._SUBSCRIPTIONS_PATH, "w") as f:
                json.dump({}, f)
        # Seed org records required by runner.register()
        fake_orgs = {
            org_id: Organization(
                org_id=org_id, api_key_hash="hash", name=org_id,
                created_at="2026-01-01T00:00:00+00:00",
                plan_tier=PlanTier.STARTER, workflow_quota_ceiling=9999,
                plan_changed_at=None, billing_webhook_url=None,
            )
            for org_id in ("org_a", "org_b")
        }
        org_module.save_orgs(fake_orgs)

    def test_two_orgs_independent_baselines(self):
        submit(WORKFLOW_A, org_id="org_a")
        submit(WORKFLOW_B, org_id="org_b")
        baseline_a = load_baseline("org_a", "shared_name")
        baseline_b = load_baseline("org_b", "shared_name")
        self.assertIsNotNone(baseline_a)
        self.assertIsNotNone(baseline_b)
        self.assertNotEqual(baseline_a.total_weight, baseline_b.total_weight)

    def test_composite_key_in_storage(self):
        import monitor.baseline as bl_module
        submit(WORKFLOW_A, org_id="org_a")
        with open(bl_module._BASELINE_PATH) as f:
            data = json.load(f)
        self.assertIn("org_a::shared_name", data)
        self.assertNotIn("shared_name", data)

    def test_no_todo_wq212_comments(self):
        from pathlib import Path
        project_root = Path(__file__).resolve().parent.parent.parent
        for filepath in [
            project_root / "monitor" / "baseline.py",
            project_root / "dashboard" / "server.py",
        ]:
            with open(filepath) as f:
                content = f.read()
            self.assertNotIn("TODO WQ-212", content, f"Found TODO WQ-212 in {filepath}")


if __name__ == "__main__":
    unittest.main()
