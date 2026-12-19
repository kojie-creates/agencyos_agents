# Identity Service API Guide

## Overview
The Identity Service provides secure authentication and authorization for multi-tenant deployments. It implements ADR-033 (ServiceIdentityAndAuth) with identity federation capabilities.

## Quick Start

### Installation
```python
from src.protocols.identity_service import IdentityService, AuthenticationMiddleware

# Create identity service
identity_service = IdentityService(issuer="agencyos")

# Create authentication middleware
middleware = AuthenticationMiddleware(identity_service)
```

### Creating Access Tokens
```python
# Create a token for a user
token = identity_service.create_access_token(
    subject="user-123",
    tenant_id="tenant-abc",
    roles=["admin", "user"]
)

print(f"Token: {token}")
# Example output: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

### Verifying Identity
```python
# Verify an identity token
verification = identity_service.verify_identity(token)

if verification["valid"]:
    print(f"Subject: {verification['subject']}")
    print(f"Tenant: {verification['tenant_id']}")
    print(f"Roles: {verification['roles']}")
    print(f"Expires: {verification['expires_at']}")
else:
    print(f"Error: {verification.get('error')}")
```

### Authentication Middleware Usage
```python
# In your intake gateway or API router
async def handle_request(request):
    auth_header = request.headers.get("Authorization", "")
    
    # Authenticate the request
    identity = await middleware.authenticate_request(auth_header)
    
    if not identity:
        return {"error": "Unauthorized"}, 401
    
    # Process authenticated request
    return process_request(identity, request)
```

## API Reference

### IdentityService Methods

#### `create_access_token(subject, tenant_id, roles=None)`
Creates a JWT access token for an authenticated identity.

**Parameters:**
- `subject` (str): Subject identifier (user/agent ID)
- `tenant_id` (str): Tenant identifier for multi-tenancy
- `roles` (list, optional): List of roles to assign

**Returns:** str - JWT access token

**Example:**
```python
token = identity_service.create_access_token(
    subject="agent-001",
    tenant_id="tenant-primary",
    roles=["execute", "read"]
)
```

#### `verify_identity(identity_token)`
Verifies an identity token and returns decoded claims.

**Parameters:**
- `identity_token` (str): JWT token to verify

**Returns:** dict with verification result
```python
{
    "valid": bool,
    "subject": str | None,
    "tenant_id": str | None,
    "roles": list[str] | None,
    "expires_at": str | None,
    "error": str | None
}
```

### AuthenticationMiddleware Methods

#### `authenticate_request(auth_header)`
Authenticates an incoming request using Bearer token.

**Parameters:**
- `auth_header` (str): Authorization header from HTTP request

**Returns:** dict with identity info or None if authentication failed

## Security Best Practices

1. **Always verify tokens** before processing sensitive operations
2. **Use short TTLs** (1-2 hours) for access tokens
3. **Implement token rotation** for long-lived credentials
4. **Log all authentication events** for audit trails
5. **Validate tenant_id** to prevent tenant confusion attacks

## Error Handling

```python
try:
    verification = identity_service.verify_identity(token)
    
    if not verification["valid"]:
        error_msg = verification.get("error", "Unknown error")
        log_error(f"Authentication failed: {error_msg}")
        return {"error": "Unauthorized"}, 401
        
except Exception as e:
    log_error(f"Identity service error: {str(e)}")
    return {"error": "Internal server error"}, 500
```

## Integration with Existing Code

### Adding to Intake Gateway
```python
from src.protocols.identity_service import AuthenticationMiddleware

# Initialize in your gateway
identity_service = IdentityService(issuer="agencyos")
middleware = AuthenticationMiddleware(identity_service)

# In your request handler
async def intake_handler(request):
    auth_header = request.headers.get("Authorization", "")
    identity = await middleware.authenticate_request(auth_header)
    
    if not identity:
        return {"error": "Authentication required"}, 401
    
    # Add identity to request context
    request.identity = identity
    return await handle_intake(request)
```

## Troubleshooting

### Common Issues

**"Token expired" error:**
- Token TTL has passed (default: 24 hours)
- Solution: Request a new token or extend TTL

**"Invalid token" error:**
- Token was not issued by this identity service
- Token signature doesn't match issuer secret
- Solution: Verify token comes from trusted issuer

**"Token already used"** (for single-use tokens):
- Token was consumed once and cannot be reused
- Solution: Request a new token for subsequent operations

## Related Documentation
- [Security Foundation Guide](../guides/security-foundation.md)
- [Credential Migration Guide](../guides/credential-migration.md)
