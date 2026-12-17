# Phase 2C Deployment Checklist

Use this checklist to ensure successful deployment of the Authorization Engine tables.

---

## Pre-Migration Checklist

- [ ] Supabase container is running (`docker ps | grep agencyos_agents_supabase`)
- [ ] Database `Orin` is accessible
- [ ] Read existing Phase 2B tables (5 tables already exist)
- [ ] Review all SQL migration files in this folder
- [ ] Backup current database state (optional but recommended)

---

## Migration Checklist

- [ ] Run `STEP_1_CHECK` to verify prerequisites
- [ ] Apply migrations with single command or individual scripts
- [ ] Verify no errors during migration
- [ ] Check that all 6 tables were created successfully

**Tables to create:**
- [ ] auth_decision_store
- [ ] approvers
- [ ] credential_bindings
- [ ] token_logs
- [ ] approval_requests
- [ ] retention_policies

---

## Post-Migration Verification Checklist

- [ ] Run `STEP_3_VERIFY` Query 1: All tables exist
- [ ] Run `STEP_3_VERIFY` Query 2: Only new Phase 2C tables listed (6 rows)
- [ ] Run `STEP_3_VERIFY` Query 3: Table structure verified
- [ ] Run `STEP_3_VERIFY` Query 4: Retention policies configured correctly
- [ ] Run `STEP_3_VERIFY` Query 5: Indexes created (21+ total)
- [ ] Run `STEP_3_VERIFY` Query 6: Foreign key constraints exist

---

## Integration Checklist

- [ ] AuthorizationEngine service can connect to new tables
- [ ] IntakeGateway service can query approvers and approval_requests
- [ ] ComplianceValidator can access auth_decision_store and token_logs
- [ ] SecurityService can manage credential_bindings
- [ ] ADR-020 configuration values are loaded (check logs)

---

## Testing Checklist

- [ ] Test: Insert sample record into approvers table
- [ ] Test: Insert sample decision into auth_decision_store
- [ ] Test: Verify token_logs captures authorization events
- [ ] Test: Create high-risk request that triggers approval workflow
- [ ] Test: Verify retention_policies return expected values

---

## Documentation Checklist

- [ ] Read MIGRATION_COMPLETE_SUMMARY.md for full overview
- [ ] Review MIGRATION_PHASE_2C_ADR-020_AUTHORIZATION_PILLAR.md for details
- [ ] Study DIAGRAM.md for schema relationships
- [ ] Save QUICK_REFERENCE.md for quick lookup
- [ ] Follow STEP_BY_STEP_GUIDE.md (or these individual files)

---

## Deployment Complete ✅

All checkmarks filled = Migration successful!

---

*Generated: December 17, 2026 | Version: v4.0.0*
