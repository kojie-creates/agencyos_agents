"""
Submit a regulatory document review workflow sample.

Usage:
    python tools/submit_doc_review.py --api-key ilk_...
    python tools/submit_doc_review.py --org-id <uuid>

Demonstrates a 5-step AI-assisted document triage and extraction
pipeline typical of insurance, legal, and compliance teams.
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
    parser = argparse.ArgumentParser(description="Submit a document review governance workflow.")
    parser.add_argument("--api-key", metavar="ilk_...", help="API key for your org")
    parser.add_argument("--org-id", metavar="UUID", help="Org UUID (alternative to --api-key)")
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
            print("\nRun: python tools/submit_doc_review.py --api-key ilk_...")
            print("  or: python tools/submit_doc_review.py --org-id <uuid>")
            sys.exit(1)

    workflow = WorkflowAuditInput(
        workflow_name="regulatory-doc-review",
        description="AI-assisted regulatory document triage, extraction, and compliance check pipeline",
        steps=[
            WorkflowStep(
                step_id="s1",
                step_name="Ingest regulatory filing",
                input_source=InputSource.EXTERNAL_FEED,
                input_fields=["document_pdf", "filing_metadata", "submission_date"],
                transformation="OCR and text extraction from uploaded regulatory filing; normalize to structured text blocks",
                output_fields=["extracted_text", "document_sections", "page_count"],
                output_consumer="classification_model",
                verification_method=VerificationMethod.AUTOMATED_CHECK,
                handoff_type=HandoffType.AUTOMATED,
                authority_binding="document-ingestion-service-v3",
            ),
            WorkflowStep(
                step_id="s2",
                step_name="Classify document type and risk tier",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["extracted_text", "document_sections"],
                transformation="LLM classifier assigns document type (amendment, new filing, correspondence) and risk tier (high, medium, low)",
                output_fields=["doc_type", "risk_tier", "confidence_score"],
                output_consumer="extraction_model",
                verification_method=VerificationMethod.NONE,
                handoff_type=HandoffType.IMPLICIT,
                authority_binding=None,
            ),
            WorkflowStep(
                step_id="s3",
                step_name="Extract key obligations and deadlines",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["extracted_text", "doc_type", "risk_tier"],
                transformation="NER model extracts obligation clauses, effective dates, response deadlines, and named parties",
                output_fields=["obligations", "deadlines", "named_parties", "clause_references"],
                output_consumer="compliance_checker",
                verification_method=VerificationMethod.NONE,
                handoff_type=HandoffType.AUTOMATED,
                authority_binding=None,
            ),
            WorkflowStep(
                step_id="s4",
                step_name="Check against compliance rulebook",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["obligations", "deadlines", "clause_references"],
                transformation="Cross-reference extracted obligations against internal compliance rulebook and flag conflicts or gaps",
                output_fields=["compliance_status", "flagged_conflicts", "missing_controls"],
                output_consumer="review_queue",
                verification_method=VerificationMethod.CROSS_REFERENCE,
                handoff_type=HandoffType.DOCUMENTED,
                authority_binding="compliance-rulebook-2025",
            ),
            WorkflowStep(
                step_id="s5",
                step_name="Analyst review and disposition",
                input_source=InputSource.PRIOR_STEP,
                input_fields=["compliance_status", "flagged_conflicts", "missing_controls", "risk_tier"],
                transformation="Human analyst reviews AI findings, confirms or overrides flags, records disposition with rationale",
                output_fields=["final_disposition", "analyst_notes", "escalation_flag"],
                output_consumer="audit_trail_archive",
                verification_method=VerificationMethod.HUMAN_REVIEW,
                handoff_type=HandoffType.DOCUMENTED,
                authority_binding="senior-compliance-analyst",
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
