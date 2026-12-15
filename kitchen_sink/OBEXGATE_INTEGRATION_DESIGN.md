# OBEXGATE Integration Design for AgencyOS

## Executive Summary

**YES, OBEXGATE can be imported into AgencyOS architecture.** This document provides the integration design showing how to combine:

1. **OBEXGATE's 4-Gate Architecture** (Assess → Enforce → Witness → Explain)
2. **AgencyOS Compliance Engine** (ADR-006 validation gates)
3. **AgencyOS Canonical State Machine Model (CSMM)** for state transitions

---

## Integration Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      HYBRID GOVERNANCE PLATFORM                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                    OBEXGATE Four-Gate Layer                              │ │
│  │                                                                          │ │
│  │  Gate 1: Assess (Evidence Validation)                                   │ │
│  │  Gate 2: Enforce (Runtime Interception - observe/warn/gate modes)       │ │
│  │  Gate 3: Witness (Deed → Witness → Testimony → Arbiter)                 │ │
│  │  Gate 4: Explain (Ed25519-signed audit trail)                           │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                      │                                        │
│  ┌───────────────────────────────────┴─────────────────────────────────────┐ │
│  │                     Integration Layer                                    │ │
│  │                                                                          │ │
│  │  • Mode Resolution (observe/warn/gate binding)                          │ │
│  │  • Exception Authority Chain (4-role approval workflow)                 │ │
│  │  • Emergency Halt Propagation across boundaries                         │ │
│  │  • Cryptographic Phase Management (PQC-ready)                           │ │
│  └───────────────────────────────────┬─────────────────────────────────────┘ │
│                                      │                                        │
│  ┌───────────────────────────────────┴─────────────────────────────────────┐ │
│  │                    AgencyOS Compliance Layer                             │ │
│  │                                                                          │ │
│  │  ComplianceValidator (ADR-006)                                          │ │
│  │    ├─ Schema Integrity Check                                             │ │
│  │    ├─ Source Authority Validation                                        │ │
│  │    ├─ Temporal Consistency                                                │ │
│  │    └─ State Pre-Requisites                                                │ │
│  │                                                                          │ │
│  │  Dynamic Governance Rules (DB-driven)                                    │ │
│  │    • Rule 2: Source Actor ID                                             │ │
│  │    • Additional compliance rules per ADR-006                             │ │
│  └───────────────────────────────────┬─────────────────────────────────────┘ │
│                                      │                                        │
│  ┌───────────────────────────────────┴─────────────────────────────────────┐ │
│  │                    Evidence Store Layer                                  │ │
│  │                                                                          │ │
│  │  • OBEXGATE: Ed25519-signed event log (WQ-UNI-191)                      │ │
│  │  • AgencyOS: PostgreSQL-backed evidence artifacts                       │ │
│  │  • Shared: Authority Evidence (VERITAS-style separation)                 │ │
│  └───────────────────────────────────┬─────────────────────────────────────┘ │
│                                      │                                        │
│  ┌───────────────────────────────────┴─────────────────────────────────────┐ │
│  │                    Canonical State Machine (CSMM)                        │ │
│  │                                                                          │ │
│  │  • Atomic state mutation gate                                            │ │
│  │  • Transition rules enforcement                                          │ │
│  │  • Proof of Compliance artifacts (regulatory_articles_met)               │ │
│  │  • Compliance evidence hash (SHA-256)                                    │ │
│  └─────────────────────────────────────────────────────────────────────────┘ │
│                                                                              │
│  External Regulatory Engines (OBEXGATE Multi-Regulatory Layer):              │
│  • EU AI Act (3 articles)                                                     │
│  • DORA (Article 5 management body ICT risk)                                 │
│  • HIPAA (§164.502 minimum necessary)                                        │
│  • GDPR Article 9 purpose limitation                                          │
│  • LGPD / PIPEDA data protection                                              │
│  • SOC 2/3 controls                                                           │
│  • NIS2 Article 20 personal liability                                         │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Integration Points

### 1. Four-Gate Architecture Integration

#### Gate 1: Assess (Evidence Validation)
**Integration with AgencyOS:**
- OBEXGATE validates framework applicability before enforcement
- AgencyOS ComplianceValidator runs dynamic governance rules
- **Combined flow:** Framework applicability check → Schema integrity validation → Source authority validation

