# AgencyOS Complete Database Migration Summary

## Deployment Information

**Version:** v4.0.0  
**Deployment Date:** December 17, 2026  
**Database:** Supabase PostgreSQL (container: agencyos_agents_supabase)  
**ADR Reference:** ADR-009 + ADR-020 + Phase 2B Supporting Tables + Phase 2C Authorization Pillar  

---

## Migration Summary

| Phase | Description | Tables Created | Applied Date |
|-------|-------------|----------------|--------------|
| Phase 2A | Core CSMM schema (Phase 1) | See earlier migrations | N/A (existing) |
| Phase 2B | Supporting Tables for Governance Foundation | 5 tables | Nov 30, 2026 |
| Phase 2C | Authorization Engine (ADR-020) Pillars | 6 tables | Dec 17, 2026 |

---

## Complete Table Inventory (11 Total Tables)

### Phase 2B - Supporting Tables (5 tables)

| # | Table Name | Schema | Purpose |
|---|------------|--------|---------|
| 1 | csmm_rules | public | Rule definitions with severity levels |
| 2 | csmm_rules_evidence_items | public | Rule-evidence mappings for validation support |
| 3 | csmm_event_domains | public | Event categorization domains (hierarchical) |
| 4 | governance_event_items | public | Governance events ledger with processing stage tracking |
| 5 | governance_event_assessments | public | Event assessments with compliance checks and risk analysis |

### Phase 2C - Authorization Engine Pillar Tables (6 tables)

| # | Table Name | Category | Purpose |
|---|------------|----------|---------|
| 1 | auth_decision_store | Core Authorization | Stores authorization decisions with risk level and approver tracking |
| 2 | approvers | Approval Workflow | List of authorized human reviewers for approval workflows |
| 3 | credential_bindings | Security | Active credential bindings with TTL for fail-closed security |
| 4 | token_logs | Audit Trail | Audit trail for all authorization events and token lifecycle |
| 5 | approval_requests | Approval Workflow | Tracks high-risk authorization decisions requiring human approval |
| 6 | retention_policies | Retention | Retention policy configuration per ADR-020 |

---

## Application Integration

### Services Using Phase 2B Tables

| Service | Tables Used |
|---------|-------------|
| ComplianceValidator | csmm_rules, csmm_rules_evidence_items |
| EvidenceStore | csmm_rules_evidence_items, governance_event_items |
| StateService | governance_event_items, governance_event_assessments |
| KnowledgeLinker | csmm_event_domains |

### Services Using Phase 2C Tables

| Service | Tables Used |
|---------|-------------|
| AuthorizationEngine | auth_decision_store, approvers, credential_bindings, token_logs, approval_requests, retention_policies |
| IntakeGateway | approvers, approval_requests (for high-risk approvals) |

---

## Deployment Verification Commands

```bash
# Verify all tables exist in Supabase container
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"

# Verify ADR-020 configuration is loaded
docker logs authorization_engine-1 --tail=5 2>&1 | grep "Human-involvement"
```

---

## Migration Files Location

| Phase | Directory | Files |
|-------|-----------|-------|
| Phase 2B | database/schema_migrations/ | 002_csmm_rules.sql through 006_governance_event_assessments.sql |
| Phase 2C | database/schema_migrations_2026-12-17/ | auth_decision_store.sql, approvers.sql, credential_bindings.sql, token_logs.sql, approval_requests.sql, retention_policies.sql |

---

## Database Schema Diagram (Text Representation)

```
csmm_rules
├── csmm_rules_evidence_items (references rule_id)
└── governance_event_assessments (references rule_id)

csmm_event_domains
└── governance_event_items (references domain_id)

governance_event_items
└── governance_event_assessments (references event_id)

auth_decision_store ← credential_bindings (revoked_by FK) ← approvers(approved_by FK)
                                         ↑
                                    approval_requests
retention_policies (configuration for above tables)
```

---

## Notes

