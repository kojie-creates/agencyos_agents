# OBEXGATE Data Sovereignty Posture Statement — IDA

**Status:** Design document (pre-engineering)
**Target:** IDA (Indigenous Data Authority) — first deployment customer
**Topology:** On-prem (Tier 1), sovereign cloud (Tier 2) ready
**IP Owner:** Kojie / InnerLight OS
**Created:** 2026-05-02
**Sources:** `project_lisa_uk_milestones.md`, `indigenous_deployment_strategy.md` (WQ-UNI-462), `project_obexgate_deployment_topology.md`, `2026-04-23_lisa_ida_demo_script.md`, Lisa Pizzoni meeting record (2026-04-20/26)

---

## 1. Purpose

Single reference for what OBEXGATE guarantees about IDA's data sovereignty. Consolidates meeting outcomes, architecture decisions, and engineering posture into one guarantee document. Covers: data residency, encryption, access control, audit, portability, contract-end handling, and sovereignty model.

This is a living document. Updates require architectural review.

---

## 2. Sovereignty Model

OBEXGATE operates a **dual-authority model** (per Lisa Q10 confirmation):

| Authority | Source | Scope | Status |
|-----------|--------|-------|--------|
| Individual | GDPR/LGPD/CCPA data-subject rights | Individual data (aku) | Binding floor, always active |
| Collective | Indigenous sovereignty (Mana/Whakaae/Whakapapa/Haepapa) | Collective/cultural data (oku) | Additional, never supersedes individual |

Both must clear independently. Neither is optional. Individual erasure (GDPR Art 17) honoured regardless of collective authority.

**Standards anchor (Q9):** UNDRIP + OCAP + CARE simultaneously. Conflict resolution is jurisdiction-dependent, configured per tenant.

---

## 3. Data Classification

Two categories determine all enforcement behavior:

| Category | Meaning | Examples | Enforcement |
|----------|---------|---------|-------------|
| **Aku** | Things acted upon by individual | Email, browsing history, purchase records, individual consent decisions, location history | Individual rights. Standard GDPR-level processing. Any topology tier. |
| **Oku** | Relationships of belonging to collective | Whakapapa (genealogical), moko kauae (cultural imagery), traditional knowledge, sacred sites, community membership | Collective consent required. Tier 1 or 2 storage only. Never property. Never raw cross-boundary. |

**Unclassified default:** Fail-closed. In indigenous contexts, default to oku (most protective). In non-indigenous contexts, default to aku.

---

## 4. Data Residency

| Data Category | Allowed Locations | Prohibited Locations | Guarantee |
|---------------|------------------|---------------------|-----------|
| Aku (individual) | Tier 1-4 any topology | None | Data residency per jurisdictional law |
| Oku (collective) | Tier 1 (on-prem Indigenous-governed) or Tier 2 (sovereign cloud, Indigenous-controlled board) | Tier 3 (partner cloud), Tier 4 (federated storage) | Never leaves Indigenous-controlled infrastructure |

**Jurisdictional scope (Q3):** Aotearoa NZ, Australia, Canada. Each jurisdiction has distinct sovereignty law traditions. OBEXGATE enforces per-tenant residency rules, not hard-coded boundaries.

**Sovereign cloud providers:** Catalyst Cloud (NZ certified) is the reference sovereign provider. OBEXGATE does not hard-code any provider; any sovereign provider meeting independence requirements is supported.

---

## 5. Encryption

| Layer | Mechanism | Key Control | Status |
|-------|-----------|-------------|--------|
| Data at rest | AES-256-GCM | Indigenous-held keys. Root of trust resides with Indigenous authority, not cloud provider. | Design (not yet implemented) |
| Data in transit | TLS 1.3 | Standard PKI | Implemented |
| Key management | HSM or software HSM on-prem | Indigenous authority controls key lifecycle. No cloud provider access. | Design (not yet implemented) |
| Oku data at rest | Additional wrap key held by collective authority | Dual-key: infrastructure key + governance key. Both required for decryption. | Design (P2) |

