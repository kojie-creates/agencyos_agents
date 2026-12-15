"""Shared EVF test fixtures — WQ-UNI-3193 + WQ-UNI-3194.

Provides ``auth_headers`` and ``customer_id`` fixtures used by EVF
REST-layer tests after the X-API-Key auth requirement on
submit / validate-partial / form-context (3193) and the explicit
ERR_EVF_MISSING_CUSTOMER_ID 422 (3194).

Pattern mirrors the existing
``runtime/evf/tests/test_wq_uni_p0_sessions_list.py`` ``_org_and_api_key``
fixture: redirect ``monitor.org._ORGS_PATH`` to a temp file, mint a
fresh test org, return the raw ``ilk_...`` key.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid

import pytest


@pytest.fixture
def evf_test_api_key():
    """Mint a fresh test-tenant ``ilk_...`` key isolated to a tmp orgs.json."""
    import monitor.org as org_mod

    with tempfile.TemporaryDirectory() as d:
        original = org_mod._ORGS_PATH
        org_mod._ORGS_PATH = os.path.join(d, "orgs.json")
        with open(org_mod._ORGS_PATH, "w", encoding="utf-8") as f:
            json.dump({}, f)
        try:
            _, raw_key = org_mod.create_org("evf-test-tenant")
            yield raw_key
        finally:
            org_mod._ORGS_PATH = original


@pytest.fixture
def auth_headers(evf_test_api_key) -> dict[str, str]:
    """Header dict carrying the test ``X-API-Key`` for EVF REST calls."""
    return {"X-API-Key": evf_test_api_key}


@pytest.fixture
def customer_id() -> str:
    """Stable opaque customer_id (UUID v4) for submit-path tests."""
    return str(uuid.uuid4())
