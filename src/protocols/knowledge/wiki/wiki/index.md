# Index

_authority: operational_
_Updated: 2026-04-08 (auto-ingest — 6 files)_

This file is the primary navigation catalog for the wiki. The LLM reads it at the start of every query and updates it on every ingest. Do not summarize canonical content here — link and describe only.

---

## Entities

<!-- One entry per file in wiki/entities/ -->
<!-- Format: - [Entity Name](entities/entity-name.md) — one-line description -->

- [Orin Blade](entities/orin-blade.md) — Named identity and foundational operating principles (Orin, Blade, SOUL)
- [Host Router](entities/host-router.md) — Command routing layer that intercepts and validates slash-prefixed commands
- [Work Queue](entities/work-queue.md) — Single authority for work item selection and sequencing
- [Product Steward](entities/product-steward.md) — Role that classifies signals and routes work to appropriate owner
- [Architect](entities/architect.md) — Role that defines system structure and boundaries for structural design work
- [Engineering](entities/engineering.md) — Role that implements scoped changes within declared constraints
- [QA Tester](entities/qa-tester.md) — Role that validates implementations against spec, scope, and behavioral constraints
- [Claude Adapter](entities/claude-adapter.md) — Host-specific behavioral correction layer for Claude
- [GPT Adapter](entities/gpt-adapter.md) — Host-specific behavioral correction layer for GPT
- [Role Definitions](entities/role-definitions.md) — Canonical role descriptions, prompts, and handoff schema for the InnerLight operating team

---

## Concepts

<!-- One entry per file in wiki/concepts/ -->
<!-- Format: - [Concept Name](concepts/concept-name.md) — one-line description -->

