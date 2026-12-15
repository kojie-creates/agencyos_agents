# RLS Policy Matrix — Governance Tables

**Status:** authoritative
**Source ticket:** WQ-UNI-3466
**Migration:** `tools/ticketing/migrations/013_enable_rls_governance_tables.sql`
**Date:** 2026-05-20

## 1. Purpose

This document is the canonical reference for Row-Level Security (RLS) policy
classification across the 19 governance tables surfaced by the Supabase
`rls_disabled` advisory. It records:

- the class assigned to each table
- the template applied per class
- which tables are flagged for follow-up tenant_id backfill
- the service-role bypass contract

Per `CLAUDE.md` authority rules, this file is read-only governance after
creation. Changes require architect review.

## 2. Classification taxonomy

| Class | Definition | When to use |
|-------|------------|-------------|
| `TENANT_BOUND` | Per-tenant isolation enforced via `tenant_id` claim in JWT. | Table has a direct `tenant_id` column. Authenticated reads/writes scoped to that tenant. |
| `SYSTEM_WIDE` | Governance-shared data, no per-tenant partitioning. | Single-tenant deployment surface OR no tenant column available; authenticated read allowed, writes service-role only. |
| `APPEND_ONLY_AUDIT` | Immutable ledger; UPDATE/DELETE forbidden. | Witness chains and audit logs; authenticated read OK, writes service-role only, no UPDATE/DELETE policy granted to anyone. |
| `DEV_SANDBOX` | Persistence scratchpad. | `persistence_sandbox`; no policies at all — service_role only by RLS default-deny. |

## 3. Policy templates (verbatim from architect §6)

### 3.A TENANT_BOUND

```sql
CREATE POLICY "<table>_tenant_select" ON public.<table>
  FOR SELECT TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));

CREATE POLICY "<table>_tenant_insert" ON public.<table>
  FOR INSERT TO authenticated
  WITH CHECK (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));

CREATE POLICY "<table>_tenant_update" ON public.<table>
  FOR UPDATE TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'))
  WITH CHECK (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));

CREATE POLICY "<table>_tenant_delete" ON public.<table>
  FOR DELETE TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));
```

### 3.B SYSTEM_WIDE

```sql
CREATE POLICY "<table>_sys_select" ON public.<table>
  FOR SELECT TO authenticated USING (true);
-- No INSERT/UPDATE/DELETE policies — service_role bypass only.
```

### 3.C APPEND_ONLY_AUDIT

```sql
CREATE POLICY "<table>_audit_select" ON public.<table>
  FOR SELECT TO authenticated USING (true);
-- No INSERT/UPDATE/DELETE policies — service_role bypass only.
-- UPDATE forbidden by absence of policy.
```

### 3.D DEV_SANDBOX

```sql
-- No policies. service_role retains full access via RLS bypass.
```

## 4. Table → class mapping (final, post-Q2)

| # | Table | Class | tenant column | Notes |
|---|-------|-------|---------------|-------|
| 1 | `persistence_sandbox` | DEV_SANDBOX | none | Scratchpad. |
| 2 | `import_anomalies` | SYSTEM_WIDE | none | Governance-shared diagnostic. |
| 3 | `action_attribution_log` | APPEND_ONLY_AUDIT | none | Action audit ledger. |
| 4 | `evf_sessions` | SYSTEM_WIDE | none (downgraded) | Has `customer_id` but no `tenant_id`. Flagged §5. |
| 5 | `evf_domain_responses` | SYSTEM_WIDE | session_id only | Flagged §5. |
| 6 | `evf_question_responses` | SYSTEM_WIDE | session_id only | Flagged §5. |
| 7 | `evf_diagnostic_summaries` | SYSTEM_WIDE | session_id only | Flagged §5. |
| 8 | `evf_session_metadata` | SYSTEM_WIDE | session_id only | Flagged §5. |
| 9 | `evf_prism_pipeline_jobs` | SYSTEM_WIDE | session_id only | Flagged §5. |
| 10 | `prequal_submissions` | SYSTEM_WIDE | none | Flagged §5. |
| 11 | `prism_reports` | SYSTEM_WIDE | none | Flagged §5. |
| 12 | `nist_ai_rmf_profiles` | TENANT_BOUND | `tenant_id` | Per-tenant NIST profiles (WQ-UNI-3464). |
| 13 | `witness_evf` | APPEND_ONLY_AUDIT | none | Witness EVF ledger; immutable by tetrad contract. |
| 14 | `witness_evf_draft` | APPEND_ONLY_AUDIT | none | Witness draft ledger. |
| 15 | `witness_admin_actions` | APPEND_ONLY_AUDIT | none | Witness admin audit. |
| 16 | `ticket_links` | SYSTEM_WIDE | none | Work-queue links. |
| 17 | `ticket_notes` | SYSTEM_WIDE | none | Lifecycle notes. |
| 18 | `handoffs` | SYSTEM_WIDE | none | Stage transitions. |
| 19 | `tickets` | SYSTEM_WIDE | none | Work queue root. |

