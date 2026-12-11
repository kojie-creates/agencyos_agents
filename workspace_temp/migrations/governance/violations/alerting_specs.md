# Violation Detection Alerting Integration Specifications

**Phase 2B • Supabase Project:** `upqbjkgdiohyfoqzamkh`  
**Generated:** `2026-11-29`

---

## Executive Summary

This document defines the alerting infrastructure for the Phase 2B Violation Detection Engine. It specifies webhook payloads, email templates, and escalation policies to ensure stakeholders are notified appropriately when governance rule violations occur.

---

## Alert Routing Matrix

| Severity | Response Time SLA | Notification Channels | Auto-Remediate? |
|----------|-------------------|----------------------|-----------------|
| 🚨 Critical (CRITICAL) | <5 minutes | Slack #alerts-critical, PagerDuty | ❌ No human approval |
| ⚠️ High (HIGH) | <4 hours | Slack #governance-alerts, Email | ⚠️ Limited auto-fix |
| ℹ️ Medium (MEDIUM) | <24 hours | Weekly digest email | ✅ Yes with confirmation |
| 🔍 Low (LOW) | No deadline | Monthly report | ✅ Optional batch fix |

---

## Webhook Integration: Slack Alerts

### Critical Violations (🚨)

**Endpoint:** `https://hooks.slack.com/services/YOUR/CRITICAL/HOOK`  
**Trigger Event:** New CRITICAL severity violation detected  
**Rate Limiting:** 1 webhook per violation event, batched every 60 seconds for same source

#### Payload Structure

```json
{
  "text": "🚨 CRITICAL GOVERNANCE VIOLATION DETECTED",
  "attachments": [
    {
      "color": "#FF0000",
      "title": "Insufficient Evidence Count (GOV-R001)",
      "fields": [
        {"title": "Assessment ID", "value": "5002", "short": true},
        {"title": "Evidence Items Needed", "value": "5", "short": true},
        {"title": "Current Count", "value": "1", "short": true},
        {"title": "Severity", "value": "CRITICAL", "short": false}
      ],
      "footer": "AgencyOS Governance Enforcement Engine",
      "ts": 1698765432
    }
  ]
}
```

#### Implementation Query (for webhook firing)

```sql
CREATE OR REPLACE FUNCTION slack_send_critical_alert(
    p_assessment_id INTEGER,
    p_violation_type VARCHAR(100)
) RETURNS VOID AS $$
BEGIN
    -- Check if alert already sent in last 60 seconds for this event
    IF EXISTS (
        SELECT 1 FROM csmm_rules_rule_violations rv
        WHERE rv.assessment_item_id = p_assessment_id
          AND rv.severity = 'CRITICAL'
          AND rv.sent_to_slack_at > NOW() - INTERVAL '60 seconds'
    ) THEN
        RAISE NOTICE 'Alert already sent for violation event';
        RETURN;
    END IF;

    -- Mark alert as being prepared
    UPDATE csmm_rules_rule_violations 
    SET alert_status = 'slack_prepared'
    WHERE assessment_item_id = p_assessment_id 
      AND severity = 'CRITICAL';

    -- Fire webhook (implementation via application layer)
    RAISE NOTICE 'Sending Slack critical alert for assessment %', p_assessment_id;

EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Failed to send Slack alert: %', SQLERRM;
END;
$$ LANGUAGE plpgsql;
```

### High Violations (⚠️)

**Endpoint:** `https://hooks.slack.com/services/YOUR/HIGH/HOOK`  
**Rate Limiting:** 1 webhook per violation, batched every 300 seconds

#### Payload Structure

