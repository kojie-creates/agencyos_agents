"""
Dispatch Invariant Ledger — append-only substrate for dispatch-stratum
governance (WQ-UNI-295.1).

Public surface:
    DispatchInvariantLedgerEntry  — dataclass for ledger entries
    validate_entry                — JSON-schema validator
    SchemaError                   — raised on schema violation
    canonical_form_for_hash       — deterministic UTF-8 canonicalization
    sign_entry                    — Ed25519 signing
    verify_entry                  — single-entry verification
    DispatchLedgerStore           — append-only filesystem store
    G_META, G1..G7                — genesis entry bodies

Stratum discipline: every entry has stratum="dispatch". Module MUST NOT
import from runtime/compliance/invariant/.
"""

from src.protocols.runtime.dispatch.ledger.schema import (  # noqa: F401
    DispatchInvariantLedgerEntry,
    SchemaError,
    validate_entry,
)
from src.protocols.runtime.dispatch.ledger.chain import (  # noqa: F401
    canonical_form_for_hash,
    sign_entry,
    verify_entry,
)
from src.protocols.runtime.dispatch.ledger.store import DispatchLedgerStore  # noqa: F401
from src.protocols.runtime.dispatch.ledger.genesis import (  # noqa: F401
    G_META,
    G1,
    G2,
    G3,
    G4,
    G5,
    G6,
    G7,
)
