# Usage Examples Guide

## Overview
Practical code examples showing how to use the implemented features in real-world scenarios.

## Table of Contents
- [Identity Service Examples](#identity-service-examples)
- [Performance Monitoring Examples](#performance-monitoring-examples)
- [Compliance Data Retention Examples](#compliance-data-retention-examples)
- [Tokenization Engine Examples](#tokenization-engine-examples)

---

## Identity Service Examples

### Basic Authentication Flow
```python
from src.protocols.identity_service import IdentityService, AuthenticationMiddleware
import asyncio

async def main():
    # Initialize identity service
    identity_service = IdentityService(issuer="agencyos", secret="your-secret-key")
    middleware = AuthenticationMiddleware(identity_service)
    
    # Create access token for a user
    token = identity_service.create_access_token(
        subject="agent-001",
        tenant_id="tenant-primary",
        roles=["execute", "read", "write"]
    )
    
    print(f"Created token: {token[:50]}...")  # Show first 50 chars
    
    # Verify identity (simulating request authentication)
    auth_header = f"Bearer {token}"
    identity = await middleware.authenticate_request(auth_header)
    
    if identity and identity["valid"]:
        print(f"✓ Authenticated as: {identity['subject']}")
        print(f"  Tenant: {identity['tenant_id']}")
        print(f"  Roles: {', '.join(identity['roles'])}")
    else:
        print("✗ Authentication failed")

# Run the example
asyncio.run(main())
```

### Multi-Tenant Setup
```python
from src.protocols.identity_service import IdentityService

def create_tenant_services():
    """Create identity services for different tenants."""
    services = {
        "tenant-enterprise": IdentityService(issuer="enterprise", secret="enterprise-secret"),
        "tenant-startup": IdentityService(issuer="startup", secret="startup-secret"),
        "tenant-sandbox": IdentityService(issuer="sandbox", secret="sandbox-secret")
    }
    return services

services = create_tenant_services()

# Each tenant has isolated token space
token1 = services["tenant-enterprise"].create_access_token(
    subject="user-001",
    tenant_id="tenant-enterprise"
)

token2 = services["tenant-startup"].create_access_token(
    subject="user-002",
    tenant_id="tenant-startup"
)

# Tokens are not cross-compatible
print(f"Enterprise token: {token1[:30]}...")
print(f"Startup token: {token2[:30]}...")
```

### Token Refresh Pattern
```python
from src.protocols.identity_service import IdentityService
from datetime import datetime, timedelta

def refresh_token(identity_service, old_token):
    """Refresh an expiring token."""
    
    # Verify the old token is still valid
    verification = identity_service.verify_identity(old_token)
    
    if not verification["valid"]:
        print("Token expired or invalid")
        return None
    
    # Create new token
    new_token = identity_service.create_access_token(
        subject=verification["subject"],
        tenant_id=verification["tenant_id"],
        roles=verification.get("roles", [])
    )
    
    return new_token

# Usage
identity_service = IdentityService(issuer="agencyos")
new_token = refresh_token(identity_service, old_token)
```

---

## Performance Monitoring Examples

### Decorating Critical Operations
```python
from src.metrics.performance_metrics import PerformanceTracker
import time

tracker = PerformanceTracker()

@tracker.track_operation("process_state_transition")
def process_state_transition(state_data):
    """Process a state transition with automatic timing."""
    start_time = time.perf_counter()
    
    # Your business logic here
    result = apply_business_logic(state_data)
    
    duration_ms = (time.perf_counter() - start_time) * 1000
    print(f"State transition took {duration_ms:.2f}ms")
    
    return result

# Execute
result = process_state_transition({
    "from": "pending",
    "to": "completed",
    "data": {"user_id": "123"}
})
```

### Context Manager for Database Queries
```python
from src.monitoring.latency_tracker import LatencyTracker

latency_tracker = LatencyTracker()

async def fetch_user_data(user_id):
    """Fetch user data with automatic latency tracking."""
    async with latency_tracker.track_context("database_query_user"):
        # Your database query logic
        result = await db.query(f"SELECT * FROM users WHERE id = {user_id}")
        return result

# Execute
user_data = await fetch_user_data(123)
print(f"Fetched user data in ~{latency_tracker.records[-1].duration_ms:.2f}ms")
```

### Circuit Breaker for External Services
```python
from src.metrics.performance_metrics import CircuitBreaker

breaker = CircuitBreaker(failure_threshold=5, recovery_timeout_seconds=60)

async def call_external_api(endpoint, payload):
    """Call external API with circuit breaker protection."""
    
    if not breaker.can_execute():
        print("⚠️  Circuit breaker is open - service unavailable")
        raise Exception("Service temporarily unavailable")
    
    try:
        # Your external API call here
        response = await http.post(endpoint, json=payload)
        response.raise_for_status()
        
        breaker.record_success()
        return response.json()
        
    except Exception as e:
        print(f"External service error: {str(e)}")
        breaker.record_failure()
        raise

# Usage
try:
    result = await call_external_api("https://api.example.com/data", {"query": "test"})
    print(f"Got result: {result}")
except Exception as e:
    print(f"Failed to call external service")
```

### Prometheus Metrics Export
```python
from src.monitoring.performance_monitor import PrometheusMetricsExporter

exporter = PrometheusMetricsExporter(registry_name="agencyos_production")

# Register custom metrics
def on_state_transition_complete(operation_name, duration_ms):
    """Callback when state transition completes."""
    exporter.register_metric(
        metric_name=f"state_transition_duration_{operation_name}",
        value=duration_ms,
        labels={"operation": operation_name}
    )

# Usage in your code
def process_state_transition(state_data):
    start_time = time.perf_counter()
    
    # Your logic here
    result = apply_business_logic(state_data)
    
    duration_ms = (time.perf_counter() - start_time) * 1000
    
    # Report to metrics
    on_state_transition_complete("process", duration_ms)
    
    return result
```

---

## Compliance Data Retention Examples

### Setting Up Retention Policies
```python
from src.data.governance.compliance_data_retention import (
    DataRetentionManager, 
    DataRetentionPolicy,
    create_retention_manager,
    register_default_policies
)

# Create manager with default policies
manager = create_retention_manager()
register_default_policies(manager)

print(f"Registered {len(manager.policies)} retention policies")

# Custom policy for sensitive data
sensitive_policy = DataRetentionPolicy(
    data_type="pii_data",
    retention_days=2555,  # 7 years
    archive_after_days=2400,
    delete_after_days=2555,
    encryption_required=True
)

manager.register_policy(sensitive_policy)
```

### Archiving Old Data
```python
from src.data.governance.compliance_data_retention import DataRetentionManager

manager = create_retention_manager()
register_default_policies(manager)

# Check retention status
result = manager.check_retention("state_transition_logs", record_age_days=75)

if result["action"] == "archive":
    print(f"✓ Data ready for archiving (75 days old)")
    
    # Archive the data
    archive_result = manager.archive_data(
        data_type="state_transition_logs",
        record_id="record-12345"
    )
    
    print(f"Archived: {archive_result['success']}")
    print(f"Archive metadata: {archive_result['archive_metadata']}")
```

### Deleting Expired Data
```python
from src.data.governance.compliance_data_retention import DataRetentionManager

manager = create_retention_manager()
register_default_policies(manager)

# Check if data should be deleted
result = manager.check_retention("state_transition_logs", record_age_days=95)

if result["action"] == "delete":
    print(f"✓ Data ready for deletion (95 days old)")
    
    # Delete the data
    delete_result = manager.delete_data(
        data_type="state_transition_logs",
        record_id="record-67890"
    )
    
    print(f"Deleted: {delete_result['success']}")

# Generate compliance report
report = manager.generate_compliance_report()
print(f"Compliance report generated at: {report['generated_at']}")
```

### Audit Trail Review
```python
from src.data.governance.compliance_data_retention import DataRetentionManager

manager = create_retention_manager()

# Get all audit entries
all_audits = manager.get_audit_trail()
print(f"Total audit entries: {len(all_audits)}")

# Get audit trail for specific data type
state_transition_audits = manager.get_audit_trail(data_type="state_transition_logs")
print(f"State transition audits: {len(state_transition_audits)}")

# Get all deletions (for compliance reporting)
deletion_audits = manager.get_audit_trail(action="delete")
print(f"Total deletions: {len(deletion_audits)}")
```

---

## Tokenization Engine Examples

### Creating Single-Use Tokens
```python
from src.security.tokens.tokenization_engine import TokenizationEngine

engine = create_tokenization_engine()

# Create a single-use token for an operation
token = engine.create_single_use_token(
    subject="agent-001",
    permissions=["execute", "read_reports"],
    ttl_hours=1,  # Token expires in 1 hour
    resource_scope="reports/v1"
)

print(f"Token ID: {token.token_id}")
print(f"Expires at: {token.expires_at}")
print(f"Permissions: {', '.join(token.permissions)}")
```

### Validating and Consuming Tokens
```python
from src.security.tokens.tokenization_engine import TokenizationEngine

engine = create_tokenization_engine()

# Create a token
token = engine.create_single_use_token(
    subject="report-generator",
    permissions=["read_reports"],
    ttl_hours=2
)

print(f"Created token: {token.token_id[:30]}...")

# Validate the token before use
validation_result = engine.validate_token(token.token_id)

if validation_result["valid"]:
    print("✓ Token is valid")
    print(f"  Subject: {validation_result['subject']}")
    print(f"  Permissions: {', '.join(validation_result['permissions'])}")
    
    # Consume the token (mark as used)
    consumption_result = engine.consume_token(token.token_id)
    print(f"✓ Token consumed: {consumption_result['success']}")
else:
    print(f"✗ Token validation failed: {validation_result.get('error')}")

# Try to validate again (should fail - token already used)
second_validation = engine.validate_token(token.token_id)
print(f"Second validation result: {second_validation['valid']}")  # Should be False
```

### Token Status Checking
```python
from src.security.tokens.tokenization_engine import TokenizationEngine

engine = create_tokenization_engine()

# Create a token
token = engine.create_single_use_token(
    subject="status-checker",
    permissions=["read"],
    ttl_hours=24
)

print(f"Created token: {token.token_id}")

# Check token status
status = engine.get_token_status(token.token_id)
print(f"Token status: {status['status']}")
print(f"Usage count: {status.get('usage_count', 0)}")
print(f"Time remaining: {status.get('time_remaining_hours', 'N/A')} hours")

# Token is still active
assert status['status'] == "active"

# Consume the token
engine.consume_token(token.token_id)

# Check status again
status = engine.get_token_status(token.token_id)
print(f"After consumption: {status['status']}")  # Should be "used"
```

### Batch Token Operations
```python
from src.security.tokens.tokenization_engine import TokenizationEngine

engine = create_tokenization_engine()

# Create multiple tokens for batch operations
tokens = []
for i in range(5):
    token = engine.create_single_use_token(
        subject=f"batch-worker-{i}",
        permissions=["execute"],
        ttl_hours=1
    )
    tokens.append(token)

print(f"Created {len(tokens)} tokens")

# Validate all tokens
valid_tokens = []
for token in tokens:
    validation = engine.validate_token(token.token_id)
    if validation["valid"]:
        valid_tokens.append(token)
        # Consume the token
        engine.consume_token(token.token_id)

print(f"Validated and consumed {len(valid_tokens)} tokens")
```

---

## Best Practices

### Security
1. **Never log full tokens** - Only log token IDs or first/last 4 characters
2. **Use short TTLs** for single-use tokens (1-2 hours recommended)
3. **Validate all tokens** before using them in operations
4. **Implement token refresh** pattern for long-running processes

### Performance
1. **Track critical paths** - Focus on state transitions, authentication, external calls
2. **Set realistic budgets** - Start conservative, adjust based on metrics
3. **Use circuit breakers** - Prevent cascade failures from slow services
4. **Monitor p95 latencies** - Tail latency matters most for user experience

### Compliance
1. **Enable encryption** for sensitive data types
2. **Maintain audit trails** - Review deletions and archiving regularly
3. **Generate compliance reports** - Export reports for audits
4. **Test retention policies** - Verify automatic archiving/deletion works

---

## Troubleshooting Common Issues

### "Token already used" Error
```python
# Solution: Request a new token
old_token = engine.create_single_use_token(subject="user", permissions=["execute"])
engine.consume_token(old_token.token_id)  # Mark as used

# For next operation, create a new token
new_token = engine.create_single_use_token(subject="user", permissions=["execute"])
```

### "Token expired" Error
```python
# Solution: Refresh the token or extend TTL
old_token = engine.create_single_use_token(subject="user", permissions=["execute"], ttl_hours=1)

# Wait for expiration
time.sleep(3600)  # 1 hour

# Create new token with longer TTL
new_token = engine.create_single_use_token(
    subject="user", 
    permissions=["execute"],
    ttl_hours=24  # Extended to 24 hours
)
```

### Circuit Breaker is Open
```python
# Solution: Wait for recovery timeout or manually reset
print(f"Circuit breaker status: {breaker.get_status()}")

# Wait for recovery
import time
time.sleep(breaker.recovery_timeout_seconds + 1)

# Or implement manual reset logic if needed
breaker.is_open = False
```

---

## Related Documentation
- [Identity Service API Guide](../api/identity_service.md)
- [Performance Monitoring API Guide](../api/performance_monitoring.md)
- [Security Foundation Guide](../guides/security-foundation.md)