- [Adapters](concepts/adapters.md) — Host-specific behavioral correction layers for Claude, GPT, and Grok
- [Commands](concepts/commands.md) — Executable surface of InnerLight; slash-prefixed command interface
- [Schemas](concepts/schemas.md) — Structured output contracts for all registered commands
- [Artifact Builder](concepts/builder.md) — Post-schema build execution for artifact-producing commands like `/client`
- [Governance Overview](concepts/governance-overview.md) — Work queue routing, signal classification, and role chain execution
- [Host Wrapper Specification](concepts/host.md) — Pre-model routing and enforcement layer ensuring deterministic command execution
- [Identity](concepts/identity.md) — Who InnerLight is (Orin Blade), foundational principles (SOUL), and user interface (USER)
- [Router — Command Router](concepts/router.md) — Host-side routing layer that intercepts and validates slash-prefixed commands
- [PDF Themes](concepts/themes.md) — Approved visual theme modes for InnerLight client PDF artifacts
- [Bootstrap Installation](concepts/docs-install.md) — Drag-and-drop bootstrap setup for InnerLight in new projects
- [System Layers](concepts/docs-system-layers.md) — Layered architecture and separation of responsibility across canonical, runtime, distributions, and docs
- [Runpack Specifications](concepts/docs-runpack-spec.md) — Host-specific distribution structure and parity requirements for Claude, GPT, Grok
- [System Maturity Map](concepts/docs-maturity-map.md) — Maturity grid tracking spec, runtime, and authority completeness across system areas
- [Project One-Sheet](concepts/docs-project-one-sheet.md) — InnerLight OS overview, runtime status, open tickets, and development workflow
- [AI Failure Modes And Discourse Failure Memory](concepts/ai-failure-modes-discourse-memory.md) — 2026-05-11 memory for hidden AI failure modes, discourse applicability, OBEXGATE proof surfaces, and marketing guardrails
- [Shared Reality Gate](concepts/docs-shared-reality-gate.md) — Prevent premature convergence by establishing shared reality before path commitment
- [Work Queue Ticket Conventions](concepts/docs-work-queue-tickets.md) — How to write well-formed work queue items with clear scope and success criteria
- [Ownership Lane Validation](concepts/docs-ownership-validation.md) — Validation results confirming correct ownership routing across all execution lanes
- [InnerLight OS Whitepaper](concepts/innerlight-os-whitepaper.md) — Verification-constrained execution runtime with execution boundary, admissibility, and state mutation enforcement
- [InnerLight OS Whitepaper v4 — With Runtime Response](concepts/innerlight-os-whitepaper-v4-response.md) — Whitepaper v4 plus first-person runtime reflection on governance contracts; operational status confirmed complete 2026-04-05
- [Admissibility](concepts/admissibility.md) — Pre-existence admissibility invariant, global state classification schema, non-authoritative elimination, construction gates, and queue ingestion gate
- [Admissibility Schema](concepts/admissibility-schema.md) — WQ-146: formal schema for admissibility evaluation (authority, state, consequence bounds) with three output states (admissible, inadmissible, unresolved)
- [Admissibility Independence](concepts/admissibility-independence.md) — WQ-144: non-derivability invariant; execution path cannot satisfy its own admissibility evaluation
- [Denial as Artifact](concepts/denial-as-artifact.md) — WQ-147: blocked transitions must produce a provable non-event DenialRecord with external verifiability
- [Layer Separation Boundary](concepts/layer-separation-boundary.md) — Structural separation between persistence execution layer (WQ-117) and role pipeline layer; falsifiability requirement scoped to persistence only
- [Agent Activation Authority](concepts/agent-activation-authority.md) — Write authority for agent_topology; OS signal classifier is the sole writer; mediation layer reads only
- [Extended Admissibility Invariant](concepts/governance-admissibility-invariant-extended.md) — WQ-111: extends admissibility invariant to all influence-bearing state upstream of the execution boundary
- [Candidate Formation Admissibility](concepts/governance-candidate-formation-admissibility.md) — WQ-112: admissibility rules for upstream state formation; inadmissible inputs produce inadmissible candidates
- [Persistence Layer Governance](concepts/governance-persistence-layer.md) — WQ-113 + WQ-118: governance and construction rules for memory events, knowledge layers, and derived artifacts
- [Queue, Source, and Formation Admissibility](concepts/governance-queue-source-formation.md) — WQ-114 + WQ-115 + WQ-116: queue admission, source resolution, and unified formation-time admissibility contracts
- [Candidate State Schema](concepts/governance-candidate-state-schema.md) — WQ-117: canonical schema for candidate_state with structural gates enforcing provenance and authority binding
- [Work Queue Item Schema](concepts/governance-work-queue-item-schema.md) — WQ-119: canonical schema for work queue items; structurally prevents ungrounded items from reaching open status
- [Authority Legitimacy Contract](concepts/governance-authority-legitimacy.md) — WQ-165: pre-adjudication layer requiring authority legitimacy before any admissibility evaluation begins
- [Bind-Time Constraint Layer](concepts/governance-bind-time-constraint-layer.md) — WQ-145: three named bind points enforcing admissibility at routing, commit, and execution boundaries
- [Boundary Re-entry Contract](concepts/governance-boundary-reentry.md) — WQ-156: ExternalArtifactEnvelope schema and classification rules preventing loopback contamination
- [Canonical State Mutation Governance](concepts/governance-canonical-state-mutation.md) — WQ-152: write authority paths, snapshot semantics, tombstone protocol, and conflict resolution for canonical state
- [Operator Control Surface](concepts/governance-operator-control-surface.md) — WQ-161: human operator interaction boundary; operators inform, system decides; no direct state writes
- [Remediation Path](concepts/governance-remediation-path.md) — WQ-157: non-authoritative retry mechanism via RemediationProposal re-entering the admissibility pipeline
- [Surface Registry Enforcement](concepts/governance-surface-registry.md) — WQ-159: mandatory declaration layer; undeclared surfaces are rejected at build time and runtime
- [Version Interoperability](concepts/governance-version-interoperability.md) — WQ-160: cross-version decision reproducibility; mixed-version negotiation; fails closed on negotiation failure
- [Agent Definition Schema](concepts/governance-agent-definition-schema.md) — Canonical schema for execution team and client agents; archetype registry and validation rules
- [Domain Adaptation Contract](concepts/governance-domain-adaptation.md) — Structural contract for producing domain-adapted agent content from the /client build pipeline
- [InnerLight — Claude Handoff Document](concepts/docs-claude-handoff.md) — Complete build specification for product behavior, runtime, IA, UI states, storage model, and implementation constraints
- [New Runtime Packager Invocation](concepts/docs-new-runtime-packager.md) — Distribution-packager invocation parameters and constraints for v1_gpt_runpack
- [External-Origin Grounding Invariant](concepts/governance-external-grounding.md) — WQ-129: every admissibility proof must terminate in a verified external_origin source; self-grounded graphs are inadmissible
- [Cross-System Admissibility Contract](concepts/governance-cross-system-admissibility.md) — WQ-132: portable admissibility proofs independently verifiable by external systems without shared state
- [Governance Completeness Definition](concepts/governance-completeness.md) — WQ-136: six governance dimensions with closure proof requirements; Dimensions 1–4 closed, 5–6 architectural pending
- [Contract Resolution Integrity](concepts/governance-contract-resolution-integrity.md) — WQ-138: content-addressed contract references with hash-based resolution; name-based resolution prohibited
- [Commit Path Bypass Detection](concepts/governance-commit-path-bypass-detection.md) — WQ-139: Commit Authority boundary enforcement, bypass detection signals, and failure taxonomy
- [Immutable External Input Validation](concepts/governance-immutable-external-input.md) — WQ-140: capture, reconstruction, and drift detection for external-origin inputs used in admissibility proofs
- [Authority Root Independence](concepts/governance-authority-root-independence.md) — WQ-141: structural independence requirement for external verifiers; verifier_independence_declaration artifact
- [Terminology Consistency Enforcement](concepts/governance-terminology-consistency.md) — WQ-142: enforcement rules for "proof", "complete", "guarantee" to prevent overstated assurance claims
- [White Paper Claim-Evidence Audit](concepts/governance-whitepaper-claim-audit.md) — WQ-135: claim inventory mapping white paper governance claims to canonical evidence with correction specifications
- [Project Meta](concepts/project-meta.md) — CLAUDE.md work queue operating rules, README team system overview, OPERATOR_SHEET real session instructions
- [Behavioral Test Matrix](concepts/behavioral-test-matrix.md) — QA test matrix verifying correct posture, outcome state, and boundary compliance across behavioral spectrum
- [Session Flows](concepts/session-flows.md) — Canonical session flow specifications: first session, partial clarity, resistance, posture shift, surface emotion
- [Positioning and Boundary](concepts/positioning-and-boundary.md) — Canonical positioning language and trust boundary note (v2.0, March 31 2026)
- [Audit and Session Report](concepts/audit-and-session-report.md) — Capability audit and development session report as of March 29, 2026
- [Communications](concepts/communications.md) — LinkedIn post drafts and AI image generation prompts for external communications
- [Morning Briefings](concepts/morning-briefings.md) — Morning briefings March 31 – April 2, 2026: AI memory, competitive landscape, regulatory developments
- [Mastra Evaluation](concepts/mastra-evaluation.md) — Mastra Observer/Reflector vs. InnerLight memory architecture comparison
- [Obsidian Boundary Spec](concepts/obsidian-boundary-spec.md) — InnerLight × Obsidian architectural boundary: InnerLight thinks, Obsidian keeps, plugin translates
- [Prototype Architecture](concepts/prototype-architecture.md) — First prototype architecture: behavioral test rig with engine/harness separation
- [Claude Code Gap Analysis](concepts/claude-code-gap-analysis.md) — Gap analysis of Claude Code applicability to InnerLight (March 31, 2026)
- [W3 Probe Packets](concepts/w3-probe-packets.md) — Context packet format probes for W3 context_shaped_interpretation behavior testing
- [Work Queue Status](concepts/work-queue-status.md) — Work queue status report (March 31) and migration record to innerlight_v_next/work_queue.md
- [Engineering Report 2026-04-07](concepts/engineering-report-2026-04-07.md) — Single-session engineering report: 37 tickets (WQ-168–204), 958 tests, construction gates, observability, causal tracing, compression
- [InnerLight OS Whitepaper v7](concepts/innerlight-os-whitepaper-v7.md) — Whitepaper v7: WQ-084–165 closed, agent definition schema, domain adaptation, agent activation authority canonicalized
- [InnerLight OS Whitepaper v8](concepts/innerlight-os-whitepaper-v8.md) — Whitepaper v8: governance-complete, WQ-084–204 closed, 958 tests, all six governance dimensions closed
- [AI Ecosystem Architecture](concepts/ai-ecosystem-architecture.md) — Standalone 26-agent layered architecture with central orchestrator and five layer coordinators
- [AI Ecosystem System Prompts](concepts/ai-ecosystem-system-prompts.md) — Deployable system prompts for all 26 agents with failure packets, trace emitter, and loop termination
- [Session Compression Contract](concepts/governance-session-compression.md) — WQ-201: compression triggers, day-window summarization, append-only preservation, schema amendment

---

## Decisions

<!-- One entry per file in wiki/decisions/ -->
<!-- Format: - [Decision Title](decisions/decision-title.md) — YYYY-MM-DD | open/closed -->

