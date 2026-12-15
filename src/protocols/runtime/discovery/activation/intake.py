"""
Shadow discovery activation intake (WQ-UNI-3106).

Owns the practitioner-confirmed submission of a DiscoveryActivationConfig.
Mirrors the confirm-commit pattern from src.protocols.runtime.evf.intake_commit:
  -- confirmed_by_practitioner is a keyword-only parameter.
  -- Callers passing False are rejected fail-closed (no return, no side-effect).
  -- Default-True is forbidden; the value MUST be passed explicitly.
"""

from __future__ import annotations

from src.protocols.runtime.discovery.activation.schema import DiscoveryActivationConfig


def submit_activation(
    config: DiscoveryActivationConfig,
    *,
    confirmed_by_practitioner: bool,
) -> DiscoveryActivationConfig:
    """Submit a practitioner-confirmed discovery activation config.

    Args:
        config:                    The completed DiscoveryActivationConfig.
        confirmed_by_practitioner: Must be True. Passing False raises ValueError
                                   fail-closed before any value is returned.

    Returns:
        The unchanged config, as confirmation of acceptance.

    Raises:
        ValueError: if confirmed_by_practitioner is not True.
    """
    if not confirmed_by_practitioner:
        raise ValueError("practitioner confirmation required")
    return config


__all__ = ["submit_activation"]
