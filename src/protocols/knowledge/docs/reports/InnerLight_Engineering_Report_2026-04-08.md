# InnerLight Engineering Report — 2026-04-08

**Governance Monitor: tier gates, workflow lifecycle, skills library, and documentation.**

---

## Executive Summary

Today's session completed the Governance Monitor product surface and established a reusable skills library for the team execution model. The dashboard now enforces plan tier boundaries structurally — Free orgs cannot export PDFs, cannot accumulate workflows beyond one slot, and can recycle that slot through deletion. A plan toggle enables live tier switching during demos. Ten skills were extracted from the agent definitions and written as standalone workflow files, giving the InnerLight and Dream Team agents a callable skill layer for the first time.

---

## I. Plan Tier Enforcement

**What:** PDF export gated to Pro and Enterprise tiers. Starter tier receives a 403 with an upgrade message — not a generic error.

| Layer | Change |
|---|---|
| `dashboard/server.py` | `_handle_export` checks `org.plan_tier == PlanTier.STARTER` before serving PDF |
| `dashboard/index.html` | `exportPdf()` handles 403 with upgrade prompt; Export PDF button hidden for Starter orgs |
| `dashboard/index.html` | Plan badge (Starter / Pro / Enterprise) rendered in header alongside org name |

**Implication:** A Starter org user never sees a broken export — they see a clear upgrade path. The gate is enforced server-side; the UI hides the button as a courtesy, not a security control.

---

## II. Workflow Deletion and Slot Recycling

**What:** Free tier orgs have one workflow slot. Without deletion, that slot is permanently occupied after first use. Deletion frees the slot immediately.

| Layer | Change |
|---|---|
| `monitor/subscription.py` | `delete(org_id, workflow_name)` removes the slot reservation |
| `monitor/baseline.py` | `delete_baseline(org_id, workflow_name)` removes the scored record |
| `dashboard/server.py` | `DELETE /api/workflows/<name>` — removes from both stores; CORS updated |
| `dashboard/index.html` | Delete button per workflow card with confirmation dialog; reloads on success |

**Implication:** Free tier is no longer a one-shot deal. Orgs can replace a workflow, iterate on their description, or clean up test submissions without upgrading.

---

## III. Plan Toggle for Testing and Demos

**What:** A live upgrade/downgrade button in the dashboard header. Switches tier in `orgs.json` immediately and reloads the dashboard — badge, Export PDF visibility, and button label all update in one pass.

| Layer | Change |
|---|---|
| `dashboard/server.py` | `POST /api/plan` — accepts `{"plan": "free"\|"paid"}`, calls `set_plan()`, returns new tier |
| `dashboard/index.html` | Header shows plan badge + toggle button beneath Disconnect; `togglePlan()` POSTs and reloads |

**Implication:** Plan transitions can be demonstrated live in a client session without touching the filesystem or restarting the server.

---

## IV. Skills Library (10 skills)

**What:** The `skills/` directory was empty. Ten skills extracted from the agent definitions and written as standalone, callable workflow files.

| Skill | Source | Purpose |
|---|---|---|
| `work-routing` | Product Steward | Classify work → produce bounded `role_handoff_schema` packet |
| `qa-verdict` | QA Tester | 9-check test matrix → PASS/FAIL verdict with blocking findings |
| `truth-check` | Runtime Truth Keeper | 6 honesty checks → CLEARED or VIOLATED with evidence |
| `runpack-assembly` | Distribution Packager | Manifest validation → flat copy → zip; BLOCKED on any missing file |
| `adr` | Dream Team Architect | Problem → alternatives → constraints → Architecture Decision Record |
| `design-spec` | UX Designer | User goal → flow → all interface states → usability risks |
| `competitive-analysis` | Market Intelligence | Domain → named competitors → gaps → sourced landscape report |
| `positioning-brief` | Marketing Strategy | Positioning statement → 3 core messages → audience → GTM sequence |
| `experiment-design` | Experimentation | Hypothesis → design → results with validated/invalidated/inconclusive verdict |
| `failure-packet` | All agents (contract) | Standard failure format; handling rules for specialists, coordinators, orchestrator |

**Implication:** Repeatable workflows are no longer embedded only in agent definitions. Any agent or operator can invoke a skill directly without inheriting the full agent context. The failure packet skill is especially load-bearing — it enforces the contract that no role may silently return empty output.

---

## V. Documentation

**What:** `knowledge/docs/getting-started.md` updated to reflect all product changes and a new usage example.

| Section | Change |
|---|---|
| Plan tiers table | PDF export corrected to **No** for Free tier |
| Dashboard route table | `DELETE /api/workflows/<name>` added |
| Plan tiers | New "Recycling the Free tier slot" section with dashboard and curl instructions |
| Usage example | New section: 3-step credit decision workflow with step table, gap explanation, and full JSON payload |

---

## Summary Table

| Area | Files Changed |
|---|---|
| Server tier gate + deletion + plan API | `dashboard/server.py` |
| Dashboard UI (badge, delete, toggle, export gate) | `dashboard/index.html` |
| Subscription slot deletion | `monitor/subscription.py` |
| Baseline record deletion | `monitor/baseline.py` |
| Skills library (10 new files) | `skills/*.md` |
| Documentation | `knowledge/docs/getting-started.md` |
| This report | `knowledge/docs/reports/InnerLight_Engineering_Report_2026-04-08.md` |
