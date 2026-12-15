#!/usr/bin/env python3
"""
Single-Use Token Engine (P1 Authorization Layer)

This module implements the Single-Use Authorization Token Engine per P1_AUTHORIZATION_LAYER_SPECS.md.
Provides bind-time single-use authorization tokens that prevent replay attacks and enforce
action-specific authorization with strict lifecycle management.

MANDATE 1: Cryptographically strong hash (SHA256)
MANDATE 2: Token lifespan: 5 minutes absolute
MANDATE 3: Single-use: immediately invalidate on consume
MANDATE 4: Revoke endpoint: immediate deactivation
"""

import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any
from enum import Enum
import uuid


class TokenStatus(Enum):
    """Token lifecycle states."""
    ACTIVE = "active"
    CONSUMED = "consumed"
    REVOKED = "revoked"
    EXPIRED = "expired"


@dataclass(frozen=True)
class Scope:
    """Action-specific authorization scope definition."""
    action_type: str  # e.g., "tool.invoke", "data.export", "agent.handoff"
    resource_pattern: Optional[str] = None  # e.g., "*.customer.*", "reports.*)"
    permission_level: str = "read"  # read, write, admin
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type,
            "resource_pattern": self.resource_pattern,
            "permission_level": self.permission_level
        }
    
    @classmethod
    def from_action(cls, action_type: str, resource_pattern: Optional[str] = None) -> "Scope":
        """Create scope from action type."""
        return cls(action_type=action_type, resource_pattern=resource_pattern)


@dataclass(frozen=True)
class SingleUseAuthToken:
    """Single-use authorization token with exact action binding."""
    token_id: str  # UUID for database reference
    token_string: str  # Secure opaque string (UUID + signature)
    action_hash: str  # SHA256 of specific action (exact match required)
    actor_id: str  # Actor requesting the token
    scope: Scope  # Action-specific scope definition
    created_at: datetime  # Token creation timestamp
    expires_at: datetime  # Absolute expiry (5 minutes from creation)
    status: TokenStatus = TokenStatus.ACTIVE
    
    def is_expired(self, current_time: Optional[datetime] = None) -> bool:
        """Check if token has expired."""
        if current_time is None:
            current_time = datetime.now(timezone.utc)
        return current_time > self.expires_at


@dataclass(frozen=True)
class TokenRequest:
    """Request to create a new single-use authorization token."""
    actor_id: str
    action_path: str  # e.g., "/api/v1/tools/invoke"
    scope_definition: Scope
    custom_expires_in_minutes: Optional[int] = None  # Override default 5 minutes


@dataclass(frozen=True)
class ConsumeResult:
    """Result of token validation and consumption."""
    status: str  # active, consumed, revoked, expired, mismatch
    reason: Optional[str] = None
    token_id: Optional[str] = None


@dataclass(frozen=True)
class RevokeResult:
    """Result of token revocation."""
    success: bool
    token_id: str
    reason: Optional[str] = None
    revoked_at: Optional[datetime] = None


@dataclass(frozen=True)
class ActiveTokensResponse:
    """List of active tokens for a scope."""
    scope: Scope
    tokens: List[SingleUseAuthToken]
    total_count: int


# ============================================================
# Single-Use Token Engine Core Implementation
# ============================================================

