---
name: IP boundaries across the five-package decomposition
description: Witness, framework_library, OBEXGATE, and INNERLIGHT are Kojie's IP; EVF (Testimony substrate) and PRISM (decision-trace engine) belong to Amelie at Niti Logic — her packages plug into Kojie's tetrad as peers, not as absorbed components
type: project
originSessionId: 9725c759-37fd-4863-a364-2e2e281733d0
---
IP ownership across the proposed five-peer-package decomposition (established 2026-04-19):

**Kojie's IP:**
- `witness/` — the tetrad core (Deed → Witness → Testimony → Arbiter), attestation schema, lane model
- `framework_library/` — compliance framework corpora + cross-mappings + control inventory (commodity wedge product)
- `obexgate/` — institutional/regulatory wrapper
- `innerlight/` — personal-companion wrapper

**Amelie / Niti Logic IP:**
- `testimony/` (currently `runtime/evf/`) — evidence substrate; plays the Testimony primitive role in the tetrad
- `prism/` — decision-trace engine; attaches to Deed as adjunct module

**Why:** EVF and PRISM are Amelie's pre-existing IP brought into the project. They plug into Kojie's Witness tetrad as peer packages; they are not absorbed or owned by the tetrad.

**Licensing update 2026-04-20:** Kojie confirmed a signed contract licensing EVF and PRISM IP from Niti Logic to OBEXGATE. **OBEXGATE = EVF + InnerLight (Witness) + PRISM.** Three-component IP stack. EVF and PRISM are Niti Logic IP licensed in; InnerLight/Witness is Kojie's IP. Integrated into a single shipping product.

**IP-stack scope correction (2026-04-20):** earlier session drift conflated customer/reference relationships with IP ownership. Correcting: Lisa Pizzoni's Āku/Ōku framework and IDA's certification architecture are **cited external references + customer-side relationships**, NOT part of OBEXGATE's IP stack. Citation of Lisa's framework is permitted per scholarly convention; operational encoding of her framework inside OBEXGATE runtime requires her explicit approval (open Q21 sub-component as of 2026-04-20). See `context/governance/references/pizzoni_2026_aku_oku_framework.md`. This means:
- OBEXGATE MAY encode Niti Logic's authoritative EVF intake instrument (10 domains, practitioner-led, 3-state risk signals per domain) directly in the repo under license
- IP ownership is unchanged — EVF/PRISM are still Amelie's; the license governs use, not ownership
- Public attribution, sales/investor materials, refactor governance, and partnership language still treat them as Niti Logic IP
- Repo files containing Niti Logic instrument text should carry license attribution (copyright notice, NOTICE file, or SPDX marker) to preserve the boundary in the code itself

**How to apply:**
- When discussing architecture publicly, with investors, co-founders, or in product/sales materials — always attribute EVF and PRISM to Niti Logic / Amelie; never imply they are Kojie's IP
- When proposing refactors, renames (e.g. EVF → Testimony), or code decomposition — treat EVF/PRISM packages as requiring Amelie/Niti Logic consultation; do not unilaterally restructure them
- When drafting licensing, commercial, or partnership language — the boundary is clean peer dependency: OBEXGATE and INNERLIGHT depend on Amelie's packages via defined interfaces, not ownership
- When writing internal docs or memory — keep this boundary explicit so future sessions don't blur it
