"""
WQ-UNI-2990 — unified scoped-key auth tests.

17 cases covering: per-key scope resolution, header aliases, credential
confusion guard, legacy INNERLIGHT_API_TOKEN env path, timing-safe
resolve_credential, legacy api_key_hash auto-migration, audit log shape.

Run with: python -m pytest tests/auth/test_scoped_keys.py -v
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi.testclient import TestClient


def _reset_orgs_path(tmpdir: Path) -> None:
    """Point monitor.org persistent store at a fresh JSON file."""
    import monitor.org as _org
    _org._ORGS_PATH = str(tmpdir / "orgs.json")


def _mint(org_id_label: str, scopes: list[str]) -> tuple[str, str, str]:
    """Create an org and mint a named scoped key. Returns (org_id, key_id, raw)."""
    from monitor.org import create_org, mint_api_key
    org, _legacy_raw = create_org(org_id_label)
    rec, raw = mint_api_key(org.org_id, label=f"{org_id_label}-key", scopes=scopes)
    return org.org_id, rec.key_id, raw


class AuthScopedKeysTest(unittest.TestCase):

    def setUp(self) -> None:
        # Isolate persistent state per test
        self._tmp = tempfile.TemporaryDirectory()
        _reset_orgs_path(Path(self._tmp.name))
        # Reset legacy env token
        os.environ.pop("INNERLIGHT_API_TOKEN", None)
        import tools.mcp.server.main as _main
        _main._INNERLIGHT_API_TOKEN = ""
        _main._LEGACY_ENV_TOKEN_DEPRECATION_WARNED = False
        self._main = _main
        self.client = TestClient(_main.app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ------------------------------------------------------------------
    # 1. Happy-path: evaluate-scoped key via X-API-Key
    # ------------------------------------------------------------------
    def test_01_evaluate_scope_via_x_api_key(self):
        _org_id, _kid, raw = _mint("acme", ["evaluate"])
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": raw},
            json={"workflow_id": "wf1", "step": {}},
        )
        # evaluate_action returns 200 with a verdict; may 500 on trace writes —
        # we only assert we are NOT 401/403
        self.assertNotIn(r.status_code, (401, 403), r.text)

    # ------------------------------------------------------------------
    # 2. Same key via Authorization: Bearer
    # ------------------------------------------------------------------
    def test_02_evaluate_scope_via_bearer(self):
        _org_id, _kid, raw = _mint("acme", ["evaluate"])
        r = self.client.post(
            "/api/evaluate",
            headers={"Authorization": f"Bearer {raw}"},
            json={"workflow_id": "wf1", "step": {}},
        )
        self.assertNotIn(r.status_code, (401, 403), r.text)

    # ------------------------------------------------------------------
    # 3. missing_credential — no headers
    # ------------------------------------------------------------------
    def test_03_missing_credential(self):
        r = self.client.post("/api/evaluate", json={"workflow_id": "w", "step": {}})
        self.assertEqual(r.status_code, 401)
        self.assertIn("missing_credential", r.text)

    # ------------------------------------------------------------------
    # 4. invalid_credential — garbage key
    # ------------------------------------------------------------------
    def test_04_invalid_credential(self):
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": "ilk_bogus"},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 401)
        self.assertIn("invalid_credential", r.text)

    # ------------------------------------------------------------------
    # 5. scope_denied — evaluate route, submit-only key
    # ------------------------------------------------------------------
    def test_05_scope_denied(self):
        _org_id, _kid, raw = _mint("acme", ["submit"])
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": raw},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 403)
        body = r.json()
        self.assertEqual(body["detail"]["error"], "scope_denied")
        self.assertEqual(body["detail"]["required"], "evaluate")
        self.assertIn("submit", body["detail"]["granted"])

    # ------------------------------------------------------------------
    # 6. ambiguous_credential — same key both headers
    # ------------------------------------------------------------------
    def test_06_ambiguous_same_key_both_headers(self):
        _org_id, _kid, raw = _mint("acme", ["evaluate"])
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": raw, "Authorization": f"Bearer {raw}"},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 401)
        self.assertIn("ambiguous_credential", r.text)

    # ------------------------------------------------------------------
    # 7. ambiguous_credential — different keys each header
    # ------------------------------------------------------------------
    def test_07_ambiguous_different_keys(self):
        _o1, _k1, raw1 = _mint("acme", ["evaluate"])
        _o2, _k2, raw2 = _mint("beta", ["admin"])
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": raw1, "Authorization": f"Bearer {raw2}"},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 401)
        self.assertIn("ambiguous_credential", r.text)

    # ------------------------------------------------------------------
    # 8. admin scope via Bearer opens /api/retention/policies
    # ------------------------------------------------------------------
    def test_08_admin_scope_bearer(self):
        _org_id, _kid, raw = _mint("acme", ["admin"])
        r = self.client.get(
            "/api/retention/policies",
            headers={"Authorization": f"Bearer {raw}"},
        )
        # 501 is the implementation stub; auth passed
        self.assertEqual(r.status_code, 501)

    # ------------------------------------------------------------------
    # 9. export scope allows /api/events/export; evaluate scope does not
    # ------------------------------------------------------------------
    def test_09_export_scope_gating(self):
        _org_id, _kid, raw_eval = _mint("acme", ["evaluate"])
        r1 = self.client.get(
            "/api/events/export",
            headers={"Authorization": f"Bearer {raw_eval}"},
        )
        self.assertEqual(r1.status_code, 403)

        _org_id2, _kid2, raw_exp = _mint("beta", ["export"])
        r2 = self.client.get(
            "/api/events/export",
            headers={"Authorization": f"Bearer {raw_exp}"},
        )
        self.assertNotIn(r2.status_code, (401, 403))

    # ------------------------------------------------------------------
    # 10. Legacy env token admits admin-scope routes
    # ------------------------------------------------------------------
    def test_10_legacy_env_admin_admits(self):
        self._main._INNERLIGHT_API_TOKEN = "legacy-admin-token"
        r = self.client.get(
            "/api/retention/policies",
            headers={"Authorization": "Bearer legacy-admin-token"},
        )
        self.assertEqual(r.status_code, 501)  # passed auth, hit stub
        self.assertIn("Warning", r.headers)
        self.assertIn("INNERLIGHT_API_TOKEN deprecated", r.headers["Warning"])

    # ------------------------------------------------------------------
    # 11. Legacy env token REJECTED on non-admin scopes
    # ------------------------------------------------------------------
    def test_11_legacy_env_rejected_on_evaluate(self):
        self._main._INNERLIGHT_API_TOKEN = "legacy-admin-token"
        r = self.client.post(
            "/api/evaluate",
            headers={"Authorization": "Bearer legacy-admin-token"},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 403)
        self.assertIn("scope_denied", r.text)

    # ------------------------------------------------------------------
    # 12. Legacy env deprecation warning emitted ONCE per process
    # ------------------------------------------------------------------
    def test_12_legacy_deprecation_once(self):
        self._main._INNERLIGHT_API_TOKEN = "legacy-admin-token"
        # Capture logger output
        buf = io.StringIO()
        h = logging.StreamHandler(buf)
        h.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger("innerlight.auth.audit")
        logger.addHandler(h)
        try:
            self.client.get("/api/retention/policies", headers={"Authorization": "Bearer legacy-admin-token"})
            self.client.get("/api/retention/policies", headers={"Authorization": "Bearer legacy-admin-token"})
            self.client.get("/api/retention/policies", headers={"Authorization": "Bearer legacy-admin-token"})
        finally:
            logger.removeHandler(h)
        deprecation_lines = [
            ln for ln in buf.getvalue().splitlines()
            if '"event": "auth_deprecation_warning"' in ln
        ]
        self.assertEqual(len(deprecation_lines), 1, buf.getvalue())

    # ------------------------------------------------------------------
    # 13. resolve_credential is timing-safe (constant-count iteration)
    # ------------------------------------------------------------------
    def test_13_resolve_credential_constant_count(self):
        import hmac as _hmac
        from monitor.org import resolve_credential

        # Seed: two orgs, three keys each (one revoked on each)
        _o1, _k1, raw1_a = _mint("org1", ["evaluate"])
        from monitor.org import mint_api_key, revoke_api_key
        _rec1b, _r1b = mint_api_key(_o1, "k1b", ["submit"])
        _rec1c, _r1c = mint_api_key(_o1, "k1c", ["admin"])
        revoke_api_key(_o1, _rec1c.key_id)

        _o2, _k2, raw2_a = _mint("org2", ["evaluate"])
        _rec2b, _r2b = mint_api_key(_o2, "k2b", ["submit"])
        _rec2c, _r2c = mint_api_key(_o2, "k2c", ["admin"])
        revoke_api_key(_o2, _rec2c.key_id)

        # Count hmac.compare_digest invocations on a known-miss vs known-hit
        calls = {"n": 0}
        real = _hmac.compare_digest

        def counting(a, b):
            calls["n"] += 1
            return real(a, b)

        _hmac.compare_digest = counting
        try:
            calls["n"] = 0
            resolve_credential("ilk_deadbeef")  # miss
            miss = calls["n"]
            calls["n"] = 0
            resolve_credential(raw1_a)  # first-key hit
            hit_first = calls["n"]
            calls["n"] = 0
            resolve_credential(raw2_a)  # last-org first-key hit
            hit_last = calls["n"]
        finally:
            _hmac.compare_digest = real
        # All three comparison counts must be equal — no short-circuit.
        self.assertEqual(miss, hit_first, (miss, hit_first, hit_last))
        self.assertEqual(hit_first, hit_last, (miss, hit_first, hit_last))
        # 2 orgs × (1 seed legacy from create_org + 3 minted) = 8 compares.
        self.assertEqual(miss, 8)

    # ------------------------------------------------------------------
    # 14. Revoked key does not authenticate
    # ------------------------------------------------------------------
    def test_14_revoked_key_rejected(self):
        from monitor.org import revoke_api_key
        org_id, kid, raw = _mint("acme", ["evaluate"])
        revoke_api_key(org_id, kid)
        r = self.client.post(
            "/api/evaluate",
            headers={"X-API-Key": raw},
            json={"workflow_id": "w", "step": {}},
        )
        self.assertEqual(r.status_code, 401)
        self.assertIn("invalid_credential", r.text)

    # ------------------------------------------------------------------
    # 15. load_orgs auto-migrates legacy api_key_hash into ApiKeyRecord
    # ------------------------------------------------------------------
    def test_15_legacy_api_key_hash_auto_migration(self):
        import hashlib
        import json as _json
        import monitor.org as _org
        legacy_raw = "ilk_" + "a" * 64
        legacy_hash = hashlib.sha256(legacy_raw.encode()).hexdigest()
        # Write a pre-WQ-UNI-2990 orgs.json (no api_keys field)
        payload = {
            "org-old": {
                "org_id": "org-old",
                "api_key_hash": legacy_hash,
                "name": "old",
                "created_at": "2024-01-01T00:00:00+00:00",
                "plan_tier": "starter",
                "workflow_quota_ceiling": 1,
                "plan_changed_at": None,
                "billing_webhook_url": None,
                "stripe_customer_id": None,
                "subscription_ends_at": None,
                "payment_grace_deadline": None,
                "starter_expires_at": None,
                "total_submissions": 0,
                "demo_mode": False,
                "enforcement_mode": "observer",
            }
        }
        os.makedirs(os.path.dirname(_org._ORGS_PATH), exist_ok=True)
        with open(_org._ORGS_PATH, "w", encoding="utf-8") as f:
            _json.dump(payload, f)

        orgs = _org.load_orgs()
        self.assertIn("org-old", orgs)
        org = orgs["org-old"]
        self.assertEqual(len(org.api_keys), 1)
        self.assertEqual(org.api_keys[0].label, "legacy")
        self.assertEqual(set(org.api_keys[0].scopes), {"evaluate", "submit"})
        self.assertEqual(org.api_keys[0].hash, legacy_hash)
        # File MUST NOT be mutated by pure read
        with open(_org._ORGS_PATH, "r", encoding="utf-8") as f:
            on_disk = _json.load(f)
        self.assertNotIn("api_keys", on_disk["org-old"])

    # ------------------------------------------------------------------
    # 16. Auth audit log has the 10-field schema and leaks nothing sensitive
    # ------------------------------------------------------------------
    def test_16_audit_log_schema_and_no_secret_leakage(self):
        _org_id, _kid, raw = _mint("acme", ["evaluate"])
        buf = io.StringIO()
        h = logging.StreamHandler(buf)
        h.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger("innerlight.auth.audit")
        logger.addHandler(h)
        try:
            self.client.post(
                "/api/evaluate",
                headers={"X-API-Key": raw},
                json={"workflow_id": "w", "step": {}},
            )
        finally:
            logger.removeHandler(h)

        auth_lines = [ln for ln in buf.getvalue().splitlines() if '"event": "auth"' in ln]
        self.assertTrue(auth_lines, buf.getvalue())
        rec = json.loads(auth_lines[-1])
        self.assertEqual(
            set(rec.keys()),
            {"event", "ts", "route", "method", "org_id", "key_id",
             "scope_required", "scope_granted", "header_used", "status"},
        )
        # Never leak raw key or its hash
        import hashlib
        raw_hash = hashlib.sha256(raw.encode()).hexdigest()
        self.assertNotIn(raw, buf.getvalue())
        self.assertNotIn(raw_hash, buf.getvalue())

    # ------------------------------------------------------------------
    # 17. rotate_api_key preserves (org, raw_key) return + revokes prior
    # ------------------------------------------------------------------
    def test_17_rotate_api_key_signature_and_revocation(self):
        from monitor.org import create_org, rotate_api_key, resolve_credential
        org, old_raw = create_org("rot")
        # Old key authenticates (legacy-labelled, scopes evaluate+submit)
        hit_before = resolve_credential(old_raw)
        self.assertIsNotNone(hit_before)

        result = rotate_api_key(org.org_id)
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)
        new_org, new_raw = result
        self.assertEqual(new_org.org_id, org.org_id)
        self.assertNotEqual(new_raw, old_raw)

        # Old raw no longer resolves; new raw does.
        self.assertIsNone(resolve_credential(old_raw))
        hit_after = resolve_credential(new_raw)
        self.assertIsNotNone(hit_after)
        # Scopes preserved on the replacement key
        _new_org_returned, new_rec = hit_after
        self.assertEqual(set(new_rec.scopes), {"evaluate", "submit"})


if __name__ == "__main__":
    unittest.main()