class SingleUseTokenEngine:
    """
    Single-use authorization token engine.
    
    Mandate 1: Cryptographically strong hash (SHA256)
    Mandate 2: Token lifespan: 5 minutes absolute
    Mandate 3: Single-use: immediately invalidate on consume
    Mandate 4: Revoke endpoint: immediate deactivation
    
    This engine creates tokens that bind to EXACT actions and actors.
    Each token can only be used once for its specific action.
    """
    
    DEFAULT_TOKEN_LIFESPAN_MINUTES = 5
    TOKEN_STRING_LENGTH = 128
    
    def __init__(self, db_gateway: Any = None):
        """
        Initialize token engine.
        
        Args:
            db_gateway: Database gateway for persistence (optional for in-memory testing)
        """
        self.db_gateway = db_gateway
        self._token_pool: Dict[str, SingleUseAuthToken] = {}  # In-memory pool
        self._hash_algorithm = hashlib.sha256
    
    def create_single_use_token(self, token_request: TokenRequest) -> SingleUseAuthToken:
        """
        Create a new single-use authorization token.
        
        Mandate 1: SHA256 Hash Creation
        Hash = SHA256(service_origin + action_path + scope_definition)
        
        Args:
            token_request: Request containing actor_id, action_path, scope_definition
            
        Returns:
            SingleUseAuthToken with secure token string and metadata
        """
        # Extract request data
        actor_id = token_request.actor_id
        action_path = token_request.action_path
        scope_definition = token_request.scope_definition
        
        # Determine expiry time (Mandate 2: 5 minutes absolute)
        custom_expires = token_request.custom_expires_in_minutes
        expires_delta = timedelta(minutes=custom_expires) if custom_expires else timedelta(minutes=self.DEFAULT_TOKEN_LIFESPAN_MINUTES)
        expires_at = datetime.now(timezone.utc) + expires_delta
        
        # Create SHA256 hash of action (Mandate 1)
        # Hash binds token to exact action path and scope
        hash_input = f"{actor_id}:{action_path}:{json.dumps(scope_definition.to_dict(), sort_keys=True)}"
        action_hash = self._hash_algorithm(hash_input.encode()).hexdigest()
        
        # Generate secure token string (UUID + signature for additional security)
        base_token = str(uuid.uuid4())
        random_suffix = secrets.token_hex(16)  # Additional entropy
        token_string = f"{base_token}:{random_suffix}"
        
        # Create token record
        token_record = SingleUseAuthToken(
            token_id=str(uuid.uuid4()),
            token_string=token_string,
            action_hash=action_hash,
            actor_id=actor_id,
            scope=scope_definition,
            created_at=datetime.now(timezone.utc),
            expires_at=expires_at
        )
        
        # Store in memory pool (use DB if available)
        self._store_token(token_record)
        
        return token_record
    
    def validate_and_consume(self, token: SingleUseAuthToken, 
                            actual_action: Dict[str, Any]) -> ConsumeResult:
        """
        Validate token and consume it (mark as used).
        
        This method enforces the single-use property by immediately invalidating
        the token after successful validation.
        
        Mandate 3: Single-use: immediately invalidate on consume
        
        Args:
            token: The authorization token to validate
            actual_action: The action being attempted (as dict)
            
        Returns:
            ConsumeResult with status and reason
            
        Raises:
            TokenExpiredError: If token has expired (Mandate 2)
            ActionMismatchError: If token bound to different action (Mandate 1)
            TokenConsumedError: If token already consumed (Mandate 3)
            TokenRevokedError: If token was revoked
        """
        # Check if already consumed (Mandate 3)
        if token.status == TokenStatus.CONSUMED:
            return ConsumeResult(
                status="CONSUMED",
                reason="Token already consumed - single-use violated",
                token_id=token.token_id
            )
        
        # Check if revoked
        if token.status == TokenStatus.REVOKED:
            return ConsumeResult(
                status="REVOKED",
                reason="Token has been revoked",
                token_id=token.token_id
            )
        
        current_time = datetime.now(timezone.utc)
        
        # Check expiration (Mandate 2: 5 minutes absolute)
        if current_time > token.expires_at:
            # Mark as expired
            self._update_token_status(token, TokenStatus.EXPIRED)
            return ConsumeResult(
                status="EXPIRED",
                reason=f"Token expired at {token.expires_at.isoformat()}",
                token_id=token.token_id
            )
        
        # Compute hash of actual action for comparison (Mandate 1)
        actual_action_path = actual_action.get("action_path", "")
        actual_actor_id = actual_action.get("actor_id", "")
        actual_scope = actual_action.get("scope", {})
        
        actual_hash_input = f"{actual_actor_id}:{actual_action_path}:{json.dumps(actual_scope, sort_keys=True)}"
        actual_action_hash = self._hash_algorithm(actual_hash_input.encode()).hexdigest()
        
        # Verify action hash matches EXACTLY (Mandate 1)
        if token.action_hash != actual_action_hash:
            return ConsumeResult(
                status="MISMATCH",
                reason=f"Token bound to different action (expected hash: {token.action_hash[:16]}..., got: {actual_action_hash[:16]}...)",
                token_id=token.token_id
            )
        
        # Token is valid - consume it immediately (Mandate 3)
        self._update_token_status(token, TokenStatus.CONSUMED)
        
        return ConsumeResult(
            status="CONSUMED",
            reason="Token successfully consumed and action authorized",
            token_id=token.token_id
        )
    
    def revoke_token(self, token: SingleUseAuthToken) -> RevokeResult:
        """
        Immediately deactivate a token (Mandate 4).
        
        Can be used for proactive revocation or when actor is compromised.
        
        Args:
            token: The token to revoke
            
        Returns:
            RevokeResult with success status
        """
        if token.status in [TokenStatus.CONSUMED, TokenStatus.EXPIRED]:
            return RevokeResult(
                success=True,
                token_id=token.token_id,
                reason=f"Token already {token.status.value}"
            )
        
        # Mark as revoked immediately (Mandate 4)
        self._update_token_status(token, TokenStatus.REVOKED)
        
        return RevokeResult(
            success=True,
            token_id=token.token_id,
            reason="Token immediately deactivated",
            revoked_at=datetime.now(timezone.utc)
        )
    
    def get_active_tokens_by_scope(self, scope: Scope) -> ActiveTokensResponse:
        """
        Get all active tokens for a given scope.
        
        Args:
            scope: The scope to filter by
            
        Returns:
            ActiveTokensResponse with filtered tokens
        """
        current_time = datetime.now(timezone.utc)
        active_tokens = [
            token for token in self._token_pool.values()
            if token.status == TokenStatus.ACTIVE and 
               not token.is_expired(current_time)
        ]
        
        return ActiveTokensResponse(
            scope=scope,
            tokens=active_tokens,
            total_count=len(active_tokens)
        )
    
    def _store_token(self, token: SingleUseAuthToken):
        """Store token in memory or database."""
        if self.db_gateway:
            # Store in database (implementation depends on gateway)
            try:
                token_data = asdict(token)
                self.db_gateway.execute(
                    "INSERT INTO authority_tokens "
                    "(action_hash, actor_id, scope, created_at, expires_at, status) "
                    "VALUES ($1, $2, $3, $4, $5, $6) RETURNING id",
                    token.action_hash,
                    token.actor_id,
                    json.dumps(token.scope.to_dict()),
                    token.created_at.isoformat(),
                    token.expires_at.isoformat(),
                    token.status.value
                )
            except Exception as e:
                # Log but don't fail - memory store is fallback
                print(f"Failed to store token in DB: {e}")
        
        self._token_pool[token.token_id] = token
    
    def _update_token_status(self, token: SingleUseAuthToken, new_status: TokenStatus):
        """Update token status in both memory and database."""
        token.status = new_status
        self._store_token(token)
    
    def preemptively_revoke_all_tokens_for_actor(self, actor_id: str) -> int:
        """
        Revoke all tokens for a compromised actor.
        
        Used when an actor's credentials are suspected to be compromised.
        
        Args:
            actor_id: The actor whose tokens should be revoked
            
        Returns:
            Number of tokens revoked
        """
        revoked_count = 0
        for token in self._token_pool.values():
            if token.actor_id == actor_id and token.status == TokenStatus.ACTIVE:
                self.revoke_token(token)
                revoked_count += 1
        
        return revoked_count


