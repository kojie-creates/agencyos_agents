# Grok Image Prompt — Governance Monitor Form with Sample Data

---

A clean, modern web dashboard form titled "Submit Workflow" on a dark navy background. The form has a minimal, professional design — think fintech SaaS with generous whitespace, subtle card borders, and a monochrome palette with teal accents.

**Top section — Workflow header fields:**
- "Workflow name" field filled in with: `customer-credit-decision`
- "Description" field filled in with: `Automated credit scoring and approval pipeline`

**Below that — three collapsible step cards, each showing filled-in form fields:**

**Step 1 — "Ingest application data"**
- Step name: `Ingest application data`
- Input source dropdown: `Human Provided`
- Input fields: `applicant_name, income, credit_score`
- Transformation: `Validate and normalise applicant fields`
- Output fields: `validated_application`
- Output consumer: `scoring_model`
- Verification method dropdown: `Automated Check`
- Handoff type dropdown: `Automated`
- Authority binding: `data-ingestion-service`
- This card has a subtle green left border or teal accent — healthy, no gaps.

**Step 2 — "Score application"**
- Step name: `Score application`
- Input source dropdown: `Prior Step`
- Input fields: `validated_application`
- Transformation: `ML model produces risk score 0-100`
- Output fields: `risk_score`
- Output consumer: `decision_engine`
- Verification method dropdown: `None` — highlighted in amber/orange
- Handoff type dropdown: `Implicit` — highlighted in amber/orange
- Authority binding: empty / blank — highlighted in amber/orange
- This card has an amber or warm orange left border — flagged, gaps detected. The three flagged fields glow faintly or have a subtle warning background to draw the eye.

**Step 3 — "Approve or decline"**
- Step name: `Approve or decline`
- Input source dropdown: `Prior Step`
- Input fields: `risk_score`
- Transformation: `Threshold rule: score >= 60 approved`
- Output fields: `decision, reason`
- Output consumer: `notification_service`
- Verification method dropdown: `Human Review`
- Handoff type dropdown: `Documented`
- Authority binding: `credit-policy-v2`
- This card has a green/teal left border — healthy, no gaps.

**At the bottom:** A teal "Run Audit" button.

**Style:** Dark UI (navy/charcoal background, light text). Cards are slightly elevated with soft shadows. Dropdowns and text inputs look realistic — not wireframes. The overall feel is a real product screenshot, not a mockup. Clean typography, no decorative elements. The amber highlights on Step 2 should be the visual focal point — they tell the story of governance gaps being surfaced in context.

**Do not include:** logos, people, abstract art, binary code, or any text outside the form itself.

**Aspect ratio:** 1200x627 (LinkedIn recommended)

---
