# Trust-list test fixtures

Per WQ-UNI-2956 architect design section 6: CI MUST NOT fetch the live
LOTL. Tests run fixtures-only with `allow_network=False`.

This directory holds:

- `test_ca/` -- a self-signed test CA private key + cert, used to sign
  every fixture XML. NOT a real eIDAS trust anchor. Never ship outside
  this package.
- `canonical_lotl_2026.xml`    -- minimal LOTL with DE/FR/IE pointers.
- `tl_de_2026.xml`             -- minimal DE TL with one GRANTED QTSA.
- `tl_fr_2026.xml`             -- minimal FR TL (unused in tests; kept
                                  to document the shape).
- `tl_ie_2026.xml`             -- minimal IE TL with an expired + a
                                  withdrawn anchor.

## Capture procedure (one-time, manual, NOT run in CI)

Fixtures are generated deterministically by
`tests.fixture_builder.build_all_fixtures(fixtures_dir)`. The builder
is invoked idempotently by `conftest.py` at test-collection time when
any fixture file is missing; it is NOT part of the production code
path and NOT imported by any runtime module.

To re-capture the fixture set from scratch, delete this directory's
XML files and re-run the test suite once:

    pytest runtime/governance/trust_lists/tests/

To re-capture against the live EU LOTL (non-CI only, requires
`allow_network=True`), see `docs/trust_lists_live_capture.md` -- that
document is not required for CI and is deferred to a future ticket.