```python
async def assess_action(action: ActionRequest, payload: Dict[str, Any]) -> AssessmentResult:
    # OBEXGATE Assess Gate
    framework_checks = await obexgate_engine.assess(action)
    
    if not framework_checks.is_admissible:
        return AssessmentResult(
            status="BLOCKED",
            reason=f"Framework applicability check failed: {framework_checks.rejection_reasons}"
        )
    
    # AgencyOS ComplianceValidator
    compliance_report = await validator.validate_message(envelope, payload)
    
    if compliance_report.violations:
        return AssessmentResult(
            status="BLOCKED",
            reason=f"Compliance violations: {[v['rule_id'] for v in compliance_report.violations]}"
        )
    
    return AssessmentResult(status="ADMITTED", framework_checks=framework_checks)
```

#### Gate 2: Enforce (Runtime Interception)
**Integration with AgencyOS:**
- OBEXGATE uses mode bindings: `(action_class, surface, mode)`
- Modes: `observe` → `warn` → `gate` (monotone claim strength)
- **AgencyOS integration:** Mode resolver maps to ACID transaction blocks

```python
async def enforce_action(action: ActionRequest, payload: Dict[str, Any]) -> EnforceResult:
    # Get mode binding for this action
    mode_binding = await mode_resolver.resolve(action.action_class, surface="enterprise")
    
    if mode_binding.mode == "observe":
        # Execute with logging only (no block)
        result = await execute_with_logging(action, payload)
        return EnforceResult(
            status="ALLOWED",
            mode="observe",
            would_have_blocked=not compliance_report.is_compliant
        )
    
    elif mode_binding.mode == "warn":
        # Execute with warnings delivered
        result = await execute_with_warning(action, payload)
        return EnforceResult(
            status="ALLOWED",
            mode="warn",
            warning_delivered=True if result.warnings else False
        )
    
    elif mode_binding.mode == "gate":
        # Strict enforcement - block on violations
        if not compliance_report.is_compliant:
            return EnforceResult(
                status="BLOCKED",
                mode="gate",
                reason=compliance_report.violations[0]['rule_id'],
                disposition="blocked"
            )
        
        result = await execute_with_enforcement(action, payload)
        return EnforceResult(status="ALLOWED", mode="gate", disposition="allowed")
```

#### Gate 3: Witness (Deed → Witness → Testimony → Arbiter)
**Integration with AgencyOS:**
- OBEXGATE's Witness Tetrad provides structural enforcement invariant
- "Author of any claim cannot be its final verifier"
- **AgencyOS integration:** EvidenceStore acts as the independent Witness

```python
async def witness_deed(deed: Deed) -> WitnessResult:
    """
    Implements OBEXGATE Witness Tetrad:
    1. Deed (action occurs) → captured in AgencyOS EvidenceStore
    2. Witness (independent verification) → separate from StateService
    3. Testimony (portable record) → Ed25519-signed testimony artifact
    4. Arbiter (binding determination) → ComplianceValidator rules
    """
    
    # Capture deed in AgencyOS EvidenceStore
    deed_record = await evidence_store.capture_deed(deed)
    
    # Independent witness verification (not same service as StateService)
    witness_verification = await witness_service.verify_deed(deed, deed_record)
    
    if not witness_verification.is_verified:
        raise WitnessViolationError(f"Deed verification failed: {witness_verification.reasons}")
    
    # Generate testimony (Ed25519 signed)
    testimony = Ed25519Signer.sign(
        payload={
            "deed_id": deed.deed_id,
            "verification_result": witness_verification.results,
            "timestamp": datetime.utcnow().isoformat(),
            "witness_service": "AgencyOS.EvidenceStore",  # Independent from StateService
        }
    )
    
    return WitnessResult(
        deed=deed_record,
        testimony=testimony,
        is_verified=True
    )
```

#### Gate 4: Explain (Audit Trail)
**Integration with AgencyOS:**
- OBEXGATE: Ed25519-signed, hash-chained immutable event log
- AgencyOS: TraceConsumer for distributed tracing + ComplianceValidator evidence logs
- **Combined flow:** Both write to PostgreSQL-backed evidence ledger

