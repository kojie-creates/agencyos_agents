retract_and_redo_disposition — WQ-UNI-081 (Digital Identity & Trust Binding Engine)

## Retraction

Prior closure dispositions on 081 predated the 381 wiring and understated Art 26(a)(b) coverage. Retracting and redoing against current HEAD (commit 46969c2).

## Current state per current HEAD

### Schema (identity_schema.py)
- IdentityType closed taxonomy covering natural_person, legal_entity, device, service, wallet, organization, public_authority (identity_schema.py:22-46). Aligned with eIDAS 2.0 Reg (EU) 2024/1183 identity subject set.
- TrustLevel closed taxonomy LOA_LOW / LOA_SUBSTANTIAL / LOA_HIGH / QUALIFIED_TRUST (identity_schema.py:49-66) — direct eIDAS LoA mapping.
- VerificationState closed taxonomy (identity_schema.py:69-90) with UNVERIFIED/PENDING/VERIFIED/EXPIRED/REVOKED/SUSPENDED.
- BindingType closed taxonomy (identity_schema.py:93-112) including SIGNATURE_BINDING, the load-bearing link to WQ-UNI-082.
- IdentityBindingRecord frozen dataclass with deterministic_hash + trace_id (identity_schema.py:115-183).
- IdentityValidationResult + IdentityCoverageReport value objects with full round-trip (to_dict/from_dict).

### Engine (identity_engine.py)
- verify_identity (identity_engine.py:99-152) — input validation + trust-level verification.
- bind_action_to_identity (identity_engine.py:154-231) — deterministic hash, store persistence, trace emission.
- validate_identity_binding (identity_engine.py:233-290) — verification-state branching covering UNVERIFIED/EXPIRED/REVOKED/SUSPENDED.
- enforce_trust_level (identity_engine.py:292-360) — trust-level + allowed-actions matrix enforcement.
- _TRUST_ENFORCEMENT_MATRIX (identity_engine.py:49-71) maps each LoA to allowed_actions + reverification window + MFA/qualified-cert requirements. QUALIFIED_TRUST uniquely requires requires_qualified_certificate=True.

### Cross-engine wiring (381 consumed)
IdentityStore is now a first-class dependency of QualifiedSignatureEngine (signature_engine.py:139, 668-717). signer_identity_id on every SignatureRecord must resolve to a VERIFIED IdentityBindingRecord whose trust_level meets _MIN_TRUST_LEVEL_BY_SIGTYPE (signature_engine.py:62-68). This is the Art 26(a)(b) enforcement path; 081 is the authority of record.

## Article-level citations (eIDAS 2.0)

- Art 3 definitions — P, pending WQ-UNI-380. Taxonomies align substantively; formal term alignment is 380's scope.
- Art 6 (general principles of electronic identification) — R. IdentityType + TrustLevel + VerificationState cover the subject/assurance/state triad.
- Art 8 (assurance levels LOA low/substantial/high) — R. identity_schema.py:49-66 + enforcement matrix.
- Art 11a (re-use of electronic identification means) — P. Framework present (bindings are re-queryable by identity_id via store.get_by_identity_id); no explicit cross-context re-use attestation emitted. Residual gap.
- Arts 5a-5f (EUDI Wallet issuance) — O. IdentityType.WALLET is a relying-party acceptance type, not an issuance surface.
- Arts 26(a)(b) (signer identity uniquely linked + capable of identifying) — R via 381 wiring in signature_engine.py:668-717.

## Disposition

081 now delivers a ratified Art 6 + Art 8 + Art 26(a)(b)-enforcement substrate with one documented partial (Art 11a cross-context re-use attestation) and one pending-child (Art 3 via 380). The engine is the authority consumed by 082/383/384; no duplication of identity semantics lives elsewhere.

## Routing

Routing 081 to runtime_truth_keeper for truth-check of this new disposition. Evidence is file-grounded (schema + engine + 381 integration). If TK ratifies, PS closes on the new disposition without needing a fresh ticket spawn.
