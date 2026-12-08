# Accessibility Statement — AGENCYOS_AGENTS by InnerLight

**Last reviewed:** 2026-04-23
**Product:** AGENCYOS_AGENTS
**Vendor:** InnerLight
**Contact:** [accessibility@innerlight.ai](mailto:accessibility@innerlight.ai)

---

## Commitment

InnerLight is committed to ensuring that AGENCYOS_AGENTS is accessible to all users, including those with disabilities. We aim to meet the requirements of the Web Content Accessibility Guidelines (WCAG) 2.2, Level AA, in conformance with the European Accessibility Act (EAA).

---

## Scope

This statement covers all web-accessible dashboard surfaces delivered by the AGENCYOS_AGENTS product, including:

- Governance dashboard
- Enforcement gate surfaces
- Decision trace viewer
- EVENT session interfaces
- Approval and override workflows
- Report and audit export surfaces

This statement does not cover third-party integrations or embedded content served from external origins.

---

## Conformance Status

AGENCYOS_AGENTS targets **WCAG 2.2 Level AA** conformance across all in-scope surfaces.

Current status: **Partial conformance** — the product meets most WCAG 2.2 Level AA criteria. Known exceptions are listed below.

---

## Known Limitations and Planned Remediation

The following items represent known AA-level gaps as of the last review date. Each has a planned remediation path.

| Area                    | Limitation                                                                                                  | Planned Remediation                                              |
| ----------------------- | ----------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| PDF export              | Exported PDF/UA documents may not fully pass screen-reader tag-tree validation in all viewer environments   | Remediation scoped under WQ-UNI-228/229; re-audit target Q3 2026 |
| Session timeout warning | Keyboard focus is not always trapped within the timeout modal on all supported browsers                     | Fix targeted in next UI release sprint                           |
| Complex data tables     | Some enforcement-gate result tables lack explicit row/column header associations for assistive technologies | Scheduled for markup revision in next release                    |

If you encounter an accessibility barrier not listed above, please contact us using the details in the Contact section.

---

## Technical Approach

AGENCYOS_AGENTS web surfaces are built with semantic HTML, ARIA landmarks, and keyboard-navigable interaction patterns. Color contrast ratios are tested against WCAG 2.2 SC 1.4.3 (AA). Focus indicators are visible on all interactive elements per SC 2.4.11.

---

## Contact

To report an accessibility issue or request an accommodation:

**Email:** [accessibility@innerlight.ai](mailto:accessibility@innerlight.ai)

We aim to respond to accessibility enquiries within 5 business days.

---

## Review Cycle

This statement is reviewed at minimum annually and updated whenever a significant product change affects accessibility conformance.
