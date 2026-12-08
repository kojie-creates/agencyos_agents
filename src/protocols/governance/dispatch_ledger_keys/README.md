# Dispatch Ledger Keys

This directory holds the Ed25519 **public** keys authorized to sign entries
on the Dispatch Invariant Ledger (`runtime/dispatch/ledger/`). No private
keys, seed material, or signing secrets are ever committed to this directory
or anywhere else in the repository.

## File format

- **One key per file.**
- **Key encoding:** Ed25519 raw public key encoded as **64 hexadecimal
  characters** (32 bytes, lowercase hex). No PEM, no base64, no line breaks.
- **Filename pattern:** `<role>-<key_id>.pub`
  - `<role>` — the dispatch-stratum role authorized to sign with this key
    (e.g. `product_steward`, `architect`).
  - `<key_id>` — a short opaque identifier for the key (e.g. the first 8 hex
    characters of the key itself, or a monotonic counter such as `k001`).
  - Example: `product_steward-k001.pub`

Any file in this directory that does not match the pattern, or whose contents
are not exactly 64 lowercase hex characters (optionally followed by a single
trailing newline), is invalid and must be ignored by verifiers.

## Rotation protocol

A key is added, superseded, or removed only via a dedicated `key_rotation`
ticket class. The rotation ticket MUST include:

1. The **diff** to this directory (file added / file removed / file modified).
2. A **countersignature** — both the **product_steward** role and the
   **architect** role must endorse the rotation in the ticket body (each
   leaves a signed attestation note).
3. A reference to the superseding ledger entry (if the rotation is being
   recorded into the ledger itself via a `supersedes` link).

No key may be added, changed, or removed by a single actor. No key may be
added outside a `key_rotation` ticket. Lane D (Truth Keeper) rejects any
PR that modifies this directory without a linked `key_rotation` ticket and
both countersignatures present.

## Scope

These keys authorize appends to the **dispatch-stratum** ledger only. They
are distinct from:

- `runtime/state/immutable_event_log.py` per-session Ed25519 keys, which
  are generated in memory and never persisted.
- Any witness-stratum or runtime-stratum key material handled elsewhere.

Do not reuse a key across strata.
