"""
runtime/decommission/phase_credentials.py — WQ-UNI-3089 Phase 1.

Revoke agent credentials: API keys, secrets, tokens.
Adapter over secrets_management.revocation_publisher.
"""

from __future__ import annotations

from src.protocols.runtime.decommission.ceremony_record import PhaseName, PhaseResult
from src.protocols.runtime.secrets_management.revocation_publisher import RevocationPublisher


def revoke_agent_credentials(
    agent_id: str,
    publisher: RevocationPublisher | None = None,
) -> PhaseResult:
    """Revoke all credentials for agent_id. Returns PhaseResult."""
    try:
        pub = publisher or RevocationPublisher()
        pub.publish(
            key_id=agent_id,
            revoked_by="sunset_ceremony",
            reason="agent_decommission",
        )
        return PhaseResult(
            phase=PhaseName.CREDENTIALS,
            success=True,
            details=f"credentials revoked for {agent_id}",
        )
    except Exception as exc:
        return PhaseResult(
            phase=PhaseName.CREDENTIALS,
            success=False,
            details=f"credential revocation failed: {exc}",
        )
