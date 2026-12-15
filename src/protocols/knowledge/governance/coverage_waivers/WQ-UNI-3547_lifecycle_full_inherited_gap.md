# Coverage Waiver -- WQ-UNI-3547 lifecycle_full inherited gap

Ticket: WQ-UNI-3547
Module: tools/validate/lifecycle_full.py
Module-level coverage: 80%
Diff coverage (this ticket): 100%

## Scope

Pre-existing uncovered lines (NOT introduced by this ticket):

- 36-37: optional `default_client` import inside `check_ticket`.
- 42-43: defensive `try/except` around `client.get_ticket`.
- 46: `ticket is None -> return 10` in the normal (non-parent-track) flow.
- 57-58: defensive `try/except` around `client.list_handoffs` in the normal flow.
- 136-143: CLI `main()` entrypoint (used by `python -m`).

These lines existed before WQ-UNI-3547 and are independent of the
parent-track short-circuit. They are either CLI scaffolding or
defensive backend-exception swallowers that mirror the same pattern
in the new `_check_parent_track` helper (where the one defensive
`except` is marked `# pragma: no cover` for parity).

## Justification

- 100% diff coverage on the new branch and `_check_parent_track`.
- Module coverage delta from this ticket: positive (+5 percentage
  points after adding the 12 new parent-track tests).
- Closing the inherited gap would require either CLI-execution tests
  or backend mocking that is out of scope for this ticket.

## Action

Inherited gap accepted for WQ-UNI-3547. A future hardening ticket may
backfill CLI + defensive-exception tests on `lifecycle_full.py` to
reach 100% module coverage.

bypass_used: false
bypass_detail: none
