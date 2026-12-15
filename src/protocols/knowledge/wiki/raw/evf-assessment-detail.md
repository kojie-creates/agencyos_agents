# EVF Assessment Detail

## What this is
A detailed view of a single EVF assessment — shows the original intake form data alongside the generated PRISM report, plus a DSI score and the option to resubmit.

## How to get here
Go to **EVF Assessments List** and click on any assessment row. You can also arrive here directly from a link in an email notification or governance event.

## Key terms explained

- **DSI score** — Decision Support Index. A number (0–100) derived from the assessment answers, indicating how well the AI system supports good decision-making. Higher is better.
- **Resubmit** — Running the assessment through the compliance engine again, typically after you have corrected something.
- **Top tabs** — Two main tabs at the top of the page: "Form" and "PRISM".

## Steps

### Page header and navigation

1. **Back to Assessments link** — A left-pointing arrow at the top. Click it to return to the EVF Assessments List.

2. **Assessment title** — Shows the session reference number and organisation name.

3. **Status and date information** — Shows the assessment date, submission date, and current status badge.

4. **DSI Score badge** — A coloured badge showing the DSI score (0–100). Appears in the header area.

5. **Refresh button** — Reloads the assessment data from the server.

6. **Print button** — Prints the current tab view using your browser's print function.

### Switching between tabs

7. **Form tab** — Shows the complete read-only view of the intake form as it was submitted: all session metadata, domain-by-domain responses, risk signals, notes, and priority actions.

8. **PRISM tab** — Shows the PRISM report generated from this assessment. Uses the same four-mode layout as the main PRISM Report page (Governance, Executive, Auditor, Regulatory Detail). Use the mode selector to switch views.

### Form tab — reading the assessment data

9. **Session section** — Organisation name, primary contact, role, date of intake, completed-by, reference number, assessment type, and Prequal gate status.

10. **Domain sections (1–10)** — Each domain shows:
    - Domain name and description
    - Risk signal badge (Indicator Present / Partial Unclear / Not Present)
    - Question answers
    - Session notes
    - Priority action

### PRISM tab

11. **Mode selector** — Governance, Executive, Auditor, Regulatory Detail. Works identically to the main PRISM Report page.

12. **Report content** — Displays the report for this specific assessment, not the organisation-wide report.

### Resubmitting

13. **Resubmit button** — Appears at the bottom or in the header area. Click to rerun this assessment through the compliance engine. A spinner appears while processing. Use this if you have updated underlying rules and want to see fresh results.

## What the statuses mean

| DSI score range | Colour | Meaning |
|---|---|---|
| 80–100 | Green | Strong decision support. System is well-positioned. |
| 60–79 | Yellow | Some gaps. Review recommended. |
| Below 60 | Red | Significant gaps. Attention required. |

| Risk signal badge | Meaning |
|---|---|
| Indicator Present | Risk factor is present in this domain. |
| Partial / Unclear | Partial evidence or ambiguity exists. |
| Not Present | No risk factor detected in this domain. |

## If something goes wrong

**"No form data available" message in the Form tab**
The intake form data was not saved with this assessment. This can happen with older assessments. Contact your administrator.

**PRISM tab shows an error or spinner that never resolves**
The PRISM report for this assessment could not be loaded. Click Refresh. If it still fails, try using the Resubmit button to regenerate the report.

**Resubmit button shows an error**
The resubmission failed. Check your internet connection and try again. If it continues to fail, contact your administrator with the assessment reference number.
