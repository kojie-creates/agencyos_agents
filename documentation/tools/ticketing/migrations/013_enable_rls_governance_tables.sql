-- WQ-UNI-3466: enable RLS + tenant/system/audit/sandbox policies on 19 governance tables
--
-- HIGH BLAST RADIUS. Apply on Supabase BRANCH first. DO NOT apply directly to
-- production without QA + Runtime Truth Keeper sign-off on the full 5-phase
-- branch apply (architect design §9 + §12).
--
-- Load-bearing contract: TicketingClient (`tools/ticketing/client.py`) and
-- runtime persistence (`runtime/persistence`) MUST use the Supabase service_role
-- key (stored as SUPABASE_SECRET_KEY). The service_role key bypasses RLS at the
-- PostgREST layer; anon clients are denied by default-deny.
--
-- References:
--   team/handoffs/WQ-UNI-3466_architect_design.md
--   context/governance/rls_policy_matrix.md
--
-- Q2 downgrade decisions applied (engineering Q2 probe 2026-05-20):
--   Only nist_ai_rmf_profiles has a tenant_id column among the 19 tables.
--   All other tables classified TENANT_BOUND* in §5 are downgraded to
--   SYSTEM_WIDE. event child tables (event_domain_responses, event_question_responses,
--   event_diagnostic_summaries, event_session_metadata) carry session_id; a
--   subquery-based TENANT_BOUND policy is deferred pending tenant_id backfill
--   (follow-up ticket — see context/governance/rls_policy_matrix.md).
--
-- Rollback: see commented section at the end of this file.
-- ============================================================================

-- ======================================================================
-- Phase 1: lowest-risk (sandbox + diagnostic logs)
-- ======================================================================

-- persistence_sandbox: DEV_SANDBOX — no policies; service_role only.
ALTER TABLE public.persistence_sandbox ENABLE ROW LEVEL SECURITY;

-- import_anomalies: SYSTEM_WIDE
ALTER TABLE public.import_anomalies ENABLE ROW LEVEL SECURITY;
CREATE POLICY "import_anomalies_sys_select" ON public.import_anomalies
  FOR SELECT TO authenticated USING (true);

-- action_attribution_log: APPEND_ONLY_AUDIT
ALTER TABLE public.action_attribution_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY "action_attribution_log_audit_select" ON public.action_attribution_log
  FOR SELECT TO authenticated USING (true);

-- ======================================================================
-- Phase 2: event + PREQUAL (all SYSTEM_WIDE after Q2 downgrade)
-- ======================================================================

ALTER TABLE public.event_sessions ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_sessions_sys_select" ON public.event_sessions
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.event_domain_responses ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_domain_responses_sys_select" ON public.event_domain_responses
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.event_question_responses ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_question_responses_sys_select" ON public.event_question_responses
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.event_diagnostic_summaries ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_diagnostic_summaries_sys_select" ON public.event_diagnostic_summaries
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.event_session_metadata ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_session_metadata_sys_select" ON public.event_session_metadata
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.event_prism_pipeline_jobs ENABLE ROW LEVEL SECURITY;
CREATE POLICY "event_prism_pipeline_jobs_sys_select" ON public.event_prism_pipeline_jobs
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.prequal_submissions ENABLE ROW LEVEL SECURITY;
CREATE POLICY "prequal_submissions_sys_select" ON public.prequal_submissions
  FOR SELECT TO authenticated USING (true);

-- ======================================================================
-- Phase 3: PRISM + NIST
-- ======================================================================

-- prism_reports: SYSTEM_WIDE (no tenant_id column per Q2)
ALTER TABLE public.prism_reports ENABLE ROW LEVEL SECURITY;
CREATE POLICY "prism_reports_sys_select" ON public.prism_reports
  FOR SELECT TO authenticated USING (true);

-- nist_ai_rmf_profiles: TENANT_BOUND (tenant_id confirmed via 012_nist_profiles.sql + Q2)
ALTER TABLE public.nist_ai_rmf_profiles ENABLE ROW LEVEL SECURITY;
CREATE POLICY "nist_ai_rmf_profiles_tenant_select" ON public.nist_ai_rmf_profiles
  FOR SELECT TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));
CREATE POLICY "nist_ai_rmf_profiles_tenant_insert" ON public.nist_ai_rmf_profiles
  FOR INSERT TO authenticated
  WITH CHECK (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));
CREATE POLICY "nist_ai_rmf_profiles_tenant_update" ON public.nist_ai_rmf_profiles
  FOR UPDATE TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'))
  WITH CHECK (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));
CREATE POLICY "nist_ai_rmf_profiles_tenant_delete" ON public.nist_ai_rmf_profiles
  FOR DELETE TO authenticated
  USING (tenant_id = (current_setting('request.jwt.claims', true)::json->>'tenant_id'));

