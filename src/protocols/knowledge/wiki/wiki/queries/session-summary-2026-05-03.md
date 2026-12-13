# Session Summary — 2026-05-03 — Kojie + Amelie (Niti Logic)

_authority: operational_

---

## One Number

**13 agenda items covered. 9 decisions made. 3 items pending Amelie. 3 bugs confirmed. FRIA mapped to EVF Admission gate, not documentation. PRISM stubs + addendum schema for EU AI Act domains 11-17 delivered.**

---

## Decisions

| # | Topic | Decision |
|---|-------|----------|
| 1 | Pricing | GBP products for UK-first market. Amelie to supply tier prices + descriptions. |
| 2 | Stage 3 trigger | Client opt-in. EVF scope = AI systems only, not full tech landscape. |
| 3 | FRIA ownership | Amelie investigating — newly discovered topic. Decision pending. |
| 4 | Vendor contract scope | Generate report. Customer must remediate or document answers before proceeding. Gate. |
| 5 | Referral commission | Partner does intake → % of fee. OBEXGATE closes sale (certification) → 1-yr commission. |
| 6 | Shadow AI merge | Separate add-on. EVF shows risk/liability. Client opts into Tech Assessment → Shadow feeds landscape. |
| 7 | T1-T15 priority | Current ordering works as-is. |
| 8 | ArticleAssessment schema | Signed off. |
| 9 | sys_count guard | Approach confirmed. Needs full documentation. |
| 10 | Open tickets | 458: await Amelie descriptions. 466: wait until functional. 484/485: schema+stubs delivered. 486: rework after bugs. |
| 11 | 3 bugs | Fix approach confirmed. |
| 12 | IP attribution | All good. Run audit to verify doc completeness. |
| 13 | AOB | Nothing. |

## FRIA Deep Dive

Amelie provided extensive analysis. FRIA (Article 27) is pre-deployment obligation tied to deployer, not provider. Integration point is EVF Admission layer as blocking gate, not documentation/reporting layer. Key principles:

- FRIA must convert structured input into enforceable runtime constraints
- Ownership split: legal/accountable (standard), business/responsible (context), technical/enforcement (runtime)
- If it doesn't affect runtime behaviour, it's not real compliance
- Full `FRIAConstraintRecord` schema provided with admission decision model
- Deployer owns FRIA. Provider feeds Article 13 instructions.

## Deliverables Received from Amelie

1. PRISM Framework Stubs — Domains 11-17 (EU AI Act)
2. schema_euaia_addendum_v1.json — 55-field addendum with system inventory, per-system domains (11-15), org-wide domains (16-17)
3. 6-stage workflow YAML — Sales → EVF → Tech Assessment → Systems → Implementation → Training
4. FRIA constraint mapping schema (`FRIAConstraintRecord`)

## Action Items

- [ ] Amelie: GBP pricing + descriptions per tier
- [ ] Amelie: FRIA ownership investigation
- [ ] Amelie: Final descriptions for WQ-UNI-458
- [ ] Kojie: Fix 3 bugs (rest_api.py docstring, jurisdiction_registry, decision_context)
- [ ] Kojie: Rework WQ-UNI-486 after bug fixes
- [ ] Kojie: Document sys_count guard clause
- [ ] Kojie: Run IP attribution documentation audit
- [ ] Both: Revisit FRIA + rework 486 at next sync

## Ticket Inventory

| ID | Title | Status | Action |
|----|-------|--------|--------|
| WQ-UNI-487 | Amelia session — pricing, workflow, FRIA, T1-T15 | Open | Post-meeting notes appended |
| WQ-UNI-484 | Schema contract — EU AI Act domains 11-17 | Architect (paused) | Amelie delivered PRISM stubs + schema. Ready to route Engineering. |
| WQ-UNI-485 | DOCX SDT mapping — v3 instrument | Architect (paused) | Delivered as part of addendum schema. |
| WQ-UNI-486 | EVF frontend/backend integration API | Architect | Needs rework after bug fixes. |
| WQ-UNI-458 | Pricing tier feature definitions | product_steward | Awaiting Amelie GBP descriptions. |
| WQ-UNI-466 | Tunnel access for Amelie | product_steward | Wait until project functional, then provision. |
