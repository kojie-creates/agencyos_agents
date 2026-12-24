"""
Tests for Single-Use Token Engine - ADR-020
"""

import pytest
from datetime import datetime

from src.security.tokens.tokenization_engine import (
    TokenizationEngine,
    SingleUseToken,
    create_tokenization_engine,
    create_default_single_use_token
)


class TestTokenizationEngine:
    """Test TokenizationEngine functionality."""
    
    def setup_method(self):
        self.engine = create_tokenization_engine()
    
    def test_create_single_use_token(self):
        """Test token creation."""
        token = self.engine.create_single_use_token(
            subject="user-123",
            permissions=["read", "write"],
            ttl_hours=1,
            resource_scope="api/v1"
        )
        
        assert isinstance(token, SingleUseToken)
        assert token.payload.get("sub") == "user-123"
        assert len(token.payload.get("permissions", [])) == 2
        assert token.used is False
    
    def test_validate_active_token(self):
        """Test validation of active token."""
        token = self.engine.create_single_use_token(
            subject="test-user",
            permissions=["admin"]
        )
        
        result = self.engine.validate_token(token.token_id)
        
        assert result["valid"] is True
        assert result["subject"] == "test-user"
    
    def test_validate_used_token(self):
        """Test validation of already-used token."""
        token = self.engine.create_single_use_token(
            subject="test-user",
            permissions=["read"]
        )
        
        # Consume the token first
        self.engine.consume_token(token.token_id)
        
        result = self.engine.validate_token(token.token_id)
        
        assert result["valid"] is False
        assert result["error"] == "Token already used"


class TestTokenConsumption:
    """Test token consumption lifecycle."""
    
    def setup_method(self):
        self.engine = create_tokenization_engine()
    
    def test_consume_token_success(self):
        """Test successful token consumption."""
        token = self.engine.create_single_use_token(
            subject="consumer",
            permissions=["execute"]
        )
        
        result = self.engine.consume_token(token.token_id)
        
        assert result["success"] is True
        assert result["action"] == "token_consumed"
    
    def test_consume_expired_token(self):
        """Test consuming expired token."""
        token = self.engine.create_single_use_token(
            subject="expired-user",
            permissions=["read"],
            ttl_hours=-1  # Already expired
        )
        
        result = self.engine.validate_token(token.token_id)
        
        assert result["valid"] is False
        assert "expired" in result.get("error", "").lower()


class TestTokenExpiration:
    """Test token expiration handling."""
    
    def setup_method(self):
        self.engine = create_tokenization_engine()
    
    def test_token_has_expiration(self):
        """Test that tokens have proper expiration."""
        token = self.engine.create_single_use_token(
            subject="expiry-test",
            permissions=["test"],
            ttl_hours=24
        )
        
        # Token should not be expired immediately
        assert datetime.fromisoformat(token.expires_at) > datetime.utcnow()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
