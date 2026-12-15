# Phase 2B: Violation Detection Engine 🎯

**Prepared for:** AgencyOS Governance Team  
**Date:** `2026-11-29`  
**Status:** Ready to Execute

---

## Executive Summary

Phase 2B represents the critical bridge between **static schema** (Phase 2A) and **live enforcement** (Phase 3). This phase will build a real-time rule violation detection engine that monitors all governance-related database events, identifies policy breaches automatically, and prepares alerting infrastructure for human-in-the-loop remediation.

---

## What You'll Build 🏗️

### Core Deliverables

| Component | Purpose | Complexity |
|-----------|---------|------------|
| Rule Violation Detector Queries | SQL query set for all severity levels (Critical/High/Medium/Low) | Medium |
| Detection Triggers/Procedures | Auto-detect violations on evidence creation, assessment completion | High |
| Three-Layer Architecture Design | Proactive → Reactive → Continuous monitoring strategy | Medium |
| Performance Tuning Plan | Partitioning, indexing, query optimization strategies | Medium |
| Alerting Integration Specs | Webhook payloads, email templates for violation notifications | Low |
| Test Harness Suite | SQLite/PostgreSQL test suite with 90%+ coverage | High |

---

## Key Architecture Decisions ⚖️

### 1. Detection Timing Strategy (Choose One)

**Option A: Event-Driven Triggers** (Recommended for Phase 2B)
```sql
CREATE TRIGGER after_evidence_intake
AFTER INSERT ON csmm_rules_evidence_items
FOR EACH ROW
EXECUTE FUNCTION detect_violation_automatically();
```
✅ Pros: Immediate detection, minimal latency  
⚠️ Cons: Tricky error handling, potential trigger storms

**Option B: Background Job Queue**
- Polls new items every N seconds via dedicated worker
✅ Pros: Burst-tolerant, retry logic built-in  
⚠️ Cons: Small delay (5-30s), requires separate service

**Option C: Hybrid Approach**
- Triggers for critical rules only
- Batch processing for lower-priority checks

### 2. Severity Tiers & Escalation

| Severity | Response Time | Auto-Remediate? | Notify Channels |
|----------|---------------|-----------------|-----------------|
| 🚨 Critical (GOV-R001, GOV-R003) | <5 min | No | PagerDuty + Slack |
| ⚠️ High (GOV-R002) | <24 hrs | Limited | Email + Slack #alerts |
| ℹ️ Medium (GOV-R004) | <7 days | Yes, with confirmation | Weekly digest email |
| 🔍 Low (GOV-R005) | No deadline | Optional | Monthly report |

### 3. Three-Layer Detection Engine

**Layer 1: Proactive Prevention**  
- Real-time validation at write boundaries
- Prevents violations before data enters system
- Example: Reject assessment submission if evidence_count < required_threshold

**Layer 2: Reactive Investigation**  
- Post-write analysis of completed transactions
- Cross-references related items for complex rule logic
- Example: "This assessment is complete, but its related evidence items were added yesterday"

**Layer 3: Continuous Monitoring**  
- Scheduled background scans for state drift
- Detects violations that evolve over time
- Example: Evidence item deleted after assessment completion = retro violation

---

## Implementation Roadmap 🗺️

### Week 1: Core Detection Queries (Phase 2B.1)
```
Day 1-2: Write baseline violation detection queries for each rule
Day 3: Optimize query plans, add EXPLAIN ANALYZE tests
Day 4-5: Build test harness with realistic data scenarios
```

### Week 2: Trigger Infrastructure (Phase 2B.2)
```
Day 1-2: Design trigger/procedure interfaces
Day 3-4: Implement event-driven triggers for critical rules
Day 5: Test rollback/replay scenarios
```

### Week 3: Alerting & Integration (Phase 2B.3)
```
Day 1-2: Define webhook payloads, email templates
Day 3-4: Create alert routing configuration
Day 5: Document escalation policies and response runbooks
```

---

## What Success Looks Like ✅

### Performance Metrics

| Metric | Target | Phase 2B Goal |
|--------|--------|---------------|
| Detection latency (critical) | <5 min | Build to <15 min |
| False positive rate | <2% | Initial target: <10% |
| Query response time (p95) | <100ms | Indexing phase |
| Trigger firing accuracy | 100% | Achieve 95%+ |

### Code Quality Targets

- SQL queries with EXPLAIN ANALYZE documented for all
- Test harness achieves 90%+ rule coverage
- All procedures have error handling and rollback logic
- Migration scripts remain idempotent (IF NOT EXISTS patterns)

---

## Technical Dependencies 📦

### Required from Phase 2A ✅
- `csmm_rules_rule_violations` table with proper indexes
- `governance_rules` with severity classifications
- `rule_violations` table for violation records

### New Dependencies (Phase 3)
- Alerting service endpoints (PagerDuty/Slack webhooks)
- Notification queue infrastructure
- Remediation workflow APIs

---

## Risk Assessment ⚠️

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Trigger storms under high load | Medium | High | Implement batch triggers, rate limiting |
| False positives overwhelming alerts | Medium | High | Start with conservative thresholds, tune iteratively |
| Query performance degradation | Low | Medium | Design indexes upfront, plan partitioning |
| Rollback complexity if schema changes | Low | Medium | Keep all migrations versioned and reversible |

---

## What's Next After Phase 2B? ➡️

```
Phase 2C: Feedback Loop Integration
├── Appeal/correction workflow implementation
├── Message envelope extensions for feedback types
└── Witness key pinning migration

Phase 3: Live Enforcement Integration
├── Hook detection into production API endpoints
├── Compliance dashboard UI
└── Production alerting rules deployment
```

---

## Recommended Approach 💡

**Start with Queries First, Then Triggers:**

1. **Week 1:** Validate all rule logic works correctly via pure SQL queries
   - ✅ Benefits: Fast iteration, easy to debug, testable before commit
   
2. **Week 2:** Wrap working queries in triggers/procedures
   - ⚠️ Caution: Triggers are harder to test and rollback
   
3. **Week 3:** Integrate alerting and documentation
   - ✅ Ensures operational readiness alongside technical implementation

---

## File Structure Preview 📁

```
workspace_temp/migrations/governance/violations/
├── queries/
│   ├── violation_detection.sql          # All baseline detection queries
│   └── performance_tuning.sql            # Indexing & partitioning plans
├── triggers/
│   ├── evidence_intake_violation_trigger.sql
│   ├── assessment_completion_violation_trigger.sql
│   └── bulk_operation_violation_procedure.sql
└── test/
    └── violation_detection_tests.sqlite  # Test harness

workspace_temp/design/detection/
├── architecture.md                       # Three-layer design doc
├── alerting_specs.md                     # Webhook & email templates
└── escalation_policies.md                 # Response time SLAs
```

---

## Next Steps: Ready to Proceed? 🚦

I'll now begin Phase 2B implementation with this approach:

1. ✅ **Create baseline detection queries** for all governance rules (GOV-R001 through GOV-R005)
2. 📊 **Build test harness** in SQLite for validation
3. 🔗 **Wrap queries in triggers/procedures** with proper error handling
4. 📝 **Generate alerting specs** and escalation documentation

---

*Report prepared by: OpenCode Agent*  
*Supabase Project: upqbjkgdiohyfoqzamkh*  
*Ready to execute Phase 2B Violation Detection Engine*
