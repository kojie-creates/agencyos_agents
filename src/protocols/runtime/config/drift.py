"""
Config-drift detection primitive (stub — no scheduler, no agent loop).

Public surface:
    DriftReport        — frozen dataclass describing what changed
    compute_drift()    — compare declared schema against live env
    emit_drift_event() — emit a DriftReport through an injected sink

Constraint: never log env values, only key names. Secret hygiene.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from pydantic_settings import BaseSettings


@dataclass(frozen=True)
class DriftReport:
    """Describes environment-config drift relative to the declared schema."""

    missing_in_live: tuple[str, ...]
    extra_in_live: tuple[str, ...]
    value_changed: tuple[str, ...]
    snapshot_at: str

    def __repr__(self) -> str:
        """Custom repr that only exposes key names, never values."""
        return (
            f"DriftReport("
            f"missing_in_live={self.missing_in_live!r}, "
            f"extra_in_live={self.extra_in_live!r}, "
            f"value_changed={self.value_changed!r}, "
            f"snapshot_at={self.snapshot_at!r})"
        )


def compute_drift(
    declared: type[BaseSettings],
    live_env: Mapping[str, str],
    prior_snapshot: Mapping[str, str] | None = None,
) -> DriftReport:
    """Compare declared schema fields against live environment.

    Args:
        declared: A pydantic BaseSettings subclass defining expected fields.
        live_env: The current environment mapping (e.g. os.environ).
        prior_snapshot: Optional previous snapshot for value-change detection.

    Returns:
        DriftReport with field-name tuples (never values) for each category.
    """
    field_aliases: dict[str, str] = {}
    for field_name, f_info in declared.model_fields.items():
        alias = f_info.alias or field_name
        field_aliases[field_name] = alias

    declared_aliases = set(field_aliases.values())
    live_keys = set(live_env.keys())

    missing = declared_aliases - live_keys
    extra = live_keys - declared_aliases

    value_changed: list[str] = []
    if prior_snapshot is not None:
        for field_name, alias in field_aliases.items():
            current = live_env.get(alias)
            previous = prior_snapshot.get(alias)
            if current != previous:
                value_changed.append(alias)

    return DriftReport(
        missing_in_live=tuple(sorted(missing)),
        extra_in_live=tuple(sorted(extra)),
        value_changed=tuple(sorted(value_changed)),
        snapshot_at=datetime.now(timezone.utc).isoformat(),
    )


def emit_drift_event(
    report: DriftReport, *, sink: Callable[[Mapping[str, Any]], None]
) -> None:
    """Emit DriftReport to an event log via the injected sink.

    Args:
        report: The DriftReport to emit.
        sink: A callable that accepts the report as a Mapping.
              Injected to preserve test isolation — drift.py does NOT
              import runtime/audit/ or runtime/witness/ directly.
    """
    sink({
        "event": "config_drift",
        "missing_in_live": report.missing_in_live,
        "extra_in_live": report.extra_in_live,
        "value_changed": report.value_changed,
        "snapshot_at": report.snapshot_at,
    })
