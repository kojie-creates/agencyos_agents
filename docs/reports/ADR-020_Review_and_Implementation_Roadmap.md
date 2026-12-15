# ADR-020 Review & Implementation Roadmap

**Date:** 2026-12-13
**Reviewer:** pi (Qwen4-35B-A3B, Strata) — peer review of ADR-020 + Gemma-4-E4B gap review
**Status:** REVIEW APPROVED → proceeding with Step 2

---

## 1. Review Verdict

The ADR-020 single-use token engine implementation (Step 1) is **verified and compliant**:
- All 4 mandates (SHA256 binding, 5-min lifespan, single-use, revocation) implemented in `src/auth/token_engine.py`.
- Two-ledger evidence store (`src/auth/two_ledger_evidence_store.py`) correctly separates WHY (`authority_decisions`) from WHAT (`audit_events`).
- Migration 004 (`src/migrations/004_add_authorization_layer_tables.py`) covers the 5 authorization tables.
- IntakeGatewayService integration (`src/services/intake_gateway/IntakeGatewayService.py`) exposes create/consume/revoke endpoints.

**Gaps identified (from Gemma-4-E4B review + my own audit):**

| # | Gap | Severity | Where it bites |
|---|-----|----------|----------------|
| 1 | **Policy Management (PDP)** — rules are hardcoded in service calls; no externalized Policy Decision Point | HIGH | Mandates 1 & 2 can't be adjusted without code deployment |
| 2 | **Identity & Trust Federation** — `actor_id` is trusted at intake with no authentication boundary; no JWT/credential issuance before token creation | HIGH | All mandates depend on `actor_id` being provably valid |
| 3 | **Data Governance / Retention (TTL)** — no retention policy, no expiration service; compliance (GDPR/CCPA) timelines undefined | MEDIUM | `authority_decisions` + `audit_events` have no lifecycle |
| 4 | **Human Approval Gate (Step 2)** — ADR-020 lists it as remaining; `approval_requests` table exists but no gate service | HIGH | Privileged operations have no explicit approval workflow |
| 5 | **Credential-Target Binding (Step 4)** — `credential_bindings` table exists but no binding layer | MEDIUM | Credential reuse attacks unmitigated |
| 6 | **Evidence store conversion (Step 3)** — `evidence_store.jsonl` not yet converted to two-table structure | MEDIUM | Legacy evidence not migrated |

---

## 2. Roadmap — Steps in Order

**Step 2: Human Approval Gate Service** (next, per ADR-020 "Remaining Steps")
- Implement `src/auth/human_approval_gate.py`: `HumanApprovalGateService` with `check_authority_level`, `evaluate_risk_profile`, `requires_human_approval`, `create_pending_approval`.
- Wire into IntakeGatewayService so privileged operations route to the approval workflow before token consumption.
- Use `approval_requests` table (already created by migration 004).

**Step 3: Database migration + evidence store conversion**
- New migration 005: adds tables for the three missing pillars (policy rules, identity credentials, retention policies) + converts `evidence_store.jsonl` to the two-table structure.
- SQL migration script in `sql/scripts/`.

**Step 4: Credential-Target Binding Layer**
- Implement binding logic against `credential_bindings` table; bind credentials to specific targets to prevent reuse.

**Step 5: Deployment configuration updates**
- Update docker-compose / env config to expose the new authorization endpoints and P1 services.

**Step 6 (new, from gap review): Policy Decision Point (PDP)**
- Externalize authorization rules into a `policy_rules` table + PDP service so compliance officers can adjust rules without code deployment.

**Step 7 (new, from gap review): Identity & Trust Federation**
- Authentication boundary: issue short-lived credentials (JWT) signed by an Identity Provider before token creation; validate `actor_id` from JWT payload.

**Step 8 (new, from gap review): Data Governance / Retention**
- Retention policy table + TTL-based expiration service for both ledgers.

---

## 3. Human-Involvement Boundary

Implementation proceeds autonomously through Steps 2–5 and the new pillars 6–8 **until** a decision point that requires a human:

1. **Approval workflow configuration** — who are the approvers (user/role/system), what authority thresholds trigger a gate, and the approval SLA. These are policy decisions, not code decisions.
2. **Retention periods** — legal/compliance mandates (GDPR 7-year, CCPA, etc.) must be set by a human compliance officer; the code can only implement the mechanism, not the legal values.
3. **Identity Provider choice** — which IdP issues the JWTs (Supabase Auth? custom?), and the JWT lifetime vs. the 5-minute token lifespan reconciliation.

These three are the **human-involvement boundary**: everything up to them is implemented; beyond them, human decisions are required.

---

## 4. Updated SQL Migrations (final deliverable)

Migration 005 SQL script (`sql/scripts/005_authorization_governance.sql`) creates:
- `policy_rules` (PDP — externalized authorization rules)
- `identity_credentials` (identity federation — JWT/credential issuance)
- `retention_policies` (data governance — TTL per ledger)
- Plus the existing 004 tables re-confirmed: `authority_tokens`, `authority_decisions`, `audit_events`, ``approval_requests`, `credential_bindings`.

This ensures **all tables we need** are present for the full P1 authorization + governance stack.

---

## 5. Implementation Status (completed autonomously, 2026-12-13)

All implementable steps done; demos verified:

- **Step 2**: `src/auth/human_approval_gate.py` (HumanApprovalGateService) + wired into `src/services/intake_gateway/IntakeGatewayService.py` (PENDING_APPROVAL path before token issuance).
- **Step 3**: `sql/scripts/005_authorization_governance.sql` + `src/migrations/005_authorization_governance.py` (Migration005.apply/rollback, 8 tables + indexes).
- **Step 4**: `src/auth/credential_binding.py` (CredentialBindingLayer, fail-closed unbound pairs).
- **Step 5**: `src/services/authorization_engine_entry.py` + `src/services/Dockerfile.authorization_engine` + `authorization_engine` service in `docker-compose.yml` (port 8087, healthcheck).
- **Step 6**: `src/auth/policy_decision_point.py` (PDP evaluate/add_rule/deactivate_rule, fail-closed deny).
- **Step 7**: `src/auth/identity_federation.py` (15-min credential lifespan > 5-min token lifespan, signature re-verification).
- **Step 8**: `src/auth/retention_service.py` (TTL purge per ledger, HUMAN-SET retention_days).

Demo runs verified: PDP allow/require_approval/deny; federation auth + impersonation rejection; retention purge; binding allow/reject; engine stack init + token issuance; compose YAML valid.

**STOP POINT**: human-involvement boundary (3 decision points in section 3 above).
