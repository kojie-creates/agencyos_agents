---
name: OBEXGATE deployment topology — four-option model, IDA-confirmed structural enforcement
description: OBEXGATE supports four deployment topologies (on-prem / sovereign cloud / partner cloud with Indigenous-held keys / federated). IDA (Lisa) confirmed structural enforcement preference and ranked on-prem safest, open to sovereign cloud. Federated maps directly to Witness tetrad.
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
**OBEXGATE must be deployable across four topologies.** Confirmed 2026-04-20 during Lisa Pizzoni / IDA discovery meeting. Structural enforcement appetite confirmed as the preferred model (not policy-based).

## Four topologies (ranked by IDSov strength, inverse to operational friction)

1. **On-prem Indigenous-owned or Indigenous-governed infrastructure** — highest sovereignty, highest operational burden. Realistic for larger Nations or consortia. **Lisa's preferred MVP target — felt safest.**

2. **Sovereign cloud within national jurisdiction**, operated by Indigenous authority or under Indigenous-controlled governance board — middle path. **Lisa open to this.** Hard constraint: *"formal decision-rights structure, not just contractual assurances."* Implication: `authority_legitimacy_contract.md` and `authority_root_independence.md` extend to deployment infrastructure, not just data flow.

3. **Partner cloud (AWS/Azure/GCP sovereign regions)** with Indigenous-held keys, Indigenous-controlled access policy, Indigenous Arbiter in the control plane — lowest friction, requires strongest structural governance to be credible. Not prioritized for MVP.

4. **Federated / data-stays-home** — data never leaves the community; only governed queries and auditable results cross the boundary. **Strongest IDSov posture, most technically demanding.** Maps directly to Witness tetrad: Deed (query) at edge, Testimony emitted, Arbiter (IDA or community) decides before results leave. See `project_witness_pattern.md`.

## Architectural consequences

- **Runtime must be deployable air-gapped / on-prem.** Not cloud-native only. Affects InnerLight enforcement layer, Supabase dependency (ticketing / submissions / reports), auth model, any assumption of hosted SaaS.
- **Authority root independence extends to hosting.** A sovereign cloud whose governance board derives authority from the hosting vendor violates `authority_root_independence.md`. Contract language alone does not satisfy the independence requirement.
- **MVP ≠ final form.** On-prem (Option 1) is the first deployable build. Federated-Witness (Option 4) is the long-term positioning and the strongest competitive moat — same architecture as Kojie's Witness tetrad in its purest form.
- **Indigenous-held keys + Indigenous Arbiter in control plane** (Option 3 language) encodes concrete technical requirements: key management cedes root-of-trust to the Indigenous authority; control-plane authority model has an Indigenous seat as a gate, not as a participant.

## How to apply

- When designing InnerLight / runtime features: **do not assume SaaS.** Assume the feature must run in an air-gapped deployment where the only external reachability is the Indigenous authority's review surface.
- When designing governance contracts: codify the hosting-authority question formally, not as a contractual afterthought. A sovereign cloud deployment is only credible if the governance board's authority is independently rooted.
- When positioning competitively: federated topology + Witness tetrad is the moat. Competitors who ship cloud-only or centralized SaaS cannot match the IDSov posture.
- When estimating MVP scope: Option 1 (on-prem) unblocks Lisa. Option 4 (federated) is the roadmap target that validates the product thesis at its strongest.

## Source

Kojie's prep notes for the 2026-04-20 Lisa/IDA meeting, joint with Amelie. The federated model's explicit Witness framing (*"Deed (query) at edge, Testimony emitted, Arbiter decides"*) is Kojie-authored. Lisa's topology preferences were captured during the discovery meeting.
