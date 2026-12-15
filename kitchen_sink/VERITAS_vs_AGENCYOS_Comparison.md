# VERITAS OS vs AgencyOS: Architectural Comparison

## Executive Summary

Both systems are **execution-governance control planes** designed to make AI-agent actions enforceable, traceable, and auditable. They share similar high-level principles but differ in implementation approach, target domain, and architectural focus.

---

## Core Philosophy Alignment

| Aspect | VERITAS OS | AgencyOS |
|--------|------------|-----------|
| **Mission** | Make AI execution authority explicit, constrained, independently reviewable | Enforce compliance at data layer via canonical state machine |
| **Key Insight** | AI output = Decision Candidate ≠ Execution Authority | State mutation must be atomic, proven, or fail-closed |
| **Governance Model** | Authority Evidence (why action authorized) + Audit Log (what happened) | Compliance Validator + Evidence Ledger within ACID transaction |
| **Failure Mode** | Fail-closed execution controls | Fail-closed state transitions |

---

## Architecture Comparison

### VERITAS OS Architecture

**Core Components:**
- **Authority Engine** - Validates authorization, policy, and approval before execution
- **Bind Boundary** - Single-use execution authorization with credential/target binding
- **TrustLog (PostgreSQL)** - Evidence ledger for verifiable audit trails
- **MemoryOS** - Persistent state for authority evidence

**Data Model:**
- PostgreSQL-backed persistence (production path)
- Advisory-lock chain serialization for contention handling
- JSONL → PostgreSQL migration tooling

**Execution Flow:**
```
Decision Candidate → Bind Boundary Check → Human Approval Gate → Single-use Authorization → Credential Binding → Commit OR Fail
```

### AgencyOS Architecture

**Core Components:**
- **ComplianceValidator** - Validates messages against governance rules (ADR-006)
- **EvidenceStore** - Stores compliance evidence artifacts
- **StateService** - Atomic state mutation gate with transition rules
- **Intake Gateway** - Ingress routing by `message_type`
- **Knowledge Linker** - Rule/governance knowledge base + semantic search
- **Trace Consumer** - Distributed tracing with correlation IDs

**Data Model:**
- PostgreSQL/Supabase as canonical state machine (CSMM)
- Dynamic governance rules from database lookup
- ACID transaction blocks for fail-closed guarantees

**Execution Flow:**
```
Input → ComplianceValidator → EvidenceStore → StateService → Atomic Commit (or rollback)
```

---

## Key Differences

### 1. **Authority vs Compliance Focus**

| Dimension | VERITAS OS | AgencyOS |
|-----------|------------|-----------|
| Primary concern | **Execution authorization** - "May this exact action commit?" | **Compliance enforcement** - "Are all regulatory rules satisfied?" |
| Authorization model | Single-use, bind-time authorization with human approval gates | Continuous compliance validation against dynamic rule set |
| Evidence type | Authority evidence (why authorized) + audit log | Compliance evidence hash + proof of compliance artifacts |

### 2. **State Management Approach**

**VERITAS OS:**
- Uses separate **TrustLog** and **MemoryOS** for evidence vs state
- PostgreSQL-backed with advisory locks for contention
- Focus on evidence chain reconstruction

**AgencyOS:**
- Unified **Canonical State Machine Model (CSMM)**
- State transitions governed by transition rules
- Proof of Compliance artifacts (`regulatory_articles_met`, `compliance_evidence_hash`)

### 3. **Rule Execution Paradigm**

**VERITAS OS:**
- Static authority + policy validation
- Human approval gates for privileged actions
- Evidence chain verification before commit

**AgencyOS:**
- Dynamic governance rules from database (ADR-driven)
- Transition rules enforce state machine integrity
- Compliance evidence hash as transition proof

### 4. **Message Protocol**

**VERITAS OS:**
- Focus on action-specific authorization envelopes
- Single-use execution tokens
- Credential and target binding in envelope

**AgencyOS:**
- AgencyOSMessageEnvelope with schema versions (V1/V2)
- Service-to-service messaging via RabbitMQ
- Correlation ID-based tracing across services

---

## Shared Design Principles

### ✅ Both Implement:

