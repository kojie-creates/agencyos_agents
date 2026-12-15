# LinkedIn — Shadow AI Discovery Variant (E)

**Date:** 2026-05-02
**Channel:** LinkedIn (Felix Montanez personal)
**Hook:** You can't govern what you can't see. Shadow-AI inventory under EU AI Act Art 16.

---

## Variant A — Short (≤ 700 chars)

Most enterprises can't answer the simplest AI governance question:

*How many AI agents are running in your environment right now?*

OBEXGATE's **Discovery** scanner answers it. Read-only sweep across AWS / Azure / GCP plus Terraform / Helm / Ansible inventory — every agent, every model endpoint, every shadow Lambda calling an LLM API.

Each finding emits a `shadow_agent.discovered` Witness event. That's not a report. That's EU AI Act **Article 16(c)** record-keeping — the immutable inventory log regulators ask for.

Witness pairs with Discovery: find the shadow agents, then bring them under the Enforce floor.

---

## Variant B — Long-form

**The AI inventory question that should be embarrassing.**

Boards are waking up to AI risk. Procurement is filtering for governance. Auditors are asking about agent inventory under the EU AI Act.

And the answer most enterprises have is: *we'll get back to you on that.*

The reason isn't carelessness. It's structural. AI agents now spawn in every layer of a modern stack — a Bedrock call buried inside a Lambda, an Azure OpenAI deployment behind a function app, a Helm chart with an LLM sidecar, a Terraform module nobody owns anymore. There's no equivalent of a CMDB for them.

OBEXGATE's **Discovery** layer is the read-only inventory primitive. We've been shipping it under our governance runtime since this week.

Discovery runs four scanner kinds against a customer environment:

- **Cloud-API scanners** — AWS (Bedrock, Lambda, SageMaker), Azure (OpenAI, Functions), GCP (Vertex, Cloud Run)
- **Config-audit scanners** — Terraform, Helm, Ansible inventory parsing
- **Network-discovery scanners** — endpoint fingerprinting against a curated catalogue of LLM SDK markers
- **Log-audit scanners** — egress evidence of LLM/agent-framework traffic

Every finding gets risk-classified (Critical / High / Medium / Low based on reversibility and blast radius), gets a Witness registration recommendation, and emits a `shadow_agent.discovered` event to the immutable Witness log.

That last part is the load-bearing one.

Under the EU AI Act, **Article 16(b)** requires deployer technical documentation that covers system inventory (Annex IV §1(b)). **Article 16(c)** requires record-keeping. **Article 26(5)** puts a monitoring obligation on deployers specifically.

Most "AI inventory" tools produce a report. A report is not a record-keeping system. A regulator asking for your Article 16(c) log doesn't want a screenshot — they want the immutable, append-only, hash-chained event sequence that proves what was inventoried, when, by whom, with what classification.

That's what OBEXGATE Discovery emits, by construction. It's not a feature; it's the same Witness ledger that backs every other governance event in the system.

Six dimensions of governance. Discovery is the **Witness**-half answer to the inventory question. Pair it with **Enforce** and you have the runtime floor that turns inventory from a compliance artefact into operational control.

If you're scoping AI governance under the EU AI Act, UK SMCR, or NIST AI RMF — the inventory question is the first one regulators ask and the last one most stacks can answer. Happy to walk through Discovery.

#AIGovernance #EUAIAct #ShadowAI #AIInventory #InnerLightOS #OBEXGATE

---

## Source claims

- `runtime/discovery/` — scanner engine, AWS/Azure/GCP cloud providers, Terraform/Helm/Ansible config parsers, fingerprints catalogue, risk classifier, Witness bridge, report generator
- Witness event: `shadow_agent.discovered` — `runtime/witness/emitter.py:148` (`emit_discovery_finding`)
- CLI binding: `/discover scan <environment_id> [provider ...]` — `runtime/entry/runtime_entrypoint_wired.py:116, 1436, 1526`
- Dashboard endpoints: `POST /api/discovery/scan`, `GET /api/discovery/last` — `dashboard/server.py:1005, 1087`
- Dashboard page: `/discovery` — `dashboard/src/pages/Discovery.tsx`
- Wired and shipped via WQ-UNI-3147 (commits a4d3e81 + 38b79d3); marketing surface this ticket WQ-UNI-3153.
