# Submit Workflow

## What this is
The form where you describe an AI workflow step by step so that OBEXGATE can check it for compliance gaps and give you a report.

## How to get here
Click **Submit Workflow** in the left navigation menu.

## Key terms explained

- **Workflow** — A named process your AI system runs (e.g. "customer-credit-decision"). It is made up of one or more steps in sequence.
- **Step** — One action within the workflow (e.g. "Ingest application data", "Score creditworthiness").
- **PDF upload** — Instead of typing everything manually, you can upload a PDF document that describes your workflow, and the system will try to fill in the form for you.
- **Compliance audit** — After you submit, OBEXGATE checks every step against the rules and produces a report. You can view this on the Dashboard.

## Steps

### Choose a method

1. **Manual Entry tile** — Click to fill in the form yourself from scratch. Best when you know your workflow details.

2. **PDF Upload tile** — Click to upload a PDF document. OBEXGATE reads the document and pre-fills as many fields as it can. You review the results before submitting.

---

### Manual entry mode

3. **Workflow Name field** (required) — A short, unique identifier for this workflow. Use lowercase letters and hyphens, no spaces (e.g. `customer-credit-decision`). This name appears on the Dashboard.

4. **Description field** (optional) — A plain-English sentence or two describing what the workflow does.

5. **Webhook URL field** (paid plans only) — A web address where OBEXGATE should send notifications when issues are detected. Leave blank if you do not need this.

6. **Steps section** — Each workflow needs at least one step. The first step is created for you.

7. **Step ID** — Assigned automatically (S1, S2, S3 ...). You cannot edit this.

8. **Step Name field** (required for each step) — A short description of what this step does (e.g. "Ingest application data").

9. **Input Source dropdown** — Where the data that enters this step comes from. Options:
   - *Human Provided* — a person typed or submitted it
   - *System Generated* — another system created it automatically
   - *External Feed* — it comes from an outside data source
   - *Prior Step* — it comes from the previous step in this workflow
   - *Unknown* — you are not sure

10. **Input Fields** — The names of the data fields this step receives, separated by commas (e.g. `name, income, postcode`).

11. **Output Fields** — The names of the data fields this step produces, separated by commas (e.g. `risk_score, decision`).

12. **Transformation** — A plain-English description of what this step does to its inputs to produce its outputs (e.g. "Applies credit scoring model to calculate risk score").

13. **Verification Method dropdown** — How the outputs of this step are checked for accuracy. Options:
    - *Automated Check* — software checks the result
    - *Human Review* — a person reviews it
    - *Cross Reference* — it is compared against another source
    - *None* — no verification is done
    - *Unknown* — you are not sure

14. **Handoff Type dropdown** — How this step passes its output to the next step. Options:
    - *Documented* — there is a written record of the handoff
    - *Automated* — it happens automatically with no human involvement
    - *Manual* — a person carries the output to the next step
    - *Implicit* — it happens but is not formally recorded
    - *None* — there is no handoff
    - *Unknown* — you are not sure

15. **Authority Binding field** (optional) — The name of the policy or rule that governs what this step is allowed to do (e.g. `credit-policy-v2`). Leave blank if not applicable.

16. **Output Consumer field** — The system or person that receives this step's output (e.g. `decision_engine`).

17. **+ Add Step button** (dashed border) — Adds a new blank step below the existing ones.

18. **Remove button** on a step — Removes that step. Disabled if only one step exists.

19. **Submit button** — Runs the compliance audit. The button shows "Submitting..." while processing.

---

### PDF upload mode

3. **Upload area** — Click the dashed box, or drag and drop a PDF file onto it. Maximum file size is 10 MB. Only PDF files are accepted.

4. **Confidence banner** (appears after upload) — Tells you how well the system could read your document:
   - Green / "All fields extracted" — most fields were populated correctly
   - Green / "Most fields inferred" — fields were filled using pattern-matching; check carefully
   - Yellow / "Some steps not extracted" — partial extraction; fill in the missing fields manually
   - Red — the file could not be read at all

5. **Imported badge** (green, on a field) — This field was successfully read from your PDF.

6. **Not Found in Doc badge** (yellow, on a field) — This field was not found in the PDF. You must fill it in manually.

7. **Review the pre-filled form** — Scroll through all steps and correct any fields that look wrong or are marked "Not Found in Doc".

8. **Submit / Confirm button** — Submits the workflow for compliance analysis.

9. **Discard & Enter Manually button** — Discards the PDF extraction and lets you type everything from scratch.

---

### After submission

A result pop-up window appears:

| Result type | Meaning |
|---|---|
| Green / "Audit complete — no gaps found" | Your workflow passed all checks. |
| Yellow / "Regression detected" | New problems appeared compared to the last time you submitted this workflow. |
| Red / "Network error" or similar | The submission failed. |

- **Dashboard button** — Takes you to the Dashboard to see the full report.
- **Submit Another button** — Closes the pop-up and resets the form so you can submit a new workflow.
- **Dismiss button** (on error) — Closes the error pop-up so you can try again.

## If something goes wrong

**"Workflow name required" alert**
You left the Workflow Name field blank. Fill it in and click Submit again.

**"Add at least one step with a name" alert**
None of your steps have a name filled in. Fill in the Step Name field on at least one step.

**File upload fails or shows "only PDF files are supported"**
The file must be a PDF. Make sure you are not trying to upload a Word document or image.

**File upload shows "file exceeds 10 MB"**
Your PDF is too large. Try reducing the file size (e.g. by printing to PDF from your original document).

**"Encrypted PDF" error**
Your PDF has a password on it. Remove the password and upload again.

**Submission takes a long time or shows a network error**
Check your internet connection and try again. If the problem persists, contact your administrator.
