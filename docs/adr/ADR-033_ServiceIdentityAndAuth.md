# ADR-033 Service Identity and Authentication

**Document:** ADR-033 Identity Federation Boundary Configuration  
**Version:** 1.0  
**Status:** ✅ **APPROVED**  
**Last Updated:** {now}  

---

## Overview

This document defines the identity federation boundary for AgencyOS, establishing authentication boundaries that prove caller identity before token creation. This ADR implements Pillar 2 of the authorization architecture, ensuring that all callers are authenticated and authorized before receiving single-use tokens.

**Key Principles:**
1. **Authentication First** - Caller identity must be proven before any token issuance
2. **Federated Identity** - Support multiple identity providers (IdPs) with unified authentication
3. **Boundary Enforcement** - Clear separation between trusted and untrusted callers
4. **Zero-Trust Authentication** - Every request requires valid, verifiable identity

---

## Context

### Problem Statement

Currently, AgencyOS has implemented single-use token authorization (ADR-020), but lacks a robust identity federation layer. This creates gaps in:

1. **Caller Identity Verification** - No standard mechanism to prove caller identity before token creation
2. **Multi-Tenant Support** - Inability to handle requests from multiple trusted identity providers
3. **Cross-Service Authentication** - Services cannot authenticate each other using federated identities
4. **Compliance Gaps** - GDPR/CCPA require clear audit trails of who authenticated and what they accessed

### Decision Drivers

- **Security:** Prevent unauthorized token issuance by enforcing authentication boundaries
- **Scalability:** Support multiple identity providers without code changes
- **Compliance:** Meet regulatory requirements for identity management
- **Interoperability:** Enable seamless integration with external systems using SAML/OIDC

---

## Decision

### 3.1 Identity Federation Architecture

We will implement a **federated identity gateway** that:

1. **Accepts multiple identity providers** (SAML, OIDC, JWT-based)
2. **Validates caller identity** before any authorization logic executes
3. **Issues federation tokens** that prove authenticated identity
4. **Enforces authentication boundaries** at service entry points

### 3.2 Authentication Flow

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐     ┌─────────────┐
│   Caller    │────▶│  Identity    │────▶│   Gateway    │────▶│  Service    │
│  (External) │     │  Federation  │     │  (AuthN First)│    │  Backend    │
└─────────────┘     └──────────────┘     └──────────────┘     └─────────────┘
       │                  │                     │                   │
       │                  ▼                     ▼                   │
       │         Validate Identity           Issue Federation      │
       │                    Token                    Token          │
       │                                                 │
       │              Verify Caller Identity             │
       │                    Before                        │
       │              Any Authorization                    │
```

### 3.3 Supported Identity Providers

| Provider | Protocol | Use Case |
|----------|----------|----------|
| **Supabase Auth** | JWT/OIDC | Internal users, primary IdP |
| **Azure AD** | SAML/OIDC | Enterprise customers |
| **Custom JWT** | JWT | Service-to-service authentication |
| **API Keys** | HMAC | Legacy system integration |

---

## Implementation Details

### 4.1 Identity Gateway Interface

```python
from typing import Dict, Optional, List
from datetime import datetime
from pydantic import BaseModel

class FederationConfig(BaseModel):
    """Configuration for identity federation."""
    
    supported_providers: List[str] = [
        "supabase",
        "azure_ad",
        "custom_jwt"
    ]
    
    default_provider: str = "supabase"
    
    session_timeout_minutes: int = 15
    
    require_mfa_for_admin: bool = True

class FederationToken(BaseModel):
    """Federation token representing authenticated identity."""
    
    sub: str  # Subject (unique user ID)
    issuer: str  # Identity provider
    audience: List[str]  # Expected audiences
    exp: int  # Expiration timestamp
    iat: int  # Issued at timestamp
    
    # Federation-specific claims
    roles: List[str] = []
    permissions: List[str] = []
    metadata: Dict[str, str] = {}

class AuthenticationResult(BaseModel):
    """Result of authentication attempt."""
    
    success: bool
    identity: Optional[FederationToken] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    requires_mfa: bool = False
    
    # For MFA flow
    mfa_challenge_url: Optional[str] = None