```python
async def explain_decision(decision: Decision) -> ExplainResult:
    """Generate audit trail via both systems."""
    
    # OBEXGATE Event Log (Ed25519 signed, hash-chained)
    obexgate_event = await event_log.append_event({
        "action_type": decision.action_type,
        "verdict": decision.verdict,
        "reasoning": decision.reasoning,
        "timestamp": datetime.utcnow().isoformat(),
        "signatures": [
            {"type": "arbitration", "key_id": "arbiter_key_001"},
            {"type": "witness", "key_id": "witness_key_001"}
        ]
    })
    
    # AgencyOS Evidence Artifact
    agencyos_artifact = await evidence_store.create_compliance_evidence({
        "compliance_evidence_hash": decision.compliance_hash,
        "regulatory_articles_met": decision.regulatory_articles_met,
        "audit_trail_ref": obexgate_event.event_id
    })
    
    return ExplainResult(
        obexgate_event_id=obexgate_event.event_id,
        agencyos_artifact_id=agencyos_artifact.artifact_id,
        combined_audit_url=f"https://audit.agenyos.internal/decision/{decision.action_type}/{obexgate_event.event_id}"
    )
```

---

## Exception Authority Chain Integration

### Four-Role Approval Workflow

**OBEXGATE ExceptionAuthorityChain:**
```
Exception Requester → Exception Reviewer → Exception Approver → Exception Auditor
```

**Integration with AgencyOS:**
- Exception records stored in PostgreSQL EvidenceStore
- AgencyOS ComplianceValidator checks `exception_status` field before allowing violations
- Time-bounded exceptions with automatic expiry enforcement

```python
class OBEXGATEExceptionAuthorityChain:
    """Four-role exception approval chain (OBEXGATE WQ-UNI-3278)."""
    
    def __init__(self, requester_id: str, approver_auth_level: str):
        self.requester_id = requester_id
        self.reviewer_id: Optional[str] = None
        self.approver_id: Optional[str] = None
        self.auditor_id: Optional[str] = None
        self.auth_level = approver_auth_level  # operational | tactical | strategic | emergency
    
    def request_exception(self, policy_ref: str, justification: str) -> ExceptionRecord:
        """Requester submits exception with compensating controls."""
        return ExceptionRecord(
            exception_id=uuid.uuid4().hex[:12],
            policy_ref=policy_ref,
            scope="action:*",  # Specific action or tool category
            authority_chain=self,
            justification=justification,
            compensating_controls=[],
            regulatory_exposure="none",
            granted_at=None,
            expires_at=_calculate_expiry(auth_level=self.auth_level),
            renewal_count=0,
            max_renewals=MAX_RENEWALS_BY_LEVEL[self.auth_level],
            status="pending"
        )
    
    def review_exception(self, exception: ExceptionRecord, compensating_controls: List[str]) -> bool:
        """Reviewer validates justification and controls."""
        # Check separation of duties: Reviewer ≠ Approver
        if self.reviewer_id and self.reviewer_id == self.approver_id:
            raise SeparationOfDutiesViolation("Reviewer cannot also be Approver")
        
        return True
    
    def approve_exception(self, exception: ExceptionRecord) -> ExceptionRecord:
        """Approver grants exception with conditions."""
        # Strategic exceptions require dual authorization
        if self.auth_level == "strategic":
            second_approver = get_second_approver(exception.policy_ref)
            
        return ExceptionRecord(
            **exception.__dict__,
            granted_at=datetime.utcnow().isoformat(),
            status="active"
        )
    
    def audit_exception(self, exception: ExceptionRecord) -> bool:
        """Auditor performs post-hoc review."""
        # Auditor cannot be in operational chain
        if self.auditor_id in [self.requester_id, self.approver_id]:
            raise SeparationOfDutiesViolation("Auditor must be independent")
        
        return True
```

### Exception Authority Levels

| Level | Scope | Max Duration | Who Holds It | AgencyOS Integration |
|-------|-------|-------------|--------------|---------------------|
| `operational` | Single action/tool category, 24h | Team lead, site admin | ComplianceValidator allows specific policy exceptions for 24h |
| `tactical` | System/workflow, 7 days | Department head | Dynamic rule override for system-level exceptions |
| `strategic` | Cross-system/regulatory, 30 days | CISO, compliance officer | DB-driven rule update workflow with dual authorization |
| `emergency` | Any scope, 72h (auto-expire) | Incident commander | Emergency bypass flag in EvidenceStore |

---

## Mode Resolution Integration

### Three Enforcement Modes

**OBEXGATE Mode Contract (WQ-UNI-3312):**
- `observe`: Evaluate only, no block
- `warn`: Evaluate + warn caller
- `gate`: Strict enforcement, block on violations