```json
{
  "text": "⚠️ HIGH PRIORITY GOVERNANCE VIOLATION",
  "attachments": [
    {
      "color": "#FFA500",
      "title": "Submission Window Exceeded (GOV-R003)",
      "fields": [
        {"title": "Assessment ID", "value": "5004", "short": true},
        {"title": "Required Hours", "value": "24", "short": true},
        {"title": "Hours Since Creation", "value": "60+", "short": true},
        {"title": "Severity", "value": "HIGH", "short": false}
      ],
      "footer": "AgencyOS Governance Enforcement Engine",
      "ts": 1698765432
    }
  ]
}
```

---

## Email Integration: Digest Reports

### High Severity Digest (Daily, 9 AM)

**Recipient List:** `governance-team@agencyos.internal`  
**Schedule:** Every day at 09:00 UTC  
**Condition:** Any HIGH or MEDIUM violations in last 24 hours

#### Email Template

```
Subject: [ALERT] Governance Violations Report - Daily Digest

Dear Governance Team,

The following high-priority violations require attention:

📋 CRITICAL & HIGH VIOLATIONS (Last 24 Hours)
========================================================

Violation Type: Insufficient Evidence Count (GOV-R001)
--------------------------------------------------------
Assessment ID: 5002
Evidence Required: 5 items
Current Count: 1
Timestamp: {{created_at}}
Priority: CRITICAL

Action Required: Submit at least 4 more evidence items for this assessment.

Violation Type: Submission Window Exceeded (GOV-R003)
--------------------------------------------------------
Assessment ID: 5004  
Evidence Path: /evidence/assessment_5004/report.pdf
Hours Since Creation: {{hours_elapsed}}
Required Window: {{required_hours}} hours
Timestamp: {{created_at}}
Priority: HIGH

Action Required: Resubmit assessment within the required window.

========================================================
SUMMARY METRICS
========================================================

Total Violations Today: {{total_violations_count}}
Critical Violations: {{critical_count}}
High Violations: {{high_count}}
Medium Violations: {{medium_count}}

Auto-Remediated Items: {{auto_remediated_count}}

View Full Report: https://dashboards.agencyos.internal/governance/violations?date={{query_date}}

Best regards,
AgencyOS Governance Enforcement Engine
```

### Medium Severity Digest (Weekly, Friday 10 AM)

**Recipient List:** `governance-leads@agencyos.internal`  
**Schedule:** Every Friday at 10:00 UTC  
**Condition:** MEDIUM violations from Monday-Friday

#### Email Template

```
Subject: [REPORT] Medium Severity Governance Violations - Weekly Review

Hello Team,

This is your weekly summary of medium-severity governance violations.
These items have been partially auto-remediated but require human review.

WEEKLY SUMMARY: {{start_date}} to {{end_date}}
========================================================

Total MEDIUM Violations: {{total_medium_count}}
Auto-Remediation Success Rate: {{remediation_rate}}%
Manual Review Needed: {{manual_review_count}} items

See attached CSV for full details.

View Dashboard: https://dashboards.agencyos.internal/governance/weekly-report

========================================================

Questions or concerns? Contact: governance@agencyos.internal

Best regards,
AgencyOS Governance Team
```

---

## PagerDuty Integration (Critical Only)

### Service Configuration

**Integration Key:** `{{PAGERDUTY_INTEGRATION_KEY}}`  
**Service Name:** `agencyos-governance-violations-critical`  
**Severity Mapping:** 
- Database severity `CRITICAL` → PagerDuty severity `critical`
- All other violations → No PagerDuty alert

#### Incident Classification

| Violation Count | Severity | Auto-Acknowledge? | Runbook Link |
|-----------------|----------|-------------------|--------------|
| 1-2 CRITICAL | P1 | Yes (5 min) | https://runbooks.agencyos.internal/violations/r001 |
| 3+ CRITICAL | P0 | No, escalate to on-call manager immediately | https://runbooks.agencyos.internal/violations/multiple-critical |

#### PagerDuty Payload Example