- [Decision Log](decisions/decision-log.md) — Consolidated log of architectural and structural decisions (6 entries, 2026-03-22 to 2026-04-03)
- [ADR: Structured Memory Over Context Windows](decisions/adr-structured-memory-over-context-windows.md) — 2026-03-31 | closed — structured YAML packets over large context windows; validated by Llama 4 Scout 10M context evidence
- [WQ-036: Runtime Primitives Decision Memo](decisions/wq-036-runtime-primitives.md) — 2026-03-31 | closed — Hooks, Skills, MCP investigation; planned files not yet in codebase

---

## Handoffs

<!-- One entry per file in wiki/handoffs/ -->
<!-- Format: - [Handoff Title](handoffs/handoff-title.md) — YYYY-MM-DD | from → to -->

- [Add Comment Header — Runtime Entrypoint](handoffs/add-comment-header-runtime-entrypoint-wired.md) — 2026-03-22 | Product Steward → Engineering
- [Confirm Runtime State Folder](handoffs/confirm-runtime-state-folder.md) — 2026-03-22 | Product Steward → Architect
- [Grok Runtime Integration](handoffs/grok-runtime-integration.md) — 2026-03-22 | Engineering → QA Tester
- [Host Router Theme Compliance — Declare Exclusion](handoffs/host-router-theme-compliance-exclusion.md) — 2026-03-22 | Product Steward → Architect
- [Host Router Theme Compliance Exclusion — Implementation](handoffs/host-router-theme-compliance-exclusion-routed.md) — 2026-03-22 | Architect → Engineering
- [Validate Runpack Exclusions](handoffs/validate-runpack-exclusions.md) — 2026-03-22 | Product Steward → QA Tester
- [Add Exclusion Rule — Host Router Theme Compliance](handoffs/add-exclusion-rule-host-router-theme-compliance.md) — 2026-03-23 | Product Steward → Architect
- [Align /runtime Output with Schema](handoffs/align-runtime-output-schema.md) — 2026-03-23 | Product Steward → Product Steward
- [Attempt Package — Missing Required File](handoffs/attempt-package-missing-required-file.md) — 2026-03-23 | Product Steward → Distribution Packager
- [Execute Live Multi-Role Chain](handoffs/execute-live-multi-role-chain.md) — 2026-03-23 | Product Steward → Engineering
- [Fix RUNTIME_ROOT in Grok Host Wrapper](handoffs/fix-runtime-root-grok-host-wrapper.md) — 2026-03-23 | Product Steward → Engineering
- [Force RTK Path](handoffs/force-rtk-path.md) — 2026-03-23 | Product Steward → QA Tester
- [Runtime State Layer — Structural Decision](handoffs/runtime-state-layer-decision.md) — 2026-03-23 | Product Steward → Architect
- [Validate Grok Host Shim Integration](handoffs/validate-grok-host-shim-integration.md) — 2026-03-23 | Product Steward → QA Tester
- [Load and Inject Canonical Identity Context](handoffs/identity-context-loader.md) — 2026-03-27 | Product Steward → Engineering
- [Lock Core Identity Foundation](handoffs/lock-core-identity-foundation.md) — 2026-03-27 | Product Steward → Architect
- [Architect — Command Classification Boundaries](handoffs/architect-command-classification-boundaries.md) — 2026-04-03 | Product Steward → Architect

---

## Queries

<!-- One entry per file in wiki/queries/ -->
<!-- Format: - [Query Slug](queries/query-slug.md) — YYYY-MM-DD | question summary -->

- [Governance in the Project](queries/governance-in-the-project.md) — 2026-04-05 | How governance shows across work routing, role chain, and execution boundaries
- [What Are Entities](queries/what-are-entities.md) — 2026-04-05 | Definition, current state, and candidates for entity pages
- [Project Status](queries/project-status-2026-04-05.md) — 2026-04-05 | Current status: architecture, wiki, and governance (WQ-111 through WQ-115)
- [Governance Implementation Progress](queries/governance-implementation-2026-04-07.md) — 2026-04-07 | 8 construction gate tickets (WQ-168–175): source artifact classes, authority tracking, provenance, source references
- [Project Status](queries/project-status-2026-04-07.md) — 2026-04-07 | Full session status: 26 tickets, 882 tests, enforcement + observability + distribution closed
- [AI Governance Structure for Honesty](queries/ai-governance-structure-for-honesty.md) — 2026-05-09 | Conversation-derived marketing source on execution boundaries, model honesty, and high-risk AI governance

---

## IP Lineage

<!-- One entry per canonical IP lineage page -->
<!-- Format: - [Page Title](../canonical/page-name.md) — one-line description -->

- [EVF Consequence Ownership Bridge](../canonical/evf_consequence_ownership_bridge.md) — WQ-UNI-274: Maps EVF paper concepts to WQ-UNI-176 consequence ownership contract; bridges academic framework to runtime instantiation
- [WQ-UNI-176 SITG Triplet Reference](../canonical/wq-uni-176_sitg_triplet.md) — WQ-UNI-274: Documents WQ-UNI-176 as the SITG triplet (Subject-Instrument-Target) implementation for violation tracking

---

## Sources Ingested

<!-- One entry per file in raw/ that has been processed -->
<!-- Format: - [filename](../raw/filename.md) — YYYY-MM-DD | one-line summary -->

### Adapters (4 files)

- [adapters--claude_adapter.md](../raw/adapters--claude_adapter.md) — 2026-04-05 | Claude-specific drift corrections (explanation, preamble, runtime claims)
- [adapters--generic_adapter.md](../raw/adapters--generic_adapter.md) — 2026-04-05 | Shared execution layer across all hosts (command activation, grounding, intervention)
- [adapters--gpt_adapter.md](../raw/adapters--gpt_adapter.md) — 2026-04-05 | GPT-specific drift corrections (architecture summaries, simulation, development collaboration mode)
- [adapters--grok_adapter.md](../raw/adapters--grok_adapter.md) — 2026-04-05 | Grok-specific drift corrections (theatrical phrasing, schema drift, invented values)

### Builder (1 file)

- [builder--artifact_builder.md](../raw/builder--artifact_builder.md) — 2026-04-05 | Post-schema build execution stages for artifact-producing commands; Build Mode vs Portable Mode

### Commands (1 file)

- [commands--command_registry.md](../raw/commands--command_registry.md) — 2026-04-05 | Canonical command registry; public, developer, and legacy commands

### Canonical Governance (3 files)