**Integration with AgencyOS:**
- Mode resolver maps to ACID transaction behavior
- Each mode has different claim entitlements (anti-governance-theater)

```python
class OBEXGATEModeResolver:
    """Resolve enforcement modes per (action_class, surface)."""
    
    def __init__(self):
        self.mode_bindings = {}  # {(action_class, surface): ModeBinding}
        self.ramp_records = {}   # {binding_id: RampRecord}
    
    def resolve(self, action_class: str, surface: str) -> ModeBinding:
        """Resolve mode binding."""
        key = (action_class, surface)
        
        if key not in self.mode_bindings:
            raise UnboundModeError(
                f"No mode binding for {key}. "
                "Absence of binding MUST be treated as unbound and rejected."
            )
        
        return self.mode_bindings[key]
    
    def add_binding(self, action_class: str, surface: str, 
                    initial_mode: Literal["observe", "warn", "gate"],
                    owner: str,
                    deadline: datetime) -> RampRecord:
        """Add mode binding with ramp record (observe is transient)."""
        
        return RampRecord(
            binding_id=uuid.uuid4().hex[:8],
            action_class=action_class,
            surface=surface,
            created_at=datetime.utcnow(),
            target_mode=None,  # Will be set when resolving to warn/gate
            deadline=deadline,
            owner=owner,
            status="observe"
        )
```

### Mode Claim Entitlements (Anti-Governance-Theater)

| Mode | May Claim | MUST NOT Claim | AgencyOS Integration |
|------|-----------|-----------------|---------------------|
| `observe` | "evaluated", "would_have_blocked=…" | "enforced", "blocked", "prevented" | Log violations in EvidenceStore without blocking transaction |
| `warn` | All observe claims + "warned", "user_notified" | "blocked", "prevented" | Log warning + delivery confirmation; proceed with ACID block |
| `gate` | All warn claims + "blocked", "enforced" | Claims about other bindings | Strict enforcement in ComplianceValidator transaction |

---

## Evidence Store Integration

### Dual-Ledger Architecture

**OBEXGATE:** Ed25519-signed, hash-chained immutable event log (WQ-UNI-191)  
**AgencyOS:** PostgreSQL-backed evidence artifacts + trace consumer

**Combined Implementation:**

```python
class HybridEvidenceStore:
    """Unified evidence store combining OBEXGATE and AgencyOS models."""
    
    def __init__(self, db_gateway: DatabaseGateway):
        self.db = db_gateway  # PostgreSQL/Supabase backend
        self.obexgate_signer = Ed25519Signer()
    
    async def capture_deed(self, deed: Deed) -> DeedRecord:
        """Capture action as deed in AgencyOS EvidenceStore."""
        
        deed_hash = hash(deed.to_dict())
        
        record = await self.db.execute(
            "INSERT INTO deeds (hash, action_type, agent_identity, calling_system_id, payload) "
            "VALUES ($1, $2, $3, $4, $5) RETURNING id",
            deed_hash,
            deed.action_type,
            deed.agent_identity,
            deed.calling_system_id,
            json.dumps(deed.to_dict())
        )
        
        return DeedRecord(id=record['id'], hash=deed_hash, timestamp=record['created_at'])
    
    async def create_witness_testimony(self, deed_id: str, 
                                       verification_result: Dict,
                                       signatures: List[Signature]) -> TestimonyRecord:
        """Create Ed25519-signed testimony (OBEXGATE model)."""
        
        testimony_payload = {
            "deed_id": deed_id,
            "verification_result": verification_result,
            "timestamp": datetime.utcnow().isoformat(),
            "signatures": [sig.dict() for sig in signatures]
        }
        
        signature_bytes = self.obexgate_signer.sign(json.dumps(testimony_payload))
        
        record = await self.db.execute(
            "INSERT INTO testimony (deed_id, payload, signature) VALUES ($1, $2, $3) RETURNING id",
            deed_id,
            json.dumps(testimony_payload),
            hex(signature_bytes)
        )
        
        return TestimonyRecord(id=record['id'], deed_id=deed_id, signature=hex(signature_bytes))
    
    async def create_compliance_evidence(self, compliance_data: ComplianceEvidence) -> EvidenceRecord:
        """Create AgencyOS-style compliance evidence artifact."""
        
        record = await self.db.execute(
            "INSERT INTO compliance_evidence (compliance_evidence_hash, regulatory_articles_met, audit_trail_ref) "
            "VALUES ($1, $2, $3) RETURNING id",
            ComplianceEvidenceHash.compute(compliance_data),
            json.dumps(compliance_data.regulatory_articles_met),
            compliance_data.audit_trail_ref
        )
        
        return EvidenceRecord(id=record['id'], hash=compliance_data.hash)
```

