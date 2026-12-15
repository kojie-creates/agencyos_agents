# Deployment Strategy: Indigenous vs Non-Indigenous Contexts

**WQ ticket:** WQ-UNI-462 (P2)
**Stage:** architect
**Contract Version:** 1.0.0
**Created:** 2026-04-28
**IP Owner:** Kojie / InnerLight OS
**Lock list enforced:** No changes to `runtime/` or `context/governance/`. This document lives in `knowledge/wiki/design/` only.

---

## Table of Contents

1.  [Purpose and Scope](#1-purpose-and-scope)
2.  [Deployment Topology Decision Tree](#2-deployment-topology-decision-tree)
3.  [Indigenous Context Requirements](#3-indigenous-context-requirements)
4.  [Aku/Oku Data Classification Matrix](#4-akuoku-data-classification-matrix)
5.  [Non-Indigenous Context Defaults](#5-non-indigenous-context-defaults)
6.  [MVP Impact Assessment](#6-mvp-impact-assessment)
7.  [Topology Options Table](#7-topology-options-table)
8.  [Cost Implications Summary](#8-cost-implications-summary)
9.  [Engineering Constraints](#9-engineering-constraints)
10. [Future Work](#10-future-work)

---

## 1. Purpose and Scope

### 1.1 Problem Statement

OBEXGATE must be deployable across two fundamentally different governance contexts:

- **Indigenous context** (first customer: IDA / Lisa Pizzoni, Aotearoa New Zealand) -- data sovereignty is collective not just individual, infrastructure must be under Indigenous control or governance, cultural classification frameworks (aku/oku) determine storage and access topology.
- **Non-indigenous context** (future customers: healthcare, finance, platform governance) -- standard cloud deployment is acceptable, individual data-subject rights are the binding floor, collective authority is institutional/fiduciary rather than tribal/sovereign.

These two contexts impose different requirements on deployment topology, data classification, authority model, and infrastructure choice. This design defines the framework for distinguishing between them and routing each to the correct topology and governance template.

### 1.2 Scope

- Decision criteria for on-prem vs sovereign cloud vs standard cloud
- Aku/oku data classification and its mapping to storage topology
- Cultural governance layer for indigenous contexts
- Non-indigenous default topology
- MVP impact: does indigenous requirement change the on-prem-first approach?
- High-level cost implications (detailed cost research is WQ-UNI-463)

### 1.3 Out of Scope

- Detailed cost analysis (WQ-UNI-463)
- Implementation of the cultural governance layer (future ticket)
- Implementation of per-tenant authority configuration (future ticket)
- Implementation of aku/oku classification enforcement in runtime (future ticket)
- Changes to `context/governance/` (read-only per authority rules)
- Changes to `runtime/` (per lock list)

### 1.4 Existing Architecture Context

This design builds on:

- **Four-topology model** (from `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_obexgate_deployment_topology.md`): on-prem / sovereign cloud / partner cloud with Indigenous-held keys / federated data-stays-home. Lisa confirmed on-prem safest and open to sovereign cloud; federated maps to Witness tetrad.
- **Pillar 5 admission gate** (`context/governance/deployment_admission_contract.md`, WQ-UNI-288): region/jurisdiction/topology pre-execution enforcement at the cryptographic level. This design extends its topology concept to include indigenous governance topology as a first-class axis.
- **Multi-tenancy model** (from `knowledge/wiki/raw/memory_snapshot_2024-04-20/project_obexgate_multi_tenancy.md`): codebase-multi-tenant required everywhere; deployment-multi-tenant topology-dependent. Authority layers are pluggable per-tenant. MVP is one customer (IDA), one deployment.
- **Aku/oku framework** (from `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_lisa_uk_milestones.md`): confirmed by Lisa Pizzoni 2026-04-20. Aku = things acted upon (individual data/actions). Oku = relationships of belonging (collective/cultural data that cannot be administered as property).
- **Standards anchors** (per Lisa/IDA meeting Q9): UNDRIP + OCAP + CARE simultaneously. Conflict-resolution rule when frameworks diverge: not yet specified by IDA; likely jurisdiction-dependent.
- **Jurisdictional scope** (per Lisa/IDA meeting Q3): Aotearoa New Zealand, Australia, and Canada -- three-jurisdiction scope, each with distinct Indigenous sovereignty law traditions.

---

## 2. Deployment Topology Decision Tree

### 2.1 Primary Decision Axis: Tenant Governance Context

The deployment topology decision starts from the tenant's governance context, not from technical requirements. The following decision tree determines which topology options are available:

```
[New tenant onboarding]
         |
         v
[Is the tenant an Indigenous authority
 or serving Indigenous data subjects
 under an Indigenous data sovereignty framework?]
         |                               |
        YES                              NO
         |                               |
         v                               v
[Indigenous Context]              [Non-Indigenous Context]
         |                               |
    Evaluate:                         Default to:
    - Data classification             Standard cloud deployment
      (aku/oku split)                 (Option 3 or equivalent)
    - Sovereignty requirements        Shared governance template
    - Standards anchor                Individual rights + institutional
      (UNDRIP+OCAP+CARE)                authority layer
    - Jurisdiction-specific law       No sovereignty override
      (NZ/AU/CA differences)
         |
         v
[Does the Indigenous authority
 require infrastructure control?]
         |                    |
      YES (IDA-style)        NO (partner org
         |                   with Indigenous
    Evaluate sovereignty        governance board)
    tier:                          |
         |                    Evaluate:
    - Tier 1: On-prem              - Sovereign cloud
      (Indigenous-owned/             (national jurisdiction,
       governed infra)               Indigenous-controlled board)
    - Tier 2: Sovereign cloud      - Partner cloud
      (national jurisction,          (Indigenous-held keys,
       Indigenous-controlled         Indigenous access policy)
       governance board)
    - Tier 3: Partner cloud        - Federated (data stays home,
       (Indigenous-held keys,         governed queries only)
        Indigenous access policy)
    - Tier 4: Federated
      (data stays home,
       governed queries only)
```

### 2.2 Decision Factors for Topology Tier (Indigenous Context)

Within the indigenous context, four factors determine which topology tier is appropriate:

| Factor | Weight | Description |
|--------|--------|-------------|
| **Data sensitivity tier** | High | Determined by aku/oku classification (see Section 4). Oku data (collective/cultural) requires Tier 1 or Tier 2. Aku individual data may be Tier 3 or Tier 4. |
| **Community infrastructure capacity** | High | Does the Indigenous community have the technical capacity to operate on-prem infrastructure? If no, sovereign cloud (Tier 2) becomes the practical minimum. |
| **Jurisdictional law** | Medium | NZ-specific: Catalyst Cloud is government-certified sovereign option. Australia: Indigenous data sovereignty law is less codified. Canada: OCAP framework + First Nations-specific laws apply. |
| **Governance board authority** | High | Tier 2 requires a governance board whose authority is independently rooted (not derived from the cloud vendor). Contractual assurances alone do not satisfy `authority_root_independence.md`. |

### 2.3 Decision Factors for Topology Tier (Non-Indigenous Context)

| Factor | Weight | Description |
|--------|--------|-------------|
| **Regulatory requirement** | High | EU GDPR Art 44-49 transfer restrictions, LGPD, CCPA may require data residency within specific jurisdictions. |
| **Customer preference** | Medium | Enterprise customers may require single-tenant dedicated infrastructure. |
| **PQC readiness** | Medium | Per Pillar 5 admission gate: some jurisdictions require specific cryptographic phases. |
| **Cost tolerance** | Low | Standard cloud is cheapest; on-prem is most expensive. Determined by customer. |

### 2.4 Decision Tree Implementation Constraints for Engineering

1. The deployment topology decision must be codified as a **tenant-level configuration property**, not a build-time or environment variable. This is because topology affects runtime enforcement behavior (Pillar 5 gate) and data classification rules, not just deployment scripts.
2. The decision tree must produce a **topology_tier** output that feeds into:
   - Infrastructure provisioning (which cloud provider, region, data residency)
   - Pillar 5 admission gate (which topology constraints apply)
   - Data classification engine (which aku/oku rules are active)
   - Authority layer binding (which governance template to use)
3. The topology_tier must be **audit-logged** at tenant onboarding time and on any change. Changes to topology_tier must follow the same governance lifecycle as the rest of OBEXGATE (Product Steward -> Architect -> Engineering -> QA -> Truth Keeper).

---

## 3. Indigenous Context Requirements

### 3.1 Cultural Governance Layer

Indigenous deployments require a cultural governance layer that sits **above** the standard compliance layer. This is not a replacement for GDPR/LGPD/CCPA compliance (which remains the binding floor per Lisa Q10 confirmation) but an additional, simultaneous authority that operates at the collective/sovereign level.

The cultural governance layer consists of three sub-layers:

#### 3.1.1 Standards Anchor Layer

Per IDA Q9 confirmation, three standards frameworks apply simultaneously:

| Standard | Scope | Purpose | Applies To |
|----------|-------|---------|------------|
| **UNDRIP** (UN Declaration on the Rights of Indigenous Peoples) | International | Self-determination, free prior informed consent (FPIC), cultural integrity | All indigenous deployments |
| **OCAP** (Ownership, Control, Access, Possession) | First Nations Canada | Establishes First Nations ownership of data, community control over collection/use, access rights, physical possession | Canada-jurisdiction indigenous deployments |
| **CARE** (Collective Benefit, Authority to Control, Responsibility, Ethics) | International (GIDA) | Collective benefit, right to govern data, responsible use, ethical frameworks | All indigenous deployments as secondary framework |

**Conflict resolution**: When UNDRIP, OCAP, and CARE diverge on a specific requirement, the resolution is jurisdiction-dependent and must be configured per tenant. Engineering must not hard-code a priority order. This is a governance-authority mapping decision that IDA defines, not architecture.

#### 3.1.2 Aku/Oku Classification Layer

The aku/oku framework (Pizzoni 2026b) classifies data into two fundamental categories that determine storage, access, and enforcement topology.

See [Section 4](#4-akuoku-data-classification-matrix) for the full classification matrix.

#### 3.1.3 Four-Enforcement-Point Model

Per Lisa Q22 confirmation, OBEXGATE's enforcement must be demonstrated at four lifecycle touchpoints:

1. **Collection** -- first Deed; Witness captures authority at ingress; Arbiter (IDA-certified policy) decides ingest
2. **Use** -- subsequent Deeds; every downstream operation re-presents the authority question
3. **Sharing** -- Arbiter gates cross-boundary release (federated / Tier 4 topology)
4. **Storage** -- continuous Witness maintains ongoing attestation authority still holds (maps to `valid_until` + drift detection)

For indigenous contexts, each enforcement point must additionally evaluate aku/oku classification and apply the corresponding storage/access topology rules.

### 3.2 Sovereign Cloud Requirements

When an indigenous deployment uses sovereign cloud (Tier 2), the following requirements apply:

1. **Data residency**: All data must remain within the national jurisdiction (NZ for Aotearoa, Canada for First Nations, Australia for Aboriginal/Torres Strait Islander communities).
2. **Certified provider**: For NZ, Catalyst Cloud is the government-certified sovereign cloud provider. AWS/Azure/GCP sovereign regions are also acceptable if they meet the same certification bar.
3. **Governance board authority independence**: The cloud provider's governance board must include Indigenous authority representation with decision rights, not just advisory participation. The board's authority must be independently rooted -- if it derives from the cloud vendor, it violates `authority_root_independence.md` (see `project_obexgate_deployment_topology.md`).
4. **Key management**: Indigenous-held encryption keys. The root of trust must reside with the Indigenous authority, not the cloud provider.
5. **Access policy**: The Indigenous authority controls who can access data and under what conditions. This is enforced at the control plane level, not just the application level.

### 3.3 Catalyst Cloud (NZ-Specific)

Catalyst Cloud is the New Zealand government-certified sovereign cloud provider. Key characteristics relevant to OBEXGATE:

- **Certification**: NZ Government CCaaS (Cloud Compute as a Service) certified
- **Data residency**: All data remains in NZ
- **Ownership**: NZ-owned and operated
- **Applicable tier**: Tier 2 (sovereign cloud within national jurisdiction) or Tier 3 (partner cloud with Indigenous-held keys, pending governance board structure confirmation)
- **MVP relevance**: Not the MVP target (IDA has confirmed on-prem preference), but the most likely first sovereign cloud deployment

The decision to use Catalyst Cloud vs another sovereign provider for a specific indigenous deployment should be made by the Indigenous authority, not by OBEXGATE's deployment configuration. OBEXGATE must support any sovereign provider that meets the independence requirements; it must not hard-code Catalyst Cloud.

### 3.4 Jurisdictional Differences (NZ, AU, CA)

Per Q3 confirmation, IDA operates across three jurisdictions. Each has distinct Indigenous sovereignty law traditions:

| Jurisdiction | Indigenous Sovereignty Framework | Key Difference |
|-------------|--------------------------------|----------------|
| **Aotearoa New Zealand** | Treaty of Waitangi (Te Tiriti o Waitangi) | Most codified. Treaty settlement process creates enforceable obligations. Catalyst Cloud certified sovereign. |
| **Australia** | Native Title Act + emerging Indigenous Data Sovereignty movement | Less codified at federal level. AIATSIS codes of ethics. No certified sovereign cloud equivalent. |
| **Canada** | OCAP framework + First Nations-specific legislation | OCAP is well-established. UNDRIP implementation act (2021). Specific cloud sovereignty options emerging. |

Engineering constraint: The jurisdiction-specific governance rules must be **configurable per tenant** and must not be hard-coded. OBEXGATE's Pillar 5 admission gate already carries region/jurisdiction; the indigenous context adds a `governance_framework` axis to this model.

---

## 4. Aku/Oku Data Classification Matrix

### 4.1 Core Classification

The aku/oku framework (Pizzoni 2026b) establishes two fundamental categories:

| Category | Meaning | Nature | Examples |
|----------|---------|--------|----------|
| **Aku** | Things acted upon by me (individual) | Individual data, actions, preferences, transactional records | Email, browsing history, purchase records, individual consent decisions, location history |
| **Oku** | Relationships of belonging to us (collective) | Cultural data, community knowledge, identity markers that carry whakapapa/mana/iwi affiliation | Genealogical records (whakapapa), cultural imagery (moko kauae), traditional knowledge, community membership, sacred sites |

**Critical distinction**: Oku data cannot be administered as property. It is a relationship of belonging, not an asset. This has direct architectural consequences -- oku data cannot be treated as a deletable/transferable/owned asset in the standard sense.

### 4.2 Storage Topology Mapping

| Data Category | Minimum Storage Tier | Rationale |
|---------------|---------------------|-----------|
| Aku (individual) | Tier 3 (partner cloud) or Tier 4 (federated) | Individual data can be stored on partner cloud infrastructure as long as the individual retains control rights. Federated is stronger. |
| Oku (collective/cultural) | Tier 1 (on-prem Indigenous-governed) or Tier 2 (sovereign cloud Indigenous-controlled board) | Collective/cultural data must never leave Indigenous-controlled infrastructure. Tier 3 (partner cloud) is insufficient because the partner retains infrastructure-level access. |

### 4.3 Enforcement Implications Per Category

| Enforcement Point | Aku (Individual) | Oku (Collective) |
|-------------------|-------------------|-------------------|
| **Collection** | Individual consent required. Standard GDPR-level processing basis. | Collective consent (Nation/community governance process) required. Both individual AND collective consent must clear (dual-authority model per Q10). |
| **Use** | Individual can withdraw consent at will. Standard data-subject rights apply. | Collective consent withdrawal follows IDA's governance process. Residual open: exact scope boundary of community/Nation withdrawal (single Nation/consortium/iwi-level/other) -- governance-authority mapping Lisa defines, not architecture. |
| **Sharing** | Sharing gated by individual consent + applicable lawful basis. | Sharing must never expose oku data outside Indigenous-controlled infrastructure. Federated queries only (Tier 4). Arbiter (IDA or community representative) gates release. |
| **Storage** | Storage in any topology tier that meets regulatory data residency requirements. | Storage must be on Indigenous-controlled infrastructure (Tier 1 or Tier 2). No partner cloud (Tier 3) for oku data. |

### 4.4 Architectural Consequence for Runtime

The aku/oku classification must be a first-class concept in OBEXGATE's enforcement layer (per `project_lisa_uk_milestones.md` consequences section). Specifically:

1. **Data classification label**: Each data element in OBEXGATE's scope must carry an `aku_oku_category` field: `"aku"`, `"oku"`, or `"unclassified"` (default, subject to policy).
2. **Tenant-configurable classification rules**: The criteria that determine which data is aku vs oku are community-specific. OBEXGATE must provide a framework for declaring classification rules, not hard-code a universal taxonomy.
3. **Enforcement gating**: The Pillar 5 admission gate or a parallel gate must check:
   - Is this data element classified as oku?
   - Is the deployment topology allowed for oku data (Tier 1 or Tier 2 only)?
   - If no to either: BLOCKED_HARD with violation code in the UCL-030-036 range or new UCL codes.
4. **Cross-boundary query**: Federated queries against oku data must never return raw data; only governed results (aggregated, anonymized, or Testimony-form) may cross the boundary. This maps directly to the Witness tetrad: Deed (query) at edge, Testimony emitted, Arbiter decides.

### 4.5 Mapping to Existing Pillar 5 Model

Pillar 5 (WQ-UNI-288) currently evaluates region/jurisdiction/topology at the cryptographic level. The indigenous deployment context adds a new evaluation axis:

**New axis: `governance_topology`**

| Value | Meaning | Implication |
|-------|---------|-------------|
| `standard` | Non-indigenous context | Standard Pillar 5 checks (crypto/region/jurisdiction only) |
| `indigenous` | Indigenous context | Pillar 5 extended: check aku/oku classification, enforce storage tier, enforce governance framework (UNDRIP+OCAP+CARE) |

The `governance_topology` axis should be added as a dimension to the `ExecutionTopology` dataclass (or a parallel `GovernanceContext` struct), alongside the existing `region_code`, `jurisdiction_tag`, and cryptographic fields.

---

## 5. Non-Indigenous Context Defaults

### 5.1 Default Topology

For non-indigenous contexts, the default deployment topology is:

- **Default**: Tier 3 -- Partner cloud (AWS/Azure/GCP standard regions)
- **Alternative**: Tier 2 -- Sovereign cloud, where regulatory data residency requirements exist (EU GDPR, Brazil LGPD, etc.)
- **Rare**: Tier 1 -- On-prem, only when customer explicitly requires air-gapped deployment

This is the inverse of the indigenous context, where on-prem and sovereign cloud are the defaults and standard cloud is the exception.

### 5.2 Default Governance Template

Non-indigenous deployments use the **shared governance template**, which consists of:

1. **Individual rights floor**: GDPR/LGPD/CCPA data-subject rights as the binding minimum (per Lisa Q10 confirmation, individual rights are never optional).
2. **Institutional authority layer**: Pluggable group authority (HIPAA covered-entity, fiduciary, regulatory) configured per tenant. Same pluggable authority slot as the indigenous collective/tribal layer, different binding.
3. **Standard compliance framework**: The existing compliance engine (60 modules across BR/EU/US/CA) applies.
4. **No sovereignty override**: Standard cloud provider terms apply. No Indigenous-held keys, no Indigenous-controlled governance board.

### 5.3 Authority Model Differences

| Dimension | Indigenous | Non-Indigenous |
|-----------|-----------|----------------|
| Collective authority | Tribal sovereignty (Mana/Whakaae/Whakapapa/Haepapa) | Institutional (HIPAA covered-entity, fiduciary, regulatory) |
| Individual rights | Binding floor (GDPR/LGPD/CCPA) | Binding floor (GDPR/LGPD/CCPA) |
| Dual-authority model | Both must clear simultaneously | Individual + institutional, but institutional may be regulatory (not sovereign) |
| Oku-equivalent concept | Cultural data (cannot be property) | No equivalent; all data is property under law |
| Enforcement posture | Structural blocking at collection boundary | Structural + policy (customer choice) |

### 5.4 When Non-Indigenous Becomes Indigenous-Adjacent

A non-indigenous deployment may encounter indigenous data when:
- A healthcare customer serves Indigenous patients
- A financial customer serves Indigenous communities
- A platform user submits Indigenous cultural data

In these cases, the aku/oku classification rules apply to the specific data elements, even though the deployment topology is non-indigenous. OBEXGATE must support **mixed contexts** where some data elements carry oku classification and require Indigenous-controlled storage, even within a predominantly non-indigenous deployment. The mechanism for this is:

1. The data element carries an `aku_oku_category` field (see Section 4.4)
2. If `aku_oku_category == "oku"`, the storage location must be evaluated against the permitted topology
3. If the deployment topology cannot accommodate oku data, the system must either:
   a. Route the oku data to an Indigenous-controlled storage node (federated model), OR
   b. Block the operation with a clear explanation

---

## 6. MVP Impact Assessment

### 6.1 Current MVP Target

Per the confirmed MVP scope:
- **Customer**: IDA (Lisa Pizzoni) as trusted governance appliance
- **Topology**: On-prem (Tier 1), Indigenous-owned/governed infrastructure
- **Scope**: One customer, one deployment, single-tenant
- **Deployment form**: Appliance -- packaged, self-contained, minimal external dependencies

### 6.2 Does Indigenous Requirement Change the On-Prem First Approach?

**No.** The indigenous requirement reinforces the on-prem first approach, it does not contradict it.

Rationale:

1. **IDA has confirmed on-prem preference.** Lisa felt safest on Tier 1 (on-prem Indigenous-owned/governed). Per the Lisa meeting record: "felt safest on Option 1" and "open to Option 2" but not preferring it.

2. **Aku/oku requirements naturally align with on-prem.** Oku data (collective/cultural) must never leave Indigenous-controlled infrastructure. An on-prem deployment is the strongest guarantee of this.

3. **Sovereign cloud is a next-phase concern.** Sovereign cloud (Tier 2) is relevant when:
   - The Indigenous community lacks the technical capacity to operate on-prem infrastructure
   - OR the deployment scales beyond a single community to multi-community shared infrastructure
   - OR regulatory requirements (e.g., NZ government mandate for certified cloud) override on-prem preference

4. **The on-prem appliance model is the correct starting point.** It enables:
   - Strongest data sovereignty posture
   - Minimal external dependencies (IDA controls the environment)
   - Verifiable integrity boundaries (provably does what it says)
   - Independent auditability (IDA can certify their own instance)

### 6.3 MVP Impact: What Does Change

While the on-prem-first approach is confirmed, the indigenous requirements **add scope** to the MVP that would not be present in a non-indigenous first deployment:

| New MVP Scope Item | Impact | Priority |
|-------------------|--------|----------|
| Aku/oku classification field in data model | Classification label per data element | HIGH -- required for enforcement |
| Tenant-configurable classification rules | Framework for declaring what is aku vs oku | HIGH -- community-specific |
| Cultural governance layer configuration | Which standards apply (UNDRIP+OCAP+CARE) and conflict resolution | HIGH -- required for IDA |
| Dual-authority enforcement (individual + collective) | Both consent paths must clear independently | HIGH -- per Q10 confirmation |
| Enforcement at four touchpoints | Collection, use, sharing, storage each evaluated for aku/oku compliance | HIGH -- per Q22 confirmation |
| Governance topology axis in Pillar 5 | Extension of existing region/jurisdiction model | MEDIUM -- required before sovereign cloud deployment but not for on-prem MVP |
| Federated query support for oku data | Governed queries only, no raw data cross-boundary | MEDIUM -- needed for cross-community scenarios, not for single-community on-prem |

### 6.4 MVP Roadmap Phasing

```
Phase 1 (current MVP -- IDA on-prem):
  - Aku/oku classification field
  - Tenant-configurable classification rules
  - Dual-authority enforcement (individual + collective)
  - Four-touchpoint enforcement model
  - Cultural governance layer configuration
  - Storage tier enforcement for oku data
  - On-prem (Tier 1) only

Phase 2 (post-MVP -- IDA sovereign cloud option):
  - Governance topology axis in Pillar 5 admission gate
  - Catalyst Cloud (NZ) sovereign integration
  - Sovereign cloud (Tier 2) support
  - Governance board authority independence verification

Phase 3 (post-IDA -- cross-community):
  - Federated query support (Tier 4 topology)
  - Cross-community shared infrastructure
  - Multi-Nation governance configuration
  - Partner cloud (Tier 3) with Indigenous-held keys

Phase 4 (non-indigenous customers):
  - Standard cloud deployment template
  - Institutional authority layer configuration
  - Mixed-context support (indigenous data in non-indigenous deployments)
```

---

## 7. Topology Options Table

### 7.1 Complete Topology Options

| Tier | Name | Infrastructure | Key Control | Governance Board | Data Residency | IDSov Strength | Operational Friction | MVP Applicability |
|------|------|---------------|-------------|-----------------|----------------|----------------|---------------------|-------------------|
| 1 | On-prem Indigenous-governed | Indigenous-owned hardware | Indigenous-held | Indigenous authority | Local (community facility) | Highest | Highest | Phase 1 (MVP) |
| 2 | Sovereign cloud (national) | Catalyst Cloud (NZ) or equivalent certified provider | Indigenous-held | Indigenous-controlled with independently-rooted authority | National jurisdiction | High | Medium | Phase 2 |
| 3 | Partner cloud (standard) | AWS/Azure/GCP sovereign regions | Indigenous-held keys | Indigenous Arbiter in control plane | Sovereign region | Medium | Low | Phase 4 |
| 4 | Federated (data stays home) | Edge nodes (community) + aggregator (IDA) | Community-held at edge | Community Arbiter at edge, aggregator governed by IDA | Never leaves community | Highest (strongest posture) | Highest (technical) | Phase 3 |

### 7.2 Topology by Governance Context

| Context | Default Tier | Permitted Tiers | Prohibited Tiers | Notes |
|---------|-------------|----------------|------------------|-------|
| Indigenous (NZ) -- MVP | 1 | 1, 2, 4 | 3 (partner cloud insufficient for oku data) | 4 only for cross-community; 2 only post-MVP |
| Indigenous (AU) -- future | 1 or 2 | 1, 2, 4 | 3 | No certified sovereign cloud equivalent; jurisdiction law less codified |
| Indigenous (CA) -- future | 1 or 2 | 1, 2, 4 | 3 | OCAP framework modifies Possession requirement; may mandate Tier 1 |
| Non-indigenous (healthcare) | 3 | 2, 3 | None | HIPAA may require BAA with cloud provider |
| Non-indigenous (finance) | 3 | 2, 3 | None | Regulatory data residency requirements vary by jurisdiction |
| Non-indigenous (platform) | 3 | 3, 4 | None | Federated may be desired for privacy but not required |

### 7.3 Topology Decision Table

The following table encodes the decision logic for selecting a topology tier given the governance context and data classification:

```
IF governance_context == "indigenous":
    IF dominant_data_category == "oku":
        ALLOWED_TIERS = [1, 2]  # Tier 3 and 4 prohibited for oku storage
        RECOMMENDED_TIER = 1    # On-prem is safest
    ELSE:  # dominant aku, some oku
        ALLOWED_TIERS = [1, 2, 4]  # Tier 4 for cross-boundary queries on oku
        RECOMMENDED_TIER = 1       # On-prem until sovereign cloud is configured
        NOTE: "Any oku data present must be routed to Tier 1 or 2 storage"

IF governance_context == "non_indigenous":
    IF regulatory_data_residency_required:
        ALLOWED_TIERS = [2, 3]  # Sovereign cloud or partner with data residency
        RECOMMENDED_TIER = 3    # Partner cloud is default
    ELSE:
        ALLOWED_TIERS = [3, 4]  # Standard partner cloud or federated
        RECOMMENDED_TIER = 3    # Partner cloud is default
```

---

## 8. Cost Implications Summary

### 8.1 High-Level Cost Comparison

| Topology Tier | Infrastructure Cost | Operational Cost | Governance Cost | Relative Cost |
|---------------|-------------------|------------------|-----------------|---------------|
| 1 -- On-prem | Highest (hardware purchase, facility, power/cooling) | Highest (dedicated operations staff) | Lowest (full control, no vendor governance) | $$$$ |
| 2 -- Sovereign cloud | Medium (pay-as-you-go, premium pricing for certified sovereign) | Medium (shared provider operations) | Medium (governance board establishment and maintenance) | $$$ |
| 3 -- Partner cloud | Low (standard cloud pricing) | Low (standard operations) | Lowest (standard compliance, no sovereignty overhead) | $$ |
| 4 -- Federated | Lowest per node (community hardware) + highest for aggregator | Medium per node + high aggregator | Highest (distributed governance, cross-community coordination) | $$-$$$$ (varies by scale) |

### 8.2 Non-Monetary Costs

| Cost Type | Description |
|-----------|-------------|
| **Technical complexity** | Federated (Tier 4) is highest. On-prem (Tier 1) is moderate. Standard cloud (Tier 3) is lowest. |
| **Community capacity** | Tier 1 requires the Indigenous community to have or develop technical operations capacity. This is a real constraint that may make Tier 2 (sovereign cloud) more practical even though it has weaker sovereignty posture. |
| **Governance overhead** | Tier 2 requires establishing an independently-rooted governance board. This is a non-trivial organizational effort for each deployment. |
| **Lock-in risk** | Tier 3 (partner cloud) has the highest vendor lock-in risk. Tier 1 (on-prem) has zero lock-in risk. Tier 2 (sovereign cloud) has moderate lock-in risk depending on the provider. |
| **Audit burden** | Tiers 1 and 4 require proof of infrastructure integrity (the operator is also the infrastructure owner). Tiers 2 and 3 can leverage existing cloud provider certifications. |

### 8.3 Cost Research Forward Path

Detailed cost research is assigned to **WQ-UNI-463**. The following questions should guide that research:

1. What is the premium for Catalyst Cloud vs standard AWS/Azure/GCP for equivalent compute/storage?
2. What is the estimated cost of on-prem infrastructure for a single-community OBEXGATE deployment?
3. What are the operational staffing costs for an on-prem deployment vs sovereign cloud?
4. What is the cost of establishing an independently-rooted governance board for sovereign cloud?
5. What is the estimated per-node cost of a federated deployment?

---

## 9. Engineering Constraints

These are the structural constraints Engineering must follow when implementing this design:

1. **No hard-coding of aku/oku rules.** The classification rules are community-specific and must be configurable per tenant. OBEXGATE provides the framework (classification field, enforcement gate, storage routing); the Indigenous authority provides the classification criteria.

2. **Pluggable collective-authority slot.** The collective/tribal authority layer is one binding of a generalized primitive. Healthcare, finance, and other domains bind different group authorities to the same slot. The enforcement path must not assume tribal-collective semantics.

3. **Aku/oku classification is a data element attribute, not a deployment attribute.** A single deployment may contain both aku and oku data. The classification lives on the data element, not on the tenant or deployment configuration.

4. **Four-touchpoint enforcement model.** Collection, use, sharing, and storage are the four enforcement points (per Q22). Each must independently evaluate aku/oku compliance.

5. **Dual-authority model.** Individual rights (GDPR/LGPD/CCPA) are always a binding floor. Collective authority applies additionally. Neither supersedes the other. Both must clear independently.

6. **Governance topology axis in Pillar 5.** The existing Pillar 5 admission gate (WQ-UNI-288) must be extended to carry a `governance_topology` dimension alongside the existing `region_code`/`jurisdiction_tag`. This is not a replacement of the existing gate logic but an extension.

7. **Fail-closed for unclassified data.** If a data element's `aku_oku_category` cannot be determined, the system must block rather than assume a default. In indigenous contexts, this means defaulting to oku (most protective); in non-indigenous contexts, defaulting to aku (standard treatment).

8. **No direct oku data cross-boundary.** Federated queries against oku data must return only governed results (aggregated, anonymized, or Testimony-form), never raw data. This maps to the Witness tetrad.

9. **Audit trail for aku/oku classification decisions.** Every classification decision must be logged with: the rule that determined it, the timestamp, the authorizing governance framework, and the applied category.

10. **Mixed contexts are permitted.** A non-indigenous deployment may contain oku data. Engineering must support routing oku data to Indigenous-controlled storage even within a non-indigenous deployment.

---

## 10. Future Work

The following items are out of scope for this design and should be routed as separate tickets:

| Item | Dependency | Priority | Notes |
|------|-----------|----------|-------|
| Detailed cost analysis | None | P2 | WQ-UNI-463 |
| Aku/oku classification field implementation | This design | P2 | Engineering ticket |
| Aku/oku classification rule framework | Classification field | P2 | Engineering ticket |
| Governance topology axis in Pillar 5 | Classification framework | P2 | Extends WQ-UNI-288/289 |
| Catalyst Cloud (NZ) sovereign integration | Governance topology axis | P3 | Post-MVP |
| Dual-authority enforcement implementation | Classification framework | P1 | IDA MVP blocker |
| Four-touchpoint enforcement model | Dual-authority enforcement | P1 | IDA MVP blocker |
| Cultural governance layer configuration | Classification framework | P1 | IDA MVP blocker |
| Federated query support for oku data | Four-touchpoint enforcement | P3 | Phase 3 |
| Non-indigenous deployment template | None | P3 | Phase 4 (second customer) |
| Mixed-context support | Non-indigenous + indigenous | P3 | Phase 4 |
