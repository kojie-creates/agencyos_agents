"""
Token Revocation Verification Utility
Per ADR-039: Incident Response Revocation
Verify that a token revocation was successful after execution.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.client import get_db_client
from src.data.models.token import Token


async def verify_revocation(token_id: str) -> dict:
    """
    Verify the revocation status of a specific token.
    
    Args:
        token_id: The token ID to check
        
    Returns:
        Dictionary with verification results
    """
    db = get_db_client()
    
    token = await db.query(Token).filter(Token.id == token_id).first()
    
    if not token:
        return {
            "status": "NOT_FOUND",
            "token_id": token_id,
            "message": f"Token {token_id} not found in database"
        }
    
    is_revoked = token.status == TokenStatus.REVOKED
    
    result = {
        "token_id": token.id,
        "current_status": token.status.value,
        "is_revoked": is_revoked,
        "verification_passed": is_revoked,
        "details": {}
    }
    
    if token.issued_at:
        result["details"]["issued_at"] = token.issued_at.isoformat() + "Z"
    if token.expires_at:
        result["details"]["expires_at"] = token.expires_at.isoformat() + "Z"
    if token.revoked_at is not None:
        result["details"]["revoked_at"] = token.revoked_at.isoformat() + "Z"
    if token.revocation_reason:
        result["details"]["revocation_reason"] = token.revocation_reason
    
    return result


async def verify_revocations_for_actor(actor_id: str) -> list:
    """
    Verify revocation status for all tokens belonging to an actor.
    
    Args:
        actor_id: The actor ID
        
    Returns:
        List of verification results for each token
    """
    db = get_db_client()
    
    # Get all tokens for the actor
    tokens = await db.query(Token).filter(Token.actor_id == actor_id).all()
    
    results = []
    all_revoked = True
    
    for token in tokens:
        result = await verify_revocation(token.id)
        if not result.get("verification_passed", False):
            all_revoked = False
        results.append(result)
    
    return {
        "actor_id": actor_id,
        "total_tokens": len(tokens),
        "all_revoked": all_revoked,
        "results": results
    }


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Verify token revocation status")
    parser.add_argument("--token-id", "-t", help="Token ID to verify (single)")
    parser.add_argument("--actor-id", "-a", help="Actor ID to verify all tokens (all)")
    
    args = parser.parse_args()
    
    if args.token_id:
        result = asyncio.run(verify_revocation(args.token_id))
        print(f"\nToken: {args.token_id}")
        print("-" * 50)
        print(f"Status:       {result['current_status']}")
        print(f"Is Revoked:   {'YES' if result['verification_passed'] else 'NO'}")
        print(f"Message:      {result['message']}")
        
        if result.get('details'):
            print("\nDetails:")
            for key, value in result['details'].items():
                print(f"  {key}: {value}")
    
    elif args.actor_id:
        result = asyncio.run(verify_revocations_for_actor(args.actor_id))
        
        print(f"\nActor Revocation Verification: {args.actor_id}")
        print("-" * 50)
        print(f"Total Tokens:   {result['total_tokens']}")
        print(f"All Revoked:    {'YES' if result['all_revoked'] else 'NO'}")
        
        if not result['all_revoked']:
            # Show non-revoked tokens
            unrevoked = [r for r in result['results'] if not r.get('verification_passed', False)]
            print("\nActive Tokens (not revoked):")
            for r in unrevoked:
                print(f"  - {r['token_id']} ({r['current_status']})")
        
        print("\nToken Details:")
        for r in result['results']:
            status_icon = "✓ REVOKED" if r.get('verification_passed') else "✗ ACTIVE"
            print(f"\n  {status_icon}")
            print(f"    ID:       {r['token_id']}")
            if r.get('details'):
                for key, value in r['details'].items():
                    if key != 'verification_passed':  # Skip the computed field
                        print(f"    {key}:    {value}")


if __name__ == "__main__":
    main()
