"""
WQ-UNI-454 / WQ-UNI-3469 -- UK DUAA Section 80 Secretary of State Powers (Art 22D).

Provides a data record for Secretary of State regulations issued under Art 22D
and a date-aware loader that reads from the SI registry JSON file.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SecretaryOfStateRegulations:
    """
    Record of Art 22D regulations applicable to a given assessment.

    Fields:
        instrument_reference:  Reference to the statutory instrument (e.g., "SI 2026/1234").
        title:                 Title of the regulations.
        issued_at:             ISO8601 date the regulations were issued.
        in_force_at:           ISO8601 date the regulations came into force.
        summary:               Summary of the regulatory provisions.
        category_additions:    Significant decision categories added by this SI (Art 22A(6)).
        safeguard_specifications: Additional safeguard requirements specified by this SI.
    """
    instrument_reference: str = ""
    title: str = ""
    issued_at: str = ""
    in_force_at: str = ""
    summary: str = ""
    category_additions: tuple[str, ...] = ()
    safeguard_specifications: dict[str, Any] = field(default_factory=dict)


def _registry_path() -> str:
    """Return the absolute path to the SI registry JSON file."""
    return os.path.join(os.path.dirname(__file__), "si_registry.json")


def load_active_regulations(as_of: str | None = None) -> list[SecretaryOfStateRegulations]:
    """
    Load Art 22D regulations from the SI registry that are in force as of a given date.

    Reads the registry JSON file and returns all Statutory Instruments with
    in_force_at <= as_of. If as_of is None, the current UTC date is used.

    Args:
        as_of: ISO8601 date string (e.g. "2026-05-20") or None for current date.

    Returns:
        List of SecretaryOfStateRegulations records. Empty list if the registry
        file does not exist, is malformed, or no SIs are in force. Never None.
    """
    if as_of is None:
        as_of = datetime.now(timezone.utc).date().isoformat()

    if not os.path.isfile(_registry_path()):
        return []

    try:
        with open(_registry_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        _logger.warning("Failed to parse SI registry: %s", exc)
        return []

    instruments = data.get("instruments", [])
    if not isinstance(instruments, list):
        return []

    active = []
    for entry in instruments:
        try:
            if entry["in_force_at"] <= as_of:
                active.append(SecretaryOfStateRegulations(
                    instrument_reference=entry.get("instrument_reference", ""),
                    title=entry.get("title", ""),
                    issued_at=entry.get("issued_at", ""),
                    in_force_at=entry.get("in_force_at", ""),
                    summary=entry.get("summary", ""),
                    category_additions=tuple(entry.get("category_additions", [])),
                    safeguard_specifications=entry.get("safeguard_specifications", {}),
                ))
        except (KeyError, TypeError):
            continue

    return active


def get_applicable_regulations() -> list[SecretaryOfStateRegulations]:
    """
    Retrieve applicable Art 22D regulations as of the current date.

    Returns:
        List of SecretaryOfStateRegulations (empty if none apply).
    """
    return load_active_regulations()