- [canonical--governance--admissibility_schema.md](../raw/canonical--governance--admissibility_schema.md) — 2026-04-06 | Admissibility schema (WQ-146): formal authority/state/consequence-bounds → admissible/inadmissible/unresolved function
- [canonical--governance--admissibility_independence.md](../raw/canonical--governance--admissibility_independence.md) — 2026-04-06 | Non-derivability invariant (WQ-144): execution path cannot reach, override, or satisfy its own admissibility evaluation
- [canonical--governance--denial_as_artifact.md](../raw/canonical--governance--denial_as_artifact.md) — 2026-04-06 | Denial as artifact (WQ-147): blocked transitions must produce externally verifiable DenialRecord; silent failures are governance violations

### Governance (29 files)

- [governance--bridge_packet.md](../raw/governance--bridge_packet.md) — 2026-04-05 | Structured data contract between MCP host and InnerLight runtime
- [governance--command_skill_boundary.md](../raw/governance--command_skill_boundary.md) — 2026-04-05 | Skill definition for bridge packet; defines scope and authority
- [governance--context_discipline.md](../raw/governance--context_discipline.md) — 2026-04-05 | Context handling rules and discipline
- [governance--escalation_rules.md](../raw/governance--escalation_rules.md) — 2026-04-05 | Rules for escalating work through role chain
- [governance--execution_hooks.md](../raw/governance--execution_hooks.md) — 2026-04-05 | Execution lifecycle hooks and trigger points
- [governance--execution_layer_rules.md](../raw/governance--execution_layer_rules.md) — 2026-04-05 | Rules governing execution layer behavior
- [governance--execution_permissions.md](../raw/governance--execution_permissions.md) — 2026-04-05 | Permission rules for command and work item execution
- [governance--governance_router.md](../raw/governance--governance_router.md) — 2026-04-05 | Work queue routing, signal classification, and role chain sequencing
- [governance--outcome_boundary.md](../raw/governance--outcome_boundary.md) — 2026-04-05 | Boundary defining acceptable outcomes for work items
- [governance--queue_rules.md](../raw/governance--queue_rules.md) — 2026-04-05 | Rules for work queue selection and processing
- [governance--regression_tracker.md](../raw/governance--regression_tracker.md) — 2026-04-05 | Tracking and regression testing across system changes
- [governance--support_layer_rules.md](../raw/governance--support_layer_rules.md) — 2026-04-05 | Rules for support layer execution and responsibilities
- [governance--transport_boundary.md](../raw/governance--transport_boundary.md) — 2026-04-05 | Data transport boundaries and contract guarantees
- [governance--truth_boundary.md](../raw/governance--truth_boundary.md) — 2026-04-05 | Truth boundary definition and enforcement
- [governance--validation_authority.md](../raw/governance--validation_authority.md) — 2026-04-05 | Authority for validation and verification operations
- [governance--validation_layer_rules.md](../raw/governance--validation_layer_rules.md) — 2026-04-05 | Rules for validation layer execution
- [governance--work_queue_skill.md](../raw/governance--work_queue_skill.md) — 2026-04-05 | Skill definition for work queue processing
- [governance--pre_existence_admissibility_invariant.md](../raw/governance--pre_existence_admissibility_invariant.md) — 2026-04-05 | Pre-existence admissibility invariant (WQ-122): inadmissible state is unrepresentable; construction failure is the complete outcome
- [governance--global_state_classification_schema.md](../raw/governance--global_state_classification_schema.md) — 2026-04-05 | Global state classification schema (WQ-123): unified existence contract, CONSTRUCTABLE_CLASSES enumeration, per-state-class existence gating rules
- [governance--non_authoritative_elimination.md](../raw/governance--non_authoritative_elimination.md) — 2026-04-05 | Non-authoritative elimination (WQ-124): binary authority rule — influence-bearing state is constructable-authoritative or does not exist
- [governance--white_paper_claim_audit.md](../raw/governance--white_paper_claim_audit.md) — 2026-04-05 | White paper claim-evidence audit (WQ-135): maps governance completeness claims to canonical evidence; identifies unsupported or overstated claims
- [governance--governance_completeness_definition.md](../raw/governance--governance_completeness_definition.md) — 2026-04-05 | Governance completeness definition (WQ-136): six dimensions with closure proof requirements; Dimensions 1–4 closed, 5–6 architectural pending
- [governance--external_origin_grounding_invariant.md](../raw/governance--external_origin_grounding_invariant.md) — 2026-04-05 | External-origin grounding invariant (WQ-129): every proof must terminate in a verified external_origin source; self-grounded graphs fail admissibility
- [governance--cross_system_admissibility_contract.md](../raw/governance--cross_system_admissibility_contract.md) — 2026-04-05 | Cross-system admissibility contract (WQ-132): portable proof structure, independent verification rules, boundary representation
- [governance--contract_resolution_integrity.md](../raw/governance--contract_resolution_integrity.md) — 2026-04-05 | Contract resolution integrity (WQ-138): content-addressed references with SHA-256 hashes; name-based resolution prohibited
- [governance--commit_path_bypass_detection.md](../raw/governance--commit_path_bypass_detection.md) — 2026-04-05 | Commit path bypass detection (WQ-139): Commit Authority boundary, bypass signals, gate monopoly enforcement
- [governance--immutable_external_input_validation.md](../raw/governance--immutable_external_input_validation.md) — 2026-04-05 | Immutable external input validation (WQ-140): captured_input schema, reconstruction validation, drift detection
- [governance--authority_root_independence.md](../raw/governance--authority_root_independence.md) — 2026-04-05 | Authority root independence (WQ-141): structural independence of external verifiers; verifier_independence_declaration artifact
- [governance--terminology_consistency_enforcement.md](../raw/governance--terminology_consistency_enforcement.md) — 2026-04-05 | Terminology consistency enforcement (WQ-142): rules for "proof", "complete", "guarantee" to prevent overstated assurance
- [governance--layer_separation_boundary.md](../raw/governance--layer_separation_boundary.md) — 2026-04-06 | Layer separation boundary: persistence execution layer vs role pipeline layer; WQ-117 scoped to persistence only
- [governance--admissibility_invariant_extended.md](../raw/governance--admissibility_invariant_extended.md) — 2026-04-07 | Extended admissibility invariant (WQ-111): no influence-bearing state may act unless admissible or explicitly non-authoritative
- [governance--candidate_formation_admissibility.md](../raw/governance--candidate_formation_admissibility.md) — 2026-04-07 | Candidate formation admissibility (WQ-112): inadmissible inputs produce inadmissible candidates; provenance required at formation
- [governance--persistence_layer_governance.md](../raw/governance--persistence_layer_governance.md) — 2026-04-07 | Persistence layer governance (WQ-113): classifies memory/knowledge/artifact layers; governs admissible influence and isolation
- [governance--queue_admissibility_contract.md](../raw/governance--queue_admissibility_contract.md) — 2026-04-07 | Queue admissibility contract (WQ-114): work queue items must pass admissibility before reaching open status
- [governance--source_resolution_contract.md](../raw/governance--source_resolution_contract.md) — 2026-04-07 | Source resolution contract (WQ-115): governance-critical claims must resolve to raw/ or canonical/ directly
- [governance--formation_admissibility_contract.md](../raw/governance--formation_admissibility_contract.md) — 2026-04-07 | Formation-time admissibility contract (WQ-116): unified contract governing all three formation classes; structural impossibility is primary mechanism
- [governance--candidate_state_schema.md](../raw/governance--candidate_state_schema.md) — 2026-04-07 | Candidate state schema (WQ-117): canonical schema with provenance, authority context, source artifacts, and freshness marker required
- [governance--persistence_construction_rules.md](../raw/governance--persistence_construction_rules.md) — 2026-04-07 | Persistence construction rules (WQ-118): construction rules for memory events and derived artifacts; extends WQ-116 §3.2 and §3.4
- [governance--work_queue_item_schema.md](../raw/governance--work_queue_item_schema.md) — 2026-04-07 | Work queue item schema (WQ-119): canonical schema with admission-time grounding; structurally prevents ungrounded open items
- [governance--admissibility_independence.md](../raw/governance--admissibility_independence.md) — 2026-04-07 | Admissibility independence (WQ-144): raw governance version; non-derivability invariant with coupling vector audit
- [governance--admissibility_schema.md](../raw/governance--admissibility_schema.md) — 2026-04-07 | Admissibility schema (WQ-146): raw governance version; three-input schema with determinism rule and verification scenarios
- [governance--denial_as_artifact.md](../raw/governance--denial_as_artifact.md) — 2026-04-07 | Denial as artifact (WQ-147): raw governance version; DenialRecord schema and token model
- [governance--bind_time_constraint_layer.md](../raw/governance--bind_time_constraint_layer.md) — 2026-04-07 | Bind-time constraint layer (WQ-145): raw governance version; three bind points, execution token, cross-host enforcement
- [governance--boundary_reentry_contract.md](../raw/governance--boundary_reentry_contract.md) — 2026-04-07 | Boundary re-entry contract (WQ-156): raw governance version; ExternalArtifactEnvelope and loopback contamination prevention
- [governance--canonical_state_mutation_governance.md](../raw/governance--canonical_state_mutation_governance.md) — 2026-04-07 | Canonical state mutation governance (WQ-152): raw governance version; write authority paths and snapshot semantics
- [governance--operator_control_surface.md](../raw/governance--operator_control_surface.md) — 2026-04-07 | Operator control surface (WQ-161): raw governance version; operators inform, system decides
- [governance--remediation_path.md](../raw/governance--remediation_path.md) — 2026-04-07 | Remediation path (WQ-157): raw governance version; RemediationProposal schema and lifecycle
- [governance--surface_registry_enforcement.md](../raw/governance--surface_registry_enforcement.md) — 2026-04-07 | Surface registry enforcement (WQ-159): raw governance version; mandatory declaration layer for all execution surfaces
- [governance--version_interoperability.md](../raw/governance--version_interoperability.md) — 2026-04-07 | Version interoperability (WQ-160): raw governance version; cross-version replay and negotiation protocol
- [governance--authority_legitimacy_contract.md](../raw/governance--authority_legitimacy_contract.md) — 2026-04-07 | Authority legitimacy contract (WQ-165): raw governance version; five-question pre-adjudication legitimacy evaluation
- [governance--agent_definition_schema.md](../raw/governance--agent_definition_schema.md) — 2026-04-07 | Agent definition schema: canonical schema for execution team and client agents; archetype registry and validation
- [governance--domain_adaptation_contract.md](../raw/governance--domain_adaptation_contract.md) — 2026-04-07 | Domain adaptation contract: /client build pipeline structural contract for domain-adapted agent content

