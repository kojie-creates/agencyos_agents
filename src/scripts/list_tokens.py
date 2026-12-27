"""
Token Listing Utility
Per ADR-039: Incident Response Revocation
Quick script to list all tokens for an actor or search criteria.
"""
import sys
from typing import Optional
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.client import get_db_client
from src.data.models.token import Token, TokenStatus


async def list_tokens(actor_id: Optional[str] = None, status: Optional[TokenStatus] = None):
    """List tokens with optional filters."""
    db = get_db_client()
    
    conditions = []
    if actor_id:
        conditions.append(Token.actor_id == actor_id)
    if status:
        conditions.append(Token.status == status)
    
    query = db.query(Token).filter(*conditions) if conditions else db.query(Token)
    tokens = await query.order(Token.issued_at, desc=True).all()
    
    print(f"\n{'='*70}")
    print(f"Tokens {'for actor ' + actor_id if actor_id else 'with status ' + str(status)}")
    print(f"{'='*70}\n")
    
    for token in tokens:
        issued = token.issued_at.strftime("%Y-%m-%d %H:%M:%S") if token.issued_at else "N/A"
        expires = token.expires_at.strftime("%Y-%m-%d %H:%M:%S") if token.expires_at else "N/A"
        print(f"ID: {token.id}")
        print(f"  Status:    {token.status.value}")
        print(f"  Actor ID:  {token.actor_id}")
        print(f"  Issued At: {issued}")
        print(f"  Expires At: {expires}")
        
        if token.revoked_at:
            print(f"  Revoked At: {token.revoked_at} (Reason: {token.revocation_reason})")
        
        if token.actor and token.actor.status:
            print(f"  Actor Status: {token.actor.status.value}")
        
        print()
    
    print(f"{'='*70}")
    print(f"Total: {len(tokens)} tokens")
    print('='*70)


async def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="List tokens with filters")
    parser.add_argument("--actor-id", "-a", help="Filter by actor ID")
    parser.add_argument("--status", "-s", help="Filter by token status (ACTIVE, REVOKED, etc.)")
    
    args = parser.parse_args()
    
    # Convert status string to TokenStatus enum
    status_map = {
        "ACTIVE": TokenStatus.ACTIVE,
        "REVOKED": TokenStatus.REVOKED,
        "EXPIRED": TokenStatus.EXPIRED,
        "INHERITED": TokenStatus.INHERITED,
        "SUSPENDED": TokenStatus.SUSPENDED,
    }
    
    status = status_map.get(args.status) if args.status else None
    
    await list_tokens(actor_id=args.actor_id, status=status)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
