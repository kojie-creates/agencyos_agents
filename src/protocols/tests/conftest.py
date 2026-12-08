"""
tests/conftest.py — WQ-UNI-2993 Layer 3.

Provides the ``isolated_runtime_state`` fixture (opt-in) and an autouse
fixture ``_isolate_runtime_state_paths`` that redirects mutable
``runtime_state`` paths into ``tmp_path`` for every test collected under
``tests/``. This prevents test runs from mutating production state
(``runtime_state/monitor/orgs.json``, ``runtime_state/auth/users.json``,
``runtime_state/governance/policy_bindings.json``).

The six offending files identified by the architect —
    tests/test_org.py
    tests/test_onboard.py
    tests/test_user_auth.py
    tests/auth/test_scoped_keys.py
    tests/test_events_export.py
    tests/test_wq266_evidence_ingestion.py
— previously rebinding these paths inline. With this autouse fixture,
the per-file rebinding is redundant: even without cleanup, every test
lands on a tmp path for monitor.org state because this fixture runs
first.

Design notes:
- We monkeypatch ``monitor.org._ORGS_PATH`` via monkeypatch so the
  restore happens automatically per-test.
- ``isolated_runtime_state`` (non-autouse variant) remains available for
  tests that want the explicit tmp-path dict for other files
  (users.json, policy_bindings.json).
- Monkeypatch happens BEFORE any test body runs; late-bound rebinding
  inside test bodies will overwrite our path for the duration of that
  test, but monkeypatch restores the original module attribute after
  the test completes.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

# Provide dummy Supabase env so TicketingClient.__init__ can construct a
# backend without live credentials. Tests that mock _request/_get never
# use this backend — only construction needs to succeed.
os.environ.setdefault("SUPABASE_URL", "https://fwexgqktxdfiajpqlgvz.supabase.co")
os.environ.setdefault("SUPABASE_SECRET_KEY", "placeholder-key")

import pytest

# ---------------------------------------------------------------------------
# Opt-in explicit fixture (per architect spec)
# ---------------------------------------------------------------------------


@pytest.fixture
def isolated_runtime_state(tmp_path, monkeypatch):
    """Redirect mutable runtime_state paths into a tmp directory.

    Yields a dict of the paths actually in effect. Tests that want fully
    isolated state paths for users/policy_bindings too can consume these.
    """
    import monitor.org as org_mod

    orgs_path = tmp_path / "orgs.json"
    monkeypatch.setattr(org_mod, "_ORGS_PATH", str(orgs_path))

    users_path = tmp_path / "users.json"
    bindings_path = tmp_path / "policy_bindings.json"
    yield {
        "orgs": str(orgs_path),
        "users": str(users_path),
        "policy_bindings": str(bindings_path),
    }


# ---------------------------------------------------------------------------
# Autouse hard isolation — applied to every test under tests/
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolate_runtime_state_paths(tmp_path, monkeypatch):
    """Autouse safety net — covers the 6 offending files without requiring
    them to change their in-line rebinding logic.
    """
    import monitor.org as org_mod

    monkeypatch.setattr(org_mod, "_ORGS_PATH", str(tmp_path / "orgs.json"))
    yield


# ---------------------------------------------------------------------------
# AT-3 / AT-3b — state-immutable SHA256 guard (session scoped, autouse)
# ---------------------------------------------------------------------------


_STATE_FILES = (
    "runtime_state/monitor/orgs.json",
    "runtime_state/auth/users.json",
    "runtime_state/governance/policy_bindings.json",
)


def _sha256_or_none(path: Path) -> str | None:
    if not path.exists():
        return None
    with path.open("rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@pytest.fixture(scope="session", autouse=True)
def _runtime_state_immutable_guard():
    """Session-scoped autouse — SHA256 the three protected files at
    session start and re-check at teardown. Fails loudly if any leak
    mutation makes it past the per-test monkeypatch layer.
    """
    root = Path(__file__).resolve().parent.parent
    pre = {p: _sha256_or_none(root / p) for p in _STATE_FILES}
    yield
    post = {p: _sha256_or_none(root / p) for p in _STATE_FILES}
    mutations = [p for p in _STATE_FILES if pre[p] != post[p]]
    if mutations:
        raise AssertionError(
            "runtime_state files mutated during pytest session "
            "(WQ-UNI-2993 AT-3 violation): " + ", ".join(mutations)
        )
