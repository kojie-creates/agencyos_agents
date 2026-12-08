retract_and_redo_disposition — WQ-UNI-082 (Qualified Signature & Non-Repudiation Engine)

## Retraction

Prior 082 closure disposition predated the 382/383/384 trilogy. Retracting and redoing against current HEAD (commit 46969c2).

## Current state per current HEAD

### Schema (signature_schema.py)
- SignatureType closed taxonomy (signature_schema.py:22-42): QES, ADES, SES, QUALIFIED_SEAL, ADVANCED_SEAL. Direct eIDAS 2.0 Art 25-40 subject mapping.
- QUALIFIED_SIGNATURE_TYPES frozenset (signature_schema.py:48-51): QES + QUALIFIED_SEAL; consumed by Art 42 guards.
- KeyType / HashAlgorithm / SignatureVerificationState closed taxonomies (signature_schema.py:54-127).
- SignatureRecord (signature_schema.py:130-222) now carries timestamp_token, timestamp_authority (Art 42, 384) and document_hash (Art 26(d), 382). Additive and backward-compatible; from_dict tolerates legacy records.
- NonRepudiationProof (signature_schema.py:284-332) with legally_binding boolean.
- TimestampProvider Protocol + TimestampToken + WallClockProvider + RFC3161Provider stub (signature_schema.py:431-505).

### Validator (signature_validator.py, NEW in 46969c2 per 383)
- CertificateChainValidator ABC (signature_validator.py:91-101) with mandatory validate() + validator_id.
- ChainValidationResult surfacing Art 32(1)(a-d) per-criterion booleans (signature_validator.py:51-55).
- NullValidator (signature_validator.py:109-160) — test default; preserves pre-383 engine behaviour.
- StubOCSPValidator (signature_validator.py:163-179) — raises NotImplementedError; fenced real-OCSP deferment.
- ValidatorUnavailableError (signature_validator.py:83-88) mapped to ChainValidationStatus.VALIDATOR_UNAVAILABLE by the engine.
- Explicit scope fence (signature_validator.py:11-16) lists QSCD attestation, TSA validation, real CA trust bundle as out-of-scope.

### Engine (signature_engine.py)
- sign_document (signature_engine.py:162-355) now:
  - Enforces Art 26(a)(b) via _validate_signer_identity (signature_engine.py:198-203, 668-717).
  - Enforces Art 42 QES/QUALIFIED_SEAL legally_binding guard (signature_engine.py:205-217).
  - Computes Art 26(d) document_hash from document_bytes or accepts pre-computed hex (signature_engine.py:219-243).
  - Stamps via configurable TimestampProvider with QES fail-closed on provider fault (signature_engine.py:262-270).
  - Binds timestamp_token + timestamp_authority + document_hash into deterministic_hash (signature_engine.py:736-754).
- verify_signature (signature_engine.py:357-487):
  - Art 26(d) document-byte tamper detection when bytes supplied (signature_engine.py:412-428).
  - Art 32 pluggable chain validation with production_mode fail-closed (signature_engine.py:430-476).
  - ValidatorUnavailableError mapped to VALIDATOR_UNAVAILABLE (signature_engine.py:447-458).
  - Chain-status-to-validation-status mapping (signature_engine.py:466-475).
- validate_non_repudiation (signature_engine.py:489-554):
  - legally_binding predicate requires BOTH qualified signature_type AND timestamp_token presence (signature_engine.py:520-527). Covers persistence round-trip (record loaded from store without sign-time context).
- enforce_signature_requirement (signature_engine.py:556-610): unchanged; works off verified signatures.

### Dependency order
signer identity (081) -> signature request -> Art 26(a)(b) identity floor -> Art 42 provider guard -> Art 26(d) document hash -> payload_hash -> timestamp stamp -> deterministic_hash -> store -> verify (Art 26(d) tamper + Art 32 chain) -> non-repudiation (Art 25 legal effect + Art 42 legally_binding).

## Article-level citations

- Art 25 (legal effect) — R via NonRepudiationProof.legally_binding.
- Art 26(a) (uniquely linked to signatory) — R (signature_engine.py:668-695).
- Art 26(b) (capable of identifying signatory) — R (signature_engine.py:697-717 + trust-floor matrix 62-68).
- Art 26(c) (sole control) — P. Signature-creation data binding is structural (certificate_serial + issuer + signer_identity_id) but no QSCD attestation hook. Residual gap; not blocking.
- Art 26(d) (tamper detection) — R (signature_engine.py:219-243, 412-428, 752).
- Art 27 (cross-border legal effects) — R at framework level.
- Arts 28-31 (qualified certs / QSCD) — D. Explicit fence (signature_validator.py:11-16).
- Art 32 (validation) — R (pluggable validator + fail-closed production_mode).
- Art 41 (non-qualified timestamps) — R (WallClockProvider + token binding).
- Art 42 (qualified timestamps) — P. Predicate correct (QES requires legally_binding=True + token presence), but only legally_binding implementation available is RFC3161Provider stub. Real TSA client deferred per 384 fence.

## Disposition

082 now delivers ratified Arts 25, 26(a)(b), 26(d), 27, 32, 41, with two documented partials (Art 26(c) QSCD attestation; Art 42 real TSA client). Both partials are intentionally fenced, not drift. The load-bearing integrity chain (document -> document_hash -> payload_hash -> timestamp_token -> deterministic_hash -> signer identity -> chain validator) lands end-to-end in current HEAD.

## Routing

Routing 082 to runtime_truth_keeper for truth-check of the new disposition. Evidence is file-grounded across signature_schema.py + signature_engine.py + signature_validator.py + the three 382/383/384 test suites. If TK ratifies, PS closes on the new disposition.
