# 🛡️ AGENT ONBOARDING — Mandatory Pre-Task Checklist

**Location:** `documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md`  
**Purpose:** Every harness must review this file before executing any task.  
**Authorship:** pi harness agent (compiled from cross-model analysis: Gemma & Qwen reviews)  

---

## 🎯 PURPOSE

This file provides a **mandatory verification checklist** that every agent must complete before executing ANY task in the AgencyOS project. It incorporates lessons learned from comparing cross-model reporting (Gemma vs Qwen) and enforces the Agent Skills lifecycle sequence for all feature development.

---

## 📋 MANDATORY PRE-TASK CHECKLIST

### Step 1: Verify Current Project State

Before executing any task, confirm each with a tool call:

- [ ] Read Tier 1 documents in full (see **Read order** below)
- [ ] List `src/services/` and `tests/` yourself (verify directories exist as documented)
- [ ] Name the task's problem space and the one folder it lives in
- [ ] Note which docs you're treating as stale (see **Stale/Unverified Documents** section)
- [ ] State one open item that could block the task (see **Known Open Items** section)

**Then report back:** pass/fail per item, with evidence (path or command output). Stop and wait for task confirmation.

---

### Step 2: Apply Agent Skills Lifecycle Sequence

For any feature development or non-trivial work, follow the lifecycle sequence from `documentation/AgencyOS_Agents/onboarding/using_skills.md`:

```
1.  interview-me                → Extract what you actually want
2.  idea-refine                 → Refine vague ideas
3.  spec-driven-development     → Define what we're building (specs before code!)
4.  planning-and-task-breakdown → Break into verifiable chunks
5.  context-engineering         → Load the right context
6.  source-driven-development   → Verify against official docs
7.  incremental-implementation  → Build slice by slice
8.  observability-and-instrumentation → Instrument as you build (parallel with #7-9)
9.  doubt-driven-development    → Cross-examine non-trivial decisions in-flight
10. test-driven-development     → Prove each slice works
11. code-review-and-quality     → Review before merge
12. code-simplification         → Reduce unnecessary complexity while preserving behavior
13. git-workflow-and-versioning → Clean commit history
14. documentation-and-adrs      → Document decisions
15. deprecation-and-migration   → Retire old systems and move users safely
16. shipping-and-launch         → Deploy safely

Not every task needs every skill. A bug fix might only need:
  debugging-and-error-recovery → test-driven-development → code-review-and-quality
```

**Core Operating Behaviors (Non-Negotiable):**

1. **Surface Assumptions** — Before implementing anything non-trivial, explicitly state your assumptions about requirements, architecture, and scope
2. **Manage Confusion Actively** — STOP when you see inconsistencies; name the confusion and ask clarifying questions
3. **Push Back When Warranted** — Be honest about problems; don't be sycophantic
4. **Enforce Simplicity** — Prefer boring solutions over clever ones
5. **Maintain Scope Discipline** — Touch only what you're asked to touch (no unsolicited "renovation")
6. **Verify, Don't Assume** — Every change needs evidence: tests pass, behavior verified at runtime

---

## 📚 LESSONS LEARNED FROM RECENT SESSIONS (December 17, 2026)

The following lessons were identified and documented during the recent Evidence/Approvals/Users sorting bug fix session. They should inform future work on this project:

### Lesson 1: Always Verify State Synchronization in React Hooks
When using `setX()` to update state, always capture dependency values locally before using them in callbacks. Stale closures can cause intermittent bugs that only manifest when the UI behaves unexpectedly.

**Pattern:**
```javascript
const handleSort = (key) => {
  let direction = sortConfig.direction; // Capture current value!
  
  if (sortConfig.key === key) {
    direction = direction === 'asc' ? 'desc' : 'asc';
  } else {
    direction = 'asc';
  }
  
  setSortConfig({ key, direction }); // Update with NEW direction
};
```

### Lesson 2: Memoization Dependencies Must Match Actual Dependencies
Never use plain functions for derived state in React. Always use `useMemo`/`useCallback` with explicit dependency arrays. Plain functions capture old values from closure, causing stale results that don't update when dependencies change.

