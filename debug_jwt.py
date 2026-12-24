
from src.protocols.identity_service import IdentityService

service = IdentityService(issuer="test-issuer")
print(f"Service secret: '{service.secret}'")
print(f"Secret length: {len(service.secret)}")
print(f"Secret type: {type(service.secret)}")

# Create a token
token = service.create_access_token("test-user", "test-tenant")
print(f"Token: {token}")
print(f"Token length: {len(token)}")

# Verify the token
result = service.verify_identity(token)
print(f"Result: {result}")
