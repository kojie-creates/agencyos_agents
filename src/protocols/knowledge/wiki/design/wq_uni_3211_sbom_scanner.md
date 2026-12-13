# WQ-UNI-3211 — Shadow AI SBOM + Container Scanner (Architect Design)

**Date:** 2026-05-08
**Author:** Architect
**Status:** Engineering-ready
**Lane:** A (extension within `runtime/discovery/scanners/` package)
**IP boundary:** Kojie IP only — no EVF/PRISM coupling
**Parent:** WQ-UNI-3209 (closed) — pattern source

## 1. Context

3209 shipped runtime detection (`HostProcessScanner`, `ApiKeyInventoryScanner`) under the `ScannerProvider` ABC with `WitnessBridge` emission and tenant-partitioned persistence. 3211 shifts detection left into the SDLC: lockfile/manifest walking + OCI container layer scanning + a canonical signature registry, blocking PRs via a CI subcommand. No new subsystem; additive providers.

## 2. Decisions (the six PS-flagged questions)

| # | Question | Decision | Rationale |
|---|---|---|---|
| 1 | Container scan: build vs delegate vs hybrid | **Hybrid with delegate-default** | Default to `syft` JSON SBOM via subprocess (mature, broad ecosystem coverage, Apache-2.0). Provide an in-house `OciTarballWalker` adapter behind the same `ContainerImageScanner` interface for air-gapped customers. Both feed the same signature matcher. Avoids reinventing OCI parsing while preserving the "Kojie IP only" core (signature registry + matcher are ours; the walker is interchangeable). |
| 2 | Signature registry shape | **JSON data file + frozen dataclass loader** | `runtime/discovery/scanners/signatures.json` (auditable diff; CI registry-staleness check trivial) loaded into `tuple[Signature, ...]` of `@dataclass(frozen=True)` at import time. Single source of truth; no in-code/data drift. |
| 3 | CLI entrypoint location | **`runtime/discovery/scanners/cli.py`** | Keep with the scanners it drives; matches 3209 daemon CLI placement (`runtime/discovery/daemon.py`). `tools/discovery/` reserved for ops-side glue. Invoked via `python -m runtime.discovery.scanners.cli`. |
| 4 | Inventory partitioning | **Single `inventory.jsonl` + `source` field on every record** | Avoids file-set sprawl per scanner kind. `source ∈ {"host_process","api_key","sbom","container_image"}`. Reconciler filters by source as needed. Schema-additive; backward-compatible with 3209 records (default `source="host_process"` on legacy reads). |
| 5 | `DiscoveredAgent.host_id` for static contexts | **Overload with prefixed synthetic IDs** — no schema variant | `sbom:<sha256(canonical_repo_path)[:16]>` and `image:<image_digest>`. Adds no schema; documented convention enforced by helpers in `signatures.py` (`make_sbom_host_id`, `make_image_host_id`). New evidence subtypes carry the structured fields. |
| 6 | MVP lockfile coverage | **In:** `requirements.txt`, `requirements*.lock`, `Pipfile.lock`, `pyproject.toml` (PEP 621 + `[tool.poetry.dependencies]`), `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `go.mod`, `Cargo.toml`. **Defer:** `go.sum`, `Cargo.lock` (transitive resolution adds parser cost without changing top-level LLM-SDK detection). Can be added in P2 without schema change. |

## 3. Module layout

```
runtime/discovery/scanners/
  signatures.py              # NEW — Signature dataclass, registry loader, matcher, host_id helpers
  signatures.json            # NEW — canonical signature registry (data)
  sbom.py                    # NEW — SbomScanner(ScannerProvider) + per-format parsers
  container.py               # NEW — ContainerImageScanner(ScannerProvider) + SyftAdapter + OciTarballWalker
  cli.py                     # NEW — `python -m runtime.discovery.scanners.cli`
runtime/discovery/tests/
  test_signatures.py
  test_sbom.py
  test_container.py
  test_scanner_cli.py
  fixtures/sbom/             # NEW — synthetic lockfiles per ecosystem
  fixtures/oci/              # NEW — synthetic minimal OCI tarball + canned syft JSON
