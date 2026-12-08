# Canonical per-engine coverage command (WQ-ATTEST-01)

## Problem this solves
`pytest.ini` bakes `addopts = --import-mode=importlib --cov=runtime --cov-report=term-missing
--cov-fail-under=75` into EVERY pytest run. Passing an additional `--cov=<module>` then creates a
SECOND coverage scope, and the per-engine number becomes unreliable (the same file reported 0% vs
95% depending on invocation). coverage.py also rejects `--cov=<path>.py` ("module-not-imported") —
it wants a dotted module/package.

## Canonical command (reliable, reproducible)
```
python -m pytest <TEST_PATH> -o addopts= -p no:cacheprovider \
    --cov=<DOTTED.ENGINE.MODULE> --cov-report=term
```
Then read the engine file's OWN row, e.g.:
```
runtime\compliance\dora\_371_ict_risk.py     245      9    96%
```

- `-o addopts=` overrides the baked-in pytest.ini addopts (the root cause of the swing).
- `--cov=<dotted.module>` — dotted form, NOT a `.py` path.
- Read the engine row, not TOTAL (TOTAL == engine row only when scoped to one module).

## Example
```
python -m pytest runtime/compliance/gdpr/art20 -o addopts= -p no:cacheprovider \
    --cov=runtime.compliance.gdpr.art20.engine --cov-report=term
# -> runtime\compliance\gdpr\art20\engine.py   ...   95%
```

## Automated
`tools/validate/attestation_harness.py` `_run_coverage()` uses exactly this invocation. Run the
harness over a spec (e.g. `tools/validate/needs_reaudit_spec.json`) for batch per-engine coverage.

## Hygiene
`coverage annotate` emits `*.py,cover` files into the tree. These are artifacts — never commit them.
See `.gitignore` (`*.py,cover`). WQ-ATTEST-01 removed 1761 stray ones (2026-06-14).
