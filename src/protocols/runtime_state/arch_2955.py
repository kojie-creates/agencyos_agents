from tools.ticketing import default_client

NOTE = r"""ARCHITECT DESIGN -- WQ-UNI-2955 (eIDAS 2.0 Art 42 real RFC3161 qualified-timestamp client)

Scope: promote Art 42 from partial -> ratified by implementing a real RFC 3161 client
behind the existing TimestampProvider Protocol. No schema changes. No engine changes.
Sign/validate call sites remain as-is.

----------------------------------------------------------------------
1. CLIENT CLASS SHAPE
----------------------------------------------------------------------
Keep the name RFC3161Provider. It already satisfies TimestampProvider at
runtime_checkable isinstance, and both engine wiring and existing test
(test_signature_engine_timestamp.py lines 291, 301) import that symbol.
Renaming would ripple unnecessarily and break external imports.

Promote from @dataclass(frozen=True) to a regular class. The stub is
frozen because it has no runtime state; the real client needs a held
HTTP transport and parsed cert bundle, which dataclass-frozen precludes
cleanly. Keep the three public attributes (authority_id, legally_binding,
algorithm) as plain instance attributes to preserve Protocol shape.

Constructor (signature):
    RFC3161Provider(
        authority_url: str,
        cert_bundle_path: str | Path,
        authority_id: str = "tsa:rfc3161",
        legally_binding: bool = True,
        algorithm: str = "rfc3161-sha256",
        timeout_seconds: float = 10.0,
        http_transport: HttpTransport | None = None,
        auth: tuple[str, str] | None = None,
        policy_oid: str | None = None,
        chain_validator: CertificateChainValidator | None = None,
    )

Construction must be side-effect-free (no network, no file I/O beyond
reading the PEM bundle). Drop-in replaceable for the stub in tests.

----------------------------------------------------------------------
2. PROTOCOL I/O -- LIBRARY CHOICE
----------------------------------------------------------------------
Decision: USE rfc3161ng (PyPI, MIT, maintained). Do NOT roll our own.

Justification:
  - DER ASN.1 for TimeStampReq/TimeStampResp is a real spec surface
    (RFC 3161 + RFC 5816). Rolling our own is ~400-600 lines of ASN.1
    plus edge-case bugs. Not in scope for a P2 promotion.
  - rfc3161ng wraps pyasn1 with the request/response OIDs and
    imprint/accuracy/serial fields already modelled. Narrow surface.
  - cryptography (already a QES transitive dep) handles signing-cert
    and chain verification, which is where verify() actually lives.
  - asn1crypto is a fallback only if rfc3161ng proves unfit; do not
    hand-roll DER.

Pin: rfc3161ng >=2.1,<3 (exact floor confirmed at engineering time
against the current requirements.txt solver). New runtime dep;
requirements.txt update is in engineering scope, not a separate ticket.

----------------------------------------------------------------------
3. legally_binding DERIVATION
----------------------------------------------------------------------
For THIS ticket: authority-configured at construction. The operator who
wires RFC3161Provider(..., legally_binding=True) is asserting the TSA is
eIDAS-qualified on the EU Trust List.

Fence (include in class docstring):
  "legally_binding is an operator assertion. Automated validation
   against the EU List of Trusted Lists (LOTL) is OUT OF SCOPE for
   WQ-UNI-2955 and is tracked as GAP-LOTL below."

Do NOT derive from cert chain OIDs or Trust List lookup in 2955.

----------------------------------------------------------------------
4. NETWORK TESTABILITY
----------------------------------------------------------------------
Chosen: injectable HTTP transport (DI seam). NOT recorded-fixture mode
as a primary seam.

Define a narrow Protocol (prefer new module
runtime/governance/rfc3161_transport.py to avoid bloating the schema
module):

    class HttpTransport(Protocol):
        def post(self, url, data, content_type, timeout, auth=None) -> HttpResponse: ...

    @dataclass(frozen=True)
    class HttpResponse:
        status: int
        body: bytes
        content_type: str

Default impl: RequestsTransport (thin requests or urllib wrapper;
requests is already a transitive dep). CI never instantiates it.

Tests pass a FakeTransport that returns canned DER bytes. Fixture bytes
(captured once from freetsa.org, committed under
runtime/governance/tests/fixtures/rfc3161/) feed the FakeTransport.
Recorded-fixture is test-only input data to the injected transport, not
a separate mode flag on the client.

Strictly better than a mode flag: one production code path,
recorded-fixture becomes a test-only transport instead of production
behavior.

----------------------------------------------------------------------
5. ERROR MODEL
----------------------------------------------------------------------
All failure modes map to TimestampProviderError (signature_schema.py:427).
Engine already catches it (signature_engine.py:278) and re-raises as
SignatureError for QES/seal, falls back to wall-clock for non-qualified.
No new exception types.

Mapping (raised from stamp()):
  a) Authority unreachable        -> TimestampProviderError("tsa unreachable: ...")
  b) HTTP non-200                 -> TimestampProviderError("tsa http <status>")
  c) Malformed DER response       -> TimestampProviderError("tsa response parse error: ...")
  d) Response status != granted   -> TimestampProviderError("tsa rejected: status=<n> failInfo=<oid>")
  e) Imprint mismatch             -> TimestampProviderError("tsa imprint mismatch")
  f) Policy OID mismatch (if set) -> TimestampProviderError("tsa policy mismatch")
  g) TSA signing cert expired     -> TimestampProviderError("tsa signing cert expired")

verify() returns False on (c)(d)(e)(f)(g). Do NOT raise on
cryptographic failure -- match WallClockProvider.verify contract (bool
return). verify may raise TimestampProviderError only on malformed
INPUT (non-base64 token string).

----------------------------------------------------------------------
6. VERIFY PATH
----------------------------------------------------------------------
verify(token: str, payload_hash: str) -> bool must:
  1. base64-decode token -> DER TimeStampResp bytes
  2. parse via rfc3161ng; extract TSTInfo
  3. check messageImprint matches payload_hash (hash-algo + digest)
  4. check TSTInfo.genTime is well-formed ISO/UTC
  5. verify PKCS#7 SignerInfo signature over TSTInfo using the TSA
     signing cert from the embedded chain (cryptography lib)
  6. validate the TSA signing cert chain via the injected
     CertificateChainValidator from WQ-UNI-383:
         chain_validator.validate(OCSPRequest(
             certificate_serial=<tsa cert serial>,
             certificate_issuer=<tsa issuer DN>,
             expires_at=<tsa cert notAfter ISO>,
         ))
     Require result.valid is True.

If no chain_validator is injected, fall back to NullValidator() (matches
signature_engine.py:152 precedent). TSA chain gets the SAME validator
plug-in point the signer chain already uses. No new validator subclass,
no new interface, exact same Art 32 surface.

----------------------------------------------------------------------
7. TEST CONTRACT (engineering deliverable -- minimum 6 tests; 7 recommended)
----------------------------------------------------------------------
  T1. test_rfc3161_stamp_round_trip_via_fake_transport
      FakeTransport returns a fixture TimeStampResp for a known imprint;
      stamp() produces a TimestampToken with legally_binding=True,
      non-empty base64 token, algorithm="rfc3161-sha256", ISO stamped_at.

  T2. test_rfc3161_verify_round_trip
      verify(token_from_T1, payload_hash) returns True.

  T3. test_rfc3161_verify_imprint_mismatch_returns_false
      verify(token_from_T1, different_hash) returns False.

  T4. test_rfc3161_malformed_response_raises_timestamp_provider_error
      FakeTransport returns garbage bytes; stamp() raises
      TimestampProviderError.

  T5. test_rfc3161_authority_unreachable_raises_timestamp_provider_error
      FakeTransport raises ConnectionError; stamp() re-raises as
      TimestampProviderError. Confirm engine path converts this to
      SignatureError for QES (piggybacks existing
      test_signature_engine_timestamp coverage).

  T6. test_rfc3161_integrates_with_qes_sign_path
      Engine wired with RFC3161Provider(http_transport=FakeTransport(...))
      successfully signs a QES record; resulting SignatureRecord has
      non-empty timestamp_token; validate_non_repudiation returns
      legally_binding=True.

  T7. test_rfc3161_chain_validator_revoked_fails_verify
      Inject a validator that returns REVOKED on the TSA cert; verify()
      returns False. (Bridges to 383.)

Out of scope for test contract: live network, LOTL lookup, long-term
archival re-stamp.

Non-binding-provider-still-rejected-in-QES: already covered by the
existing test_signature_engine_timestamp suite; do NOT duplicate.

----------------------------------------------------------------------
8. OUT-OF-SCOPE FENCE (explicit)
----------------------------------------------------------------------
Not in WQ-UNI-2955:
  - EU LOTL / qualified TSP list lookup and automated legally_binding
    derivation (GAP-LOTL).
  - Offline queue / retry / cache layer (GAP-RETRY).
  - Long-term archival per Art 34 (re-stamping before TSA cert expiry).
  - TSA key rotation handling beyond single-chain verification
    (cross-cert, bridge CA).
  - Nonce roundtrip verification policy beyond what rfc3161ng already
    handles.

----------------------------------------------------------------------
9. DEPENDENCY COUPLING
----------------------------------------------------------------------
  - WQ-UNI-383 (CertificateChainValidator): REUSED, not modified. Real
    client accepts a chain_validator via constructor and calls it in
    verify(). No new subclass required.
  - WQ-UNI-385 (closed): no coupling.
  - WQ-UNI-386 (closed, QualifiedValidationService.timestamp_verified):
    NO facade change required. Facade derives timestamp_verified from
    record.timestamp_token presence (signature_validation_service.py:263).
    A real RFC 3161 token still populates record.timestamp_token as a
    non-empty base64 string, so the existing predicate holds.
    -> Facade is already compatible. Confirmed.
  - WQ-UNI-378 (parent, closed): this ticket is the promotion child.

----------------------------------------------------------------------
10. SIZE ESTIMATE
----------------------------------------------------------------------
Revised vs architect rough estimate (~200 impl + ~150 test + fixtures):

  runtime/governance/signature_schema.py           +30 lines
                                                   (dataclass -> class,
                                                   docstring, attr defaults)
  runtime/governance/rfc3161_client.py      (NEW)  240-280 lines
  runtime/governance/rfc3161_transport.py   (NEW)   60-80 lines
  runtime/governance/tests/test_rfc3161_client.py  (NEW) 220-260 lines
  tests/fixtures/rfc3161/*.der                     2-3 small binary
                                                   fixtures (~2-4 KB)
  requirements.txt                                 +1 line (rfc3161ng)

Total: ~550-650 lines of new code + ~30 schema touch-up. ~30-40% larger
than the architect rough estimate; the delta is the HttpTransport seam
(Item 4) and chain-validator integration in verify (Item 6) -- both
non-negotiable for testability and Art 32 parity.

Coverage target: strict 100% on new files. Unreachable-branch waivers
permitted only for structurally-unreachable network code under
FakeTransport.

----------------------------------------------------------------------
ENGINEERING CONSTRAINTS (summary)
----------------------------------------------------------------------
  - DO NOT rename RFC3161Provider.
  - DO NOT modify TimestampProvider Protocol shape.
  - DO NOT modify signature_engine.py sign/validate logic.
  - DO NOT modify QualifiedValidationService (facade is compatible).
  - DO add rfc3161ng to requirements.txt in this ticket.
  - DO keep construction side-effect-free (no network at __init__).
  - DO route all HTTP through the injected HttpTransport -- no direct
    requests.post in the client class body.
  - DO use the injected CertificateChainValidator for TSA cert chain
    verification; fall back to NullValidator() if none supplied.
  - DO commit fixture DER bytes captured once from a public TSA
    (freetsa.org recommended); fixture capture is a one-shot dev-time
    script, not CI-runtime.

----------------------------------------------------------------------
NEW GAP TICKETS PROPOSED (do not open -- product_steward decides)
----------------------------------------------------------------------
  GAP-LOTL:  EU List of Trusted Lists integration -- automated
             legally_binding derivation from trust-anchor lookup.
             Blocks full Art 22 ratification.
  GAP-RETRY: Offline queue / retry / cache for TSA requests. P3.
  GAP-ART34: Long-term archival re-stamp before TSA signing cert
             expiry (Art 34). P3 until a customer asks.

Handoff: engineering.
"""

client = default_client()
client.update_ticket("WQ-UNI-2955", stage="engineering")
t = client.get_ticket_full("WQ-UNI-2955")
print("stage:", getattr(t.ticket, "stage", None))
print("notes:", len(t.notes))