```

No changes to `schema.py`. Additive `SbomObservation` + `ContainerImageObservation` in `schema_extensions.py`.

## 4. Signature registry

### 4.1 Shape

```python
# runtime/discovery/scanners/signatures.py
@dataclass(frozen=True)
class Signature:
    ecosystem: str                  # "python" | "javascript" | "go" | "rust"
    canonical_name: str             # dist-name as it appears on the index
    aliases: tuple[str, ...]        # normalised import names + dash/underscore variants
    provider: str                   # "anthropic" | "openai" | "google" | "cohere" | ...
    sdk_kind: str                   # "llm_client" | "agent_framework" | "model_runtime"
    min_version: str | None         # informational; matcher is name-based for MVP

REGISTRY_VERSION: str               # semver string; bumped on every signatures.json change
SIGNATURES: tuple[Signature, ...]   # loaded at import; immutable
```

`registry_fingerprint()` returns sha256 of canonicalised `signatures.json` for the CI staleness check.

### 4.2 MVP entries

**Python (canonical_name → aliases → provider):**
- `anthropic` → (`anthropic`,) → anthropic
- `openai` → (`openai`,) → openai
- `langchain` → (`langchain`, `langchain-core`, `langchain_core`) → langchain
- `llama-index` → (`llama_index`, `llama-index-core`, `llama_index_core`) → llamaindex
- `transformers` → (`transformers`,) → huggingface
- `cohere` → (`cohere`,) → cohere
- `mistralai` → (`mistralai`,) → mistral
- `google-generativeai` → (`google_generativeai`, `google.generativeai`) → google
- `vertexai` → (`google-cloud-aiplatform`, `google_cloud_aiplatform`) → google

**JS:**
- `@anthropic-ai/sdk` → () → anthropic
- `openai` → () → openai
- `langchain` → (`@langchain/core`,) → langchain
- `llamaindex` → (`@llamaindex/core`,) → llamaindex
- `@google/generative-ai` → () → google

Alias matching is case-insensitive and `_`/`-` normalised.

### 4.3 Customer extension

Out of MVP. Boundary defined: `Reconciler` will accept an optional second registry layer in P2 (`signatures_custom.json` per tenant under `runtime_state/<tenant_id>/discovery/`). No code surface in v1.

## 5. SBOM scanner

`SbomScanner(ScannerProvider)`:
- `provider_name = "sbom"`
- `scan(scope: Path) -> ScanResult` walks `scope` for known manifest filenames (no recursion into `node_modules`, `.venv`, `vendor/`, `target/`)
- Per-format parsers in `sbom.py`:
  - `requirements.txt` / `*.lock`: line regex `^([A-Za-z0-9_.\-]+)\s*(==|>=|~=|@)?\s*(.+)?` (stdlib `re`)
  - `Pipfile.lock`: `json`
  - `pyproject.toml`: `tomllib` (3.11+) — parse `[project.dependencies]` + `[tool.poetry.dependencies]`
  - `package.json`: `json` — `dependencies` + `devDependencies` + `peerDependencies`
  - `package-lock.json`: `json` — top-level `packages` keys
  - `yarn.lock`: line regex (`^"?([^"@]+)@`) — no full grammar parse for MVP
  - `pnpm-lock.yaml`: `pyyaml` — `packages:` keys
  - `go.mod`: line regex `^require\s+([\w./\-]+)\s+v[\w.\-+]+`
  - `Cargo.toml`: `tomllib` — `[dependencies]` + `[dev-dependencies]`
- Each detected dep is matched against `SIGNATURES` (ecosystem-scoped); matches emit a `DiscoveredAgent` with `evidence=[SbomObservation(...)]`, `host_id=make_sbom_host_id(scope)`.
- Non-LLM deps are silently dropped (no logging).

```python
@dataclass(frozen=True)
class SbomObservation:
    host_id: str            # "sbom:<hash>"
    manifest_path: str      # repo-relative
    ecosystem: str
    package_name: str
    declared_version: str | None
    matched_signature: str  # canonical_name
    first_seen: str         # ISO8601 UTC
