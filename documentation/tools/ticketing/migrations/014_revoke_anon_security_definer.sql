-- WQ-UNI-3468: revoke anon/authenticated EXECUTE on witness_event_admin_wipe SECURITY DEFINER.
--
-- Surfaced by Supabase advisory id=anon_security_definer_function_executable +
-- authenticated_security_definer_function_executable after WQ-UNI-3466 RLS apply.
--
-- Function remains SECURITY DEFINER (required: writes to witness_admin_actions audit
-- log with current_user; INVOKER would break the audit trail). Only EXECUTE permission
-- is locked down — anon + authenticated + PUBLIC stripped; service_role retained.
--
-- Sole production caller: tools/witness/backfill_event.py:242 (admin_wipe_all) — already
-- authenticates with service_role key, so caller-side is unaffected.
--
-- Rollback (commented at bottom): re-grant EXECUTE to anon + authenticated if needed.
-- ============================================================================

REVOKE EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) FROM anon;
REVOKE EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) FROM authenticated;
GRANT  EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) TO   service_role;

-- ============================================================================
-- Rollback (DO NOT UNCOMMENT IN PROD WITHOUT COORDINATOR APPROVAL)
-- ============================================================================
-- GRANT EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) TO PUBLIC;
-- GRANT EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) TO anon;
-- GRANT EXECUTE ON FUNCTION public.witness_event_admin_wipe(text) TO authenticated;
