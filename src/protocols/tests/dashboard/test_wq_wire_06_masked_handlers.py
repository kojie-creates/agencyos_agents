"""WQ-WIRE-06 — NON-DEMO handler tests for the two in-ticket masked-handler fixes.

Root bug class: a handler guards on `hasattr(module, "ClassName")` (class-exists,
always-ish) then calls a read method on an INSTANCE that lacks it -> AttributeError ->
caught -> empty/0 in prod, seed in DEMO_MODE. These tests exercise the NON-DEMO path
explicitly (DEMO_MODE patched False); a demo pass would prove nothing.

REQ-06-001: dashboard/server.py _handle_enforcement_status — exception_count was
  len(ExceptionRegistry().get_all()); .get_all() does NOT exist -> always 0 in prod.
  Fixed to .get_all_records() (real method).
REQ-06-002: dashboard/server.py _handle_external_actions — called
  ExternalActionInventory() (class does not exist) -> [] in prod. Fixed to
  ExternalActionInventoryStore() whose real get_all() exists.
"""
from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

try:
    from dashboard.server import Handler
except ImportError as exc:  # pragma: no cover - import guard
    pytest.fail(f"Failed to import dashboard.server: {exc}")

import runtime.compliance.invariant.exception_registry as er
import runtime.admissibility.external_action_inventory as eai


class _CapturingHandler:
    """Lightweight stand-in binding the real handler bodies plus capture hooks,
    avoiding a live HTTP server while exercising the exact handler code."""

    def __init__(self):
        self.json_payload = None
        self.error_status = None
        self.error_payload = None

    def _serve_json(self, payload):
        self.json_payload = payload

    def _serve_error(self, status, payload):
        self.error_status = status
        self.error_payload = payload

    _handle_enforcement_status = Handler._handle_enforcement_status
    _handle_external_actions = Handler._handle_external_actions


# ── REQ-06-001 — enforcement-status exception_count ──────────────────────────

def test_enforcement_status_uses_real_get_all_records():
    """REQ-06-001: non-demo path counts exceptions via the REAL get_all_records();
    a fresh registry returns 0 without raising (no AttributeError mask)."""
    reg = er.ExceptionRegistry()
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch.object(er, "ExceptionRegistry", return_value=reg):
        h._handle_enforcement_status()

    assert h.error_status is None, h.error_payload
    assert h.json_payload is not None
    assert h.json_payload["exception_count"] == len(reg.get_all_records())


def test_enforcement_status_reflects_populated_registry():
    """REQ-06-001: when get_all_records returns records, the count reflects them
    (proves the real read path is wired, not a masked 0)."""
    reg = MagicMock()
    reg.get_all_records.return_value = [object(), object(), object()]
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch.object(er, "ExceptionRegistry", return_value=reg):
        h._handle_enforcement_status()

    assert h.error_status is None, h.error_payload
    assert h.json_payload["exception_count"] == 3
    reg.get_all_records.assert_called_once()


def test_enforcement_status_old_get_all_would_have_failed():
    """Regression guard: the old call (.get_all) is not a real method on the
    registry, confirming the prior code was AttributeError-masked."""
    assert not hasattr(er.ExceptionRegistry, "get_all")
    assert hasattr(er.ExceptionRegistry, "get_all_records")


# ── REQ-06-002 — external-actions ────────────────────────────────────────────

def test_external_actions_uses_real_store_class():
    """REQ-06-002: non-demo path resolves ExternalActionInventoryStore().get_all()
    (the real class+method); returns a list without raising."""
    store = eai.ExternalActionInventoryStore()
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch.object(eai, "ExternalActionInventoryStore", return_value=store):
        h._handle_external_actions()

    assert h.error_status is None, h.error_payload
    assert h.json_payload is not None
    assert isinstance(h.json_payload["actions"], list)


def test_external_actions_returns_store_records():
    """REQ-06-002: handler returns whatever the real store get_all() yields."""
    store = MagicMock()
    store.get_all.return_value = [{"id": "a1"}, {"id": "a2"}]
    h = _CapturingHandler()
    with patch("dashboard.server.DEMO_MODE", False), \
         patch.object(eai, "ExternalActionInventoryStore", return_value=store):
        h._handle_external_actions()

    assert h.error_status is None, h.error_payload
    assert h.json_payload["actions"] == [{"id": "a1"}, {"id": "a2"}]
    store.get_all.assert_called_once()


def test_external_actions_old_class_name_did_not_exist():
    """Regression guard: the old class name (ExternalActionInventory) does not
    exist; the real store class does and exposes get_all."""
    assert not hasattr(eai, "ExternalActionInventory")
    assert hasattr(eai, "ExternalActionInventoryStore")
    assert hasattr(eai.ExternalActionInventoryStore, "get_all")