```

### 4.2 Gateway Implementation

```python
class IdentityFederationGateway:
    """
    Federation gateway for identity authentication.
    
    Enforces authentication-first policy before any authorization logic.
    """
    
    def __init__(self, config: FederationConfig):
        self.config = config
        self.identity_providers = {
            "supabase": SupabaseAuthProvider(),
            "azure_ad": AzureADAuthProvider(),
            "custom_jwt": CustomJWTAuthProvider()
        }
    
    async def authenticate_request(
        self,
        request: Request,
        provider_config: Optional[Dict] = None
    ) -> AuthenticationResult:
        """
        Authenticate incoming request using federated identity.
        
        This MUST be called before any authorization logic (ADR-020).
        """
        # Step 1: Extract authentication token from request
        auth_header = request.headers.get("Authorization", "")
        provider = self._detect_provider(auth_header)
        
        # Step 2: Validate with identity provider
        if not provider_config:
            provider_config = self._get_default_provider_config(provider)
        
        try:
            identity = await self.identity_providers[provider].validate(
                auth_header, provider_config
            )
            
            # Step 3: Check MFA requirements for admin operations
            if identity.roles and "admin" in identity.roles:
                requires_mfa = True
                
                if not requires_mfa:
                    return AuthenticationResult(
                        success=True,
                        identity=identity,
                        requires_mfa=True
                    )
                
                # Return MFA challenge
                return AuthenticationResult(
                    success=False,
                    error_code="MFA_REQUIRED",
                    error_message="Multi-factor authentication required",
                    requires_mfa=True,
                    mfa_challenge_url=self._get_mfa_challenge_url(identity)
                )
            
            return AuthenticationResult(
                success=True,
                identity=identity
            )
            
        except InvalidTokenError as e:
            return AuthenticationResult(
                success=False,
                error_code="INVALID_TOKEN",
                error_message=str(e)
            )
    
    def _detect_provider(self, auth_header: str) -> str:
        """Detect identity provider from authorization header."""
        if auth_header.startswith("Bearer "):
            # JWT token - check issuer claim
            return "supabase"  # Default, can be customized
    
    def _get_mfa_challenge_url(self, identity: FederationToken) -> str:
        """Generate MFA challenge URL."""
        return f"https://auth.agencyos.com/mfa/challenge?sub={identity.sub}"
```

### 4.3 Service Integration Pattern

```python
# Example: Service entry point with authentication-first policy
from src.identity.federation_gateway import IdentityFederationGateway

class AuthenticatedService:
    """Service that enforces authentication-first policy."""
    
    def __init__(self):
        self.gateway = IdentityFederationGateway(FederationConfig())
    
    async def handle_request(self, request: Request) -> Response:
        """Handle incoming request with authentication-first policy."""
        
        # Step 1: Authenticate (MUST happen before authorization)
        auth_result = await self.gateway.authenticate_request(request)
        
        if not auth_result.success:
            return Response(
                status=401,
                body={"error": "Authentication required", "code": auth_result.error_code}
            )
        
        identity = auth_result.identity
        
        # Step 2: Authorization (now safe to check permissions)
        if not self._has_permission(identity, request.path):
            return Response(
                status=403,
                body={"error": "Insufficient permissions"}
            )
        
        # Step 3: Process business logic
        result = await self._process_request(request, identity)
        
        return Response(status=200, body=result)
```

---

## Security Considerations

### 5.1 Authentication Boundaries

| Boundary | Enforcement | Rationale |
|----------|-------------|-----------|
| **API Gateway** | All requests must authenticate | Prevent unauthorized access |
| **Service Entry Points** | Every service validates identity | Zero-trust architecture |
| **Internal Services** | Service-to-service uses federated tokens | Secure inter-service communication |
| **Admin Operations** | MFA required for privileged actions | Defense in depth |

### 5.2 Token Security

- **Short-lived tokens:** Federation tokens expire after 15 minutes (configurable)
- **Revocation support:** Gateway supports immediate token revocation
- **Secure storage:** Tokens stored in HTTP-only, secure cookies
- **CSRF protection:** All state-changing operations require CSRF tokens

### 5.3 Provider Security

Each identity provider must:
- Use strong cryptography (RSA-2048 or ECC P-256)
- Validate signature on all tokens
- Revoke tokens immediately upon compromise
- Log all authentication attempts for audit

---

## Compliance Requirements

### GDPR (European Union):

- **Right to be forgotten:** Federation tokens must be revocable
- **Data minimization:** Only collect identity claims necessary for authorization
- **Consent management:** Track user consent for each identity provider

### CCPA (California):

- **Disclosure:** Inform users which identity providers are used
- **Opt-out:** Allow users to revoke access to all federated identities
- **Deletion:** Support deletion of all federation tokens on request

---

## Configuration

### 5.1 Federation Gateway Configuration

```yaml
# config/federation_gateway.yaml

