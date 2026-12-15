"""
WQ-UNI-3138 — IDA tenant Aku/Oku pre-gate composition root integration.

Drives the production IDA-route entry point
(``runtime.dispatch.enforcement_bridge.evaluate_aku_oku_pregate_for_ida``)
end-to-end against real Supabase and asserts that ≥1 row lands in each of
``aku_oku_classifications``, ``aku_oku_authority_decisions``, and
``aku_oku_trace_records`` carrying ``tenant_id="ida-nz"`` in the
``metadata`` JSON column.

Per memory ``feedback_verify_subagent_supabase_writes`` and the architect
REQ table this test uses NO mocks for the Supabase write path; the
persistence singleton is the live AkuOkuSupabasePersistence pointed at the
project Supabase instance via SUPABASE_URL + SUPABASE_SECRET_KEY.

Skipped when Supabase env vars are not configured (CI matrices that do not
hold the secret_key).
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Optional

import pytest
import requests

# Load .env so SUPABASE_URL + SUPABASE_SECRET_KEY are present when this test
# runs outside an environment that already injects them (matches the loader
# pattern used by tools/secret_loader.py and innerlight_mcp.py).
try:
    from tools.secret_loader import _load_dotenv as _load_orin_dotenv
    _load_orin_dotenv()
except Exception:  # pragma: no cover - defensive
    pass

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
)
from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
    ConsentContext,
    DataElementInput,
)
from src.protocols.runtime.dispatch.enforcement_bridge import (
    _get_aku_oku_persistence_singleton,
    _reset_aku_oku_persistence_singleton_for_tests,
    evaluate_aku_oku_pregate_for_ida,
)


# ---------------------------------------------------------------------------
# Supabase env gating
# ---------------------------------------------------------------------------

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = (
    os.environ.get("SUPABASE_SECRET_KEY", "")
    or os.environ.get("SUPABASE_SERVICE_KEY", "")
)

pytestmark = pytest.mark.skipif(
    not (SUPABASE_URL and SUPABASE_KEY),
    reason="WQ-UNI-3138: requires SUPABASE_URL + SUPABASE_SECRET_KEY in env.",
)


# ---------------------------------------------------------------------------
# Helpers — direct Supabase REST queries used only for assertions / cleanup.
# ---------------------------------------------------------------------------


def _headers() -> dict:
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }


def _select(table: str, query: str) -> list[dict[str, Any]]:
    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/{table}?{query}"
    resp = requests.get(url, headers=_headers(), timeout=10)
    resp.raise_for_status()
    return resp.json()


def _delete(table: str, query: str) -> None:
    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/{table}?{query}"
    resp = requests.delete(url, headers=_headers(), timeout=10)
    # Tolerate 404 — rows may not exist on a fresh tenant.
    if resp.status_code not in (200, 204, 404):
        resp.raise_for_status()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def session_id() -> str:
    """Unique session id so this test's rows are isolatable for cleanup."""
    return f"wq3138_{uuid.uuid4().hex[:12]}"


@pytest.fixture(autouse=True)
def _reset_singleton_around_test():
    """Force the persistence singleton to be re-resolved each test so env
    changes / cleanup are honoured deterministically."""
    _reset_aku_oku_persistence_singleton_for_tests()
    yield
    _reset_aku_oku_persistence_singleton_for_tests()


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------


def test_ida_route_persists_classification_authority_and_trace(session_id: str):
    """Drive the IDA-route pre-gate; assert rows land in all 3 tables.

    The element type ``moko_kauae_image`` is an O-category element under the
    DEFAULT_CLASSIFICATION_RULES, which guarantees ``should_trace_classification``
    returns True and a trace row is persisted.
    """
    # REQ-1: persistence singleton resolved at composition root.
    persistence = _get_aku_oku_persistence_singleton()
    assert persistence is not None, (
        "IDA composition root must resolve a live AkuOkuSupabasePersistence "
        "singleton when SUPABASE_URL + SUPABASE_SECRET_KEY are configured."
    )

    # REQ-2 + REQ-3: drive the single production call site for the IDA tenant
    # with tenant_context={"tenant_id": "ida-nz", "session_id": ...}.
    result = evaluate_aku_oku_pregate_for_ida(
        elements=[
            DataElementInput(
                element_type="moko_kauae_image",
                element_id=f"{session_id}_moko",
            ),
        ],
        consent=ConsentContext(
            individual_consent=True,
            collective_consent=True,
            specific_authority="InDA_certified_tikanga_authority",
            o_category_type="moko_kauae",
        ),
        session_id=session_id,
    )

    # Pre-gate semantics: O-category with dual consent + specific authority
    # passes — but regardless of pass/block, all three rows must land because
    # classification + authority + trace are persisted on every O-category
    # evaluation.
    assert len(result.passed_elements) + len(result.blocked_elements) == 1

    # Cleanup hook — even if assertions below fail, this isolates the test's
    # rows so re-runs don't accumulate state.
    try:
        # REQ-4: ≥1 row each in aku_oku_classifications / authority_decisions /
        # trace_records carrying tenant_id="ida-nz" via metadata.
        classifications = _select(
            "aku_oku_classifications",
            f"metadata->>session_id=eq.{session_id}&select=id,metadata",
        )
        assert len(classifications) >= 1, (
            f"Expected ≥1 aku_oku_classifications row for session_id={session_id}"
        )
        for row in classifications:
            assert row["metadata"].get("tenant_id") == "ida-nz"

        authority_decisions = _select(
            "aku_oku_authority_decisions",
            f"metadata->>session_id=eq.{session_id}&select=id,metadata,passed",
        )
        assert len(authority_decisions) >= 1, (
            f"Expected ≥1 aku_oku_authority_decisions row for "
            f"session_id={session_id}"
        )
        for row in authority_decisions:
            assert row["metadata"].get("tenant_id") == "ida-nz"

        trace_records = _select(
            "aku_oku_trace_records",
            f"data_element_id=eq.{session_id}_moko&select=trace_id,data_element_id",
        )
        assert len(trace_records) >= 1, (
            f"Expected ≥1 aku_oku_trace_records row for "
            f"data_element_id={session_id}_moko"
        )
    finally:
        _delete(
            "aku_oku_trace_records",
            f"data_element_id=eq.{session_id}_moko",
        )
        _delete(
            "aku_oku_authority_decisions",
            f"metadata->>session_id=eq.{session_id}",
        )
        _delete(
            "aku_oku_classifications",
            f"metadata->>session_id=eq.{session_id}",
        )