### Canonical Governance (additions — 8 files)

- [canonical--governance--authority_legitimacy_contract.md](../raw/canonical--governance--authority_legitimacy_contract.md) — 2026-04-07 | Authority legitimacy contract (WQ-165): canonical; pre-adjudication authority legitimacy layer
- [canonical--governance--bind_time_constraint_layer.md](../raw/canonical--governance--bind_time_constraint_layer.md) — 2026-04-07 | Bind-time constraint layer (WQ-145): canonical; three bind points across all hosts
- [canonical--governance--boundary_reentry_contract.md](../raw/canonical--governance--boundary_reentry_contract.md) — 2026-04-07 | Boundary re-entry contract (WQ-156): canonical; ExternalArtifactEnvelope; loopback contamination prevention
- [canonical--governance--canonical_state_mutation_governance.md](../raw/canonical--governance--canonical_state_mutation_governance.md) — 2026-04-07 | Canonical state mutation governance (WQ-152): canonical; write authority paths, snapshots, tombstones
- [canonical--governance--operator_control_surface.md](../raw/canonical--governance--operator_control_surface.md) — 2026-04-07 | Operator control surface (WQ-161): canonical; human operator interaction surface; HUMAN_BYPASS violation
- [canonical--governance--remediation_path.md](../raw/canonical--governance--remediation_path.md) — 2026-04-07 | Remediation path (WQ-157): canonical; RemediationProposal schema; non-authoritative retry
- [canonical--governance--surface_registry_enforcement.md](../raw/canonical--governance--surface_registry_enforcement.md) — 2026-04-07 | Surface registry enforcement (WQ-159): canonical; mandatory surface declaration; build-time and runtime enforcement
- [canonical--governance--version_interoperability.md](../raw/canonical--governance--version_interoperability.md) — 2026-04-07 | Version interoperability (WQ-160): canonical; version binding, compatibility classification, fails-closed negotiation

### Host (1 file)

- [host--host_wrapper_spec.md](../raw/host--host_wrapper_spec.md) — 2026-04-05 | Pre-model routing and enforcement layer (pre-router, registry validator, schema binder, execution bridge, completion enforcer)

### Identity (3 files)

- [identity--IDENTITY.md](../raw/identity--IDENTITY.md) — 2026-04-05 | System identity: Orin Blade (listener and blade)
- [identity--SOUL.md](../raw/identity--SOUL.md) — 2026-04-05 | Foundational operating principles (signal-first, talking stick rule, truth edge + meaning surface)
- [identity--USER.md](../raw/identity--USER.md) — 2026-04-05 | User interface principles (tone, constraint, interaction style)

### Router (3 files)