| Principle | VERITAS OS Implementation | AgencyOS Implementation |
|-----------|---------------------------|-------------------------|
| **Fail-closed** | Execute OR fail at bind boundary | Atomic transaction with rollback |
| **Evidence-first** | TrustLog as SSOT for audit evidence | EvidenceStore in ACID block |
| **Single source of truth** | PostgreSQL-backed TrustLog | PostgreSQL/Supabase CSMM |
| **Human-in-loop** | Approval gates for privileged actions | Compliance validation gates |
| **Audit trail** | Authority evidence + audit log | Trace consumer + compliance artifacts |

### ✅ Both Address:

1. **AI Execution Authority Problem** - AI proposes ≠ AI executes
2. **Privileged Operation Governance** - Financial, infrastructure, IAM actions
3. **Evidence Reconstruction** - Verifiable audit trails for post-event review
4. **Fail-closed Safety** - Either succeeds with proof or fails cleanly
5. **Enterprise Use Cases** - Regulated environments (finance, healthcare, security)

---

## Integration Opportunities

### 1. **Hybrid Architecture**

```
┌─────────────────────────────────────────────────────────────┐
│                    Unified Governance Layer                   │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────┐     ┌──────────────┐                      │
│  │ VERITAS      │◄───►│ AgencyOS     │  ← Evidence +        │
│  │ Authority    │     │ Compliance   │     State            │
│  │ Engine       │     │ Validator    │                      │
│  └──────────────┘     └──────────────┘                      │
│         │                    │                              │
│         ▼                    ▼                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Unified Evidence Store (PostgreSQL)        │   │
│  │          (TrustLog + EvidenceStore merge)              │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### 2. **Complementary Strengths**

| Use Case | VERITAS OS Strength | AgencyOS Strength |
|----------|---------------------|-------------------|
| External API calls | ✓ Authority binding | — |
| Human approval gates | ✓ Built-in | — |
| Privileged operations | ✓ Policy engine | — |
| Internal state transitions | — | ✓ CSMM native |
| Regulatory compliance | — | ✓ Rule-driven validation |
| Evidence chain verification | ✓ TrustLog native | ✓ EvidenceStore + Trace |

### 3. **Recommended Integration Pattern**

```
1. External Effect Actions → Use VERITAS OS for authorization
   Decision → Bind Boundary → Human Approval → Authority Token

2. Internal State Changes → Use AgencyOS for state management
   Input → ComplianceValidator → EvidenceStore → StateService

3. Unified Evidence Store
   Both write to PostgreSQL-backed evidence ledger
   - VERITAS: Authority evidence + audit log
   - AgencyOS: Compliance artifacts + trace data
```

---

## Benchmarking Alignment

### Joint Evaluation Criteria (RCC/REVAS × VERITAS)

Both systems can be evaluated against:

- **Bind Coverage** - Percentage of actions requiring re-check at bind boundary
- **Authorization Reuse Resistance** - Prevention of token replay attacks
- **Execution Context Change Detection** - Detecting mid-flight environment shifts
- **Evidence Reconstruction Accuracy** - Completeness of audit trails
- **Security–Utility Trade-offs** - Governance overhead vs. operational capability

---

## Target Markets

| Market Segment | VERITAS OS Position | AgencyOS Position |
|----------------|---------------------|-------------------|
| AI Security Companies | ✓ Strategic partnership target | — |
| IAM Providers | ✓ Paid enterprise PoCs | — |
| Agent Platform Builders | ✓ Product integration | — |
| Regulated Industries (Finance, Healthcare) | ✓ Both applicable | ✓ Strong fit |
| National Security / Government | ✓ VERITAS lead | ✓ AgencyOS compliance focus |

---

## Conclusion

**VERITAS OS** and **AgencyOS** are complementary governance systems:

- **VERITAS OS** specializes in **execution authorization** with human approval gates and authority evidence
- **AgencyOS** specializes in **compliance enforcement** via canonical state machine and dynamic rules

**Synergy Opportunity:** Combine VERITAS's authority engine with AgencyOS's compliance validator to create a unified governance platform that handles both external effects (authorization-bound) and internal state changes (compliance-bound).

---

*Generated: 2026-12-12 | Version: v4.0.0 comparison against VERITAS OS v1.0*
