---
name: ADR-34
title:  Centralized Policy Engine
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-034: CentralizedPolicyEngine / PDP (Policy Management — Pillar 1)
Status: Accepted

## Problem Statement

Authorization rules are embedded in service code rather than externalized. Per `src/auth/policy_decision_point.py`, the Token Engine / IntakeGateway evaluate actions by hardcoding rules instead of querying a central authority. This fragmentation across services produces:

- **Inconsistent enforcement:** the same actor/action/scope can be authorized differently by different services, since each applies its own embedded logic.
- **No single source of truth:** policy decisions are scattered across service code and the regulatory engines (per the ADR-020 gap analysis), with no centralized authority.
- **Code-deployment coupling:** adjusting a rule requires redeploying service code, not merely updating a rule table.

The system requires consistent authorization decisions across all services — a single Policy Decision Point that every service queries, backed by a Policy Administration Point for rule authoring.

## Decision

Adopt a centralized **Policy Decision Point (PDP)** that evaluates policy decisions for all services, paired with a **Policy Administration Point (PAP)** for policy authoring.

Grounded in the existing implementation at `src/auth/policy_decision_point.py`:

- **PDP (`PolicyDecisionPoint`):** dedicated layer separating policy definition from enforcement. `evaluate()` accepts a `PolicyQuery` (actor_id, action_type, permission_level, resource_pattern) and returns a `PolicyDecision` (allow / deny / require_approval) with the matched rule and reasoning.
- **Fail-closed default:** unmatched queries default to `deny` ("No matching active policy rule - fail-closed denial").
- **PAP operations:** `add_rule()` / `deactivate_rule()` adjust the `policy_rules` table (per `sql/scripts/005_authorization_governance.sql` — rule_code `^AUTH-R[0-9]{4}$`, permission_level in read/write/admin, decision in allow/deny/require_approval, `is_active` flag) without requiring code deployment.
- **Enforcement point (PEP):** IntakeGateway / Token Engine query the PDP rather than hardcoding rules.

The PDP is wired into the authorization stack via `src/services/authorization_engine_entry.py`: HumanApprovalGate → PolicyDecisionPoint → IdentityFederation → CredentialBinding → Retention service, with the token engine as core. This complements the approved ADR-020 single-use token engine, whose `authority_decisions` (WHY) ledger records an `authority_rule_id` per decision.

## Status

Accepted. Approved decision.

## Consequences

**Positive:**
- **Consistent enforcement:** every service queries one PDP, so authorization decisions are uniform rather than service-local.
- **Single source of truth:** the `policy_rules` table and PDP rule dictionary are the canonical authority, replacing scattered per-service rule logic.
- **No code deployment for rule changes:** compliance officers / product managers can adjust or deactivate rules via the PAP without redeploying service code (per the `policy_decision_point.py` docstring).

**Negative:**
- **Added latency:** `evaluate()` linearly scans active rules (`for rule in self._rules.values(): ... break`), so each query is O(n) over the rule set rather than O(1).
- **Added complexity:** the PDP sits in a multi-layer chain (HumanApprovalGate → PDP → IdentityFederation → CredentialBinding → Retention), increasing moving parts per authorized action.
- **Best-effort DB persistence:** `add_rule()`'s DB write is wrapped in try/except that only prints on failure and never raises, so a persisted rule is not transactionally guaranteed.
- **Fail-closed can block legitimate ops:** unmatched queries always deny, so actions proceed only when a matching active rule exists; unseeded rules can block legitimate operations (the cost of the fail-closed mandate).