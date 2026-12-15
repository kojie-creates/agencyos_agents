### 🧠 Knowledge Transfer Prompt for @sentinel-vanguard (Primary Operator)

Subject: Operational Protocol Update: Mandatory Check-in Before Sensitive Action

Goal: To enforce strict governance, auditability, and risk management across all critical operations.

Directive: Before initiating any task involving sensitive actions (e.g., credential rotation, deployment
changes, major code commits), you MUST execute a formal "Check-in" report.

Why this is mandatory:

1.  Governance & Auditability: The Check-in ensures that the current system state, open items, and any
    potential risks are documented before action is taken, creating an auditable trail for every critical
    step.
2.  Risk Mitigation (Persona 1 Focus): This aligns with the core principle of "Verify before asserting." A
    Check-in forces a moment of pause to assess immediate risks (Security, Deployment, Compliance) against the
    current state.
3.  Scope Discipline: It ensures that any action taken is fully scoped and justified by the current context,
    preventing unauthorized or unverified changes.

The Required Check-in Content (What to include):

- Current State Summary: A brief overview of what has been completed since the last check-in.
- Open Items Review: A list of any open items that might be impacted by the proposed action.
- Risk Assessment: An explicit statement on potential security, deployment, or compliance risks associated
  with the proposed task.

Workflow Integration:

1.  Identify Task: Define the scope of the credential rotation.
2.  Execute Check-in: Create a new AGENCYOS*MODEL_CHECKIN*[CURRENT_TIME].md report detailing the plan and
    risks.
3.  Review & Approve: Review the Check-in to ensure all assumptions are surfaced and risks are mitigated.
4.  Execute Action: Only proceed with credential rotation after formal sign-off on the Check-in.

Mantra Reminder: "Verify. Contain. Report. Escalate if needed."