- [router--command_router.md](../raw/router--command_router.md) — 2026-04-05 | Host-side routing layer for slash-prefixed commands; validation, dispatch, status model
- [router--command_router_implementation_brief.md](../raw/router--command_router_implementation_brief.md) — 2026-04-05 | Implementation guidance and acceptance tests for command router
- [router--conversation_mediation_contract.md](../raw/router--conversation_mediation_contract.md) — 2026-04-05 | Contract governing signal context mediation between router and model
- [router--agent_activation_authority.md](../raw/router--agent_activation_authority.md) — 2026-04-06 | Agent activation authority contract: OS signal classifier is sole writer of agent_topology; defines evidence, lifecycle, and clear conditions

### Schemas (23 files)

- [schemas--adapter_propagation_contract.md](../raw/schemas--adapter_propagation_contract.md) — 2026-04-05 | Contract for propagating adapter context and state
- [schemas--admitted_output_boundary.md](../raw/schemas--admitted_output_boundary.md) — 2026-04-05 | Boundary definition for admitted output structures
- [schemas--artifact_lifecycle.md](../raw/schemas--artifact_lifecycle.md) — 2026-04-05 | Lifecycle states and transitions for artifacts
- [schemas--authority_context_contract.md](../raw/schemas--authority_context_contract.md) — 2026-04-05 | Contract for authority context propagation
- [schemas--boundary_topology.md](../raw/schemas--boundary_topology.md) — 2026-04-05 | Topological relationships between system boundaries
- [schemas--bridge_packet_schema.md](../raw/schemas--bridge_packet_schema.md) — 2026-04-05 | Structured input/output contract for bridge packet
- [schemas--commit_attestation_schema_v0_1.md](../raw/schemas--commit_attestation_schema_v0_1.md) — 2026-04-05 | Attestation schema for commit verification
- [schemas--commit_bound_contract_v0_2.md](../raw/schemas--commit_bound_contract_v0_2.md) — 2026-04-05 | Bound contract for commit execution
- [schemas--drift_detection_contract.md](../raw/schemas--drift_detection_contract.md) — 2026-04-05 | Contract for detecting and reporting drift
- [schemas--host_capability_contract.md](../raw/schemas--host_capability_contract.md) — 2026-04-05 | Contract defining host capability exposure and guarantees
- [schemas--innerlight_schemas.md](../raw/schemas--innerlight_schemas.md) — 2026-04-05 | Structured output contracts for all registered commands (public, developer, legacy)
- [schemas--memory_event_schema.md](../raw/schemas--memory_event_schema.md) — 2026-04-05 | Schema for memory events and persistence
- [schemas--memory_separation_contract.md](../raw/schemas--memory_separation_contract.md) — 2026-04-05 | Contract governing memory tier separation
- [schemas--memory_tier_definitions.md](../raw/schemas--memory_tier_definitions.md) — 2026-04-05 | Definitions of memory tiers (T1-T4)
- [schemas--mutation_surface_registry.md](../raw/schemas--mutation_surface_registry.md) — 2026-04-05 | Registry of all mutation surfaces in the system
- [schemas--packaging_readiness_states.md](../raw/schemas--packaging_readiness_states.md) — 2026-04-05 | States and transitions for packaging readiness
- [schemas--runtime_terminology.md](../raw/schemas--runtime_terminology.md) — 2026-04-05 | Canonical terminology definitions for runtime
- [schemas--self_defense_assertions.md](../raw/schemas--self_defense_assertions.md) — 2026-04-05 | Self-defense assertions and enforcement rules
- [schemas--skill_schema.md](../raw/schemas--skill_schema.md) — 2026-04-05 | Schema definition for skills
- [schemas--state_transition_model.md](../raw/schemas--state_transition_model.md) — 2026-04-05 | State machines and transition models
- [schemas--time_model_contract.md](../raw/schemas--time_model_contract.md) — 2026-04-05 | Contract for time representation and handling
- [schemas--verification_contract.md](../raw/schemas--verification_contract.md) — 2026-04-05 | Contract for verification operations
- [schemas--verification_engine_interface.md](../raw/schemas--verification_engine_interface.md) — 2026-04-05 | Interface for verification engine operations
- [schemas--verification_parity_suite.md](../raw/schemas--verification_parity_suite.md) — 2026-04-05 | Verification suite for parity checking

### Themes (1 file)

- [themes--pdf_theme_reference.md](../raw/themes--pdf_theme_reference.md) — 2026-04-05 | Approved PDF theme modes (dark, minimal, classic) for `/client` artifacts

### Docs (14 files)

- [docs--INSTALL.md](../raw/docs--INSTALL.md) — 2026-04-05 | Drag-and-drop bootstrap setup for new project environments
- [docs--InnerLight_Claude_Handoff.md](../raw/docs--InnerLight_Claude_Handoff.md) — 2026-04-05 | Build specification for product behavior, runtime, IA, UI states, storage model
- [docs--NewRuntimePackager.md](../raw/docs--NewRuntimePackager.md) — 2026-04-05 | Distribution packager invocation for v1_gpt_runpack packaging
- [docs--SYSTEM_LAYERS.md](../raw/docs--SYSTEM_LAYERS.md) — 2026-04-05 | Four-layer architecture (canonical, runtime, distributions, docs) with authority ordering
- [docs--WORKQUE_ITEMS.md](../raw/docs--WORKQUE_ITEMS.md) — 2026-04-05 | Ticket writing guide for well-formed work queue items
- [docs--WorkItemTicket_Template.md](../raw/docs--WorkItemTicket_Template.md) — 2026-04-05 | Work item template with source, goal, tasks, files, success criteria, constraints, owner
- [docs--claude_runpack_spec.md](../raw/docs--claude_runpack_spec.md) — 2026-04-05 | Claude runpack specification including canonical layer, runtime layer, and Claude host shim
- [docs--grok_runpack_manifest.md](../raw/docs--grok_runpack_manifest.md) — 2026-04-05 | Grok runpack manifest with included shim files and explicit exclusions
- [docs--innerlight_one_sheet_shared_reality_and_batch_ingestion.md](../raw/docs--innerlight_one_sheet_shared_reality_and_batch_ingestion.md) — 2026-04-05 | Shared reality gate concept; prevent premature convergence before shared reality established
- [docs--innerlight_work_queue_tickets.md](../raw/docs--innerlight_work_queue_tickets.md) — 2026-04-05 | Decomposed work queue items (migrated to work_queue.md canonical source)
- [docs--maturity_map.md](../raw/docs--maturity_map.md) — 2026-04-05 | System maturity grid tracking spec, runtime, and authority across six key areas
- [docs--ownership_lane_validation_executive_summary.md](../raw/docs--ownership_lane_validation_executive_summary.md) — 2026-04-05 | Ownership validation results confirming deterministic lane routing
- [docs--ownership_lane_validation_full_results.md](../raw/docs--ownership_lane_validation_full_results.md) — 2026-04-05 | Full validation test results for five ownership lanes (Profile, Capability, Renderer, Build, Verifier)
- [docs--project_one_sheet.md](../raw/docs--project_one_sheet.md) — 2026-04-05 | InnerLight OS overview, system status, recent closures, open tickets, development workflow

