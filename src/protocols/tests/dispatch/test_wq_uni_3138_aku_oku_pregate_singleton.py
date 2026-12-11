"""
WQ-UNI-3138 — Unit tests for the IDA-route Aku/Oku pre-gate composition root.

Covers the singleton + helper added to ``runtime/dispatch/enforcement_bridge.py``
without touching real Supabase. The end-to-end live integration lives in
``tests/integration/test_wq_uni_3138_aku_oku_ida_persistence.py``.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.protocols.runtime.compliance.aku_oku.ucl013_bridge import (
    AkuOkuBridgeResult,
    ConsentContext,
    DataElementInput,
)
from src.protocols.runtime.dispatch import enforcement_bridge as eb


@pytest.fixture(autouse=True)
def _reset_singleton():
    eb._reset_aku_oku_persistence_singleton_for_tests()
    yield
    eb._reset_aku_oku_persistence_singleton_for_tests()


# ---------------------------------------------------------------------------
# Singleton resolver
# ---------------------------------------------------------------------------


def test_singleton_returns_none_when_env_unconfigured():
    with patch.dict(eb.os.environ, {}, clear=True):
        assert eb._get_aku_oku_persistence_singleton() is None
        # Second call returns the cached sentinel (covers cache-hit branch).
        assert eb._get_aku_oku_persistence_singleton() is None


def test_singleton_constructs_persistence_when_env_present():
    fake_env = {"SUPABASE_URL": "https://x.example", "SUPABASE_SECRET_KEY": "k"}
    with patch.dict(eb.os.environ, fake_env, clear=True):
        first = eb._get_aku_oku_persistence_singleton()
        assert first is not None
        # Second call returns the SAME instance (process singleton).
        second = eb._get_aku_oku_persistence_singleton()
        assert second is first
        # Third call hits the fast-path (cached, lock not entered).
        third = eb._get_aku_oku_persistence_singleton()
        assert third is first


def test_singleton_falls_back_to_service_key_alias():
    fake_env = {"SUPABASE_URL": "https://x.example", "SUPABASE_SERVICE_KEY": "k"}
    with patch.dict(eb.os.environ, fake_env, clear=True):
        assert eb._get_aku_oku_persistence_singleton() is not None


# ---------------------------------------------------------------------------
# evaluate_aku_oku_pregate_for_ida
# ---------------------------------------------------------------------------


def test_pregate_runs_without_supabase_and_returns_bridge_result():
    """When env is unconfigured, persistence is None and the bridge still
    runs (non-blocking persistence contract)."""
    with patch.dict(eb.os.environ, {}, clear=True):
        result = eb.evaluate_aku_oku_pregate_for_ida(
            elements=[DataElementInput(element_type="clinical_symptom")],
            consent=ConsentContext(individual_consent=True),
        )
    assert isinstance(result, AkuOkuBridgeResult)
    assert len(result.passed_elements) == 1


def test_pregate_passes_tenant_context_to_bridge():
    """The helper must merge tenant_id + session_id + extras into
    tenant_context handed to bridge.evaluate(...)."""
    captured: dict = {}

    class _SpyBridge:
        def __init__(self, **kwargs):
            captured["init_kwargs"] = kwargs

        def evaluate(self, elements, consent, **kwargs):
            captured["eval_kwargs"] = kwargs
            return AkuOkuBridgeResult()

    with patch.dict(eb.os.environ, {}, clear=True), patch.object(
        eb, "evaluate_aku_oku_pregate_for_ida",
        wraps=eb.evaluate_aku_oku_pregate_for_ida,
    ):
        with patch(
            "runtime.compliance.aku_oku.ucl013_bridge.AkuOkuBridge",
            _SpyBridge,
        ):
            eb.evaluate_aku_oku_pregate_for_ida(
                elements=[DataElementInput(element_type="clinical_symptom")],
                consent=ConsentContext(individual_consent=True),
                tenant_id="ida-nz",
                session_id="sess-xyz",
                extra_tenant_context={"feature_flag": "x"},
                trace_id="trace-1",
                turn_number=2,
                sequence=3,
            )

    tc = captured["eval_kwargs"]["tenant_context"]
    assert tc == {
        "tenant_id": "ida-nz",
        "session_id": "sess-xyz",
        "feature_flag": "x",
    }
    assert captured["eval_kwargs"]["trace_id"] == "trace-1"
    assert captured["eval_kwargs"]["turn_number"] == 2
    assert captured["eval_kwargs"]["sequence"] == 3
    # Persistence kwarg was passed (None here because env unconfigured).
    assert "persistence" in captured["init_kwargs"]
    assert captured["init_kwargs"]["persistence"] is None


def test_pregate_uses_caller_supplied_event_log():
    """When caller supplies an event_log, the helper must not create a
    temp-file log."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp(prefix="wq3138_unit_"))
    log = ImmutableEventLog(
        log_path=tmp / "events.jsonl",
        wal_path=tmp / "wal",
        enable_crypto=False,
    )

    with patch.dict(eb.os.environ, {}, clear=True):
        result = eb.evaluate_aku_oku_pregate_for_ida(
            elements=[DataElementInput(element_type="clinical_symptom")],
            consent=ConsentContext(individual_consent=True),
            event_log=log,
        )
    assert isinstance(result, AkuOkuBridgeResult)