**Guarantee:** No entity can decrypt oku data without both the infrastructure key (held by Indigenous operator) and the governance key (held by Indigenous authority). Cloud provider infrastructure-level access does not grant data access.

---

## 6. Access Control

| Layer | Model | Enforcement |
|-------|-------|-------------|
| Infrastructure | Indigenous authority controls physical/logical access to on-prem hardware or sovereign cloud control plane | Deployment contract (Pillar 5 admission gate) |
| Application | RBAC per tenant, pluggable authority slot | Enforced at execution, not advisory (Q15 structural confirmation) |
| Data (aku) | Individual data-subject rights. Individual can grant/withdraw at will. | Witness tetrad captures every access decision |
| Data (oku) | Collective consent via IDA or Nation governance process. Withdrawal follows IDA governance process. | Dual-authority gate: both individual AND collective must clear |
| Cross-boundary | Arbiter (IDA or community representative) gates release. Only governed results (aggregated, anonymized, Testimony-form) cross boundary. | Federated (Tier 4): Deed at edge, Testimony emitted, Arbiter decides |

**Fail-closed:** If authority cannot be determined, access is blocked with clear violation code.

---

## 7. Audit & Witness

| Capability | Detail | Status |
|-----------|--------|--------|
| Every decision recorded | Witness tetrad: Deed (action) -> Witness (capture) -> Testimony (evidence) -> Arbiter (decision) | Implemented |
| Tamper-evident chain | Hash-chain log linking all decisions | Implemented |
| Continuous attestation | Witness maintains ongoing attestation that authority still holds (`valid_until` + drift detection) | Implemented |
| Aku/oku classification audit | Every classification decision logged: rule, timestamp, authorizing framework, applied category | Design (not yet implemented) |
| Who-did-what attribution | Multi-tenant audit trail | WQ-UNI-3039 (blocking demo) |
| Independent auditability | IDA can certify their own instance. On-prem appliance design enables external verification. | Architecture intent |

---

## 8. Portability

| Scenario | Mechanism | Guarantee |
|----------|-----------|-----------|
| Data export (aku) | Standard data-subject access request. Machine-readable format. | Within regulatory timeline (GDPR 30 days) |
| Data export (oku) | Collective data belongs to collective. Export governed by IDA governance process. | Oku data is not "portable" in the individual-rights sense; transfer follows collective governance |
| Tenant migration | OBEXGATE instance-to-instance transfer via Witness chain replay | Design (not yet implemented) |
| Topology migration | On-prem -> sovereign cloud: same codebase, different deployment target | Architecture intent (Phase 2) |

**Oku data constraint:** Oku cannot be treated as a transferable asset (it is a relationship of belonging, not property). Migration of oku data requires collective consent per IDA governance process.

---

## 9. Contract-End Handling

| Event | Handling |
|-------|----------|
| Contract expiration | Deployment decommissioned per IDA-agreed schedule. Witness chain preserved for audit period. |
| Data deletion (aku) | Standard erasure per individual request (GDPR Art 17). Verified via Witness attestation. |
| Data deletion (oku) | Oku data cannot be "deleted" in the standard sense (it is belonging, not property). Retention governed by IDA policy. OBEXGATE ceases active processing. |
| Instance destruction | Cryptographic attestation of destruction emitted to IDA. Hardware sanitization per community policy (on-prem) or certified provider process (sovereign cloud). |
| Audit record retention | Witness chain retained per IDA retention policy. Immutable after contract end. |

---

## 10. Enforcement Touchpoints (Q22)

OBEXGATE enforces data sovereignty at four lifecycle points (per Lisa Q22 confirmation):

