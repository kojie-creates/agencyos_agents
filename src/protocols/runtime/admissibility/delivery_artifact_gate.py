"""
WQ-184 — Delivery artifact gate.

Wraps the profile_resolver on a HostRouter instance so that hydrated
profile dicts carrying ``source_provenance`` are validated through
``DerivedArtifactConstructionGate`` before delivery.

This module does NOT modify host_router.py or admissibility_gate.py.
It installs itself externally by wrapping ``router.profile_resolver``
after construction — same pattern as execution_boundary_gate.py.

Behavior:
  - Plain profile dicts (no ``source_provenance``) pass through unchanged.
  - Dicts with ``derived_artifact_admissibility`` or ``source_provenance``
    are validated; validation failure returns ``None`` (fail-closed).
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from .construction_gates import DerivedArtifactConstructionGate

logger = logging.getLogger(__name__)

_gate = DerivedArtifactConstructionGate()


def _wrap_profile_resolver(
    resolver: Callable[[str], Optional[dict[str, Any]]],
) -> Callable[[str], Optional[dict[str, Any]]]:
    """Wrap a profile resolver with delivery artifact validation.

    Args:
        resolver: The original profile_resolver callable.

    Returns:
        Wrapped resolver that enforces derived-artifact admissibility
        when the hydrated dict carries source_provenance.
    """

    def _checked(slug: str) -> Optional[dict[str, Any]]:
        result = resolver(slug)

        if result is None:
            return None

        # Determine whether this dict carries artifact metadata that
        # requires gate validation.
        artifact_payload = result.get("derived_artifact_admissibility") or (
            result if result.get("source_provenance") else None
        )

        if artifact_payload is None:
            # Plain profile dict — no artifact metadata to validate.
            logger.debug(
                "delivery_artifact_gate: plain profile dict for '%s' — pass-through",
                slug,
            )
            return result

        # Validate through DerivedArtifactConstructionGate.
        gate_result = _gate.validate(artifact_payload)

        if gate_result.ok:
            logger.debug(
                "delivery_artifact_gate: artifact validated for '%s'",
                slug,
            )
            return result

        # Fail closed — return None so the router treats this as
        # "profile context missing".
        logger.warning(
            "delivery_artifact_gate: blocked '%s' — %s: %s (missing: %s)",
            slug,
            gate_result.failure_type,
            gate_result.detail,
            gate_result.missing_fields,
        )
        return None

    return _checked


def install_delivery_gate(router: Any) -> None:
    """Install delivery artifact gate on a HostRouter instance.

    Wraps ``router.profile_resolver`` with derived-artifact validation.
    Called once after router construction.

    Does not modify host_router.py or admissibility_gate.py.
    """
    if router.profile_resolver is None:
        logger.info("delivery_artifact_gate: no profile_resolver — skipped")
        return

    router.profile_resolver = _wrap_profile_resolver(router.profile_resolver)
    logger.info("Delivery artifact gate installed (WQ-184)")