```

## 6. Container scanner

`ContainerImageScanner(ScannerProvider)`:
- `provider_name = "container_image"`
- `scan(scope: ContainerScanInput) -> ScanResult` where `ContainerScanInput = ImageRef | OciTarballPath`
- Adapter selection:
  - `SyftAdapter` (default): subprocess `syft <ref> -o syft-json`, parse JSON, extract artifacts where `type ∈ {"python","npm","go-module","rust-crate"}`
  - `OciTarballWalker` (fallback): tarfile walk → `manifest.json` → per-layer tarballs → look for `*.dist-info/METADATA`, `package.json`, `go.mod`. Activated when `OBEXGATE_CONTAINER_SCANNER=oci_walker` env or `syft` not on PATH.
- Both return a uniform `tuple[PackageRecord, ...]` to the matcher; matches emit `DiscoveredAgent` with `evidence=[ContainerImageObservation(...)]`, `host_id=make_image_host_id(image_digest)`.

```python
@dataclass(frozen=True)
class ContainerImageObservation:
    host_id: str            # "image:<digest>"
    image_ref: str
    image_digest: str
    layer_digest: str | None
    ecosystem: str
    package_name: str
    installed_version: str | None
    matched_signature: str
    adapter: str            # "syft" | "oci_walker"
    first_seen: str
```

`subprocess` invocation is the single `# pragma: no cover` boundary (process spawn / `FileNotFoundError` paths). Parser of canned syft JSON has full coverage.

## 7. CLI + CI exit-code contract

`python -m runtime.discovery.scanners.cli scan [--path PATH] [--image REF] [--tenant-id ID] [--fail-on {unregistered,any,never}] [--json] [--registry-fingerprint FP]`

| Exit | Meaning |
|---|---|
| 0 | Clean — no unregistered LLM dep found OR `--fail-on never` |
| 1 | Unregistered LLM dep matched (policy violation) |
| 2 | Scanner error (parse failure, image unreachable, syft missing in delegate-only mode) |
| 3 | Registry staleness — `--registry-fingerprint` provided and does not match current `registry_fingerprint()` |

`--json` emits `{"scan_id","tenant_id","registry_version","registry_fingerprint","matches":[...],"errors":[...]}` to stdout. Non-JSON mode prints a human table. Block-PR semantics for CI consumers: treat exit `1` and `3` as fail; `2` configurable.

CLI module has `# pragma: no cover` only on `if __name__ == "__main__":` and `sys.exit(...)` lines; argument parsing + dispatch are tested.

## 8. WitnessBridge emission

Reuse 3209 `WitnessBridge.publish(DiscoveredAgent)`. Two new `provider_name` values registered: `"sbom"`, `"container_image"`. No schema changes; `host_id` carries the `sbom:` / `image:` prefix; consumer reconciliation treats these as static-context observations (no drift comparison against runtime fingerprint — they populate the `unregistered` set only).

## 9. Persistence

Reuse `runtime/discovery/persistence.py`. Records appended to `runtime_state/<tenant_id>/discovery/inventory.jsonl` with new mandatory `source` field. Migration: persistence reader treats missing `source` as `"host_process"` (one-line default); no rewrite of historical files.

## 10. Test strategy

- 100% strict coverage per `feedback_coverage_policy.md`.
- Pre-approved `# pragma: no cover` boundaries (must be justified inline):
  1. `subprocess.run` invocation in `SyftAdapter` (stub the result; cover parser separately)
  2. `if __name__ == "__main__":` and final `sys.exit` in `cli.py`
- Fixtures (synthetic, no live downloads):
  - `fixtures/sbom/python/requirements.txt` (mix: 2 LLM hits, 3 non-hits, 1 alias)
  - `fixtures/sbom/python/pyproject.toml` (PEP 621 + Poetry variants)
  - `fixtures/sbom/python/Pipfile.lock`
  - `fixtures/sbom/js/package.json`
  - `fixtures/sbom/js/package-lock.json`
  - `fixtures/sbom/js/yarn.lock`
  - `fixtures/sbom/js/pnpm-lock.yaml`
  - `fixtures/sbom/go/go.mod`
  - `fixtures/sbom/rust/Cargo.toml`
  - `fixtures/oci/syft_output.json` (canned)
  - `fixtures/oci/minimal_image.tar` (synthetic, ≤4KB; one layer with one METADATA file)
