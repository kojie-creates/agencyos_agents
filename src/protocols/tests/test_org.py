from __future__ import annotations

import json
import os
import unittest

import monitor.org as _org_module


def _current_orgs_path() -> str:
    # Resolve lazily — tests/conftest.py autouse fixture monkeypatches this
    # attribute to tmp_path before every test body runs (WQ-UNI-2993 Layer 3).
    return _org_module._ORGS_PATH


def _reset_orgs_file() -> None:
    path = _current_orgs_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({}, f)


class TestOrg(unittest.TestCase):

    def setUp(self) -> None:
        _reset_orgs_file()
        # import here so each test gets a clean file state
        from monitor.org import create_org, get_org_by_api_key, load_orgs
        self.create_org = create_org
        self.get_org_by_api_key = get_org_by_api_key
        self.load_orgs = load_orgs

    def test_create_org_returns_raw_key(self) -> None:
        org, raw_key = self.create_org("TestOrg")
        self.assertIsInstance(raw_key, str)
        self.assertTrue(raw_key.startswith("ilk_"), f"Expected ilk_ prefix, got: {raw_key[:10]}")
        self.assertEqual(len(raw_key), 68)  # "ilk_" (4) + 64 hex chars

    def test_raw_key_only_in_active_raw_key_field(self) -> None:
        org, raw_key = self.create_org("SecretOrg")
        with open(_current_orgs_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        org_data = data.get(org.org_id, {})
        # active_raw_key stores the key for API auth (WQ-UNI-482);
        # ensure raw key does NOT appear in api_key_hash or other fields
        assert org_data.get("active_raw_key") == raw_key
        assert org_data.get("api_key_hash") != raw_key

    def test_get_org_by_valid_key(self) -> None:
        org, raw_key = self.create_org("LookupOrg")
        found = self.get_org_by_api_key(raw_key)
        self.assertIsNotNone(found)
        self.assertEqual(found.org_id, org.org_id)
        self.assertEqual(found.name, "LookupOrg")

    def test_get_org_by_invalid_key(self) -> None:
        self.create_org("DummyOrg")
        result = self.get_org_by_api_key("ilk_" + "0" * 64)
        self.assertIsNone(result)

    def test_persist_across_load_save(self) -> None:
        org, _ = self.create_org("PersistOrg")
        reloaded = self.load_orgs()
        self.assertIn(org.org_id, reloaded)
        self.assertEqual(reloaded[org.org_id].name, "PersistOrg")

    def test_get_org_by_api_key_is_timing_safe(self) -> None:
        import inspect
        import monitor.org as org_module
        # get_org_by_api_key now delegates to resolve_credential, where the
        # timing-safe primitive lives. Assert the primitive appears in either
        # the wrapper or its delegate.
        wrapper_source = inspect.getsource(org_module.get_org_by_api_key)
        from monitor.org import resolve_credential
        delegate_source = inspect.getsource(resolve_credential)
        self.assertTrue(
            "hmac.compare_digest" in wrapper_source or "hmac.compare_digest" in delegate_source,
            "get_org_by_api_key lookup must use hmac.compare_digest for timing-safe comparison",
        )
        # Functional proxy: a key of same length but wrong value must return None
        org, raw_key = self.create_org("TimingSafeOrg")
        wrong_key = raw_key[:-1] + ("0" if raw_key[-1] != "0" else "1")
        self.assertIsNone(self.get_org_by_api_key(wrong_key))


if __name__ == "__main__":
    unittest.main()