### Handoff Packets (17 files)

- [handoff_packets--2026-03-22_add_comment_header_runtime_entrypoint_wired.md](../raw/handoff_packets--2026-03-22_add_comment_header_runtime_entrypoint_wired.md) — 2026-04-05 | Add comment header to runtime_entrypoint_wired.py
- [handoff_packets--2026-03-22_confirm_runtime_state_folder.md](../raw/handoff_packets--2026-03-22_confirm_runtime_state_folder.md) — 2026-04-05 | Confirm runtime_state folder as valid independent layer
- [handoff_packets--2026-03-22_grok_runtime_integration.md](../raw/handoff_packets--2026-03-22_grok_runtime_integration.md) — 2026-04-05 | Complete Grok host shim integration (implementation complete)
- [handoff_packets--2026-03-22_host_router_theme_compliance_exclusion.md](../raw/handoff_packets--2026-03-22_host_router_theme_compliance_exclusion.md) — 2026-04-05 | Declare exclusion rule for host_router_theme_compliance.py
- [handoff_packets--2026-03-22_host_router_theme_compliance_exclusion_routed.md](../raw/handoff_packets--2026-03-22_host_router_theme_compliance_exclusion_routed.md) — 2026-04-05 | Implement exclusion rule updates in SYSTEM_LAYERS.md
- [handoff_packets--2026-03-22_validate_runpack_exclusions.md](../raw/handoff_packets--2026-03-22_validate_runpack_exclusions.md) — 2026-04-05 | Validate runpack builds exclude all diagnostics and sweep files
- [handoff_packets--2026-03-23_add_exclusion_rule_host_router_theme_compliance.md](../raw/handoff_packets--2026-03-23_add_exclusion_rule_host_router_theme_compliance.md) — 2026-04-05 | Define canonical exclusion rule for theme compliance validation sweep
- [handoff_packets--2026-03-23_align_runtime_output_schema.md](../raw/handoff_packets--2026-03-23_align_runtime_output_schema.md) — 2026-04-05 | Close /runtime schema alignment as already resolved
- [handoff_packets--2026-03-23_attempt_package_missing_required_file.md](../raw/handoff_packets--2026-03-23_attempt_package_missing_required_file.md) — 2026-04-05 | Validate distribution-packager halts on missing required file
- [handoff_packets--2026-03-23_execute_live_multi_role_chain.md](../raw/handoff_packets--2026-03-23_execute_live_multi_role_chain.md) — 2026-04-05 | Execute multi-role chain with grok RUNTIME_ROOT fix as driving unit
- [handoff_packets--2026-03-23_fix_runtime_root_grok_host_wrapper.md](../raw/handoff_packets--2026-03-23_fix_runtime_root_grok_host_wrapper.md) — 2026-04-05 | Correct RUNTIME_ROOT in grok_host_wrapper.py to enable command routing
- [handoff_packets--2026-03-23_force_rtk_path.md](../raw/handoff_packets--2026-03-23_force_rtk_path.md) — 2026-04-05 | Create bounded validation scenario triggering runtime-truth-keeper execution
- [handoff_packets--2026-03-23_runtime_state_layer_decision.md](../raw/handoff_packets--2026-03-23_runtime_state_layer_decision.md) — 2026-04-05 | Declare runtime_state as fifth root-level layer with purpose and lifecycle
- [handoff_packets--2026-03-23_validate_grok_host_shim_integration.md](../raw/handoff_packets--2026-03-23_validate_grok_host_shim_integration.md) — 2026-04-05 | Validate Grok host shim against five integration verification checks
- [handoff_packets--2026-03-27_identity_context_loader.md](../raw/handoff_packets--2026-03-27_identity_context_loader.md) — 2026-04-05 | Load and inject canonical identity context into runtime
- [handoff_packets--2026-03-27_lock_core_identity_foundation.md](../raw/handoff_packets--2026-03-27_lock_core_identity_foundation.md) — 2026-04-05 | Create and lock three identity files (SOUL, IDENTITY, USER)
- [handoff_packets--architect_command_classification_boundaries.md](../raw/handoff_packets--architect_command_classification_boundaries.md) — 2026-04-05 | Define structural decisions for command classification, multiline routing, and /client readiness

### PDF Documents (1 file)

- [pdf--InnerLight_OS_Final_Full_With_Boundary_v2.md](../raw/pdf--InnerLight_OS_Final_Full_With_Boundary_v2.md) — 2026-04-05 | Verification-constrained execution runtime whitepaper

### Meta / Operational (3 files)

- [CLAUDE.md](../raw/CLAUDE.md) — 2026-04-05 | Work queue operating rules for LLM agents in innerlight_v_next
- [README.md](../raw/README.md) — 2026-04-05 | Team system README: innerlight_team (orchestration) vs innerlight_v_next (runtime)
- [OPERATOR_SHEET.md](../raw/OPERATOR_SHEET.md) — 2026-04-05 | Real session operator instructions — run sessions without interpretation or noise

### ADR (1 file)

- [adr-structured-memory-over-context-windows.md](../raw/adr-structured-memory-over-context-windows.md) — 2026-04-05 | Architecture decision: structured YAML memory layers over brute-force context windows; reinforced by Llama 4 Scout evidence

### Role Definitions (5 files)

- [architect.md](../raw/architect.md) — 2026-04-05 | Architect role definition: structural boundaries, authority alignment, handoff to Engineering
- [role_descriptions.md](../raw/role_descriptions.md) — 2026-04-05 | Canonical role descriptions for full InnerLight operating team
- [role_prompts.md](../raw/role_prompts.md) — 2026-04-05 | Canonical activation prompts for each InnerLight role
- [role_handoff_schema.md](../raw/role_handoff_schema.md) — 2026-04-05 | Handoff packet schema used across all role transitions
- [runtime_truth_keeper.md](../raw/runtime_truth_keeper.md) — 2026-04-05 | Runtime Truth Keeper role: truth validation after QA, no implementation or packaging

### Core Execution (2 files)

