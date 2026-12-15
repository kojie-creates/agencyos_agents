---
name: WQ-UNI lifecycle process
description: All WQ-UNI tickets must follow 6-stage lifecycle: Product Steward → Architect → Engineering → QA → Truth Keeper → Closure
type: project
originSessionId: 43591929-7ebb-4f5d-af69-c707bec77a08
---
**WQ-UNI tickets follow a strict 6-stage lifecycle that cannot be skipped:**

1. **Product Steward (Routing)** — Fetch Notion ticket, extract metadata, create Architect handoff packet
2. **Architect (Structural Design)** — Produce bounded design with schema, store, service patterns and test strategy
3. **Engineering (Implementation)** — Implement design exactly as specified, run tests
4. **QA Tester (Validation)** — Validate against requirements, produce verification report
5. **Runtime Truth Keeper (Truth Validation)** — Verify all claims are honest and evidence-backed
6. **Product Steward (Closure)** — Update Notion status to "closed", write closure report

**Why:** This lifecycle ensures architectural integrity, testable implementations, and honest claims. Established from WQ-UNI-041/042/043 implementations.

**How to apply:** When working with any WQ-UNI ticket, route through all 6 stages in order. Do not skip stages. Use the full guide at `knowledge/wiki/wq_uni_lifecycle_guide.md` for detailed patterns and templates.