## 5. tenant_id-absent flags (follow-up required)

The following tables were classified TENANT_BOUND in architect §5 intent but
DOWNGRADED to SYSTEM_WIDE in this ticket because no direct `tenant_id` column
exists. Each requires a follow-up ticket (to be opened by Product Steward at
closure of WQ-UNI-3466) to either:

- backfill a `tenant_id` column, OR
- adopt the join-via-`session_id` subquery pattern from architect §5 footnote
  for EVF child tables.

| Table | Carries session_id? | Backfill strategy |
|-------|---------------------|-------------------|
| `evf_sessions` | n/a (parent) | Add `tenant_id text` to parent; backfill from `customer_id` mapping. |
| `evf_domain_responses` | yes | Subquery policy via `evf_sessions.tenant_id` once parent backfilled. |
| `evf_question_responses` | yes | Same. |
| `evf_diagnostic_summaries` | yes | Same. |
| `evf_session_metadata` | yes | Same. |
| `evf_prism_pipeline_jobs` | yes | Same. |
| `prequal_submissions` | no (`evf_id` only) | Add `tenant_id`; backfill via `evf_id → evf_sessions`. |
| `prism_reports` | no (`assessment_id`, `system_id`) | Add `tenant_id`; backfill via assessment join. |

The governance core tables (`tickets`, `handoffs`, `ticket_notes`,
`ticket_links`) remain SYSTEM_WIDE by design under the single-tenant
deployment assumption (`project_obexgate_multi_tenancy.md`). Per-tenant
isolation for those tables is deferred until deployment-multi-tenancy is in
scope.

## 6. Service-role bypass contract

Postgres grants the service_role implicit RLS bypass. The OBEXGATE governance
backend depends on this contract:

- `tools/ticketing/client.py::default_client()` reads `SUPABASE_SECRET_KEY`,
  which must be the **service_role** key (current Supabase convention: keys
  prefixed `sb_secret_` or JWT with `role: service_role`).
- `runtime/persistence` must use the same secret for non-client paths.
- Any future client that wishes to use an anon/auth key will be RLS-enforced;
  it must provide a `tenant_id` claim in its JWT or accept SYSTEM_WIDE read
  access only.

If `SUPABASE_SECRET_KEY` is ever rotated to the anon/publishable key, the
TicketingClient will see RLS-enforced reads and most writes will fail. This
is a deployment invariant.

## 7. Tenant claim accessor convention

Adopted accessor for TENANT_BOUND tables:

```sql
(current_setting('request.jwt.claims', true)::json->>'tenant_id')
```

This is the canonical PostgREST claim accessor. It returns `NULL` when the
claim is absent (e.g. service_role with no tenant claim), which is fine because
service_role bypasses RLS entirely. Authenticated users without a `tenant_id`
claim are denied by the comparison evaluating to NULL.

Architect Q1 (existing `aku_oku_*` + `ai_group_leads` policy templates) could
not be quoted verbatim by engineering — Supabase MCP tools were not available
in the engineering environment, and `pg_policy` is not exposed via PostgREST.
If the existing policies use a different accessor (e.g. `auth.uid()`), this
file and the migration must be revised at the QA stage. Architect was not
re-engaged because the canonical PostgREST accessor is the documented default
and TENANT_BOUND is applied to only one table (`nist_ai_rmf_profiles`) in this
migration; revision blast radius is bounded.
