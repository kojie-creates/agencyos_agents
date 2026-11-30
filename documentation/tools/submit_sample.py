"""
Submit a sample workflow for a client org.

Usage:
    python tools/submit_sample.py --org-key ilk_...

The API key is printed once when the org is created via:
    python -m monitor.onboard --name "Your Org"
"""

import argparse
import sys

sys.path.insert(0, ".")

from monitor.org import get_org_by_api_key, load_orgs
from audit.schema import (
    WorkflowAuditInput,
    WorkflowStep,
    InputSource,
    VerificationMethod,
    HandoffType,
)
from monitor.runner import submit


def main():
    parser = argparse.ArgumentParser(description="Submit a sample governance workflow.")
    parser.add_argument("--api-key", metavar="ilk_...", help="API key for your org")
    parser.add_argument("--org-id", metavar="UUID", help="Org UUID (alternative to --api-key)")
    # Keep legacy flag as hidden alias
    parser.add_argument("--org-key", metavar="ilk_...", help=argparse.SUPPRESS)
    args = parser.parse_args()

    raw_key = args.api_key or args.org_key

    if raw_key:
        org = get_org_by_api_key(raw_key)
        if org is None:
            print("Error: API key not recognised. Check the key and try again.")
            sys.exit(1)
    elif args.org_id:
        orgs = load_orgs()
        org = orgs.get(args.org_id)
        if org is None:
            print(f"Error: No org found with id '{args.org_id}'.")
            sys.exit(1)
    else:
        orgs = load_orgs()
        if not orgs:
            print("No orgs found. Create one first:")
            print("    python -m monitor.onboard --name \"Your Org\"")
            sys.exit(1)
        if len(orgs) == 1:
            org = next(iter(orgs.values()))
            print(f"Using org: {org.name} ({org.org_id})")
        else:
            print("Multiple orgs found. Pass --api-key or --org-id to select one:")
            for o in orgs.values():
                print(f"  {o.name}  {o.org_id}  ({o.created_at[:10]})")
            print("\nRun: python tools/submit_sample.py --api-key ilk_...")
            print("  or: python tools/submit_sample.py --org-id <uuid>")
            sys.exit(1)

    workflow = WorkflowAuditInput(
        workflow_name="customer-credit-decision",
        description="Automated credit scoring and approval pipeline",
        steps=[
            WorkflowStep(
                step_id="s1",
                step_name="Ingest application data",
                input_source=InputSource.HUMAN_PROVIDED,
                input_fields=["applicant_name", "income", "credit_score"],
                transformation="Validate and normalise applicant fields",
                output_fields=["validated_application"],
                output_consumer="scoring_model",
                verification_method=VerificationMethod.AUTOMATED_CHECK,
                handoff_type=HandoffType.AUTOMATED,
                authority_binding="data-ingestion-service",
            ),
            WorkflowStep(
                step_id="s2",
                step_name="Score application",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["validated_application"],
                transformation="ML model produces risk score 0-100",
                output_fields=["risk_score"],
                output_consumer="decision_engine",
                verification_method=VerificationMethod.NONE,
                handoff_type=HandoffType.IMPLICIT,
                authority_binding=None,
            ),
            WorkflowStep(
                step_id="s3",
                step_name="Approve or decline",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["risk_score"],
                transformation="Threshold rule: score >= 60 approved",
                output_fields=["decision", "reason"],
                output_consumer="notification_service",
                verification_method=VerificationMethod.HUMAN_REVIEW,
                handoff_type=HandoffType.DOCUMENTED,
                authority_binding="credit-policy-v2",
            ),
        ],
    )

    result = submit(workflow, org_id=org.org_id)
    print(f"\nOrg:          {org.name}")
    print(f"Workflow:     {result.workflow_name}")
    print(f"Gaps found:   {result.gaps_found}")
    print(f"Regression:   {result.regression.regressed}")
    print(f"Summary:      {result.report_summary}")


if __name__ == "__main__":
    main()
