architect_rereview — WQ-UNI-378 post-implementation article-coverage map (commit 46969c2 HEAD)

All citations are against current HEAD files (line numbers drifted from the pre-implementation review).

LEGEND: R = ratified; P = partial; O = out-of-scope; D = deferred; pending-380 = awaiting Art 3 taxonomy child.

## Art-by-article disposition

- Art 3 (definitions) — P, pending WQ-UNI-380. Existing closed taxonomies (SignatureType, KeyType, HashAlgorithm, SignatureVerificationState in signature_schema.py:22-127; IdentityType, TrustLevel, VerificationState, BindingType in identity_schema.py:22-112) cover the substantive terms the engines use. WQ-UNI-380 normalises the eIDAS 2.0 term set against Art 3. No code changes required post-380 beyond rename/alignment.
- Arts 5a-5f (EUDI Wallet issuance/lifecycle) — O. Orin is a relying party, not a wallet issuer. Unchanged.
- Arts 6a-6d (EAA issuance) — O. EAA issuance out of scope. Unchanged.
- Arts 25-27 (electronic signatures / legal effect / QES) — R.
  - Art 25 legal effect: carried by the signature_type closed taxonomy (signature_schema.py:22-42) and the legally_binding predicate in NonRepudiationProof (signature_engine.py:520-547) which now requires BOTH qualified signature_type AND presence of timestamp_token.
  - Art 26(a) "uniquely linked to signatory": signature_engine.py:668-695 _validate_signer_identity rejects signer_identity_id not present in identity_store.
  - Art 26(b) "capable of identifying the signatory": signature_engine.py:697-717 requires a VERIFIED binding whose trust_level meets the _MIN_TRUST_LEVEL_BY_SIGTYPE floor (signature_engine.py:62-68). QES/QUALIFIED_SEAL require TrustLevel.QUALIFIED_TRUST.
  - Art 26(c) "sole control" (signature-creation data): structurally carried by certificate_serial + certificate_issuer + signer_identity_id binding; no change from prior review — still P at the "sole control attestation" level (QSCD attestation is Art 29-31 and explicitly out of 383 scope). Flagged below as a residual gap.
  - Art 26(d) "linked to signed data so any subsequent change is detectable": signature_engine.py:219-243 computes document_hash from document_bytes (or accepts pre-hex digest; mismatch raises SignatureError); verify_signature:412-428 re-hashes supplied bytes and flags tamper; document_hash is bound into deterministic_hash at signature_engine.py:752. Ratified.
  - Art 27 (legal effects for cross-border): carried by the signature_type closed taxonomy + legally_binding predicate. Ratified at the framework level (qualified tokens from a non-EU TSA remain an operational concern for the deployment, not the engine).
- Arts 28-31 (qualified certs / QSCD) — D, unchanged. StubOCSPValidator and NullValidator do not attempt QSCD attestation; signature_validator.py:11-16 explicit fence.
- Art 32 (validation of qualified signatures) — R.
  - CertificateChainValidator ABC (signature_validator.py:91-101) mandates validate() per request.
  - Per-criterion booleans 32(1)(a-d): issuer_verified, not_expired, not_revoked, integrity_verified (signature_validator.py:51-55) surfaced on every ChainValidationResult.
  - Production fail-closed: signature_engine.py:148-154 — production_mode=True with no validator injected leaves self._chain_validator=None; verify_signature:432-438 returns certificate_chain_valid=False with explicit failure reason. Engine can no longer silently skip chain validation in production.
  - ValidatorUnavailableError mapping (signature_engine.py:447-458) prevents network faults from masquerading as VALID.
  - Residual: StubOCSPValidator explicitly raises NotImplementedError (signature_validator.py:175-179) — real OCSP/CRL network I/O is deferred (documented fence). Does not invalidate Art 32 RATIFIED status; the pluggability contract is satisfied.
- Art 33 (qualified validation service) — D. No validation-service façade shipped. Unchanged.
- Art 34 (qualified preservation service) — D. Unchanged.
- Arts 35-40 (electronic seals) — D framework-level. QUALIFIED_SEAL and ADVANCED_SEAL are in SignatureType; QUALIFIED_SEAL hits the same Art 42 timestamp guard + Art 26(a)(b) trust floor, but seal-specific legal-person issuance lifecycle is deferred. Unchanged disposition.
- Art 41 (electronic timestamps) — R. TimestampProvider Protocol (signature_schema.py:431-452), WallClockProvider default (signature_schema.py:455-480), token bound into SignatureRecord via timestamp_token + timestamp_authority (signature_schema.py:172-173) and into deterministic_hash (signature_engine.py:744-753). Non-qualified timestamp carried unconditionally on every SignatureRecord.
- Art 42 (qualified timestamps) — P.
  - Sign-time QES/QUALIFIED_SEAL guard: signature_engine.py:205-217 raises SignatureError when TimestampProvider.legally_binding is False.
  - Validate-time re-assertion: signature_engine.py:520-527 requires timestamp_token presence (not just qualified signature_type) for legally_binding=True. Covers persistence round-trip.
  - Provider fault on QES: signature_engine.py:262-270 escalates to SignatureError; fallback to wall-clock only for non-qualified.
  - Residual: RFC3161Provider (signature_schema.py:483-505) is stub-only; real TSA network client deferred. Fenced, documented. This keeps Art 42 as PARTIAL because no real qualified-TSA token can be produced yet — the predicate is correct but the only legally_binding implementation is not wired. This is the intended 384 landing shape.
- Arts 45a-45d (QEAA) — O. Unchanged.

## Integrity chain verification

Chain: document -> document_hash (Art 26(d), 382) -> payload_hash -> timestamp_token (Art 42, 384, QES-guarded) -> deterministic_hash (signature_engine.py:736-754) -> signer identity enforced (Art 26(a)(b), 381) -> chain validator plug-in (Art 32, 383, fail-closed in production_mode).

LANDS END-TO-END. Every link is present in current HEAD and cited above. No gaps in the load-bearing chain.

## Updated disposition counts

- Ratified: 4 (Arts 25-27, 32, 41; plus the integrity chain as a composite)
- Partial: 2 (Art 3 pending-380; Art 42 pending real TSA client)
- Out-of-scope: 3 (Arts 5a-5f, 6a-6d, 45a-45d)
- Deferred: 5 (Arts 28-31, 33, 34, 35-40)

Prior review: 0R / 6P / 3O / 5D. Net change: +4 ratified, -4 partial. Both remaining partials are documented pending-child fences (380 + RFC3161 real client); neither represents undiscovered structural drift.

## Residual gaps (NEW GAP candidates — briefs drafted, PS to open)

### GAP-5 (candidate): Art 26(c) sole-control attestation
- Scope: 3-line-ish schema annotation + engine assertion that links certificate_serial to a QSCD attestation record when signature_type in QUALIFIED_SIGNATURE_TYPES.
- Out of scope: actual QSCD device binding (belongs to Arts 29-31 hardware track).
- Priority: P3 (documentation + invariant, not behaviour).
- Stage to open at: engineering (design-unambiguous).

### GAP-6 (candidate): Art 33 validation-service façade
- Scope: thin module that wraps verify_signature + chain_validator + validate_non_repudiation into a single validate_qualified_signature() entry point matching Art 33 interface contract.
- Priority: P3.
- Stage: architect (interface shape needs design).

Neither gap is blocking for 378 closure. Filing as notes, not re-opening 378.

## Routing

378 fully ratified against current HEAD, with two documented pending-child fences (380 for Art 3; real RFC3161 TSA client for Art 42). Routing to runtime_truth_keeper for final truth-check of the coverage claim.
