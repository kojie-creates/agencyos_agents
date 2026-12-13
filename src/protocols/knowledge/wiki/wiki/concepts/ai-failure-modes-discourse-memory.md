# AI Failure Modes And Discourse Failure Memory

_authority: operational_  
_created: 2026-05-11_  
_source status: conversation-derived and model-derived research memory_

## Core Memory

The 2026-05-11 discussion identified a recurring class of AI failure modes that apply both to deployed AI systems and to AI-mediated discourse environments. The central insight is that failure is often ordinary system behavior under real deployment pressure: fluent language, weak provenance, repeated vocabulary, tool authority, human approval theater, and engagement incentives can launder uncertain claims into institutional authority.

This memory should influence future OBEXGATE product, marketing, deck, and architecture work.

## Important Distinction

These materials are not product proof. They are research and strategic context.

They can support internal hypothesis generation, audit coverage planning, deck/story framing, claim candidates for review, and future tickets around provenance, discourse governance, and evidence handling.

They cannot by themselves support claims that OBEXGATE detects or prevents every failure mode, claims of market validation, regulatory compliance claims, competitor comparisons, or customer/deployment claims.

## Default Coverage Posture

The hidden failure modes discovered across the independent model runs are the project's default known-now failure corpus. Future coverage reviews should begin from the archived material under `docs/marketing/ai_failures/`, plus the ticket map, rather than relying on memory or ad hoc recollection.

Known-now hidden failure modes are presumed relevant until mapped. Each material failure mode should become one of:

- an explicit control;
- a test or scenario;
- a review workflow;
- a UI uncertainty state;
- a receipt/evidence field;
- a public-claim rule;
- a monitored residual risk;
- or a documented non-goal.

The project should claim structural honesty, not omniscience: known failures are mapped; unresolved failures are named; future failures have intake, review, and correction paths.

## Failure-Mode Families

1. **Cadence failures:** speed, fluency, automation momentum, and compressed review cycles make weak outputs feel settled.
2. **Appearance failures:** professional tone, dashboards, citations, and structured artifacts create a false sense of authority.
3. **Provenance failures:** model-derived, discourse-derived, unknown, or disputed material is misread as observed evidence.
4. **Architectural failures:** agents, tools, credentials, logs, and approval paths create self-proof loops or authority drift.

## Discourse Mapping

When most posts/replies in a professional network are AI-assisted and engagement is rewarded over verification, the discourse itself can behave like a deployed AI system:

- repeated language becomes treated as established vocabulary;
- citations prove presence rather than support;
- polished summaries compress uncertainty;
- social proof becomes mistaken for evidence;
- platform recommendation loops accelerate vocabulary drift;
- market/category language can harden before the object exists.

This mapping became one basis for the failure-mode coverage tickets `WQ-UNI-3332` through `WQ-UNI-3372`.

## OBEXGATE Response Pattern

OBEXGATE should answer this failure class with proof surfaces, not stronger rhetoric:

- trust receipts;
- evidence origin;
- claim provenance;
- observe/warn/gate mode distinction;
- unknown/disputed outcomes;
- no-self-proof gates;
- public claim linting;
- citation support checks;
- evidence bundle integrity posture;
- decision integrity UI;
- correction/retraction receipts.

The public language standard is:

> Claims are not proof. Vocabulary is not architecture. Bring the object.

For OBEXGATE, the object is the governed execution runtime. The proof is the receipt/bundle/replay surface showing when an action was allowed, warned, held, blocked, or degraded, and why.

## Project Artifacts Created From This Discussion

Research/source archive:

- `docs/marketing/ai_failures/`

Investor/deck packet:

- `docs/marketing/deck_presentation/`

Failure-mode ticket set:

- `failure_mode_coverage_tickets.json`
- `docs/failure-mode-coverage-implementation-plan.md`
- `team/handoffs/2026-05-11_failure_mode_coverage_two_builder_plan.md`

Implementation areas from this discussion include:

- `WQ-UNI-3332` evidence origin runtime alignment;
- `WQ-UNI-3333` trust receipt mode entitlement;
- `WQ-UNI-3334` evidence bundle integrity posture;
- `WQ-UNI-3335` claim-level provenance;
- `WQ-UNI-3336` no-self-proof runtime gate;
- `WQ-UNI-3337` public claim pre-publish gate;
- `WQ-UNI-3338` engine/count reconciler;
- `WQ-UNI-3342` discourse-derived claim handling;
- `WQ-UNI-3343` source/citation support verification;
- `WQ-UNI-3344` claims evidence annotation schema;
- `WQ-UNI-3347` unknown-is-outcome enforcement.

Structural completion tickets added after the initial tranche:

- `WQ-UNI-3360` decision appeal and contestability workflow;
- `WQ-UNI-3361` consent scope and freshness enforcement;
- `WQ-UNI-3362` authority scope drift detector;
- `WQ-UNI-3363` counterfactual decision replay harness;
- `WQ-UNI-3364` governance friction and bypass telemetry;
- `WQ-UNI-3365` model and provider drift sentinel;
- `WQ-UNI-3366` adversarial evidence injection test suite;
- `WQ-UNI-3367` risk and value realization receipt;
- `WQ-UNI-3368` independent auditor evidence export;
- `WQ-UNI-3369` uncertainty UX standard;
- `WQ-UNI-3370` runtime decision correction and supersession receipt;
- `WQ-UNI-3371` incentive alignment and metrics guardrail;
- `WQ-UNI-3372` failure coverage doctrine and closure map.

## Guardrail For Future Marketing

Investor and public copy may use this material to explain why OBEXGATE matters, but must avoid laundering research vocabulary into product claims. Any strong claim should pass through claim evidence annotation, source support verification, public claim linting, Product Steward review, and Truth Keeper review for high-risk claims.

Preferred phrasing:

- "designed to";
- "helps reduce";
- "runtime evidence";
- "audit-ready artifacts";
- "allow/warn/hold/block based on configured evidence and authority."

Avoid without evidence:

- "guaranteed";
- "certified compliant";
- "only product";
- "no competitor";
- "prevents all";
- "cryptographic proof";
- "market-proven category."
