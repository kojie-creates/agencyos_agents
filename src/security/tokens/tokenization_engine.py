"""
Tokenization Engine - ADR-020 Implementation
Single-Use Token Engine Implementation (P1 Authorization)
"""

import secrets
import hashlib
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import time


@dataclass
class SingleUseToken:
    """Single-use token with expiration and validation."""
    token_id: str
    payload: Dict[str, Any]
    created_at: str
    expires_at: str
    used: bool = False
    usage_count: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TokenizationEngine:
    """
    Single-Use Token Engine for secure authorization.
    
    Implements ADR-020: Single-Use Token Engine Implementation (P1 Authorization)
    Creates, validates, and manages single-use tokens with strict lifecycle control.
    """
    
    def __init__(self):
        self.tokens: Dict[str, SingleUseToken] = {}
        self.token_registry: List[Dict] = []
        self.usage_history: List[Dict] = []
    
    def create_single_use_token(
        self, 
        subject: str, 
        permissions: List[str], 
        ttl_hours: int = 1,
        resource_scope: str = "*"
    ) -> SingleUseToken:
        """
        Create a single-use token with automatic expiration.
        
        Args:
            subject: Subject identifier (user/agent ID)
            permissions: List of permissions granted
            ttl_hours: Time-to-live in hours before automatic expiration
            resource_scope: Resource scope the token applies to
            
        Returns:
            SingleUseToken instance
        """
        # Generate secure token ID
        token_id = self._generate_token_id(subject, permissions)
        
        # Create token payload
        payload = {
            "sub": subject,
            "permissions": permissions,
            "scope": resource_scope,
            "created_at": datetime.utcnow().isoformat(),
            "expires_in_hours": ttl_hours
        }
        
        # Set expiration time
        expires_at = (datetime.utcnow() + timedelta(hours=ttl_hours)).isoformat()
        
        # Create token instance
        token = SingleUseToken(
            token_id=token_id,
            payload=payload,
            created_at=datetime.utcnow().isoformat(),
            expires_at=expires_at
        )
        
        # Register token
        self.tokens[token_id] = token
        self.token_registry.append({
            "token_id": token_id,
            "subject": subject,
            "permissions": permissions,
            "created_at": token.created_at,
            "expires_at": token.expires_at,
            "status": "active"
        })
        
        return token
    
    def validate_token(self, token_id: str) -> Dict[str, Any]:
        """
        Validate a single-use token before usage.
        
        Args:
            token_id: Token ID to validate
            
        Returns:
            Validation result dictionary
        """
        token = self.tokens.get(token_id)
        
        if not token:
            return {
                "valid": False,
                "error": "Token not found"
            }
        
        # Check if already used
        if token.used:
            return {
                "valid": False,
                "error": "Token already used"
            }
        
        # Check expiration
        try:
            expires_at = datetime.fromisoformat(token.expires_at)
            if datetime.utcnow() > expires_at:
                return {
                    "valid": False,
                    "error": "Token expired"
                }
        except ValueError:
            return {
                "valid": False,
                "error": "Invalid expiration time"
            }
        
        # Token is valid
        token.usage_count += 1
        
        return {
            "valid": True,
            "token_id": token_id,
            "subject": token.payload.get("sub"),
            "permissions": token.payload.get("permissions", []),
            "usage_count": token.usage_count
        }
    
    def consume_token(self, token_id: str) -> Dict[str, Any]:
        """
        Consume (use) a validated single-use token.
        
        Args:
            token_id: Token ID to consume
            
        Returns:
            Consumption result
        """
        token = self.tokens.get(token_id)
        
        if not token:
            return {"success": False, "error": "Token not found"}
        
        # Mark as used
        token.used = True
        
        # Log usage
        self.usage_history.append({
            "token_id": token_id,
            "consumed_at": datetime.utcnow().isoformat(),
            "payload": token.payload
        })
        
        return {
            "success": True,
            "action": "token_consumed",
            "token_id": token_id
        }
    
    def _generate_token_id(self, subject: str, permissions: List[str]) -> str:
        """Generate a secure, unique token ID."""
        # Create hash from subject and permissions
        hash_input = f"{subject}:{','.join(sorted(permissions))}:{datetime.utcnow().timestamp()}"
        hash_digest = hashlib.sha256(hash_input.encode()).hexdigest()[:32]
        
        # Add random component for uniqueness
        random_component = secrets.token_hex(8)
        
        return f"stu_{hash_digest}_{random_component}"
    
    def cleanup_expired_tokens(self) -> int:
        """Remove expired tokens from registry."""
        now = datetime.utcnow()
        removed_count = 0
        
        # Remove from active tokens
        expired_ids = [
            token_id for token_id, token in self.tokens.items()
            if datetime.fromisoformat(token.expires_at) < now
        ]
        
        for token_id in expired_ids:
            del self.tokens[token_id]
            removed_count += 1
        
        return removed_count
    
    def get_token_status(self, token_id: str) -> Dict[str, Any]:
        """Get current status of a token."""
        token = self.tokens.get(token_id)
        
        if not token:
            return {
                "token_id": token_id,
                "status": "not_found"
            }
        
        try:
            expires_at = datetime.fromisoformat(token.expires_at)
            time_remaining = (expires_at - datetime.utcnow()).total_seconds() / 3600
        except ValueError:
            time_remaining = None
        
        return {
            "token_id": token_id,
            "status": "used" if token.used else "active",
            "usage_count": token.usage_count,
            "time_remaining_hours": time_remaining,
            "expires_at": token.expires_at
        }


# Factory function
def create_tokenization_engine() -> TokenizationEngine:
    """Create and configure tokenization engine instance."""
    return TokenizationEngine()


def create_default_single_use_token(
    engine: TokenizationEngine,
    subject: str, 
    permissions: List[str], 
    ttl_hours: int = 1
) -> SingleUseToken:
    """Factory function to create default single-use token."""
    return engine.create_single_use_token(
        subject=subject,
        permissions=permissions,
        ttl_hours=ttl_hours
    )
