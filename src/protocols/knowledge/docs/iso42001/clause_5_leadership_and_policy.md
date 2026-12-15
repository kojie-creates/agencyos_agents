# ISO 42001 Clause 5 -- Leadership, AI Policy, and Accountability

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3526
Status: DOCUMENTED (not certified)

## 5.1 Leadership and Commitment

### Top Management Commitment Statement

OBEXGATE top management (Product Steward role, held by Felix "Kojie" Montanez)
demonstrates commitment to the AIMS through the following evidence:

| Commitment Area | Evidence | Artifact |
|----------------|----------|----------|
| AIMS policy establishment | Clause 5.2 AI Policy (this document) | `knowledge/docs/iso42001/clause_5_leadership_and_policy.md` |
| AIMS objectives and scope | Clause 4.3 Scope Statement | `knowledge/docs/iso42001/clause_4_context_of_organization.md` |
| Resource allocation | Dedicated runtime engine + six lifecycle roles | `runtime/compliance/iso_42001/`, `context/agents/` |
| Continual improvement | Six-stage lifecycle with no-skip enforcement | `context/agents/execution_flow.md` |
| Communication of AIMS requirements | Lifecycle handoff packets + Supabase work queue | `team/handoffs/`, `tickets` table |
| Governance integrity | Witness tetrad: author of claim cannot be final verifier | `context/governance/` |
| Meta-governance | OBEXGATE applied to OBEXGATE development | Memory: `project_meta_governance_principle.md` |

### Resource Allocation Evidence

- **Personnel:** Product Steward, Architect, Engineering, QA Tester, Runtime Truth Keeper, Distribution Packager -- six defined lifecycle roles, each with agent definitions under `.claude/agents/innerlight_team/`
- **Infrastructure:** Supabase (work queue, handoffs, evidence), Fly.io (OBEXGATE runtime), Vercel (dashboard)
- **Tooling:** Deterministic gate stack (`tools/validate/`), ticketing client (`tools/ticketing/`), lifecycle commit tool (`tools/lifecycle_commit.py`)
- **IP investment:** Witness tetrad, Six Dimensions of Governance, InnerLight OS (DOI 10.5281/zenodo.19483455)

### Commitment to Continual Improvement

The six-stage lifecycle enforces continual improvement structurally:
- Every ticket must pass QA validation before closure
- Truth Keeper verifies claims against evidence independently
- No stage may be skipped
- Coverage gaps in requirement matrix are tracked honestly (GAP/PARTIAL)
- Feedback memories promote to governance rules at >=3 occurrences

## 5.2 AI Policy

### Policy Statement

OBEXGATE governs AI system operation through runtime enforcement of
compliance policies. This AI policy defines the scope, objectives, and
commitment framework for the AIMS.

### Policy Scope

This policy applies to:
- All AI systems governed through OBEXGATE enforcement pipelines
- All lifecycle stages processing governed AI operations
- All personnel operating within AIMS-defined roles
- All compliance evidence collected, witnessed, and reported

This policy does NOT apply to:
- AI systems not registered with OBEXGATE (out of AIMS scope per 4.3)
- Non-AI compliance frameworks except where cross-mapped in the requirement matrix
- Third-party AI systems operated by regulated entities (governed, not operated)

### Policy Objectives

1. **Enforcement integrity:** Every AI decision subject to governance must pass EVF assessment before proceeding. EVF is a blocking gate, not advisory.

2. **Evidence immutability:** All enforcement decisions produce Witness deeds that cannot be repudiated. The Witness tetrad (Deed → Witness → Testimony → Arbiter) ensures authorship separation.

3. **Honest coverage:** ISO 42001 requirement matrix must reflect truthful status. No clause may be claimed IMPLEMENTED without runtime-wired code and passing tests. GAP entries must include remediation hints.

4. **Sovereignty respect:** Indigenous data authority (Aku/Oku) pre-gate enforces data scope boundaries. Plugged sovereignty frameworks (UNDRIP, CARE, OCAP) attach via the same gate pattern.

5. **Continuous drift detection:** Authority scope drift detector monitors expanding permissions, inherited credential expansion, and scope creep at runtime.

6. **Lifecycle integrity:** No ticket lifecycle stage may be skipped. Deterministic gates run before each stage dispatch. Closure requires QA + Truth Keeper clearance.

