# OBEXGATE AI Group Demo Runbook

**Date:** 2026-05-09  
**Likely talk date:** Tuesday, 2026-05-12  
**Audience:** Artificial Intelligence (AI), 1,233 members  
**Demo environment:** Local OBEXGATE app  
**Startup command:** `./dev.sh`  
**Primary surface:** Workflow submittal page  
**Optional surface:** EVF evaluation via DOCX upload  

---

## Demo Objective

Show a complete governance loop:

1. A workflow has a governance gap.
2. OBEXGATE flags or blocks it.
3. The workflow is updated in real time.
4. The result changes.
5. Trace/report evidence shows what happened and why.

Memorable line:

> The important part is not that the AI gave an answer. It is that the organization can prove whether the answer was allowed, verified, and owned before it affected someone.

---

## Primary Demo: Customer Credit Decision

### Setup

Open the local app to the workflow submittal page.

Use workflow:

`customer-credit-decision`

### Narrative

"Credit decisioning makes the risk obvious. An AI-assisted score can affect whether someone gets approved, denied, priced differently, or escalated. The question is not only whether the model is accurate. The question is whether the decision path is governed."

### Steps

1. Show the workflow name and steps.
2. Point out the risky step: scoring or approve/decline.
3. Highlight the governance gap:
   - no independent verification,
   - missing authority binding,
   - implicit handoff,
   - missing named owner,
   - or stale/invalid attestation.
4. Submit/evaluate the workflow.
5. Show OBEXGATE flagging or blocking the issue.
6. Update the workflow field in real time.
7. Re-submit or re-evaluate.
8. Show the result changing.
9. Show the trace/report output.

### Speaker Lines

"This is the gap most dashboards do not close. They can tell you later that something happened. OBEXGATE evaluates the decision path before the action propagates."

"When I update the workflow, the governance result changes because the enforcement surface is tied to the workflow state."

"The trace matters because a regulator, auditor, or internal risk owner does not need to trust a verbal explanation. The decision path is recorded."

---

## Backup Demo: Regulatory Document Review

### Setup

Use workflow:

`regulatory-doc-review`

### Narrative

"This second workflow shows the same pattern in operations rather than credit decisioning. A regulatory filing is ingested, classified, obligations are extracted, compliance is checked, and a human analyst makes a disposition."

### Steps

1. Show the filing/document review workflow.
2. Point out classification and extraction steps.
3. Highlight missing verification or authority binding.
4. Submit/evaluate.
5. Show gap/block/report.
6. Update one field.
7. Re-run and show changed result.

### Speaker Lines

"The pattern generalizes. Whether the workflow is credit decisioning or regulatory document review, the organization needs to know who authorized the step, how it was verified, and where the evidence lives."

---

## Optional Demo: EVF DOCX Upload

Use only if time allows or if the audience asks how documents enter the system.

Show:

1. DOCX upload.
2. EVF evaluation intake.
3. Result/report surface.

Speaker line:

"For teams that already have assessment documents or workflow descriptions, the intake path can start with uploaded material rather than hand-entered workflow fields."

---

## Timing

| Time | Segment |
|---|---|
| 0:00-0:45 | Hook: audit path vs decision path |
| 0:45-2:00 | Problem: governance after the fact is not control |
| 2:00-3:00 | Mini deck: what OBEXGATE does |
| 3:00-7:30 | Live workflow demo |
| 7:30-8:30 | Why now / who needs this |
| 8:30-9:10 | Referral partner programme sidecar |
| 9:10-10:00 | CTA and booking path |

---

## CTA

"If you know a team working with AI in healthcare, finance, government, compliance, or regulated operations, I would love an introduction.

The best person is someone who owns AI governance, risk, compliance, security, DPO, CAIO, or responsible AI deployment.

If this maps to a workflow you know, book a demo here:

https://calendly.com/niti-logic/obexgate-info-call"

---

## Live Demo Backup Checklist

Before the talk:

- Start local servers with `./dev.sh`.
- Confirm the app loads before joining the meeting.
- Take screenshots of workflow submittal page.
- Take screenshots of `customer-credit-decision` before evaluation.
- Take screenshot of flagged/blocked result.
- Take screenshot of corrected workflow.
- Take screenshot of trace/report output.
- Take screenshot of `regulatory-doc-review`.
- Optional: record 2-3 minute screen capture of the primary demo.

If local app fails:

"I am going to switch to the backup recording/screenshots so we can keep the flow moving. The product works end-to-end; I do not want local demo timing to eat the whole 10 minutes."

---

## Do Not Disclose

- Private commission percentages or partner economics.
- Internal pricing unless Amelie has approved the conversation.
- Sensitive customer/design-partner details beyond approved public context.
- Internal implementation details that are not needed to explain buyer value.
