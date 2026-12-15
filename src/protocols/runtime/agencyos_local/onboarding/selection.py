"""Onboarding mode selection storage (WQ-UNI-3304).

In-memory thread-safe selection storage. Persistent on-disk storage is
deferred to a follow-up engineering ticket; this module owns the in-process
read/write contract that endpoint agent (WQ-UNI-3299) and preflight
(WQ-UNI-3308) consume via ``current_mode()`` / ``record_selection()``.
"""

from __future__ import annotations

import threading

from src.protocols.runtime.agencyos_local.onboarding.eligibility import is_mode_change_allowed
from src.protocols.runtime.agencyos_local.onboarding.modes import DEFAULT_MODE, Mode

_lock = threading.RLock()
_selected: Mode | None = None
_enterprise_enrolled: bool = False


class ModeSelectionError(RuntimeError):
    """Raised when a mode change violates eligibility rules."""


def current_mode() -> Mode:
    """Return the active onboarding mode.

    If no selection has been recorded, returns ``DEFAULT_MODE`` (Mode.M2).
    Enterprise enrolment forces Mode.M5 regardless of recorded selection.
    """
    with _lock:
        if _enterprise_enrolled:
            return Mode.M5
        return _selected if _selected is not None else DEFAULT_MODE


def record_selection(mode: Mode) -> Mode:
    """Record an onboarding mode selection.

    Returns the resulting active mode. Raises ``ModeSelectionError`` if the
    transition violates :func:`is_mode_change_allowed`.
    """
    global _selected
    with _lock:
        current = current_mode()
        if not is_mode_change_allowed(current, mode, _enterprise_enrolled):
            raise ModeSelectionError(
                f"Mode change {current.value} -> {mode.value} not allowed "
                f"(enterprise_enrolled={_enterprise_enrolled})"
            )
        if _enterprise_enrolled:
            return Mode.M5
        _selected = mode
        return _selected


def reset_selection() -> None:
    """Clear stored selection and enterprise enrolment. Test-support hook."""
    global _selected, _enterprise_enrolled
    with _lock:
        _selected = None
        _enterprise_enrolled = False


def set_enterprise_enrolment(enrolled: bool) -> Mode:
    """Set enterprise enrolment flag.

    Enrolment forces and locks Mode.M5 via :func:`current_mode`. Stored
    user selection is left untouched so un-enrolment restores the prior
    (or default) selection.
    """
    global _enterprise_enrolled
    with _lock:
        _enterprise_enrolled = bool(enrolled)
        return current_mode()