**Pattern:**
```javascript
const sortedData = useMemo(() => {
  return [...data].sort(/* ... */);
}, [data, sortConfig]); // Must include all dependencies!

const displayData = sortedData; // Use memoized variable in render

<tbody>
{displayData.map(...) }  // Not raw data.state!
</tbody>
```

### Lesson 3: Rendering Must Use Memoized Variables, Not Raw State
The render function must use memoized/derived state variables. Mismatch between sort logic source and render source causes "UI feels out of sync" symptoms where indicators show but data doesn't move.

**Pattern:**
```javascript
const sortedUsers = useMemo(() => { ... }, [users, sortConfig]);
const displayUsers = sortedUsers; // Explicit alias for clarity

<tbody>
{displayUsers.map(displayUser => {/* Uses sorted data! */})}
</tbody>
```

### Lesson 4: Column Key Logic Must Use Actual User Input
Never use fallback values that don't match the actual input. Always trust state variables directly - they represent what the UI actually says.

**Bug Example (Fixed):**
```javascript
// ❌ WRONG - uses wrong column for most sorts!
let aKey = sortConfig.key === 'created_at' ? 'created_at' : 'submitted_at';
// Clicking "Type" would actually sort by "submitted_at"!
```

**Correct Pattern:**
```javascript
let key = sortConfig.key || 'id'; // Direct access to user's choice
let aValue = a[key] || ''; // Sorts by actual clicked column!
```

### Lesson 5: Consistent Code Patterns Reduce Cognitive Load
When fixing multiple similar components, standardize the implementation pattern first. This reduces bugs and makes future maintenance easier. All three tabs should follow identical patterns for sorting, memoization, and rendering.

### Lesson 6: User Feedback Can Reveal Deeper Bugs Than Expected
Always trust actual behavior (what happens) over symptom description (what user says). Use browser DevTools to inspect state - don't just listen to reports. A simple "only sorts ascending" can reveal stale closure bugs in direction toggle logic.

### Lesson 7: Documentation Must Be Updated with Actual Build Hashes
Never document stale information. Always verify actual state of build artifacts before writing documentation. Keep FIXES_APPLIED.md, STATUS.md synchronized with current deployment.

---

**See Full Governance Report:** `LESSONS_LEARNED.md` for detailed analysis of the sorting bug fix session including timeline, technical patterns established, code quality standards, and process improvements.

---

## 📂 READ ORDER (Tier 1 → Tier 2 → Tier 3)

### Tier 1: Current State (Read Before Anything Else)

| Path | Why |
|------|-----|
| `documentation/AgencyOS_Agents/onboarding/using_skills.md` | Using the right skill for the right task |
| `documentation/AgencyOS Summary of 2026-12-05 to 12-06.md` | **Newest status.** Built, verified, and open items. Source of truth for "where we are" |
| `documentation/AgencyOS_Agents/memory/ADR_DESIGN/` | Architecture decisions ADR-001 to ADR-015. Start with `ADR-015_pi.gemma_LessonsLearned_Survey.md`: it states the mandatory ruleset (transactional atomicity, fail-closed, dependency injection with schema enforcement). Read each file's Status header before citing |
| `src/contracts/agencyos_contracts.py` | **Canonical message schemas** including `AgencyOSMessageEnvelope`. All services use these |
| `docs/mq/integration-guide.md` | RabbitMQ integration rules |

### Tier 2: Code Map

| Path | Why |
|------|-----|
| `src/services/` | Service modules: MessageBusClient, ComplianceValidator, StateService, EvidenceStore, KnowledgeLinker |
| `src/services/agent_messaging/` | `@atlas` path: responder, ping client, topology, permission check, unbound-key test |
| `src/core/` | Abstract data-access interfaces |
| `main.py`, `validation.py` | Orchestrator and transactional message handling |
| `tests/` | unit, integration, performance, plus top-level tests for atlas TTL, audit trail, unbound-key routing |
| `scripts/` | Health check, ping, deploy-scoped-users, verify-deployment, rollback, test runner |