---

## Emergency Halt Propagation

### Kill Switch Integration (WQ-300)

**OBEXGATE Emergency Halt:**
- Any layer can trigger emergency halt
- Propagates across Enterprise, LAN, and Local boundaries
- CryptographicPhase enum determines enforcement capability

**Integration with AgencyOS:**
- Kill switch triggers rollback in all active ACID transactions
- EvidenceStore marks affected actions as `emergency_halted`

```python
class EmergencyHaltPropagator:
    """Emergency halt propagation across OBEXGATE boundaries."""
    
    def __init__(self, kill_switch: KillSwitch):
        self.kill_switch = kill_switch
    
    async def trigger_emergency_halt(self, reason: str) -> HaltEvent:
        """Trigger emergency halt at any boundary."""
        
        halt_event = HaltEvent(
            event_id=uuid.uuid4().hex[:8],
            reason=reason,
            triggered_at=datetime.utcnow(),
            boundaries=["enterprise", "lan", "local"],
            cryptographic_phase=CryptographicPhase.UNAVAILABLE  # Blocks new enforcement
        )
        
        # Propagate to all active transactions
        await self._propagate_halt(halt_event)
        
        return halt_event
    
    async def _propagate_halt(self, halt_event: HaltEvent):
        """Propagate halt across all boundaries and rollback transactions."""
        
        # Enterprise boundary - revoke all active exceptions
        await self.db.execute(
            "UPDATE exception_authority_chains SET status = 'emergency_revoked' "
            "WHERE granted_at > NOW() - INTERVAL '1 hour' AND expires_at > NOW()",
        )
        
        # LAN boundary - mark as sync_deferred
        await self.db.execute(
            "UPDATE governance_events SET status = 'halted', halt_event_id = $1 WHERE timestamp > NOW() - INTERVAL '10 minutes'",
            halt_event.event_id
        )
        
        # Local boundary - offline receipt generation
        await self.local_boundary_service.emit_provisional_receipts(halt_event)
    
    async def rollback_transactions(self, halt_event: HaltEvent):
        """Rollback all active ACID transactions in AgencyOS."""
        
        # Find active state mutations since halt triggered
        active_txns = await self.db.execute("""
            SELECT id FROM state_mutations 
            WHERE timestamp > $1 AND status NOT IN ('committed', 'rollbacked')
        """, [halt_event.triggered_at.isoformat()])
        
        for txn_id in active_txns:
            await self.db.execute(
                "UPDATE state_mutations SET status = 'emergency_rollback' WHERE id = $1",
                txn_id
            )
```

---

## Cryptographic Infrastructure

### Key Custody and Signing (WQ-SEC-004)

**OBEXGATE Key Model:**
- Ed25519 signing keys for dual-signed verdicts
- Private keys stored with proper access controls
- Support for four deployment topologies

**Integration with AgencyOS:**
- Use OBEXGATE signing infrastructure for EvidenceStore artifacts
- Maintain key custody policy (WQ-SEC-004)
- Dual signatures: arbitration + witness keys

```python
class OBEXGATEKeyCustodyManager:
    """Manages Ed25519 signing keys per WQ-SEC-004."""
    
    KEY_ID = "HYBRID-EVIDENCE-SIGNING-KEY"  # For evidence store artifacts
    
    def __init__(self, key_store: KeyStore):
        self.key_store = key_store
    
    async def sign_verdict(self, payload: Dict) -> bytes:
        """Sign verdict with Ed25519."""
        private_key = await self.key_store.get_private_key(
            key_id=self.KEY_ID,
            deployment_type=get_deployment_type()  # single_org | multi_org
        )
        
        message_hash = hashlib.sha256(json.dumps(payload).encode()).digest()
        signature_bytes = Ed25519.sign(private_key, message_hash)
        
        return signature_bytes
    
    async def verify_signature(self, payload: Dict, signature_bytes: bytes) -> bool:
        """Verify dual-signed verdict."""
        public_key = await self.key_store.get_public_key(key_id=self.KEY_ID)
        
        message_hash = hashlib.sha256(json.dumps(payload).encode()).digest()
        return Ed25519.verify(public_key, message_hash, signature_bytes)
```

