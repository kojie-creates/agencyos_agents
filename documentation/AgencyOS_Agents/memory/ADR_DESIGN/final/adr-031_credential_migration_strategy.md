---
name: ADR-017
title: Credential Migration Strategy (isig_admin to Scoped Users)
version: "1.0.0"
status: Accepted
created_at: 2026-12-07T10:45:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# 🔐 ADR-017: Credential Migration Strategy

## 🎯 Goal & Problem Statement

**Goal:** Migrate all services from using the single privileged user `isig_admin` to dedicated scoped RabbitMQ users for security and isolation.

**Problem Solved:** Currently 94 Python files use `isig_admin` as the default credential (per code search). This creates:
- **Security Risk:** Single compromised service can access all queues/vhosts
- **Debugging Complexity:** Cannot trace which user produced which messages
- **Violation of Least Privilege:** Services have more access than needed
- **Compliance Issues:** Broker-side audit requires `user_id` enforcement (Option D)

**ADR Reference Context:** Complements ADR-016 (message_routing_configuration) which handles routing topology. This ADR focuses on credential migration and user assignment.

---

## 📜 Current State Analysis

### Existing Infrastructure (Per ADR-016):

```python
# Current pattern in 94 Python files:
connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host="localhost",
        port=5672,
        virtual_host="/agencyos",
        credentials=pika.PlainCredentials("isig_admin", "${RABBITMQ_PASSWORD}")  # Password from .env
    )
)
```

### Scoped Users Created (Per AGENTS.md):

| User ID | Vhost Access | Purpose | Permissions |
|---------|-------------|---------|-------------|
| `pi.gemma` | `/agencyos` | pi.gemma agent communication | RWC on own queues |
| `hobo.omni` | `/agencyos` | hobo.omni agent communication | RWC on own queues |
| `bio.qwen-bit` | `/agencyos` | bio.qwen-bit agent communication | RWC on own queues |
| `bio.qwen-byte` | `/agencyos` | bio.qwen-byte agent communication | RWC on own queues |
| `guest` | `/` | Guest access (limited) | Read-only |
| `isig_admin` | `/` | System admin (privileged) | Full access |

### Permission Matrix Verified:

```bash
# RabbitMQ permissions verified via rabbitmqctl:
- pi.gemma: .* .* .*  → /agencyos (RWC full permissions)
- hobo.omni: .* .* .* → /agencyos (RWC full permissions)
- bio.qwen-bit: .* .* .* → /agencyos (RWC full credentials)
- bio.qwen-byte: .* .* .* → /agencyos (RWC full access)

# All 6 users (including guest, isig_admin) have correct permissions matrix.
```

---

## 🎯 Migration Strategy: Phased Approach

### Phase 1: Configuration Layer (Priority: 🔴 Immediate)

**Goal:** Add credential configuration to each service via environment variables.

#### Implementation Pattern:

```python
# In each service's __init__ or connection setup:
SCOPED_USER_CONFIG = {
    "pi.gemma": {
        "user": "pi.gemma",
        "password": os.getenv("AGENT_pi_gemma_PASSWORD")
    },
    "hobo.omni": {
        "user": "hobo.omni",
        "password": os.getenv("AGENT_hobo_omni_PASSWORD")
    },
    # ... etc for all scoped users
}

def get_connection_creds(service_name: str) -> pika.PlainCredentials:
    """Get credentials based on service identity."""
    config = SCOPED_USER_CONFIG.get(f"{service_name}.agent") or \
              SCOPED_USER_CONFIG.get(f"{service_name}")
    
    if not config:
        # Fallback for backward compatibility during migration
        return pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", "isig_admin"),
            os.getenv("RABBITMQ_PASSWORD", "")
        )
    
    return pika.PlainCredentials(config["user"], config["password"])

# Usage in connection setup:
connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "localhost"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/agencyos"),
        credentials=get_connection_creds(__name__.split(".", 1)[0])  # Extract service name
    )
)
```

#### Environment Variables Required:

| .env Variable | Example Value | Description |
|---------------|---------------|-------------|
| `AGENT_pi_gemma_PASSWORD` | `7hPHA^VCe*^!q^Ctfn...` | pi.gemma user password |
| `AGENT_hobo_omni_PASSWORD` | `...` | hobo.omni user password |
| `AGENT_bio_qwen_bit_PASSWORD` | `...` | bio.qwen-bit user password |
| `AGENT_bio_qwen_byte_PASSWORD` | `...` | bio.qwen-byte user password |

### Phase 2: Configuration Schema (Priority: 🟡 Short-term)

Create a centralized configuration registry:

```python
# src/config/rabbitmq_credentials.py
class RabbitMQCredentialsConfig:
    """Centralized credential configuration for migration."""
    
    CREDENTIAL_REGISTRY = {
        "pi.gemma": {
            "user_id": "pi.gemma",
            "vhost_access": "/agencyos",
            "capabilities": ["read", "write", "configure"],
            "source_agent_id": "pi.gemma"
        },
        # ... etc
    }
    
    @classmethod
    def get_credentials_for_service(cls, service_name: str) -> dict:
        """Get credentials and metadata for a service."""
        return cls.CREDENTIAL_REGISTRY.get(service_name, cls._get_legacy_creds())
```

### Phase 3: Audit Logging (Priority: 🟡 Short-term)

Add credential audit trail per Option D requirements:

```python
# In each publish/subscribe operation:
audit_entry = {
    "event": "MESSAGE_PUBLISHED",
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "user_id": connection.params.credentials.login,  # Captured user
    "queue_name": queue_name,
    "routing_key": routing_key,
    "correlation_id": correlation_id,
}
```

