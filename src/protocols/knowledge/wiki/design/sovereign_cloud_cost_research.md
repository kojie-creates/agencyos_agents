# Sovereign Cloud Cost Research — WQ-UNI-463

No requirements — non-structural pass-through (research/documentation only). No code implementation is required.

## Executive Summary

Sovereign cloud carries **10-30% premium** over standard commercial cloud from hyperscalers. European-native providers (IONOS, OVHcloud, Scaleway) can be **50-80% cheaper** than AWS/Azure sovereign offerings — sometimes cheaper than standard hyperscaler regions. NZ-specific: Catalyst Cloud offers government pricing under all-of-government framework through DIA.

## Hyperscaler Sovereign Premiums

| Provider | Sovereign Product | Premium vs Standard | Notes |
|----------|------------------|-------------------|-------|
| **AWS** | European Sovereign Cloud (ESC) | **~15-17%** | ~65 services (vs ~160 standard). No GPU. No CloudFront until late 2026. No CI/CD until 2027. |
| **AWS** | GovCloud (US) | **20-30%** | FedRAMP authorized |
| **Azure** | Sovereign Clouds (EU) | **15-30%** | Broader service coverage. Hybrid Benefit offsets 40-55% on Windows/SQL. |
| **Azure** | Government (US) | **15-25%** | FedRAMP High |
| **GCP** | Distributed Cloud | **10-20%** | — |
| **Oracle** | EU Sovereign Cloud | **15-30%** | — |

**Negotiation note:** Enterprise discounts apply but with less room — fewer alternatives means less leverage.

## European-Native Providers (often cheaper than standard hyperscaler)

| Provider | Jurisdiction | Example: 2 vCPU/8GB/100GB SSD/1TB egress | Sovereign Cert |
|----------|-------------|-------------------------------------------|----------------|
| **IONOS** | Germany | **~€28/mo** (83% cheaper than AWS) | BSI C5 Type 2, IT-Grundschutz, GAIA-X |
| **Hetzner** | Germany | **~€20/mo** (88% cheaper) | BSI C5 Type 2 |
| **OVHcloud** | France | **~€46/mo** (73% cheaper) | SecNumCloud 3.2 |
| **Scaleway** | France | **~€30/mo** (82% cheaper) | SecNumCloud |
| **Infomaniak** | Switzerland | **~€10/mo** (94% cheaper) | Swiss data sovereignty |

**Key advantage:** European providers are outside US CLOUD Act jurisdiction. Microsoft testified June 2025 it "cannot guarantee" French data stays out of US hands. European providers can.

**OVHcloud SecNumCloud pricing (sovereign tier):**
| Pack | Spec | Price/mo |
|------|------|----------|
| PRE 48 | 2 hosts, 48GB RAM each | €1,716 |
| PRE 192 | 2 hosts, 192GB RAM each | €2,578 |
| PRE 768 | 2 hosts, 768GB RAM each | €5,141 |
| PRE vSAN 384 | 3 hosts, 384GB RAM each, 19TB NVMe | €7,924 |

**IONOS pricing (BSI C5 certified):**
- Dedicated AMD EPYC core: €0.036/hr
- RAM: €0.0045/GB/hr
- 1-year commit: cores €0.034/hr, RAM €0.0038/GB/hr
- 3-year commit: cores €0.024/hr, RAM €0.0027/GB/hr
- First 2TB egress/mo: **Free**
- Basic Cube XS (1 vCPU/2GB): ~€5/mo
- Memory Cube L (8 vCPU/32GB): ~€44/mo

## New Zealand: Catalyst Cloud

**Structure:** All-of-government framework agreement managed by DIA (Te Tari Taiwhenua), extended to Feb 2027 with option to Feb 2029.

**Published pricing (NZD, ex GST):**
| Resource | Rate |
|----------|------|
| Block storage standard | $0.21/GB/mo (HDD, 3 replicas) |
| Block storage NVMe | $0.26-$0.35/GB/mo |
| Public IPv4 | $4.50/mo |
| National outbound data | $0.12/GB |
| International outbound | $0.12/GB |
| Direct Connect 1Gbps | $300/mo |
| Direct Connect 10Gbps | $1,500/mo |

**Government pricing:** Actual discounted rates negotiated individually under Framework Agreement. 1.75% admin fee on total spend for DIA contract management.

**Sovereign credentials:**
- 100% NZ-owned and operated
- Three onshore data centres
- ISO 27001, 27017, PCI DSS, Toitū net carbonzero (ISO 14064-1)
- OpenStack-based (no vendor lock-in)
- Complies with NIST five essential cloud characteristics

**Sales contact:** sales@catalystcloud.nz, Account Manager Paul Seiler
**DIA onboarding:** subscriptions@dia.govt.nz

## Cost Multiplier Summary

| Deployment Type | vs Standard AWS | Use Case |
|-----------------|----------------|----------|
| Standard commercial cloud | 1.0x (baseline) | Non-sensitive, general purpose |
| Hyperscaler sovereign (AWS/Azure) | 1.15-1.30x | EU-regulated enterprise |
| NZ Catalyst Cloud | Comparable to standard | NZ government, Maori data |
| EU-native sovereign (IONOS/OVH) | 0.2-0.5x | Cheaper than standard. EU sovereign. |
| Dedicated on-prem | TBD (hardware + ops) | Highest security, full control |

## Hidden Costs

- Egress fees: 5-15% additional on hyperscalers (OVHcloud eliminated egress Dec 2025)
- Compliance auditing: €500K-1M+ for C5, €1M+ for SecNumCloud
- Migration/refactoring for sovereign service gaps (AWS ESC missing ~60% of services)
- EU Data Act: switching fees eliminated by Jan 2027

## Recommendations for OBEXGATE

1. **NZ MVP (on-prem or Catalyst Cloud):** Catalyst Cloud under DIA framework. Cost comparable to standard commercial cloud. Meets NZ government data sovereignty requirements. Aku/oku data classification can map to Catalyst Cloud tenancy model.

2. **EU deployments:** Use IONOS (Germany BSI C5) or OVHcloud (France SecNumCloud). 50-80% cheaper than AWS/Azure sovereign offerings while meeting CLOUD Act immunity requirements. AWS ESC only if AWS-native stack and can tolerate service gaps.

3. **Hyperscaler sovereign (AWS/Azure):** Only if customer already has deep hyperscaler commitment. Premium acceptable for migration ease, not cost efficiency.

4. **On-prem MVP:** Remains correct decision. No cloud premium, full control, strongest sovereignty guarantee.
