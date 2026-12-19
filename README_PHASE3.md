# AgencyOS v4.0.0 - Authorization Architecture

## Phase 3: Implementation & Deployment

This repository contains the implementation of AgencyOS authorization architecture, including all 41 ADRs (Architecture Decision Records) that guide the implementation.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Quick Start](#quick-start)
- [Architecture](#architecture)
- [Development Setup](#development-setup)
- [ADR Reference](#adr-reference)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Deployment](#deployment)
- [Security](#security)

---

## 🎯 Overview

AgencyOS v4.0.0 implements a comprehensive authorization architecture with the following components:

### Core Services

| Service | ADR Range | Purpose | Port |
|---------|-----------|---------|------|
| Token Service | 020-021 | Single-use token generation & validation | 8081 |
| State Service | 014-017 | Two-ledger state management | 8082 |
| Evidence Store | 001-005 | Event evidence persistence | 8083 |
| Policy Engine | 034-035 | Centralized policy decision point | 8084 |
| Identity Federation | 033 | Authentication-first identity management | 8085 |
| Governance Directives | 023-026 | Directive engine & migration | 8086 |
| Key Management | 037 | Cryptographic key storage & rotation | 8087 |
| Anomaly Detection | 038 | Abuse and DoS detection | 8088 |
| Incident Response | 039 | Incident response automation | 8089 |
| Disaster Recovery | 040 | Backup & failover | 8090 |

---

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.10+ (for development tools)
- Git

### Setup Development Environment

```bash
# 1. Clone the repository
git clone <repository-url>
cd agencyos-auth

# 2. Copy environment template
cp .env.template .env

# 3. Edit .env with your configuration
vi .env  # or use your preferred editor

# 4. Start development environment
make dev

# 5. View logs
make logs

# 6. Test health endpoints
curl http://localhost:80/health
```

### Build and Run

```bash
# Option 1: Using Makefile (recommended)
make dev

# Option 2: Using Docker Compose directly
docker-compose -f docker-compose.dev.yml up -d

# View logs
docker-compose -f docker-compose.dev.yml logs -f
```

---

## 🏗️ Architecture

### Two-Ledger Model

The authorization architecture uses a two-ledger model:

1. **Authority Ledger** (Why): Contains the reason for authorization decisions
2. **Audit Ledger** (What): Contains the actual authorization decisions

This separation ensures:
- Clear distinction between policy and execution
- Comprehensive audit trails
- Easier compliance reporting

### State Machine Pattern

The evidence store implements a state machine with the following states:

```
CREATED → VALIDATING → APPROVED | REJECTED
         ↓
      EXPIRED (if timeout)
```

---

## 🛠️ Development Setup

### Option 1: Using Makefile (Recommended)

```bash
# Start development environment
make dev

# View logs
make logs

# Run tests
make test

# Build services
make build

# Validate configuration
make validate

# Clean environment
make clean
```

### Option 2: Manual Setup

```bash
# Start PostgreSQL
docker run -d   --name agencyos-postgres   -e POSTGRES_USER=agencyos   -e POSTGRES_PASSWORD=your_password   -e POSTGRES_DB=agencyos_auth   -p 5432:5432   postgres:15-alpine

# Start Redis
docker run -d   --name agencyos-redis   -p 6379:6379   redis:7-alpine

# Build and start services
docker-compose -f docker-compose.dev.yml up -d
```

### Environment Variables

See `.env.template` for all available configuration options. Key variables:

```bash
# Database
POSTGRES_USER=agencyos
POSTGRES_PASSWORD=your_secure_password
POSTGRES_DB=agencyos_auth

# Security (CHANGE IN PRODUCTION!)
JWT_SECRET=generate-a-strong-random-secret-here
TOKEN_EXPIRY_SECONDS=3600

# Logging
LOG_LEVEL=debug
AUDIT_LOG_ENABLED=true
```

---

## 📚 ADR Reference

All 41 Architecture Decision Records are located in:

```
documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/
```

### ADR Categories

#### Phase 0-1: Core Architecture (ADRs 001-032)

| Range | Topic | Key ADRs |
|-------|-------|----------|
| 001-005 | Evidence Store | ADR-001 to ADR-005 |
| 014-017 | State Service | ADR-014 to ADR-017 |
| 020-022 | Authorization Layer | ADR-020 to ADR-022 |
| 023-026 | Governance Directives | ADR-023 to ADR-026 |

#### Phase 2: Pillars 2-7 (ADRs 033-041)

| Range | Topic | Key ADRs |
|-------|-------|----------|
| 033 | Identity Federation | ADR-033 |
| 034-035 | Policy Management | ADR-034 to ADR-035 |
| 036 | Data Governance | ADR-036 |
| 037 | Key Management | ADR-037 |
| 038 | Anomaly Detection | ADR-038 |
| 039 | Incident Response | ADR-039 |
| 040 | Disaster Recovery | ADR-040 |
| 041 | Performance | ADR-041 |

### Reading an ADR

Each ADR follows the standard format:

```markdown
# ADR-{NNN}: {Title}

## Status
{proposed|accepted|rejected|superseded}

## Context
Why this decision was made...

## Decision
The concrete decision...

## Consequences
Expected consequences...

## Meta
- Name: {name}
- Title: {title}
- Version: 1.0.0
- Status: {status}
- Authors: {author names}
- Reviewers: {reviewer names}
```

---

## 📖 API Documentation

### Health Check

```bash
curl http://localhost:80/health
```

Response:
```json
{
  "status": "healthy",
  "services": {
    "token-service": "healthy",
    "state-service": "healthy",
    ...
  }
}
```

### Token Generation (ADR-020)

```bash
curl -X POST http://localhost:8081/api/v1/tokens   -H "Content-Type: application/json"   -d '{
    "subject": "user-123",
    "action": "read",
    "resource": "/api/documents/*"
  }'
```

### Token Validation (ADR-021)

```bash
curl http://localhost:8081/api/v1/tokens/validate   -H "Authorization: Bearer <token>"
```

---

## 🧪 Testing

### Run All Tests

```bash
make test
```

This runs:
- Unit tests (`tests/unit/`)
- Integration tests (`tests/integration/`)
- Security tests (`tests/security/`)

### Test Coverage

```bash
make test-coverage
```

Generates HTML coverage report in `coverage_html_report/`.

### Performance Tests (ADR-041)

```bash
make perf-test
```

Runs performance benchmarks defined in ADR-041.

---

## 🚀 Deployment

### Deploy to Staging

```bash
# Build for staging
docker-compose -f docker-compose.dev.yml build

# Deploy to staging
make deploy
```

### Deploy to Production

```bash
# WARNING: Requires careful review first!
make deploy-production
```

### Deployment Checklist

- [ ] All ADRs reviewed and approved
- [ ] Security review completed (ADR-039)
- [ ] Performance benchmarks met (ADR-041)
- [ ] Disaster recovery tested (ADR-040)
- [ ] Rollback plan in place

---

## 🔐 Security

### Security Features Implemented

| Feature | ADR Reference | Description |
|---------|--------------|-------------|
| Single-use tokens | 020-021 | SHA256 binding prevents replay attacks |
| Key rotation | 037 | Automatic key rotation schedules |
| Anomaly detection | 038 | Detects abuse and DoS attempts |
| Incident response | 039 | Automated incident handling |
| Audit logging | Multiple | Comprehensive audit trails |

### Security Review Process

1. **Code Review**: All authorization logic reviewed by security team
2. **Threat Modeling**: Regular threat modeling sessions
3. **Penetration Testing**: Quarterly penetration tests
4. **Compliance Check**: Regular compliance audits

### Common Vulnerabilities Mitigated

- ✅ Replay attacks (via single-use tokens)
- ✅ Privilege escalation (via policy enforcement)
- ✅ Data exfiltration (via audit logging)
- ✅ Secret leakage (via key management)

---

## 📊 Monitoring & Observability

### Metrics Endpoints

```bash
# Prometheus metrics
curl http://localhost:9090/metrics

# Service-specific metrics
curl http://localhost:8081/metrics  # Token service
curl http://localhost:8082/metrics  # State service
```

### Audit Logs

Audit logs are enabled by default. View with:

```bash
docker-compose -f docker-compose.dev.yml logs --tail=100 | grep AUDIT
```

---

## 🔧 Troubleshooting

### Service Won't Start

```bash
# Check logs
make logs-service SERVICE=<service-name>

# Restart specific service
docker-compose -f docker-compose.dev.yml restart <service-name>
```

### Database Connection Issues

```bash
# Initialize database
make init-db

# Check database health
docker-compose -f docker-compose.dev.yml exec postgres psql   -U agencyos -d agencyos_auth -c "SELECT 1"
```

### Permission Errors

```bash
# Clean and rebuild
make clean
make dev
```

---

## 📝 Contributing

### Development Workflow

1. Create feature branch: `git checkout -b feature/your-feature`
2. Make changes and commit
3. Run tests: `make test`
4. Update ADRs if needed
5. Submit pull request

### Code Style

- Use `black` for formatting
- Use `isort` for imports
- Follow PEP 8 guidelines
- Add type hints where appropriate

---

## 📄 License

AgencyOS v4.0.0 Authorization Architecture - See LICENSE file for details.

---

## 🆘 Support

For issues and questions:
- Open an issue on GitHub
- Contact the security team
- Review ADRs in `documentation/`

---

*Generated: December 18, 2026*  
*AgencyOS v4.0.0 - Phase 3 Implementation*  
*Status: Ready for Development*