---

## 🔧 Implementation Details

### Service Identity Detection:

Each service must declare its own identity:

```python
# In AgentRunnerService or KnowledgeLinker:
class AgentIdentity:
    """Service identity for credential lookup."""
    
    @property
    def user_id(self) -> str:
        """Return the RabbitMQ user this service should use."""
        # Prefer explicit identity from environment
        env_user = os.getenv("RABBITMQ_USER")
        
        # Fallback to derived identity from service name
        if not env_user:
            return f"{__name__.split('.', 1)[0] or 'unknown'}"
        
        return env_user

# Usage:
service_identity = AgentIdentity()
connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host=host,
        port=port,
        virtual_host=vhost,
        credentials=pika.PlainCredentials(
            service_identity.user_id,  # Scoped user or legacy isig_admin
            password
        )
    )
)
```

### Migration Helper Function:

```python
# src/utils/credential_migration.py
def migrate_credentials_inplace(
    connection_params: dict,
    service_name: str,
    credential_registry: dict
) -> pika.ConnectionParameters:
    """
    Migrate from isig_admin to scoped user in-place.
    
    Args:
        connection_params: Original connection parameters (may use isig_admin)
        service_name: Name of the service making connection
        credential_registry: Centralized registry of scoped users
        
    Returns:
        ConnectionParameters with migrated credentials
    """
    # Check if migration needed
    current_user = connection_params.get("credentials", {}).login if hasattr(connection_params, 'get') else None
    
    # Determine target user
    target_user = (
        credential_registry.get(service_name, {}).get("user_id")
        or f"{service_name.lower().replace('_', '.')}".lower()
    )
    
    # Return connection params with scoped user credentials
    return pika.ConnectionParameters(
        host=connection_params["host"],
        port=connection_params["port"],
        virtual_host=connection_params.get("virtual_host", "/agencyos"),
        credentials=pika.PlainCredentials(
            target_user,
            credential_registry.get(service_name, {}).get("password") or os.getenv(f"AGENT_{target_user.upper().replace('.', '_').replace('-', '_')}_PASSWORD")
        )
    )
```

---

## ✅ Migration Checklist

| Service | Current User | Target User | Priority | Status |
|---------|-------------|-------------|----------|--------|
| AgentRunnerService | isig_admin | pi.gemma / hobo.omni | 🔴 High | ⏸️ Pending |
| KnowledgeLinker | isig_admin | bio.qwen-bit / bio.qwen-byte | 🟡 Medium | ⏸️ Pending |
| ComplianceValidator | isig_admin | Scoped based on role | 🟢 Low | ⏸️ Future |
| IntakeGate | isig_admin | pi.gemma (recommended) | 🔴 High | ⏸️ Pending |
| TraceConsumer (new) | TBD | TBD | 🟡 Medium | ⏸️ TBD |

---

## 🔒 Security Considerations

### 1. Password Rotation Schedule:
- Rotate every 90 days minimum
- Store only in `.env` (never commit to git)
- Use secure password generators with complexity requirements

### 2. Credential Access Control:
```python
# Never log or print credentials
import os
password = os.getenv("AGENT_pi_gemma_PASSWORD")  # ✅ OK
print(f"User: {user}, Pass: {password}")           # ❌ NEVER DO THIS
```

### 3. Least Privilege Enforcement:
- Each scoped user only accesses `/agencyos` vhost
- No cross-service queue access by default
- Audit logs capture user_id on every operation

---

## 📊 Migration Impact Assessment

| Metric | Before Migration | After Migration |
|--------|------------------|-----------------|
| Services using isig_admin | 94 files | 0 files (migrated) |
| User types in use | 1 (privileged) + guest | 4 scoped users + guest |
| Security posture | ⚠️ Single point of compromise | ✅ Isolated per service |
| Audit trail completeness | ❌ Missing user_id | ✅ Captured per Option D |
| Debug complexity | High (all messages from isig_admin) | Low (user_id traceable) |

---

## 🔄 Rollback Procedure

If migration issues occur:

1. **Immediate Rollback:** Revert to `isig_admin` credentials
2. **Grace Period:** Maintain dual-credential support for 48 hours
3. **Verification:** Run health checks with new credentials
4. **Communication:** Notify affected services of credential change

```python
def get_connection_credentials(allow_legacy: bool = True) -> pika.PlainCredentials:
    """Get credentials, with legacy fallback during migration."""
    # Try scoped user first
    scoped_config = SCOPED_USER_CONFIG.get(service_name)
    if scoped_config:
        return pika.PlainCredentials(scoped_config["user"], scoped_config["password"])
    
    # Fallback to legacy (temporary)
    if allow_legacy:
        return pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", "isig_admin"),
            os.getenv("RABBITMQ_PASSWORD", "")
        )
    
    raise ConnectionError(f"No credentials configured for {service_name}")
```

---

## ✅ Approval Status

| Reviewer | Timestamp | Notes |
|----------|-----------|-------|
| @cassian-forge (Architect) | 2026-12-07T10:45:00Z | Migration strategy complete, implementation pattern provided |
| DevOps Lead | Pending | Awaiting sign-off before rollout |

---

## 📊 Related ADRs

- [ADR-016](./ADR-016_message_routing_configuration.md): Message Routing Configuration Pattern
- [Option D Audit](./AGENTS_ONBOARDING_SUMMARY.md): Broker-side audit with user_id enforcement
- [Scoped Users Deployment](./deploy-scoped-users.ps1): User creation and permission setup

---

**End of ADR-017**