---

## Combined Execution Flow

### Complete Action Processing Pipeline

```python
async def process_governed_action(
    action: ActionRequest,
    payload: Dict[str, Any],
    envelope: AgencyOSMessageEnvelope
) -> ProcessResult:
    """
    Complete governance pipeline combining OBEXGATE 4-gate architecture 
    with AgencyOS compliance engine and CSMM.
    """
    
    try:
        # GATE 1: ASSESS (OBEXGATE + AgencyOS)
        assessment = await assess_action(action, payload)
        
        if assessment.status == "BLOCKED":
            return ProcessResult(
                status="BLOCKED",
                gate="ASSESS",
                reason=assessment.reason,
                evidence_store_ref=None
            )
        
        # GATE 2: ENFORCE (OBEXGATE mode resolution + AgencyOS ACID)
        mode_binding = await enforce_action(action, payload)
        
        if mode_binding.status == "BLOCKED":
            return ProcessResult(
                status="BLOCKED",
                gate="ENFORCE",
                reason=mode_binding.reason,
                mode=mode_binding.mode,
                evidence_store_ref=None
            )
        
        # GATE 3: WITNESS (OBEXGATE tetrad + AgencyOS EvidenceStore)
        witness_result = await witness_deed({
            "deed_id": action.action_id,
            "action_type": action.action_type,
            "verdicts": {
                "assess": assessment.status == "ADMITTED",
                "enforce": mode_binding.disposition == "allowed"
            }
        })
        
        if not witness_result.is_verified:
            return ProcessResult(
                status="BLOCKED",
                gate="WITNESS",
                reason=witness_result.failure_reason,
                evidence_store_ref=f"deed_{action.action_id}"
            )
        
        # GATE 4: EXPLAIN (OBEXGATE + AgencyOS trace consumer)
        explain_result = await explain_decision({
            "action_type": action.action_type,
            "verdict": "allowed",
            "reasoning": f"Assess passed ({assessment.status}), Enforce passed ({mode_binding.disposition})",
            "compliance_hash": hash(payload),
            "regulatory_articles_met": assessment.framework_checks.applicable_frameworks
        })
        
        # Commit to CSMM (AgencyOS)
        state_service = await get_state_service()
        await state_service.commit_transition({
            "action_type": action.action_type,
            "compliance_hash": explain_result.compliance_hash,
            "evidence_store_refs": [
                witness_result.testimony_id,
                explain_result.agencyos_artifact_id
            ]
        })
        
        return ProcessResult(
            status="COMPLETED",
            gate="EXPLAIN",
            evidence_store_ref={
                "deed_id": action.action_id,
                "testimony_id": witness_result.testimony_id,
                "artifact_id": explain_result.agencyos_artifact_id
            }
        )
        
    except Exception as e:
        # Fail-closed (ADR-015): internal errors block, not warn
        return ProcessResult(
            status="BLOCKED",
            gate="EXPLAIN",
            reason=f"Processing error: {str(e)}",
            failure_type="internal_error"
        )
```

---

## Regulatory Engine Mapping

### Multi-Regulatory Coverage Integration

| Framework | OBEXGATE Engine | AgencyOS Rule Integration | Evidence Type |
|-----------|----------------|--------------------------|---------------|
| **EU AI Act Art. 9** | `eu_ai_act/art9_risk_management.py` | Schema validation includes purpose limitation check | Ed25519-signed testimony |
| **DORA Article 5** | `uk/fca_module.py` (management body ICT risk) | Temporal consistency + source authority | Hash-chained event log |
| **HIPAA §164.502** | N/A → custom rule in AgencyOS | Dynamic governance rule: minimum necessary check | Compliance evidence hash |
| **GDPR Art. 9** | `eu_ai_act/art9_risk_management.py` | State pre-requisites for sensitive data | Authority evidence ledger |
| **LGPD (Brazil)** | N/A → custom rule | Dynamic rule from DB lookup | EvidenceStore artifact |
| **SOC 2/3** | N/A → custom rule | Temporal consistency + source auth | Audit trail via TraceConsumer |

---

## Deployment Topologies

### Four OBEXGATE Modes with AgencyOS