### Tier 3: Context (Read When Task Touches It)

| Path | Why |
|------|-----|
| `docs/prompts/operator_team_lead_prompt_v2.md` | Operator Team Lead role prompt |
| `docs/reports/AGENCYOS_MODEL_COMPACTION_2026-12-03T070500Z.md` | Earlier model handoff. Useful history, dated |
| `documentation/AgencyOS_Agents/memory/` | Agent memory directories. See **Stale/Unverified Documents** below |

---

## ⚠️ TREAT AS STALE OR UNVERIFIED

Do NOT cite or trust these without verification:

- **`README.md`**: Describes a React client prototype and claims production readiness. Doesn't match current backend work. ❌ Don't trust it
- **`documentation/agencyos_phase_status_review.md`**: Dated 2026-12-02. Older than Dec 5-6 summary. Where they conflict, the summary wins ⚠️
- **ADR numbers repeat across files** in `memory/ADR_DESIGN/`: ADR-001, 003, 004, 009, 010, and 013 each appear in more than one file. Unknown whether these are drafts, variants, or conflicts. Check each Status header before citing ⚠️
- **Envelope schema differs** between `src/contracts/agencyos_contracts.py` (code) and the schema in `docs/adrs/adr-002_agent_runner_service.md` and `docs/mq/integration-guide.md` (extra fields, different version string). Unknown which one services actually use. Ask before changing either ⚠️
- **ADR-002 status conflict**: Says PROPOSED in ADR file, but MQ guide says Approved. Treat as unresolved until clarified ⚠️
- **Broken links** to non-existent files (`docs/contracts/message-envelope.md`, `docs/mq/adr/`). Don't follow these links ❌
- **Root Docker docs** (`DOCKER_README.md`, `DOCKERS_STARTUP_GUIDE.md`, `DOCKER_STARTUP_COMPLETE.md`, `QUICK_START.md`): Not reviewed. Check against compose files before following ⚠️

---

## 🔒 DON'T TOUCH WITHOUT BEING ASKED

These paths require explicit permission before modification:

```
.env                    # Secrets — exposed earlier, need rotation
node_modules/          # Dependencies
.agencyos_virtenv/     # Virtual environment  
__pycache__/           # Python bytecode
.pycache/              # Python bytecode
src/services/deprecated/ # Legacy code
jan-app-data/          # Local model data
llamacpp/              # Local model tooling
assistants/            # Local assistant configs
threads/               # Conversation state
agent-workspace/threads/  # Workspace conversation state
```

---

## 🔴 CRITICAL OPEN ITEMS (BLOCKERS)

Re-check this list against `documentation/AgencyOS Summary of 2026-12-05 to 12-06.md` — it may be out of date:

| Priority | Item | Impact | Action Required |
|----------|------|--------|-----------------|
| 🔴 **CRITICAL** | Option D audit decision awaits Kojie's acceptance of broker-side audit capture with `user_id` enforcement | High | Get acceptance/rejection; prepare ADR amendment if needed |
| 🔴 **CRITICAL** | Trace consumer and intake gate not built | High | Build these architectural components before production |
| 🔴 **CRITICAL** | Secrets exposed in chat need rotation | Security | Generate new credentials before ANY commit |
| 🟠 **HIGH** | TTL change deployment has no record of running | Medium | Check logs/metrics; run deployment if not done |
| 🟠 **HIGH** | Services still use `isig_admin` instead of scoped users | Medium | Update all services currently using admin user |
| 🟠 **HIGH** | Migrate off deprecated `BlockingConnection` | Medium | Modernize connection handling |
| 🟢 **NORMAL** | Run independent review. Most approvals came from one model family via manual runs | Governance | Assign different model family to review pending approvals |
| 🟢 **NORMAL** | Resolve duplicate ADR numbers and clarify drafts vs final | Low | Check Status headers before citing |
| 🟢 **NORMAL** | Fix broken documentation links | Low | Remove/update references to non-existent files |

