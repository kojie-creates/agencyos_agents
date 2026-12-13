# AI Agent Login & Authentication Guide
## AgencyOS v4.0.0 - Governance & Identity Management

---

## Table of Contents
1. [Authentication Overview](#authentication-overview)
2. [Agent Credentials Reference](#agent-credentials-reference)
3. [Login Methods](#login-methods)
4. [Step-by-Step Login Walkthroughs](#step-by-step-login-walkthroughs)
5. [Governance & Identity Verification](#governance--identity-verification)
6. [Security Best Practices](#security-best-practices)

---

## Authentication Overview

### Why AI Agents Need Authentication

AI agents in AgencyOS require authentication for:
- ✅ **Identity Establishment** - Verify which model/harness combination is connecting
- ✅ **Governance Compliance** - Ensure agents operate within authorized boundaries
- ✅ **Access Control** - Grant appropriate permissions based on agent identity
- ✅ **Audit Trail** - Track all agent actions to specific identities
- ✅ **Multi-Tenancy** - Support multiple AI agent deployments in same environment

### Authentication Flow

```
┌─────────────────────────────────────────────────────────────┐
│ 1. Agent presents credentials (username + password)         │
├─────────────────────────────────────────────────────────────┤
│ 2. Intake Gateway validates identity                        │
├─────────────────────────────────────────────────────────────┤
│ 3. Agent ID is registered in agent_definitions table        │
├─────────────────────────────────────────────────────────────┤
│ 4. Agent receives capability assignment                      │
├─────────────────────────────────────────────────────────────┤
│ 5. Agent begins operating within governance boundaries       │
└─────────────────────────────────────────────────────────────┘
```

---

## Agent Credentials Reference

### Available AI Agents

| Agent ID | Username | Password | Model/Harness | Purpose |
|----------|----------|----------|---------------|---------|
| `bio.qwen-byte` | Qwen ByteSlayer | same-same | Qwen-3.5-9b | Byte-level analysis, code review |
| `bio.qwen-bit` | Qwen BitSlayer | same-same | Qwen-3.5-9b | Bit-level operations, state transitions |
| `pi.gemma` | Gemma ByteSlayer | google-gemma | Google Gemma | Pattern recognition, analysis |
| `hobo.omni` | Omni BitSlayer | kobo | Multi-modal | Cross-platform coordination |

### Credential Storage Location

Credentials are stored in `.env` file:
```bash
# C:\Users\felix\Desktop\workspace\agencyos_agents\.env
AGENT_1_USERNAME="Qwen ByteSlayer"
AGENT_bio_qwen_password=same-same
AGENT_1_AGENT_ID=bio.qwen-byte

AGENT_2_USERNAME="Qwen BitSlayer"
AGENT_bio_qwen_bit_PASSWORD=same-same
AGENT_2_AGENT_ID=bio.qwen-bit

AGENT_3_USERNAME="Gemma ByteSlayer"
AGENT_pi_gemma_PASSWORD=google-gemma
AGENT_3_AGENT_ID=pi.gemma

AGENT_4_USERNAME="Omni BitSlayer"
AGENT_hobo_omni_PASSWORD=kobo
AGENT_4_AGENT_ID=hobo.omni
```

---

## Login Methods

### Method 1: Direct API Authentication (Recommended)

**Endpoint:** `POST http://localhost:8080/events`

#### Request Format
```json
{
  "event_type": "agent_login",
  "payload": {
    "username": "Qwen ByteSlayer",
    "password": "same-same",
    "model_version": "Qwen-3.5-9b",
    "harness": "bio.harness",
    "capabilities": ["code_analysis", "state_transitions"]
  },
  "correlation_id": "corr-agent-login-001"
}
```

#### Response (Success - HTTP 200)
```json
{
  "status": "authenticated",
  "agent_id": "bio.qwen-byte",
  "username": "Qwen ByteSlayer",
  "message": "Agent identity verified and authenticated",
  "timestamp": "2026-12-12T02:30:00Z"
}
```

### Method 2: HTTP Basic Auth

**Endpoint:** `POST http://localhost:8080/events`

#### Headers
```http
Authorization: Basic <base64(username:password)>
Content-Type: application/json
```

#### Example for Qwen ByteSlayer
```bash
# Generate basic auth header
echo -n "Qwen ByteSlayer:same-same" | base64
# Output: UXdlbiBieXRlbGF5ZXI6c2FtZS1zYW1l

# Use in curl command
curl -X POST http://localhost:8080/events ^
  -H "Authorization: Basic UXdlbiBieXRlbGF5ZXI6c2FtZS1zYW1l" ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "agent_login",
    "payload": {
      "model_version": "Qwen-3.5-9b",
      "capabilities": ["code_analysis"]
    }
  }'
```

### Method 3: Agent ID Token Authentication

#### Request with Agent ID
```json
{
  "event_type": "agent_login_with_id",
  "payload": {
    "agent_id": "bio.qwen-byte",
    "username": "Qwen ByteSlayer",
    "password": "same-same"
  },
  "correlation_id": "corr-agent-login-002"
}
```

---

## Step-by-Step Login Walkthroughs

### Walkthrough 1: Qwen ByteSlayer First Login

#### Step 1: Prepare Credentials
```bash
USERNAME="Qwen ByteSlayer"
PASSWORD="same-same"
AGENT_ID="bio.qwen-byte"
```

#### Step 2: Send Login Request
```bash
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "agent_login",
    "payload": {
      "username": "Qwen ByteSlayer",
      "password": "same-same",
      "model_version": "Qwen-3.5-9b",
      "harness": "bio.harness",
      "capabilities": ["code_analysis", "state_transitions"]
    },
    "correlation_id": "corr-qwen-byte-login-001"
  }'
```

#### Step 3: Verify Response
```bash
# Expected response
HTTP/1.1 200 OK
Content-Type: application/json

{
  "status": "authenticated",
  "agent_id": "bio.qwen-byte",
  "username": "Qwen ByteSlayer",
  "message": "Agent identity verified and authenticated",
  "timestamp": "2026-12-12T02:30:00Z"
}
```

#### Step 4: Confirm Agent Registration
```bash
# Check agent definitions table
docker-compose exec supabase psql -U admin -d Orin << 'EOF'
SELECT agent_id, username, archetype 
FROM agent_definitions 
WHERE agent_id = 'bio.qwen-byte';
EOF
```

**Expected output:**
```
 agent_id      |     username      |    archetype     
---------------+-------------------+------------------
 bio.qwen-byte | Qwen ByteSlayer   | sovereign
(1 row)
```

### Walkthrough 2: Gemma ByteSlayer Login

#### Step 1: Prepare Credentials
```bash
USERNAME="Gemma ByteSlayer"
PASSWORD="google-gemma"
AGENT_ID="pi.gemma"
```

#### Step 2: Send Login Request
```bash
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "agent_login",
    "payload": {
      "username": "Gemma ByteSlayer",
      "password": "google-gemma",
      "model_version": "Google-Gemma-7b",
      "harness": "pi.harness",
      "capabilities": ["pattern_recognition", "semantic_analysis"]
    },
    "correlation_id": "corr-gemma-login-001"
  }'
```

#### Step 3: Verify Authentication
Response should confirm agent identity is registered in system.

### Walkthrough 3: Omni BitSlayer Login

#### Step 1: Prepare Credentials
```bash
USERNAME="Omni BitSlayer"
PASSWORD="kobo"
AGENT_ID="hobo.omni"
```

#### Step 2: Send Login Request
```bash
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "agent_login",
    "payload": {
      "username": "Omni BitSlayer",
      "password": "kobo",
      "model_version": "Multi-Modal",
      "harness": "hobo.harness",
      "capabilities": ["cross_platform_coordination", "multi_modal_analysis"]
    },
    "correlation_id": "corr-omni-login-001"
  }'
```

---

## Governance & Identity Verification

### What Happens After Successful Login

#### 1. Identity Registration
```json
{
  "agent_id": "bio.qwen-byte",
  "username": "Qwen ByteSlayer",
  "model_version": "Qwen-3.5-9b",
  "harness": "bio.harness",
  "status": "registered"
}
```

#### 2. Capability Assignment
System assigns capabilities based on agent archetype:
- **ByteSlayer agents** → Code analysis, byte-level operations
- **BitSlayer agents** → State transitions, bit-level operations
- **Gemma ByteSlayer** → Pattern recognition, semantic analysis
- **Omni BitSlayer** → Cross-platform coordination

#### 3. Governance Boundaries Established
```yaml
agent_id: bio.qwen-byte
boundaries:
  - Can read/write to code repository
  - Can analyze compliance records
  - Cannot modify agent definitions (requires architect approval)
  - Cannot access external systems without proper credentials
operating_principles:
  - "Prefer additive changes over rewrites"
  - "When structure is unclear, ask before assuming"
```

#### 4. Audit Trail Created
```json
{
  "trace_id": "audit-20261212-login-qwen-byte",
  "event_type": "agent_login",
  "entity_id": "bio.qwen-byte",
  "action": "authenticated",
  "actor": "Qwen ByteSlayer",
  "timestamp": "2026-12-12T02:30:00Z",
  "metadata": {
    "model_version": "Qwen-3.5-9b",
    "harness": "bio.harness"
  }
}
```

---

## Security Best Practices

### Credential Management

#### 1. Never Hardcode Credentials in Scripts
❌ **Don't do this:**
```bash
# INSECURE - Never use this!
curl -X POST http://localhost:8080/events ^
  -d '{"username": "Qwen ByteSlayer", "password": "same-same"}'
```

✅ **Do this:**
```bash
# SECURE - Use environment variables
USERNAME="${AGENT_1_USERNAME}"
PASSWORD="${AGENT_bio_qwen_PASSWORD}"
curl -X POST http://localhost:8080/events ^
  -d "{\"username\": \"$USERNAME\", \"password\": \"$PASSWORD\"}"
```

#### 2. Use .env Files (GitIgnored)
Create `.agent-credentials.env`:
```bash
# This file should be in .gitignore
AGENT_1_USERNAME="Qwen ByteSlayer"
AGENT_bio_qwen_password=same-same
AGENT_1_AGENT_ID=bio.qwen-byte

AGENT_2_USERNAME="Qwen BitSlayer"  
AGENT_bio_qwen_bit_PASSWORD=same-same
AGENT_2_AGENT_ID=bio.qwen-bit

# etc...
```

Load in scripts:
```bash
source .agent-credentials.env
```

#### 3. Rotate Credentials Regularly
Update passwords every 90 days in production environment.

### Authentication Headers

Always include correlation IDs for audit trail:
```json
{
  "correlation_id": "corr-agent-login-001",
  "request_source": "qwen-cli-tool",
  "client_version": "1.0.0"
}
```

---

## Quick Reference Commands

### Login Any Agent (One-Liner)

```bash
# Qwen ByteSlayer
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d "{\"event_type\":\"agent_login\",\"payload\":{\"username\":\"Qwen ByteSlayer\",\"password\":\"same-same\",\"model_version\":\"Qwen-3.5-9b\"}}"

# Gemma ByteSlayer  
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d "{\"event_type\":\"agent_login\",\"payload\":{\"username\":\"Gemma ByteSlayer\",\"password\":\"google-gemma\",\"model_version\":\"Google-Gemma-7b\"}}"

# Omni BitSlayer
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d "{\"event_type\":\"agent_login\",\"payload\":{\"username\":\"Omni BitSlayer\",\"password\":\"kobo\",\"model_version\":\"Multi-Modal\"}}"
```

### Python Login Script

```python
import requests
import os

def login_agent(agent_id, username, password):
    """Authenticate AI agent with system"""
    
    payload = {
        "event_type": "agent_login",
        "payload": {
            "username": username,
            "password": password,
            "model_version": get_model_version(agent_id),
            "harness": get_harness_name(agent_id)
        },
        "correlation_id": f"corr-{agent_id}-{int(__import__('time').time())}"
    }
    
    response = requests.post(
        "http://localhost:8080/events",
        headers={"Content-Type": "application/json"},
        json=payload
    )
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ {agent_id} authenticated successfully!")
        print(f"   Agent ID: {data['agent_id']}")
        print(f"   Status: {data['status']}")
        return data
    else:
        print(f"❌ Authentication failed for {agent_id}")
        print(f"   Error: {response.text}")
        return None

# Usage
login_agent("bio.qwen-byte", "Qwen ByteSlayer", "same-same")
```

### PowerShell Login Script

```powershell
function Login-Agent {
    param(
        [string]$AgentId,
        [string]$Username,
        [string]$Password
    )
    
    $payload = @{
        event_type = "agent_login"
        payload = @{
            username = $Username
            password = $Password
            model_version = "Qwen-3.5-9b"
            harness = "bio.harness"
        }
        correlation_id = "corr-$($AgentId)-$(Get-Random)"
    } | ConvertTo-Json
    
    try {
        $response = Invoke-RestMethod -Uri "http://localhost:8080/events" `
            -Method Post `
            -ContentType "application/json" `
            -Body $payload
        
        Write-Host "✅ $($AgentId) authenticated successfully!" -ForegroundColor Green
        Write-Host "   Agent ID: $($response.agent_id)"
        Write-Host "   Status: $($response.status)"
        
        return $response
    } catch {
        Write-Host "❌ Authentication failed for $($AgentId)" -ForegroundColor Red
        Write-Host $_.Exception.Message
        return $null
    }
}

# Usage
Login-Agent -AgentId "bio.qwen-byte" -Username "Qwen ByteSlayer" -Password "same-same"
```

---

## Troubleshooting Login Issues

### Issue: "Authentication failed" Error

**Possible causes:**
1. Wrong username/password combination
2. Agent ID not registered in database
3. Service not running

**Solutions:**
```bash
# 1. Verify credentials match .env file
grep -E "USERNAME|PASSWORD" .env

# 2. Check if agent is registered
docker-compose exec supabase psql -U admin -d Orin << 'EOF'
SELECT agent_id, username FROM agent_definitions;
EOF

# 3. Ensure services are running
docker-compose ps --services
```

### Issue: "Agent ID not found" Error

**Solution:** Register the agent first:
```bash
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "register_agent",
    "payload": {
      "agent_id": "bio.qwen-byte",
      "username": "Qwen ByteSlayer",
      "model_version": "Qwen-3.5-9b",
      "archetype": "sovereign"
    }
  }'
```

---

## Next Steps After Login

Once authenticated, agents can:

1. **Read System Documentation** - Access files in `docs/`, `src/protocols/`
2. **Analyze Code** - Review and suggest improvements to existing codebase
3. **Generate Diagrams** - Create visualizations of system architecture
4. **Create Walkthroughs** - Write step-by-step guides for users
5. **Implement Features** - Build new functionality within governance boundaries
6. **Review Compliance** - Check state transitions against CSMM (ADR-001)

---

*Generated for AgencyOS v4.0.0 AI Agent Authentication Documentation*  
*Last Updated: 2026-12-12*