federation:
  enabled: true
  
  default_provider: "supabase"
  
  session_timeout_minutes: 15
  
  mfa_required_for_roles:
    - admin
    - superuser
    - privileged_operator
  
  supported_providers:
    - name: supabase
      config_path: config/supabase_auth.yaml
      
    - name: azure_ad
      config_path: config/azure_ad_auth.yaml
      
    - name: custom_jwt
      config_path: config/custom_jwt_auth.yaml

supabase:
  issuer: "https://auth.supabase.co/v1/credentials"
  jwks_url: "https://auth.supabase.co/v1/keys"
  audience: ["agencyos"]
  
azure_ad:
  tenant_id: "<azure_tenant_id>"
  client_id: "<azure_client_id>"
  client_secret_path: "/secrets/azure_client_secret"
```

---

## Testing Strategy

### 6.1 Unit Tests

- Test token validation for each provider
- Test MFA challenge flow
- Test token expiration handling
- Test revocation logic

### 6.2 Integration Tests

- Test multi-provider authentication
- Test cross-service federation
- Test MFA enforcement
- Test token refresh flow

### 6.3 Security Tests

- Test token forgery prevention
- Test replay attack prevention
- Test privilege escalation prevention
- Test CSRF protection

---

## Rollout Plan

### Phase 1: Supabase Migration (Week 1-2)
1. Enable federation for existing Supabase users
2. Add MFA for admin roles
3. Monitor authentication logs

### Phase 2: Multi-Provider Support (Week 3-4)
1. Integrate Azure AD for enterprise customers
2. Add custom JWT support for service-to-service
3. Update API documentation

### Phase 3: Full Deployment (Week 5-6)
1. Enable federation for all services
2. Deprecate legacy authentication methods
3. Complete migration to federated identity

---

## Rollback Plan

If issues arise:

1. **Disable federation temporarily:** Set `federation.enabled = false`
2. **Revert to legacy auth:** Use API keys or session tokens
3. **Notify users:** Send email about authentication changes
4. **Debug and fix:** Address issues before re-enabling

---

## References

- [ADR-020](./ADR-020_SingleUseTokenEngine.md) - Single-use token engine
- [NIST SP 800-63B](https://pages.nist.gov/800-63-3/sp800-63b.html) - Digital Identity Guidelines
- [OAuth 2.1 RFC 9106](https://datatracker.ietf.org/doc/html/rfc9106) - OAuth 2.1 Framework
- [OIDC Core 1.0 RFC 8414](https://datatracker.ietf.org/doc/html/rfc8414) - OpenID Connect Core

---

## Appendix A: Token Format Example

```json
{
  "sub": "user_12345",
  "issuer": "https://auth.supabase.co",
  "audience": ["agencyos"],
  "exp": 1702987654,
  "iat": 1702987354,
  "roles": ["user", "read:documents"],
  "permissions": ["document:read", "comment:create"],
  "metadata": {
    "email": "user@example.com",
    "tenant_id": "tenant_abc123"
  }
}
```

---

## Appendix B: Migration Checklist

- [ ] Configure identity providers
- [ ] Update service entry points with authentication-first policy
- [ ] Add MFA for admin roles
- [ ] Test all authentication flows
- [ ] Update API documentation
- [ ] Deploy to staging environment
- [ ] Run security review
- [ ] Deploy to production
- [ ] Monitor logs for issues
- [ ] Complete user communication

---

*Generated: {now_str}  
AgencyOS v4.0.0 - ADR-033 Identity Federation