| Touchpoint | Aku Enforcement | Oku Enforcement | Status |
|------------|----------------|----------------|--------|
| **Collection** | Individual consent required. Standard lawful basis. | Collective consent (Nation governance) + individual consent both required. Block if either missing. | Design (P1 IDA blocker) |
| **Use** | Individual can withdraw. Standard rights apply. | Collective withdrawal follows IDA governance. Both paths independent. | Design (P1 IDA blocker) |
| **Sharing** | Gated by individual consent + lawful basis. | Never expose raw oku outside Indigenous-controlled infra. Federated queries only (governed results). | Design (P1 IDA blocker) |
| **Storage** | Any topology tier meeting residency. | Tier 1 or 2 only. Continuous Witness attestation. | Design (P1 IDA blocker) |

---

## 11. Deployment Topology Guarantees

| Tier | Name | Sovereignty Guarantee | When Used |
|------|------|----------------------|-----------|
| 1 | On-prem Indigenous-governed | Indigenous-owned hardware, Indigenous-held keys, Indigenous authority controls all access. Most protective. | MVP (Phase 1) |
| 2 | Sovereign cloud | Certified sovereign provider, Indigenous-controlled governance board, Indigenous-held keys. Board authority independently rooted (not derived from cloud vendor). | Phase 2 |
| 3 | Partner cloud with Indigenous-held keys | Standard cloud infra, Indigenous-held keys at root of trust, Indigenous Arbiter in control plane. | Phase 4 (non-oku data only) |
| 4 | Federated | Data stays at community edge. Governed queries only cross boundary. Community-held keys, community Arbiter at edge. | Phase 3 (cross-community) |

---

## 12. Gaps — Not Yet Guaranteed

These are acknowledged gaps where the desired sovereignty posture is not yet met:

| Gap | Impact | Ticket/Blocker |
|-----|--------|----------------|
| Aku/oku classification field in data model | Cannot enforce category-specific rules at runtime | P2 (future ticket) |
| Dual-authority enforcement | Individual + collective clearance not yet implemented | P1 IDA blocker |
| Four-touchpoint enforcement | Only collection enforcement partially designed | P1 IDA blocker |
| Cultural governance layer config | UNDRIP+OCAP+CARE conflict resolution not configurable | P1 IDA blocker |
| Indigenous-held encryption keys | Key management not yet implemented | P2 |
| Governance topology axis in Pillar 5 | Topology selection not codified in admission gate | P2 |
| Oku data storage tier enforcement | No runtime check preventing oku data on Tier 3 | P1 IDA blocker |
| Federated query for oku data | Cross-community governed queries not implemented | Phase 3 |
| Multi-tenant audit attribution | "Who did what" not yet reliably traceable | WQ-UNI-3039 (blocks demo) |
| Submit endpoint reliability | 404 on submission breaks demo flow | WQ-UNI-3038 (blocks demo) |

---

## 13. Key Contacts

| Role | Person | Org |
|------|--------|-----|
| Indigenous Data Authority | Lisa Pizzoni | IDA, Aotearoa New Zealand |
| OBEXGATE architect/Kojie | Felix Montanez | InnerLight OS |
| EVF + PRISM (Niti Logic) | Amelie Kingsbury Barry | Niti Logic |

---

## 14. References

| Document | Location |
|----------|----------|
| IDA meeting record (2026-04-20/26) | `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_lisa_uk_milestones.md` (also user memory `project_lisa_uk_milestones.md`) |
| Indigenous deployment strategy (WQ-UNI-462) | `knowledge/wiki/design/indigenous_deployment_strategy.md` |
| Deployment topology model | `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_obexgate_deployment_topology.md` (also user memory `project_obexgate_deployment_topology.md`) |
| Aku/Oku framework (Pizzoni 2026b) | `context/governance/references/pizzoni_2026_aku_oku_framework.md` |
| IDA demo script | `knowledge/docs/competitive/2026-04-23_lisa_ida_demo_script.md` |
| OBEXGATE pricing architecture | User memory `project_obexgate_pricing_architecture.md` |
| Multi-tenancy model | User memory `project_obexgate_multi_tenancy.md` |
| OBEXGATE three-layer architecture | User memory `project_obexgate_three_layer.md` |
| Witness tetrad pattern | User memory `project_witness_pattern.md` |
