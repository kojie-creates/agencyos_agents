# Phase 2C Schema Diagram

## Table Relationships

```
┌─────────────────────────────────────────────────────────────────────┐
│                         AUTHORIZATION STACK                          │
└─────────────────────────────────────────────────────────────────────┘

                           ┌──────────────────────┐
                           │   auth_decision_store │ ← Core table
                           │ (decisions + risk)    │
                           └──────────┬───────────┘
                                      │
        ┌─────────────────────────────┼─────────────────────────────┐
        │                             │                             │
        ▼                             ▼                             ▼
┌─────────────────┐          ┌─────────────────┐       ┌─────────────────┐
│   approvers     │          │  credential_    │       │   token_logs    │
│ (human reviewers│          │   bindings      │       │   (audit trail) │
└────────┬────────┘          └────────┬────────┘       └────────┬────────┘
         │                            │                          │
         │ approved_by FK             │ revoked_by FK            │ principal FK
         ▼                            ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                                   approval_requests                          │
│              (high-risk decisions needing human approval)                    │
│           risk_level 3-5, status PENDING/APPROVED/DENIED/EXPIRED            │
└─────────────────────────────────────────────────────────────────────────────┘

                           ┌──────────────────────┐
                           │   retention_policies │ ← Configuration table
                           │ (7yr authority,      │
                           │  1yr audit logs)     │
                           └──────────────────────┘

Relationship: credential_bindings.revoked_by → auth_decision_store.decision_id
Relationship: approvers.approver_id → approval_requests.approved_by
Relationship: token_logs.principal ↔ credential_bindings.principal (audit link)
```

---

## Data Flow

```
[Service Request] ──► [auth_decision_store]
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
       [risk < 3]      [risk >= 3]    [risk >= 5]
              │               │               │
              ▼               ▼               ▼
          [ALLOW]      ┌───────────┐    ┌───────────┐
                       │ approval_ │    │ immediate │
                       │ requests  │    │ REVIEW +   │
                       │ (PENDING) │    │ DENY       │
                       └─────┬─────┘    └───────────┘
                            │
                            ▼
                   [Notified approvers table]
                            │
                            ▼
                   [approval_requests.status = APPROVED]
                            │
                            ▼
                   [decision stored as ALLOWED]
```

---

## Key Constraints

| Table | Constraint | Purpose |
|-------|------------|---------|
| auth_decision_store | decision IN ('ALLOW','DENY','REVIEW') | Valid decisions only |
| auth_decision_store | risk_level 1-5 CHECK | Risk severity tracking |
| credential_bindings | revoked_by FK → auth_decision_store | Link revocation to decision |
| approval_requests | status DEFAULT 'PENDING' | Workflow state machine |
| approval_requests | risk_level 3-5 CHECK | Only high-risk needs approval |

---

*Phase 2C Complete - ADR-020 Authorization Pillar*