```json
{
  "routing_key": "{{PAGERDUTY_ROUTING_KEY}}",
  "event_action": "trigger",
  "payload_v4": {
    "routing_key": "{{PAGERDUTY_ROUTING_KEY}}",
    "event_type": "incident_creation",
    "description": "🚨 CRITICAL: Insufficient evidence count for assessment 5002 (GOV-R001 violation)",
    "details": {
      "assessment_id": 5002,
      "rule_violation": "insufficient_evidence_count",
      "severity": "critical",
      "evidence_items_current": 1,
      "evidence_items_required": 5,
      "timestamp": "{{created_at}}"
    },
    "client_state": "{{violation_id}}",
    "custom_fields": {
      "rule_name": "GOV-R001",
      "dashboard_url": "https://dashboards.agencyos.internal/governance/violations?assessment=5002"
    }
  }
}
```

---

## Escalation Policies

### Policy 1: Unacknowledged Critical Alerts (30-minute window)

| Time Elapsed | Action | Notification Channel |
|--------------|--------|---------------------|
| 0-5 min | Initial Slack alert to #alerts-critical | ✅ Sent |
| 5-15 min | PagerDuty critical alert (on-call engineer) | ✅ Sent |
| 15-30 min | Escalate to On-Call Manager + Slack DM | ✅ Sent |
| 30+ min | Executive notification via email | ✅ Sent |

### Policy 2: Persistent Low-Priority Violations (7-day window)

| Time Elapsed | Action | Notification Channel |
|--------------|--------|---------------------|
| 0-24 hrs | No notification (monitoring phase) | 📊 Dashboard update |
| 24-72 hrs | Weekly digest email included | ✅ Sent in Friday digest |
| 7+ days | Medium → High severity escalation | ✅ New Slack alert + Email |

---

## Database Schema for Alert Tracking

### Table: csmm_rule_violations_alerts

```sql
CREATE TABLE IF NOT EXISTS csmm_rule_violations_alerts (
    violation_id BIGINT PRIMARY KEY,
    violation_event_id INTEGER REFERENCES csmm_rules_rule_violations(violation_id) ON DELETE CASCADE,
    alert_type VARCHAR(50) NOT NULL,  -- 'slack', 'email', 'pagerduty'
    severity VARCHAR(20) NOT NULL,
    recipient_address VARCHAR(255),   -- For email/slack recipients
    sent_at TIMESTAMPTZ,
    acknowledged_by VARCHAR(100),      -- User who acknowledged alert
    acknowledged_at TIMESTAMPTZ,
    status VARCHAR(30) DEFAULT 'pending',  -- 'pending', 'sent', 'acknowledged', 'resolved'
    escalation_level INTEGER DEFAULT 0,   -- How many times escalated (0=initial)
    notes TEXT
);
```

---

## Testing & Validation

### Test Query: Verify Alert Configuration

```sql
SELECT 
    alert_type,
    severity,
    recipient_address,
    sent_at,
    status,
    escalation_level
FROM csmm_rule_violations_alerts
ORDER BY violation_event_id, sent_at DESC;
```

### Expected Behavior Validation

| Test Case | Expected Result |
|-----------|-----------------|
| New CRITICAL violation created | Slack + PagerDuty alerts fire immediately |
| Same violation persists 30+ minutes | Escalation to manager occurs automatically |
| Violation acknowledged within 5 min | No escalation, status → 'acknowledged' |
| Medium violation after 7 days | Severity escalates to HIGH with new notification |

---

## Implementation Checklist

- [ ] Configure Slack webhook endpoints for critical/high alerts
- [ ] Set up PagerDuty integration routing keys
- [ ] Create email distribution lists (team, leads, executives)
- [ ] Implement alert firing function in database layer
- [ ] Build alert tracking schema (csmm_rule_violations_alerts table)
- [ ] Create escalation logic in trigger/procedure handlers
- [ ] Test webhook payload formats with actual endpoints
- [ ] Document runbook links in alert payloads

---

*End of Phase 2B Alerting Integration Specifications*  
*Next: Implement detection triggers and procedures → Phase 2B.2*
