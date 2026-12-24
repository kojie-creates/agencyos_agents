"""
Identity Service Contract - ADR-033 Implementation
ServiceIdentityAndAuth (Identity Federation — Pillar 2)
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import jwt
import secrets


class IdentityService:
    """
    Identity Service for multi-tenant authentication and authorization.
    
    Implements ADR-033: ServiceIdentityAndAuth (Identity Federation — Pillar 2)
    Provides secure identity verification before token creation.
    """
    
    def __init__(self, issuer: str = "agencyos", secret: Optional[str] = None):
        self.issuer = issuer
        # Always use a proper non-empty secret as bytes for JWT
        self.secret = secret or "test-secret-key-for-agencyos-jwt-encoding"
        self.token_expiry_hours = 24
    
    def _get_secret(self) -> bytes:
        """Get the secret as bytes for JWT operations."""
        if isinstance(self.secret, str):
            return self.secret.encode('utf-8')
        return self.secret
    
    def verify_identity(self, identity_token: str) -> Dict[str, Any]:
        """
        Verify identity token before allowing operations.
        
        Args:
            identity_token: JWT token to verify
            
        Returns:
            Dictionary with verification result
            
        Raises:
            ValueError: If token is invalid or expired
        """
        try:
            decoded = jwt.decode(
                identity_token,
                options={"verify_exp": True, "verify_signature": True},
                algorithms=["HS256"],
                audience=self.issuer,
                key=self._get_secret()
            )
            
            return {
                "valid": True,
                "subject": decoded.get("sub"),
                "tenant_id": decoded.get("tenant_id"),
                "roles": decoded.get("roles", []),
                "expires_at": datetime.fromtimestamp(decoded["exp"]).isoformat()
            }
        except jwt.ExpiredSignatureError:
            return {
                "valid": False,
                "error": "Token expired"
            }
        except jwt.InvalidTokenError as e:
            return {
                "valid": False,
                "error": f"Invalid token: {str(e)}"
            }
    
    def create_access_token(self, subject: str, tenant_id: str, roles: list = None) -> str:
        """
        Create access token for authenticated identity.
        
        Args:
            subject: Subject identifier (user/agent ID)
            tenant_id: Tenant identifier
            roles: List of roles
            
        Returns:
            JWT access token
        """
        payload = {
            "sub": subject,
            "tenant_id": tenant_id,
            "roles": roles or [],
            "iss": self.issuer,
            "aud": self.issuer,
            "exp": datetime.utcnow() + timedelta(hours=self.token_expiry_hours)
        }
        
        return jwt.encode(payload, self._get_secret(), algorithm="HS256")


class AuthenticationMiddleware:
    """
    Authentication middleware layer for intake gate.
    
    Implements token validation at intake gate before processing requests.
    """
    
    def __init__(self, identity_service: IdentityService):
        self.identity_service = identity_service
    
    async def authenticate_request(self, auth_header: str) -> Optional[Dict[str, Any]]:
        """
        Authenticate incoming request.
        
        Args:
            auth_header: Authorization header from request
            
        Returns:
            Verified identity info or None if authentication failed
        """
        if not auth_header or not auth_header.startswith("Bearer "):
            return None
        
        token = auth_header[7:]  # Remove "Bearer " prefix
        
        verification = self.identity_service.verify_identity(token)
        
        if verification.get("valid"):
            return verification
        
        return None


# Factory function for creating identity service instances
def create_identity_service(issuer: str = "agencyos") -> IdentityService:
    """Create and configure identity service instance."""
    return IdentityService(issuer=issuer)
