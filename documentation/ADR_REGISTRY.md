# AgencyOS ADR Registry

Canonical numbering index for AgencyOS v4.0.0. Single source of truth for ADR numbers, collision resolution, and broken-reference repoint targets.

**Total ADRs: 41** (001–041).

## Canonical map — final/ folder (001–032)

All ADR files consolidated into `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/`.

| # | Topic | Status |
|---|---|---|
| 001 | Axiomatic Engine Theme | Approved |
| 002 | State Machine Model (CSMM) | Approved |
| 003 | Agent Runner Service | Approved |
| 004 | Review Report | Approved |
| 005 | Implementation Roadmap | Approved |
| 006 | Evidence Store Interface | Approved |
| 007 | Compliance Validator Interface | Approved |
| 008 | Regulatory Compliance Enforcement (RCE) | Approved |
| 009 | Completion Summary | Approved |
| 010 | Migration Patterns | Approved |
| 011 | Agent Communication Protocol | Approved |
| 012 | Mandatory Interaction Logging Receipt | Approved |
| 013 | System Implementation Signoff | Approved |
| 014 | StateService Implementation | Approved |
| 015 | StateService RPC Contract | Approved |
| 016 | StateService Transactional Pattern | Approved |
| 017 | Service Runner / Decoupling | Approved |
| 018 | Trace Consumer Design | Approved |
| 019 | Intake Gate Integration | Approved |
| 020 | Single-Use Token Engine Implementation (P1 Authorization) | ✅ APPROVED |
| 021 | Universal Time (UTC/ISO 8601) | Approved & Mandated |
| 022 | Performance Characteristics & Benchmarks | Draft |
| 023 | Qwen Mandatory Directives | Approved |
| 024 | Master Development Directives | Approved |
| 025 | Final Closeout Report | Approved |
| 026 | Master Development Directives | Approved |
| 027 | Master Development Directives | Approved |
| 028 | pi.gemma Lessons Learned Survey | Approved |
| 029 | Message Routing Configuration | Approved |
| 030 | RPC Contract (consolidated) | Approved |
| 031 | Credential Migration Strategy | Approved |
| 032 | StateService Transactional Pattern (Final) | Approved |

## Missing Pillars — to be drafted (033–041)

| # | Topic | Focus | Status |
|---|---|---|---|
| 033 | ServiceIdentityAndAuth | Identity Federation (Pillar 2) — authentication boundary proving caller identity before token creation | To be drafted |
| 034 | CentralizedPolicyEngine / PDP | Policy Management (Pillar 1) — externalize governance rules, separate PDP from enforcement code | To be drafted |
| 035 | HumanApprovalGate | Step 2 of ADR-020 — explicit human approval gate before token issuance/consumption for privileged operations | To be drafted |
| 036 | ComplianceDataRetention | Data Governance (Pillar 3) — TTL/retention policy, GDPR/CCPA compliance lifecycle | To be drafted |
| 037 | CryptographicKeyManagement | Key lifecycle, rotation cadence, HSM/secret store, compromise protocol | To be drafted |
| 038 | ObservabilityAnomalyDetection | Behavioral analytics, rate-limiting, abuse/DoS-by-token-spam detection | To be drafted |
| 039 | IncidentResponseRevocation | Compromise lifecycle — detection, containment, forensics, post-incident review | To be drafted |
| 040 | DisasterRecoveryFailover | Outage/failover for authorization-critical moments, graceful degradation | To be drafted |
| 041 | ADRProcessGovernance | Meta-gap — numbering discipline, single source of truth, collision resolution enforcement | To be drafted |

## Collision resolution (historical, pre-consolidation)

- **003**: second instance = ComplianceValidator interface. Unrelated topic → renumbered to 007 in final/.
- **004**: second instance = EvidenceStore/Proof Chain. Related to RCE → renumbered to 006 in final/.
- **009**: same topic, two versions → consolidated into canonical 009 in final/.
- **010**: second instance = migration patterns → renumbered to 010 in final/.

## Broken references → repoint targets (historical)

- **ADR-015 "Evidence Capture"** — file missing → repoint to `./final/adr-006_evidence_store_interface.md`.
- **ADR-016 "Message routing"** — lives only at `./final/adr-029_message_routing_configuration.md` → repoint.
- **ADR-003 "Validation Contract"** — `docs/IMPLEMENTATION_SUMMARY.md` links missing → repoint to actual `./final/` files.
- **ADR-018** — referenced in `docs/runbooks/phase3_operations.md`, missing → flag/create or repoint.

## Follow-up

File-level references across `docs/` + `documentation/` still point to old paths. ADRProcessGovernance (ADR-041) will enforce single-source-of-truth numbering going forward.

Generated 2026-12-12. AgencyOS v4.0.0. Updated 2026-12-13 — renumbered to 41-ADR map, consolidated into `./final/` folder.