"""
Tests for Identity Service and Authentication Middleware
"""

import pytest
from src.protocols.identity_service import IdentityService, AuthenticationMiddleware


class TestIdentityService:
    """Test IdentityService functionality."""
    
    def setup_method(self):
        self.service = IdentityService(issuer="test-issuer")
    
    def test_create_access_token(self):
        """Test token creation."""
        token = self.service.create_access_token(
            subject="user-123",
            tenant_id="tenant-abc",
            roles=["admin", "user"]
        )
        
        assert token is not None
        assert len(token) > 0
    
    def test_verify_valid_token(self):
        """Test verification of valid token."""
        # Create a valid token
        token = self.service.create_access_token(
            subject="test-user",
            tenant_id="test-tenant"
        )
        
        # Verify it
        result = self.service.verify_identity(token)
        
        assert result["valid"] is True
        assert result["subject"] == "test-user"
        assert result["tenant_id"] == "test-tenant"


class TestAuthenticationMiddleware:
    """Test AuthenticationMiddleware functionality."""
    
    def setup_method(self):
        self.service = IdentityService(issuer="test-issuer")
        self.middleware = AuthenticationMiddleware(self.service)
    
    def test_authenticate_valid_token(self, monkeypatch):
        """Test authentication with valid token."""
        # Mock jwt.decode to return valid payload
        import jwt
        
        def mock_decode(*args, **kwargs):
            return {
                "sub": "test-subject",
                "tenant_id": "test-tenant",
                "roles": ["admin"],
                "exp": 9999999999  # Far future
            }
        
        import jwt as jwt_module
        original_decode = jwt_module.decode
        
        def mock_decode(*args, **kwargs):
            return {
                "sub": "test-subject",
                "tenant_id": "test-tenant",
                "roles": ["admin"],
                "exp": 9999999999  # Far future
            }
        
        jwt_module.decode = mock_decode
        
        auth_header = f"Bearer {self.service.create_access_token('test', 'tenant1')}"
        result = self.middleware.authenticate_request(auth_header)
        
        assert result is not None
        assert result["valid"] is True
    
    def test_authenticate_invalid_token(self):
        """Test authentication with invalid token."""
        auth_header = "Bearer invalid-token"
        result = self.middleware.authenticate_request(auth_header)
        
        assert result is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
