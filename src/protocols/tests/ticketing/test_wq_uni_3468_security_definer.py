"""WQ-UNI-3468 — tests for SECURITY DEFINER permission lockdown on witness_evf_admin_wipe.

These tests are STATIC permission assertions. Live PostgREST RPC tests (anon-denied,
service_role-allowed) require Supabase URL + keys at runtime and are skipped if
SUPABASE_URL or SUPABASE_PUBLIC_KEY are unavailable.
"""
from __future__ import annotations

import os
from pathlib import Path
import pytest


MIGRATION_PATH = Path(__file__).resolve().parents[2] / "tools" / "ticketing" / "migrations" / "014_revoke_anon_security_definer.sql"


def test_migration_file_exists():
    assert MIGRATION_PATH.is_file(), f"missing migration file: {MIGRATION_PATH}"


def test_migration_revokes_from_public():
    text = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "REVOKE EXECUTE ON FUNCTION public.witness_evf_admin_wipe(text) FROM PUBLIC;" in text


def test_migration_revokes_from_anon():
    text = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "REVOKE EXECUTE ON FUNCTION public.witness_evf_admin_wipe(text) FROM anon;" in text


def test_migration_revokes_from_authenticated():
    text = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "REVOKE EXECUTE ON FUNCTION public.witness_evf_admin_wipe(text) FROM authenticated;" in text


def test_migration_grants_to_service_role():
    text = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "GRANT  EXECUTE ON FUNCTION public.witness_evf_admin_wipe(text) TO   service_role;" in text


def test_migration_has_rollback_section():
    text = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "Rollback" in text
    assert "-- GRANT EXECUTE ON FUNCTION public.witness_evf_admin_wipe(text) TO anon;" in text


@pytest.mark.skipif(
    not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_PUBLIC_KEY")),
    reason="live PostgREST creds unavailable",
)
def test_anon_rpc_call_denied():
    """Live test: anon RPC call to witness_evf_admin_wipe should return 401/403."""
    import requests
    url = f"{os.environ['SUPABASE_URL']}/rest/v1/rpc/witness_evf_admin_wipe"
    headers = {
        "apikey": os.environ["SUPABASE_PUBLIC_KEY"],
        "Authorization": f"Bearer {os.environ['SUPABASE_PUBLIC_KEY']}",
        "Content-Type": "application/json",
    }
    r = requests.post(url, headers=headers, json={"p_chain_id": "test_should_be_denied"}, timeout=5)
    assert r.status_code in (401, 403, 404), f"expected 401/403/404, got {r.status_code}: {r.text}"


@pytest.mark.skipif(
    not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SECRET_KEY")),
    reason="live service_role creds unavailable",
)
def test_service_role_rpc_call_permitted_at_perm_level():
    """Live test: service_role RPC call should NOT be denied at the permission layer.

    We pass an obviously-non-existent chain_id so the function body short-circuits;
    we only assert the call is not 401/403. Status 200 or function-level error are
    both acceptable here — we are testing the permission grant, not the function body.
    """
    import requests
    url = f"{os.environ['SUPABASE_URL']}/rest/v1/rpc/witness_evf_admin_wipe"
    headers = {
        "apikey": os.environ["SUPABASE_SECRET_KEY"],
        "Authorization": f"Bearer {os.environ['SUPABASE_SECRET_KEY']}",
        "Content-Type": "application/json",
    }
    r = requests.post(url, headers=headers, json={"p_chain_id": "nonexistent_chain_xyz"}, timeout=5)
    # 200 or 400-499 (other than 401/403) accepted; 401/403 is the failure mode
    assert r.status_code not in (401, 403), f"service_role denied at perm layer: {r.status_code}: {r.text}"