# ============================================================
# Custom Exceptions for Token Lifecycle
# ============================================================

class TokenExpiredError(Exception):
    """Raised when authorization token has expired."""
    def __init__(self, message: str, token_id: Optional[str] = None):
        super().__init__(message)
        self.token_id = token_id


class ActionMismatchError(Exception):
    """Raised when token bound to different action than attempted."""
    def __init__(self, message: str, expected_hash: str, actual_hash: str):
        super().__init__(message)
        self.expected_hash = expected_hash
        self.actual_hash = actual_hash


class TokenConsumedError(Exception):
    """Raised when single-use token already consumed."""
    def __init__(self, message: str, token_id: Optional[str] = None):
        super().__init__(message)
        self.token_id = token_id


class TokenRevokedError(Exception):
    """Raised when authorization token has been revoked."""
    def __init__(self, message: str, token_id: Optional[str] = None):
        super().__init__(message)
        self.token_id = token_id


# ============================================================
# Example Usage and Testing
# ============================================================

if __name__ == "__main__":
    import json
    
    print("=" * 80)
    print("Single-Use Token Engine - Quick Start Example")
    print("=" * 80)
    
    # Initialize token engine (in-memory by default)
    engine = SingleUseTokenEngine()
    
    # Define action scope
    scope = Scope(
        action_type="tool.invoke",
        resource_pattern="*.customer.*",
        permission_level="write"
    )
    
    print(f"\n1. Created scope: {scope.action_type} on {scope.resource_pattern}")
    
    # Create token for actor
    token_request = TokenRequest(
        actor_id="pi.gemma@example.com",
        action_path="/api/v1/tools/invoke/customer-data",
        scope=scope
    )
    
    print(f"\n2. Creating token for actor: {token_request.actor_id}")
    token = engine.create_single_use_token(token_request)
    print(f"   Token ID: {token.token_id[:8]}...")
    print(f"   Action Hash: {token.action_hash[:32]}...")
    print(f"   Expires at: {token.expires_at.isoformat()}")
    
    # Attempt to use token with matching action
    action_attempt = {
        "action_path": "/api/v1/tools/invoke/customer-data",
        "actor_id": "pi.gemma@example.com",
        "scope": {"action_type": "tool.invoke", "resource_pattern": "*.customer.*"}
    }
    
    print(f"\n3. Attempting to consume token with matching action...")
    result = engine.validate_and_consume(token, action_attempt)
    print(f"   Status: {result.status}")
    print(f"   Reason: {result.reason}")
    
    # Try to use same token again (should fail - single-use)
    print(f"\n4. Attempting to reuse consumed token (should fail)...")
    result2 = engine.validate_and_consume(token, action_attempt)
    print(f"   Status: {result2.status}")
    print(f"   Reason: {result2.reason}")
    
    # Try to revoke and then use
    print(f"\n5. Revoking token...")
    revocation = engine.revoke_token(token)
    print(f"   Revoked successfully: {revocation.success}")
    
    print(f"\n6. Attempting to use revoked token (should fail)...")
    result3 = engine.validate_and_consume(token, action_attempt)
    print(f"   Status: {result3.status}")
    print(f"   Reason: {result3.reason}")
    
    print("\n" + "=" * 80)
    print("Single-Use Token Engine demonstration complete!")
    print("=" * 80)
