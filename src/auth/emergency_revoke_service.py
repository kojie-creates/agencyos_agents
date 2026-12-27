"""
Emergency Token Revocation Service
Per ADR-039: Incident Response Revocation

Current behaviour:
- Revocations are recorded to the existing `token_logs` audit table (ADR-020).
- The repo has no tokens table, so token status is NOT changed in the database.
  Each revocation returns status "LOGGED" to make that explicit.
- Adding a tokens table is the next step before this can revoke for real.
"""
import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

# Repo root: src/auth/ -> src/ -> repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.core.db_gateway import SupabaseDatabaseGateway  # noqa: E402

logger = logging.getLogger(__name__)

EMERGENCY_REASON = "EMERGENCY_REVOKED"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EmergencyRevokeService:
    """Records emergency token revocations in token_logs (audit trail)."""

    def __init__(self, gateway: SupabaseDatabaseGateway):
        self.gateway = gateway

    @property
    def _client(self):
        return self.gateway.client

    async def _insert_log(
        self,
        principal: str,
        action: str,
        result: str,
        details: dict,
    ) -> dict:
        row = {
            "principal": principal,
            "action": action,
            "result": result,
            "details": details,
        }
        response = await asyncio.to_thread(
            self._client.table("token_logs").insert(row).execute
        )
        return response.data[0] if response.data else row

    async def revoke_token(
        self,
        token_id: str,
        actor_id: str,
        reason: str = EMERGENCY_REASON,
        evidence_file: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> dict:
        """Record a revocation for one token."""
        logger.info("Emergency revocation requested for token %s", token_id)
        action = "EMERGENCY_REVOKED" if EMERGENCY_REASON in reason else "SESSION_REVOKED"
        details = {
            "token_id": token_id,
            "reason": reason,
            "evidence_file": evidence_file,
            "operator_id": operator_id,
            "requested_at": _now_iso(),
            "token_state_changed": False,
        }
        await self._insert_log(actor_id, action, "LOGGED", details)
        return {"status": "LOGGED", "token_id": token_id, "reason": reason}

    async def revoke_actor_tokens(
        self,
        actor_id: str,
        reason: str = EMERGENCY_REASON,
        evidence_file: Optional[str] = None,
        operator_id: Optional[str] = None,
    ) -> List[dict]:
        """
        Record a revocation for all tokens of an actor.

        The repo has no tokens table to look up active tokens, so this records a
        single actor-level revocation request instead of per-token entries.
        """
        logger.info("Emergency revocation requested for actor %s", actor_id)
        action = "EMERGENCY_REVOKED" if EMERGENCY_REASON in reason else "SESSION_REVOKED"
        details = {
            "scope": "actor",
            "reason": reason,
            "evidence_file": evidence_file,
            "operator_id": operator_id,
            "requested_at": _now_iso(),
            "token_state_changed": False,
        }
        await self._insert_log(actor_id, action, "LOGGED", details)
        return [{"status": "LOGGED", "actor_id": actor_id, "reason": reason}]

    async def get_emergency_revocation_summary(self, limit: int = 10) -> dict:
        """Summarise recent emergency revocations from token_logs."""
        response = await asyncio.to_thread(
            self._client.table("token_logs")
            .select("principal, action, result, details, created_at")
            .eq("action", "EMERGENCY_REVOKED")
            .order("created_at", desc=True)
            .limit(limit)
            .execute
        )
        events = response.data or []
        return {
            "recent_events": events,
            "affected_actors": sorted({e["principal"] for e in events}),
            "count": len(events),
        }


async def main() -> None:
    """CLI entry point for emergency token revocation."""
    parser = argparse.ArgumentParser(description="Emergency Token Revocation Service")
    parser.add_argument("--token-id", "-t", help="Token ID to revoke")
    parser.add_argument("--actor-id", "-a", help="Actor ID to revoke all tokens for")
    parser.add_argument("--reason", "-r", default=EMERGENCY_REASON)
    parser.add_argument("--evidence", "-e", help="Path to evidence file")
    parser.add_argument("--operator-id", "-o", help="Operator ID initiating revocation")
    parser.add_argument("--summary", "-s", action="store_true", help="Show recent revocations")
    args = parser.parse_args()

    from dotenv import load_dotenv

    load_dotenv()
    service = EmergencyRevokeService(SupabaseDatabaseGateway())

    if args.summary:
        summary = await service.get_emergency_revocation_summary()
        print(f"Recent emergency revocations: {summary['count']}")
        print(f"Affected actors: {len(summary['affected_actors'])}")
        for event in summary["recent_events"][:5]:
            print(f"  - {event['principal']} at {event['created_at']}")
    elif args.actor_id:
        results = await service.revoke_actor_tokens(
            actor_id=args.actor_id,
            reason=args.reason,
            evidence_file=args.evidence,
            operator_id=args.operator_id,
        )
        print(json.dumps(results, indent=2))
    elif args.token_id:
        if not args.actor_id:
            parser.error("--token-id also needs --actor-id (principal for the audit row)")
        result = await service.revoke_token(
            token_id=args.token_id,
            actor_id=args.actor_id,
            reason=args.reason,
            evidence_file=args.evidence,
            operator_id=args.operator_id,
        )
        print(json.dumps(result, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())
