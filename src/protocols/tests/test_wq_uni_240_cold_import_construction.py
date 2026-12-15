"""
WQ-UNI-240 regression: ImmutableEventLog must be constructible from a cold
import of the module without any prior method call warming up a local import
of get_breach_handler.

Pre-fix symptom: ImmutableEventLog.__init__ called get_breach_handler() but
only imported it locally inside one method, so cold construction raised
NameError: name 'get_breach_handler' is not defined.

Post-fix: get_breach_handler is imported at module scope.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path


def test_get_breach_handler_is_module_level_symbol() -> None:
    """WQ-UNI-240 AC#1: the symbol must resolve at module load time."""
    # Force a cold reload so no prior test activity can pre-warm the namespace.
    for mod_name in list(sys.modules):
        if mod_name.startswith("runtime.state.immutable_event_log"):
            del sys.modules[mod_name]

    iel = importlib.import_module("runtime.state.immutable_event_log")
    assert hasattr(iel, "get_breach_handler"), (
        "runtime.state.immutable_event_log.get_breach_handler must be a "
        "module-level name (WQ-UNI-240)."
    )
    assert callable(iel.get_breach_handler)


def test_immutable_event_log_cold_construction(tmp_path: Path) -> None:
    """WQ-UNI-240 AC#4: ImmutableEventLog() must construct cleanly from a
    cold import — no NameError, no warm-up method invocation required."""
    for mod_name in list(sys.modules):
        if mod_name.startswith("runtime.state.immutable_event_log"):
            del sys.modules[mod_name]

    iel = importlib.import_module("runtime.state.immutable_event_log")
    log = iel.ImmutableEventLog(
        log_path=tmp_path / "cold.jsonl",
        fallback_path=tmp_path / "cold_fallback.jsonl",
        wal_path=tmp_path / "wal",
        enable_crypto=False,
    )
    # Confirm the breach handler wire-up actually ran.
    assert log._breach_handler is not None