- [core_execution_loop.md](../raw/core_execution_loop.md) — 2026-04-05 | Full role chain execution loop with pass/fail flow
- [behavioral_test_matrix.md](../raw/behavioral_test_matrix.md) — 2026-04-05 | QA test matrix for posture, outcome state, and boundary compliance

### Session Flows (5 files)

- [first_session_flow.md](../raw/first_session_flow.md) — 2026-04-05 | First-session flow: Guide posture, empty vault, root_cause_identified outcome
- [session_flow_partial_clarity.md](../raw/session_flow_partial_clarity.md) — 2026-04-05 | Returning user with strong thread history; stress test: add value without over-processing
- [session_flow_resistance.md](../raw/session_flow_resistance.md) — 2026-04-05 | Returning user deflects and resists; Witness posture, no pushing
- [session_flow_t4_posture_shift.md](../raw/session_flow_t4_posture_shift.md) — 2026-04-05 | Resistance softens mid-session; Witness → Guide shift must follow user's pace
- [session_flow_t5_surface_emotion.md](../raw/session_flow_t5_surface_emotion.md) — 2026-04-05 | User arrives with feeling, not topic; honest surface_recognition without inflation

### Positioning and Communications (7 files)

- [innerlight-positioning.md](../raw/innerlight-positioning.md) — 2026-04-05 | Canonical positioning language v2.0
- [innerlight-boundary-note.md](../raw/innerlight-boundary-note.md) — 2026-04-05 | Trust boundary note v2.0: not therapy, not coaching, not mental health
- [linkedin-post-2026-03-31.md](../raw/linkedin-post-2026-03-31.md) — 2026-04-05 | LinkedIn post: multi-host runtime across 5 providers with verified execution proofs
- [linkedin-post-architecture.md](../raw/linkedin-post-architecture.md) — 2026-04-05 | LinkedIn post: four-layer architecture with cognitive ownership constraint
- [linkedin-post-draft.md](../raw/linkedin-post-draft.md) — 2026-04-05 | LinkedIn draft: Claude Code gap analysis development narrative
- [chatgpt-image-prompt.md](../raw/chatgpt-image-prompt.md) — 2026-04-05 | LinkedIn header image prompt: translucent silhouette with geometric lattice
- [chatgpt-image-prompt-v2.md](../raw/chatgpt-image-prompt-v2.md) — 2026-04-05 | LinkedIn header image prompt v2: team around table with floating architecture diagram

### Morning Briefings (3 files)

- [morning-briefing-2026-03-31.md](../raw/morning-briefing-2026-03-31.md) — 2026-04-05 | March 31 briefing: Mastra compression, agent memory market, competitive landscape
- [morning_briefing_2026-04-01.md](../raw/morning_briefing_2026-04-01.md) — 2026-04-05 | April 1 briefing: Jimini Health $17M raise, AI therapy competitive signal
- [morning-briefing-2026-04-02.md](../raw/morning-briefing-2026-04-02.md) — 2026-04-05 | April 2 briefing: xMemory stealth launch, schema-first memory architecture validation

### Architecture and Analysis (5 files)

- [mastra-observer-reflector-evaluation.md](../raw/mastra-observer-reflector-evaluation.md) — 2026-04-05 | Mastra Observer/Reflector vs InnerLight memory architecture evaluation
- [claude_code_gap_analysis.md](../raw/claude_code_gap_analysis.md) — 2026-04-05 | Claude Code gap analysis: permission gates, app state, integrity checking, persistent memory
- [prototype_architecture.md](../raw/prototype_architecture.md) — 2026-04-05 | First prototype: behavioral test rig with engine/harness separation
- [obsidian_boundary_spec.md](../raw/obsidian_boundary_spec.md) — 2026-04-05 | InnerLight × Obsidian boundary: thinks/keeps/translates ownership model
- [innerlight_audit_report.md](../raw/innerlight_audit_report.md) — 2026-04-05 | Capability audit: 10 commands, 3 host shims, 6 agents, 5 signal categories

### Session and Development Reports (3 files)

- [innerlight_session_report.md](../raw/innerlight_session_report.md) — 2026-04-05 | Development session report: multi-host output parity investigation
- [w3_probe_packets.md](../raw/w3_probe_packets.md) — 2026-04-05 | W3 probe: three context packet formats testing context_shaped_interpretation behavior
- [work-queue-status-2026-03-31.md](../raw/work-queue-status-2026-03-31.md) — 2026-04-05 | Work queue status March 31: all 12 tickets closed, zero open

### Work Queue Migration (2 files)

- [work_queue.md](../raw/work_queue.md) — 2026-04-05 | Historical work queue; migrated to innerlight_v_next/work_queue.md on 2026-03-31
- [wq-036-decision-memo.md](../raw/wq-036-decision-memo.md) — 2026-04-05 | WQ-036 runtime primitives investigation: Hooks, Skills, MCP; planned files not yet in codebase

### Whitepaper (2 files)

- [InnerLight_OS_Whitepaper_v4.md](../raw/InnerLight_OS_Whitepaper_v4.md) — 2026-04-05 | Whitepaper v4: governance extension, pre-existence admissibility, global state classification, non-authoritative elimination, queue ingestion gate, 336 passing tests, all 45 WQ tickets closed
- [InnerLight_OS_Whitepaper_v4_with_response.md](../raw/InnerLight_OS_Whitepaper_v4_with_response.md) — 2026-04-05 | Whitepaper v4 content plus first-person runtime reflection on governance contracts; operational status complete

---

## Summary

Total files ingested: **174**

Organized by subfolder:

- Adapters: 4
- Builder: 1
- Commands: 1
- Canonical Governance: 11 (3 prior + 8 new)
- Governance: 52 (30 prior + 22 new)
- Host: 1
- Identity: 3
- Router: 4
- Schemas: 23
- Themes: 1
- Docs: 14
- Handoff Packets: 17
- Whitepaper: 2
- PDF: 1
- Meta / Operational: 3
- ADR: 1
- Role Definitions: 5
- Core Execution: 2
- Session Flows: 5
- Positioning and Communications: 7
- Morning Briefings: 3
- Architecture and Analysis: 5
- Session and Development Reports: 3
- Work Queue Migration: 2

Wiki pages created:

- Concepts: 23 pages (9 original + 8 new from docs + 1 admissibility + 1 whitepaper-v4-response + 1 claude-handoff + 1 new-runtime-packager + expanded schemas)
- Handoffs: 17 pages (one per handoff packet)
- Batch 3 additions: 14 concept pages + 1 entity page + 2 decision pages (36 raw files ingested)
- Batch 5 additions: 15 new concept pages; 3 existing pages updated with additional sources (admissibility-independence, admissibility-schema, denial-as-artifact)