### Policy Ownership

| Policy Area | Owner | Evidence of Ownership |
|------------|-------|----------------------|
| AIMS scope and objectives | Product Steward | Clause 4.3 scope statement; requirement matrix ownership |
| Architectural integrity | Architect | Structural design docs; Witness tetrad definition |
| Implementation correctness | Engineering | Implementation reports; test coverage |
| Validation independence | QA Tester | QA reports; independent from engineering |
| Truth verification | Runtime Truth Keeper | Truth reports; independent from QA |
| Policy communication | Product Steward | Lifecycle handoff packets; Supabase work queue |

### Continual Improvement Commitment

- Coverage gaps tracked in requirement matrix inform planning
- Feedback memories at >=3 occurrences promote to governance rules
- Post-governance learning loop (Hood steps 29-36) on roadmap
- No certification claim made until all clauses reach IMPLEMENTED or DOCUMENTED

### Policy Review

This policy is reviewed when:
- Requirement matrix coverage status changes (any clause promoted)
- A new lifecycle ticket modifies AIMS scope or process
- External regulatory requirements change (EU AI Act amendments, new frameworks)

**Claim guardrail:** This is a documented policy, not a certified one. It binds
OBEXGATE internal owners to evidence. Do not represent as externally audited
or regulator-approved.

## 5.3 Roles, Responsibilities, and Authorities

### AIMS Role-to-Authority Mapping

| Role | AIMS Responsibility | Authority | Evidence |
|------|--------------------|-----------|----------|
| Product Steward | AIMS scope, policy, objectives; closure authority | Approve/reject ticket closure; define AIMS boundaries | `context/agents/.claude/agents/innerlight_team/product-steward.md` |
| Architect | Structural integrity; boundary enforcement | Define system structure; reject designs that cross boundaries | `context/agents/.claude/agents/innerlight_team/architect.md` |
| Engineering | Implementation within architect-defined boundaries | Implement scoped changes; cannot redesign system | `context/agents/.claude/agents/innerlight_team/engineering.md` |
| QA Tester | Independent validation of implementation against spec | Reject implementations that fail requirements | `context/agents/.claude/agents/innerlight_team/qa-tester.md` |
| Runtime Truth Keeper | Independent truth verification of claims against evidence | Reject truth claims unsupported by evidence | `context/agents/.claude/agents/innerlight_team/runtime-truth-keeper.md` |
| Distribution Packager | Release artifact assembly (when required) | Package verified artifacts; cannot modify content | `context/agents/.claude/agents/innerlight_team/distribution-packager.md` |

### Authority Principles

1. **Separation of authorship:** Author of any claim cannot be its final verifier (Witness tetrad structural invariant)
2. **No stage skip:** Every ticket passes through all six lifecycle stages; coordinator shortcuts require explicit authorization
3. **Gate enforcement:** Deterministic gates filter invalid stage transitions before AI context is spent
4. **Independent QA:** QA Tester is independent from Engineering; Truth Keeper is independent from QA
5. **Evidence over assertion:** All completion claims require quoted test output, file line counts, or other verifiable evidence

### Responsibility for AIMS Decisions

| Decision Type | Responsible Role | Consultation Required |
|--------------|-----------------|----------------------|
| AIMS scope change | Product Steward | Architect (structural impact) |
| Clause status promotion | Engineering | QA (verification), Truth Keeper (evidence) |
| New lifecycle stage | Architect | Product Steward (approval) |
| Gate bypass | Product Steward | None (explicit authorization required; never default) |
| Certification claim | Product Steward | All roles (evidence bundle must be complete) |
| Framework cross-map (e.g., SOC 2, EU AI Act) | Architect | Product Steward (scope approval) |

### Evidence of Role Operation

All AIMS roles operate through Supabase-backed lifecycle:
- `tickets` table: current stage, owner, status
- `handoffs` table: stage transitions with evidence packets
- `ticket_notes` table: lifecycle notes, routing decisions, approval requests
- `ticket_links` table: parent/child ticket relationships

**Claim guardrail:** Roles are documented and operationally active within
OBEXGATE development. This is not an external certification of organizational
structure. The mapping reflects actual development practice, not an aspirational
org chart.
