# EVF Intake

## What this is
The full Execution Viability Framework assessment form — a structured 3-phase process where a practitioner (a trained assessor) evaluates an AI system across 10 governance domains and submits the findings.

## How to get here
Click **EVF Intake** in the left navigation menu.

## Key terms explained

- **EVF** — Execution Viability Framework. A rigorous method for evaluating AI governance readiness. Developed by Niti Logic.
- **Practitioner** — The person completing this assessment. This is typically a trained governance consultant or compliance officer, not the AI system's end user.
- **Domain** — One of 10 areas the assessment covers (e.g. Accountability, Data Governance, Human Oversight).
- **Risk signal** — A traffic-light indicator for each domain: "Indicator present" (red), "Partial/unclear" (yellow), or "Not present" (green).
- **Priority action** — The most important thing to fix in a specific domain.
- **DSI** (Decision Support Index) — A score produced from the assessment indicating decision-readiness.
- **PRISM report** — An automatic report generated after the assessment is submitted.

## Steps

### Choose how to enter the assessment

When you open EVF Intake, you are asked to choose a method:

1. **Manual Entry** — Fill in the form yourself. Choose this if you are typing the assessment answers directly.

2. **Upload a PDF** — Upload a completed EVF assessment PDF document. The system reads the document and pre-fills the form for you. You then review the extracted content before confirming.

---

### Upload mode (if you chose Upload)

3. **Upload widget** — Drag a PDF file into the upload area, or click it to browse your files. The system extracts the assessment data and shows you a review screen.

4. **Review screen** — Shows the extracted data for you to check. Scroll through all sections.

5. **Confirm button** — Saves the extracted data as a new assessment. A success pop-up appears.
   - **View EVF Assessments** — Takes you to the list of your assessments.
   - **Start Over** — Returns to the upload screen.

6. **Discard button** — Discards the extraction and resets to the method selector. The uploaded file is deleted.

7. **Start Over link** — Returns to upload a different file.

---

### Manual entry mode — Phase 1: Session Setup

8. **Phase stepper** — A horizontal progress indicator showing the current phase. Three steps: "Session Setup", "Domain Assessment", "Review & Submit".

9. **Organisation field** (required) — The name of the organisation whose AI system is being assessed.

10. **Primary Contact field** (required) — The name of the person at that organisation who is the main point of contact for this assessment.

11. **Role / Title field** (required) — The job title of the primary contact.

12. **Date of Intake field** (required) — The date the assessment is being conducted. Click the field and a date picker appears.

13. **Completed By field** (required) — The name of the practitioner running this assessment (usually your own name).

14. **Reference Number field** (optional) — Any internal reference code your organisation uses for this engagement.

15. **Assessment Type** (required) — Select one:
    - *Initial Assessment* — the first time this system has been assessed
    - *Reassessment* — a follow-up assessment of a previously assessed system
    - *Drift-Triggered* — triggered because the system has changed since the last assessment

16. **Prequal gate** — A section confirming that the EVF Prequal questionnaire has been completed before this assessment. Tick the "I confirm the Prequal has been completed" checkbox. If ticked, a **Prequal Reference ID** field appears — enter the ID from your Prequal report (e.g. `PREQUAL-EVF-20260430-1030`).

17. **Open Prequal link** — Opens the EVF Prequal in a new tab if you have not done it yet.

18. **Begin Assessment button** — Moves to Phase 2. All required fields must be filled in before this button works. If something is missing, the missing fields are highlighted in red.

19. **Reset button** — Clears all entered data and returns to the method selector.

---

### Manual entry mode — Phase 2: Domain Assessment

20. **Domain tab bar** — Ten tabs, one for each domain. A green tick appears on a tab when you have answered all required fields in that domain. Tabs with no tick are incomplete.

21. **Domain content** — Each tab contains questions specific to that domain. Answer every question.

22. **Risk Signal selector** — For each domain, select one:
    - *Indicator Present* — there is evidence of a risk
    - *Partial / Unclear* — some evidence or uncertainty
    - *Not Present* — no evidence of this risk

23. **Session Notes field** — Free-text notes about this domain. Record any observations or evidence.

24. **Previous / Next arrow buttons** — Navigate to the previous or next domain tab.

25. **Domain number buttons (1–10)** — Click any number to jump directly to that domain.

26. **Continue to Diagnostic Summary button** — Moves to Phase 2.5 (Diagnostic Summary). You can proceed even if some domains are incomplete, but you will need to complete them before final submission.

---

### Manual entry mode — Phase 2.5: Diagnostic Summary

27. **Priority Action fields** — For each domain, enter the single most important action needed. This appears per-domain in a summary view.

28. **Practitioner Notes field** — Overall notes from the practitioner across all domains.

29. **Recommended Next Steps field** — What the practitioner recommends as the next actions for the organisation.

30. **Continue to Review button** — Moves to Phase 3.

31. **Back to Assessment button** — Returns to Phase 2 to make changes.

---

### Manual entry mode — Phase 3: Review and Submit

32. **Read-only review** — A complete view of all your entered data. Scroll through carefully and check for errors.

33. **Back button** — Returns to Phase 2.5 to make corrections.

34. **Submit button** — Submits the assessment. Shows "Submitting..." while processing.

35. **After successful submission** — The page shows a confirmation message and begins generating a PRISM report automatically. A spinner shows while the report is being generated.

36. **View PRISM Report link** — Appears once the report is ready. Click to view the full report.

---

## What the statuses mean

| Risk signal | Colour | Meaning |
|---|---|---|
| Indicator Present | Red | This type of governance risk is observed. |
| Partial / Unclear | Yellow | Partial evidence or uncertainty. |
| Not Present | Green | No evidence of this risk. |

| Domain tab indicator | Meaning |
|---|---|
| Tick mark | All required fields in this domain are complete. |
| No tick | One or more required fields in this domain are still empty. |

## If something goes wrong

**Begin Assessment button does not respond**
One or more required fields in Phase 1 are empty or invalid. Red error messages appear below the empty fields. Fill them in and try again.

**Submission fails / "confirm failed" error**
The server could not process your submission. Check your internet connection and try again. If the problem persists, contact your administrator.

**"Discard failed" message when discarding an upload**
The uploaded file could not be cleaned up on the server. Try refreshing the page and attempting the action again.

**PRISM report generation shows "error"**
The report could not be generated automatically. Go to the EVF Assessments list, find your submission, and open it — you can trigger report generation from there.