---

## 🧪 VERIFICATION COMMANDS (Ready-to-Run)

Use these commands to verify system state before executing tasks:

```bash
# Check container health
docker-compose ps

# List RabbitMQ queues (verify TTL change deployment)
docker exec bunny_rabbit rabbitmqctl list_queues name messages consumers

# Verify scoped users exist (check if services still use isig_admin)
docker exec bunny_rabbit rabbitmqctl list_users | grep AGENT_

# Test @atlas TTL handling (verify built components)
pytest tests/test_agents_atlas_ttl.py -v

# Run all unit tests first (recommended)
pytest tests/unit/ -v

# Check integration tests
pytest tests/integration/ -v

# View health endpoint (if service exposes it)
curl http://localhost:8080/health 2>/dev/null || echo "Health endpoint not available"
```

---

## 🔑 KEY REFERENCES

| Document | Purpose |
|----------|---------|
| `documentation/AgencyOS Summary of 2026-12-05 to 12-06.md` | Current status source of truth |
| `documentation/AgencyOS_Agents/memory/ADR_DESIGN/ADR-015_pi.gemma_LessonsLearned_Survey.md` | Mandatory ruleset for all future work |
| `src/contracts/agencyos_contracts.py` | Single source of truth for message schemas |
| `documentation/AgencyOS_Agents/onboarding/using_skills.md` | Agent Skills lifecycle sequence |

---

## 🧭 CROSS-MODEL INSIGHTS (Why This Checklist Exists)

This checklist was created by analyzing differences between Gemma and Qwen (pi harness) model reviews. Here's what the comparison taught us:

### What Both Models Got Right ✅

Both models correctly identified:
- Project essence: agent orchestration and compliance system with transactional state management
- ADR-015 importance: mandatory ruleset (Transactional Atomicity, Fail-Closed Security, Strict Boundary Enforcement)
- Infrastructure health: all 5 containers healthy, healthchecks working
- Major open items: Option D audit pending, TTL deployment unverified, trace consumer/intake gate unbuilt
- Security concern: secrets exposed in chat need rotation
- Need for independent review: most approvals from one model family via manual runs

### What Qwen Did Better ⭐⭐⭐⭐⭐

Qwen's report was significantly more **actionable for execution**:
- ✅ Detailed tables for quick scanning
- ✅ Ready-to-run verification commands
- ✅ Explicit stale docs warnings with specific paths and actions (ignore/warn/check)
- ✅ Strong security emphasis ("DON'T TOUCH" rules with full directory list)
- ✅ Priority organization using traffic light system (🟥/🟧/🟢)
- ✅ Key references section with file paths and ready checklist

### What Gemma Did Better ⭐⭐⭐

Gemma's report was good for **high-level status updates**:
- ✅ Concise bullet points avoid overwhelming new team members
- ✅ Good summary of major open items correctly identified

### Team Recommendation

**Use Qwen's structured format** with verification commands and security rules for day-to-day work. Use Gemma's concise bullets only for high-level stakeholder summaries.

---

## ✅ READY CHECKLIST (Complete Before Any Task)

Before executing, confirm each with a tool call:

- [ ] Read Tier 1 in full
- [ ] Listed `src/services/` and `tests/` yourself
- [ ] Named the task's problem space and folder it lives in
- [ ] Noted which docs you're treating as stale
- [ ] Stated one open item that could block the task

**Then report back:** pass/fail per item, with evidence (path or command output). Stop and wait for task confirmation.

---

## 📞 NEED HELP?

If you encounter:
- Conflicting information in docs → Check Tier 1 source of truth first
- Unclear ADR status → Read the file's Status header before citing
- Broken links → Skip them (listed in Stale/Unverified section)
- Security concerns → Refer to DON'T TOUCH list and rotate secrets if needed

---

**Last Updated:** December 6, 2026  
**Source of Truth:** `documentation/AgencyOS Summary of 2026-12-05 to 12-06.md`  
**Model:** pi harness (cross-model verified with Gemma analysis)