- All 11 tables were successfully applied to Supabase database `Orin` on December 17, 2026
- Tables are version-controlled in `database/schema_migrations/` and `database/schema_migrations_2026-12-17/`
- Migration scripts follow PostgreSQL best practices with indexes and comments
- Retention policies configured per ADR-020 requirements (7 years authority, 1 year audit)
---

## Application Integration

### Services Using Phase 2B Tables

| Service | Tables Used |
|---------|-------------|
| ComplianceValidator | csmm_rules, csmm_rules_evidence_items |
| EvidenceStore | csmm_rules_evidence_items, governance_event_items |
| StateService | governance_event_items, governance_event_assessments |
| KnowledgeLinker | csmm_event_domains |

### Services Using Phase 2C Tables

| Service | Tables Used |
|---------|-------------|
| AuthorizationEngine | auth_decision_store, approvers, credential_bindings, token_logs, approval_requests, retention_policies |
| IntakeGateway | approvers, approval_requests (for high-risk approvals) |

---

## Deployment Verification Commands

```bash
# Verify all tables exist in Supabase container
docker exec -i agencyos_agents_supabase psql -h localhost -U postgres -d Orin -c "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;"

# Verify ADR-020 configuration is loaded
docker logs authorization_engine-1 --tail=5 2>&1 | grep "Human-involvement"
```

---

## Migration Files Location

| Phase | Directory | Files |
|-------|-----------|-------|
| Phase 2B | database/schema_migrations/ | 002_csmm_rules.sql through 006_governance_event_assessments.sql |
| Phase 2C | database/schema_migrations_2026-12-17/ | auth_decision_store.sql, approvers.sql, credential_bindings.sql, token_logs.sql, approval_requests.sql, retention_policies.sql |

---

## Database Schema Diagram (Text Representation)

```
csmm_rules
├── csmm_rules_evidence_items (references rule_id)
└── governance_event_assessments (references rule_id)

csmm_event_domains
└── governance_event_items (references domain_id)

governance_event_items
└── governance_event_assessments (references event_id)

auth_decision_store ← credential_bindings (revoked_by FK) ← approvers(approved_by FK)
                                         ↑
                                    approval_requests
retention_policies (configuration for above tables)
```

---

## Notes

- All 11 tables were successfully applied to Supabase database `Orin` on December 17, 2026
- Tables are version-controlled in `database/schema_migrations/` and `database/schema_migrations_2026-12-17/`
- Migration scripts follow PostgreSQL best practices with indexes and comments
- Retention policies configured per ADR-020 requirements (7 years authority, 1 year audit)
---

## Database Schema Index Document

| Filename | Description | Tables Covered | Location |
|----------|-------------|----------------|----------|
| MIGRATION_PHASE_2B_SUPPORTING_TABLES.md | Phase 2B supporting tables documentation | 5 tables (Phase 2B) | schema_migrations_2026-12-17/ |
| MIGRATION_PHASE_2C_ADR-020_AUTHORIZATION_PILLAR.md | Phase 2C authorization pillar documentation | 6 tables (ADR-020) | schema_migrations_2026-12-17/ |
| MIGRATION_COMPLETE_SUMMARY.md | Complete migration summary | All 11 tables | schema_migrations_2026-12-17/ |

---

## Quick Reference: Table Count by Category

| Category | Count | Purpose |
|----------|-------|---------|
| Core CSMM Schema (Phase 1) | 5+ (existing) | Canonical state machine foundation |
| Supporting Tables (Phase 2B) | 5 | Governance event tracking and evidence mapping |
| Authorization Pillar (Phase 2C, ADR-020) | 6 | Authorization decisions, approval workflows, security bindings |
| **TOTAL** | **16+ tables** | **Complete governance stack** |

---

## Next Steps

1. Review each table definition in the migration documentation files
2. Verify all services are using the correct tables (check logs)
3. Consider adding additional audit triggers for high-value tables
4. Schedule quarterly retention policy reviews per ADR-020

---

*Document generated: December 17, 2026*  
*System Version: v4.0.0*  
*Deployment Status: OPERATIONAL*