- Test classes:
  - `test_signatures.py`: registry load, alias matching, `_`/`-` normalisation, fingerprint stability, ecosystem scoping
  - `test_sbom.py`: per-format parsing, no-recursion into `node_modules`/`.venv`, host_id determinism, non-LLM deps dropped silently
  - `test_container.py`: SyftAdapter parse, OciTarballWalker walk, adapter selection (env var + missing-binary), digest carry-through
  - `test_scanner_cli.py`: each exit code (0/1/2/3), `--json` shape, `--fail-on` modes, `--registry-fingerprint` mismatch
- Tenant isolation: persisted records carry `tenant_id`; cross-tenant read raises (3209 contract preserved).

## 11. Acceptance criteria (engineering)

1. `runtime/discovery/scanners/signatures.py` exposes `Signature` (frozen dataclass), `SIGNATURES` (tuple, loaded from `signatures.json` at import), `REGISTRY_VERSION`, `registry_fingerprint()`, `match(ecosystem, package_name) -> Signature | None` with `_`/`-` and case-insensitive alias normalisation, plus `make_sbom_host_id(path)` / `make_image_host_id(digest)`.
2. `runtime/discovery/scanners/signatures.json` contains the §4.2 MVP entries with explicit `registry_version` field; tests assert per-entry presence.
3. `runtime/discovery/scanners/sbom.py` exposes `SbomScanner(ScannerProvider)` with `provider_name="sbom"`; supports the §6 lockfile set; skips `node_modules`, `.venv`, `vendor`, `target`; emits `DiscoveredAgent` with `evidence=[SbomObservation,...]` and prefixed `host_id`.
4. `runtime/discovery/scanners/container.py` exposes `ContainerImageScanner(ScannerProvider)` with `provider_name="container_image"`, `SyftAdapter` (delegate, default), and `OciTarballWalker` (in-house fallback) — both implement a single `extract(scope) -> tuple[PackageRecord, ...]` adapter contract; selection via env `OBEXGATE_CONTAINER_SCANNER` or syft availability.
5. `schema_extensions.py` adds `SbomObservation` and `ContainerImageObservation` as `@dataclass(frozen=True)` with ISO8601 timestamps; no edits to `schema.py`.
6. `runtime/discovery/persistence.py` records gain a mandatory `source` field on write; reader defaults missing `source` to `"host_process"`. No legacy file rewrites.
7. `runtime/discovery/scanners/cli.py` implements the §7 contract — flags, exit codes 0/1/2/3, `--json` output shape, `--fail-on` modes, `--registry-fingerprint` staleness check.
8. WitnessBridge emission reuses 3209 `publish()` unchanged; `provider_name` values `"sbom"` and `"container_image"` registered; no schema additions to `DiscoveredAgent`.
9. Test fixtures land under `runtime/discovery/tests/fixtures/sbom/` and `fixtures/oci/`; no live network calls in any test (assert via monkeypatched `urllib`/`socket` if needed); synthetic OCI tarball ≤4KB.
10. Strict 100% coverage; pre-approved `# pragma: no cover` only on (a) `SyftAdapter` subprocess spawn, (b) `cli.py` `__main__` guard + final `sys.exit`. Pytest summary + `coverage report` line quoted verbatim in implementation report.

## 12. Out of scope (P2+)

- `go.sum`, `Cargo.lock` transitive resolution
- Customer-extensible per-tenant signature overlays
- CycloneDX / SPDX SBOM ingestion (we emit detection, not consume external SBOMs)
- Trivy adapter (syft chosen; trivy is an interchangeable second adapter if customers demand)
- Drift detection across container image versions (no temporal comparison in v1; `unregistered` only)
- Real-time registry pull from external feed (registry is in-repo only)

## 13. Open questions

- None blocking. All six PS-flagged decisions are resolved in §2. Trivy-vs-syft preference and customer overlay design surface only after first paying customer confirms pipeline shape.

## 14. Constraints summary

- Kojie IP only — no `runtime/evf/` or PRISM imports
- Multi-tenant codebase; tenant_id mandatory on every emitted record
- Strict 100% coverage; only the two §11.10 pragma boundaries pre-approved
- No live network calls in scanner runtime or tests
- No raw secret persistence (signature scan never reads secret material; reaffirmed)
- Reuse 3209 `ScannerProvider`, `DiscoveredAgent`, `WitnessBridge`, persistence partition; no parallel hierarchy
