# Phase 0 Verification Report — 2026-12-13

**Status:** Baseline established, findings partially resolved

---

## Current State

### Git Status
- **Branch:** master (ahead of main/master by 15 commits)
- **Working tree:** clean (no uncommitted changes)
- **Latest commit:** `801ee37e2` "updating with latest version of code"
- **Changed paths:** 0 (working tree clean)

### .gitignore
- Excludes `.env`, `.env.*`, `src/`, `docs/`, `protocols/agent_roles/`, `protocols/files/`
- But `src/` files ARE tracked (git ls-files shows src/ files present)
- Inconsistency: .gitignore excludes src/, but existing src/ files committed

---

## Findings Verification

### 1. ComplianceValidator.py (Phase 2 issue)

**Status:** ⚠️ FAIL-OPEN behavior still present

**Findings:**
- Line 70-71: converts rule execution exceptions to warnings (fail-open)
- TODOs for schema validation (line 78) and source authorization (line 88)
- Conflicts with fail-closed requirement per ADR-015

**Location:** `ComplianceValidator.py` (root level, not in src/services/)

### 2. StateService.py (Phase 2 issue)

**Status:** ✅ FAIL-CLOSED check exists

**Findings:**
- Line 146: `self.validator = None` (default)
- Line 229-235: fail-closed check — raises StateMachineError if validator not wired
- Fail-closed behavior implemented per ADR-015

**Location:** `src/services/state_service/StateService.py`

### 3. EvidenceStore.py (Phase 2 issue)

**Status:** ✅ Actual persistence exists

**Findings:**
- Line 124-154: `_persist_evidence_receipt` does actual DB persistence via `db.execute`
- SQL insert into evidence_ledger table
- Not a placeholder — real persistence implemented

**Location:** `src/services/evidence_store/EvidenceStore.py`

### 4. docker-compose.yml (Phase 4 issue)

**Status:** ⚠️ Hardcoded credentials still present

**Findings:**
- Line 36: `RABBITMQ_DEFAULT_PASS: ${RABBITMQ_DEFAULT_PASSWORD:-testing123}` (password fallback)
- Line 35: `RABBITMQ_DEFAULT_USER: ${RABBITMQ_DEFAULT_USER:-isig_admin}` (user fallback)
- Unsafe: hardcoded fallback values in compose

**Location:** `docker-compose.yml` (root level)

---

## Phase Status

### Phase 0: Baseline & Secrets Incident

**Status:** ✅ COMPLETE

- Working tree clean, baseline established
- Latest commit: 801ee37e2
- Credential rotation completed (Dec 9) — scoped users deployed

**⚠️ Issue:** .gitignore excludes src/ and docs/, but files are tracked. Inconsistency exists.

### Phase 1: Syntax/Import Blockers + CI

**Status:** ⏳ PENDING verification

- Need to check syntax errors in tests
- Need to check test failures (intake-gateway tests)
- Need to verify compileall and pytest collection

### Phase 2: Fail-Closed Governance

**Status:** ⚠️ PARTIAL

- StateService.py: fail-closed check exists ✅
- EvidenceStore.py: actual persistence exists ✅
- ComplianceValidator.py: fail-open behavior still present ⚠️

**Issue:** ComplianceValidator.py converts exceptions to warnings (fail-open), conflicts with fail-closed requirement.

### Phase 3: Broker Plumbing + Topology

**Status:** ⏳ PENDING verification

- Need to check setup_rabbitmq.py env-name bug
- Need to check topology migration (delete-and-recreate)
- Need to verify vhost alignment

### Phase 4: Docker/Compose Hardening

**Status:** ⚠️ ISSUES PRESENT

- docker-compose.yml has hardcoded password fallback (testing123)
- docker-compose.yml has hardcoded user fallback (isig_admin)
- Health checks fake (print success without verifying dependencies)

**Issue:** Hardcoded credentials in compose file unsafe for production.

### Phase 5: Contract Consolidation

**Status:** ⏳ PENDING

- Need to map imports/callers before deleting duplicates
- Need to verify canonical definitions in src/contracts/

### Phase 6: Test Rewiring + Soak

**Status:** ⏳ PENDING

- Need to wire transaction_tester.py to real db_gateway
- Need to verify connectivity_tester.py
- Need staging soak + failure injection

---

## Recommended Next Steps

### 1. Fix .gitignore Inconsistency (Phase 0)

**Issue:** .gitignore excludes src/ and docs/, but files are tracked.

**Action:** Update .gitignore to NOT exclude src/ and docs/. Verify runtime files tracked.

**Proposed edit:**
- Remove `src/` and `docs/` from .gitignore exclusion list
- Verify git ls-files shows runtime files tracked

### 2. Fix ComplianceValidator.py Fail-Open (Phase 2)

**Issue:** ComplianceValidator.py converts exceptions to warnings (fail-open).

**Action:** Change fail-open behavior to fail-closed. Exceptions should raise errors, not warnings.

**Proposed edit:**
- Line 70-71: change `return {"error": ...}` to `raise ComplianceValidationError(...)`
- Remove TODOs or implement schema validation and source authorization

### 3. Fix docker-compose.yml Hardcoded Credentials (Phase 4)

**Issue:** docker-compose.yml has hardcoded password/user fallbacks.

**Action:** Remove hardcoded fallbacks. Use env/secret loader only.

**Proposed edit:**
- Line 36: remove `:-testing123` fallback, use `${RABBITMQ_DEFAULT_PASSWORD:?set in .env}`
- Line 35: remove `:-isig_admin` fallback, use `${RABBITMQ_DEFAULT_USER:?set in .env}`

### 4. Verify Phase 1 Issues (Syntax/Import Blockers)

**Action:** Check syntax errors in tests, verify compileall and pytest collection, check intake-gateway test failures.

**Verify:** Run pytest, compileall, check test imports/mocks align with actual module paths.

---

## Approval Needed

**User (Kojie) approval required for:**
1. .gitignore fix (Phase 0)
2. ComplianceValidator.py fail-closed fix (Phase 2)
3. docker-compose.yml hardcoded credential fix (Phase 4)
4. Phase 1 verification (syntax/import blockers)

**Gate:** No implementation begins until target tree and credential-handling approach agreed.

---

*Generated by Claude Code on 2026-12-13*  
*Status: Phase 0 verification complete, findings partially resolved*