-- ======================================================================
-- Phase 4: Witness (all APPEND_ONLY_AUDIT)
-- ======================================================================

ALTER TABLE public.witness_event ENABLE ROW LEVEL SECURITY;
CREATE POLICY "witness_event_audit_select" ON public.witness_event
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.witness_event_draft ENABLE ROW LEVEL SECURITY;
CREATE POLICY "witness_event_draft_audit_select" ON public.witness_event_draft
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.witness_admin_actions ENABLE ROW LEVEL SECURITY;
CREATE POLICY "witness_admin_actions_audit_select" ON public.witness_admin_actions
  FOR SELECT TO authenticated USING (true);

-- ======================================================================
-- Phase 5: governance core — HIGHEST risk (all SYSTEM_WIDE)
-- ======================================================================

ALTER TABLE public.tickets ENABLE ROW LEVEL SECURITY;
CREATE POLICY "tickets_sys_select" ON public.tickets
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.handoffs ENABLE ROW LEVEL SECURITY;
CREATE POLICY "handoffs_sys_select" ON public.handoffs
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.ticket_notes ENABLE ROW LEVEL SECURITY;
CREATE POLICY "ticket_notes_sys_select" ON public.ticket_notes
  FOR SELECT TO authenticated USING (true);

ALTER TABLE public.ticket_links ENABLE ROW LEVEL SECURITY;
CREATE POLICY "ticket_links_sys_select" ON public.ticket_links
  FOR SELECT TO authenticated USING (true);

-- ============================================================================
-- Rollback (DO NOT UNCOMMENT IN PROD WITHOUT COORDINATOR APPROVAL)
-- ============================================================================
-- Verbatim runnable when uncommented; covers every policy + table above.
--
-- DROP POLICY IF EXISTS "import_anomalies_sys_select" ON public.import_anomalies;
-- DROP POLICY IF EXISTS "action_attribution_log_audit_select" ON public.action_attribution_log;
-- DROP POLICY IF EXISTS "event_sessions_sys_select" ON public.event_sessions;
-- DROP POLICY IF EXISTS "event_domain_responses_sys_select" ON public.event_domain_responses;
-- DROP POLICY IF EXISTS "event_question_responses_sys_select" ON public.event_question_responses;
-- DROP POLICY IF EXISTS "event_diagnostic_summaries_sys_select" ON public.event_diagnostic_summaries;
-- DROP POLICY IF EXISTS "event_session_metadata_sys_select" ON public.event_session_metadata;
-- DROP POLICY IF EXISTS "event_prism_pipeline_jobs_sys_select" ON public.event_prism_pipeline_jobs;
-- DROP POLICY IF EXISTS "prequal_submissions_sys_select" ON public.prequal_submissions;
-- DROP POLICY IF EXISTS "prism_reports_sys_select" ON public.prism_reports;
-- DROP POLICY IF EXISTS "nist_ai_rmf_profiles_tenant_select" ON public.nist_ai_rmf_profiles;
-- DROP POLICY IF EXISTS "nist_ai_rmf_profiles_tenant_insert" ON public.nist_ai_rmf_profiles;
-- DROP POLICY IF EXISTS "nist_ai_rmf_profiles_tenant_update" ON public.nist_ai_rmf_profiles;
-- DROP POLICY IF EXISTS "nist_ai_rmf_profiles_tenant_delete" ON public.nist_ai_rmf_profiles;
-- DROP POLICY IF EXISTS "witness_event_audit_select" ON public.witness_event;
-- DROP POLICY IF EXISTS "witness_event_draft_audit_select" ON public.witness_event_draft;
-- DROP POLICY IF EXISTS "witness_admin_actions_audit_select" ON public.witness_admin_actions;
-- DROP POLICY IF EXISTS "tickets_sys_select" ON public.tickets;
-- DROP POLICY IF EXISTS "handoffs_sys_select" ON public.handoffs;
-- DROP POLICY IF EXISTS "ticket_notes_sys_select" ON public.ticket_notes;
-- DROP POLICY IF EXISTS "ticket_links_sys_select" ON public.ticket_links;
--
-- ALTER TABLE public.persistence_sandbox DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.import_anomalies DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.action_attribution_log DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_sessions DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_domain_responses DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_question_responses DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_diagnostic_summaries DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_session_metadata DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.event_prism_pipeline_jobs DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.prequal_submissions DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.prism_reports DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.nist_ai_rmf_profiles DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.witness_event DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.witness_event_draft DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.witness_admin_actions DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.tickets DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.handoffs DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.ticket_notes DISABLE ROW LEVEL SECURITY;
-- ALTER TABLE public.ticket_links DISABLE ROW LEVEL SECURITY;