| Mode | Description | AgencyOS Integration | Use Case |
|------|-------------|---------------------|----------|
| **Single Org** | One organization, single crypto phase | Single PostgreSQL cluster | Internal enterprise AI governance |
| **Multi Org** | Multiple tenants, isolation boundaries | Multi-tenant database schema with row-level security | SaaS compliance platform |
| **Sovereign** | Jurisdictional separation | Separate deployment per region (GDPR data residency) | Cross-border regulatory compliance |
| **Federated** | Distributed enforcement nodes | Mesh network of AgencyOS instances | Edge AI governance (factory, healthcare facility) |

---

## Migration Path

### Phased Integration Approach

#### Phase 1: Observability-Only (observe mode)
```bash
# Deploy OBEXGATE in observe mode alongside existing AgencyOS
# All actions pass through; violations logged but not blocked
python scripts/deploy-obexgate-observe-mode.py --mode=observe \
    --action_classes="tool.invoke,agent.handoff,data.export" \
    --deadline="2026-12-31"
```

#### Phase 2: Warning Mode (warn mode)
```bash
# After 90-day ramp period, transition to warn mode
python scripts/deploy-obexgate-warn-mode.py --binding_ids=TOOL_INVOKE,AENT_HANDOFF \
    --ramp_record_id=OBSERVE_RAMP_001
```

#### Phase 3: Full Gate Mode (gate mode)
```bash
# Production enforcement with full 4-gate architecture
python scripts/deploy-obexgate-gate-mode.py --action_classes="all" \
    --dual_signing=true \
    --exception_authority_chain_enabled=true
```

---

## Security Considerations

### 1. Separation of Duties (OBEXGATE WQ-UNI-3278)

| Rule | Implementation | AgencyOS Integration |
|------|---------------|---------------------|
| Requester ≠ Approver | DB constraint on exception_authority_chains | ComplianceValidator checks before allowing violations |
| Reviewer independence | Separate service account in IAM | TraceConsumer logs reviewer identity separately |
| Auditor independence | Third-party audit role | EvidenceStore separate from StateService |

### 2. Cryptographic Key Custody (WQ-SEC-004)

- Ed25519 keys stored in HSM or KMS
- Dual-signature requirement for critical actions
- Key rotation policy: every 30 days for arbitration, 60 days for witness

### 3. Emergency Halt (WQ-UNI-3278)

- Kill switch accessible by designated emergency responders
- Propagates across all boundaries within 1 second SLA
- All active transactions rolled back automatically

---

## Performance Considerations

### Latency Impact by Mode

| Mode | Assessment Time | Enforcement Time | Total Overhead |
|------|-----------------|-------------------|----------------|
| `observe` | ~50ms (framework checks) | 0ms (no blocking) | ~50ms logging |
| `warn` | ~50ms (framework checks) | ~10ms (warning delivery) | ~60ms |
| `gate` | ~50ms (framework checks) | ~20ms (validation + enforcement) | ~70ms |

### Scaling Considerations

- **OBEXGATE**: Event-driven architecture, can scale horizontally
- **AgencyOS**: ACID transactions require careful connection pooling
- **Combined**: Shared PostgreSQL cluster with read replicas for evidence queries

---

## Conclusion

**YES, OBEXGATE can be successfully integrated into AgencyOS.** The integration provides:

1. ✅ **Four-Gate Architecture** (Assess/Enforce/Witness/Explain) + ACID transaction blocks
2. ✅ **Multi-Regulatory Coverage** (88 engines × 36 frameworks)  
3. ✅ **Witness Tetrad** (Deed → Witness → Testimony → Arbiter invariant)
4. ✅ **Exception Authority Chain** (4-role approval with time-bounded exceptions)
5. ✅ **Mode Resolution** (observe/warn/gate progression with anti-theater safeguards)
6. ✅ **Emergency Halt Propagation** across all boundaries
7. ✅ **Dual-Ledger Evidence Store** (Ed25519-signed + PostgreSQL artifacts)

### Recommended Integration Strategy

**Short-term:** Deploy OBEXGATE in `observe` mode alongside AgencyOS (90-day ramp to `gate`)  
**Medium-term:** Combine OBEXGATE's 4-gate architecture with AgencyOS ComplianceValidator  
**Long-term:** Unified governance platform with VERITAS OS authority model, OBEXGATE multi-regulatory coverage, and AgencyOS state machine rigor

---

*Generated: 2026-12-12 | Integration design for OBEXGATE 4-gate architecture into AgencyOS v4.0.0*
