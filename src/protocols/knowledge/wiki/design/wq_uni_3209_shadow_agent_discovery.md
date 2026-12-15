# WQ-UNI-3209 — Shadow AI Agent Discovery Scanner (Architect Design)

**Date:** 2026-05-08
**Author:** Architect
**Status:** Engineering-ready
**Lane:** B (new subsystem extension)
**IP boundary:** Kojie IP only — no EVF/PRISM coupling

## 1. Context audit (existing surface)

WQ-UNI-3091 already shipped under `runtime/discovery/`:

- `scanner.py` — `ScannerEngine` + `CloudAPIScanner` / `NetworkDiscoveryScanner` / `LogAuditScanner` / `ConfigAuditScanner`
- `cloud_providers/` — AWS / GCP / Azure
- `config_parsers/` — terraform / helm / cloudformation / ansible / signature
- `risk_classifier.py`, `witness_bridge.py`, `report_generator.py`
- `schema.py` — `DiscoveredAgent`, `ScanResult`, `RiskClassification`, `RegistrationStatus`, `WitnessRegistrationRecommendation`

Witness primitives audited:

- `runtime/witness/emitter.py` — `emit_witness_event` writes to `runtime_state/witness_events.jsonl`
- `runtime/witness/checks/registry.py` — `CheckRegistry` is **health-check** registry, NOT agent identity
- `runtime/witness/daemon.py` — IPC daemon (contract-frozen per WQ-UNI-3117); observation server, not scheduler
- No agent-identity registry exists as a distinct module today

**Conclusion:** WQ-UNI-3209 fills the gaps WQ-UNI-3091 left open: (a) host-side process / API-key surface, (b) periodic-scan daemon, (c) authoritative reconciliation contract against the Witness event log, (d) customer dashboard surface.

## 2. Open-question decisions

| # | Question | Decision |
|---|---|---|
| 1 | Canonical agent-identity registry location | New `runtime/discovery/agent_registry.py` — persisted projection of `runtime_state/witness_events.jsonl` (events of `kind=agent.registered`). `CheckRegistry` is NOT it. |
| 2 | New daemon vs reuse `witness/daemon.py` | NEW daemon at `runtime/discovery/daemon.py`. Do not extend `witness/daemon.py` — contract-frozen, different role (IPC observation server). |
| 3 | Tetrad placement | **Witness-of-absence.** Discovery realises Witness on Deeds whose authors never registered. Confirmed. |
| 4 | MVP detection surface | Host process scan + API-key/env inventory. (Cloud / network / log / config already shipped in 3091.) |
| 5 | Inventory schema | Reuse `DiscoveredAgent`; add `HostProcessObservation` + `ApiKeyObservation` evidence subtypes; new `ReconciliationDiff` dataclass; persist as JSONL. |
| 6 | Witness-registry reconciliation | New `runtime/discovery/reconciliation.py`; reads `witness_events.jsonl`, produces (unregistered, drifted, clean) sets. |
| 7 | Deployment topology | **Federated.** Host-side daemon (on-prem); reconciliation + dashboard cloud-side. Only fingerprints/hashes egress; raw process argv stays local. |
| 8 | Multi-tenancy | `tenant_id` mandatory on every observation; storage partitioned at `runtime_state/<tenant_id>/discovery/`. |
| 9 | Customer surface | `dashboard/src/pages/ShadowAgentInventory.tsx` — NOT `ui/`. Per `feedback_dashboard_placement.md`. |

## 3. MVP scope

### In
- Host-side process scanner (`HostProcessScanner` ScannerProvider) — argv heuristics, Python/Node interpreter loading LLM SDKs (`openai`, `anthropic`, `langchain`, `autogen`, `crewai`, `llamaindex`)
- API-key / env-var inventory (`ApiKeyInventoryScanner` ScannerProvider) — env-var heuristics for known LLM provider key formats; secret-manager scan deferred to P1
- Periodic scheduler daemon (`runtime/discovery/daemon.py`)
- Reconciliation diff (`runtime/discovery/reconciliation.py`)
- Agent-identity registry projection (`runtime/discovery/agent_registry.py`)
- Tenant-partitioned persistence (`runtime/discovery/persistence.py`)
- Dashboard inventory page (`dashboard/src/pages/ShadowAgentInventory.tsx`)
- REST endpoint `/api/discovery/inventory` (already-extant `runtime/dashboard_api/` pattern)

### Out (P1+)
- Secret-manager scan (Vault, AWS Secrets Manager)
- Container-image scan
- Cloud IAM principal scan (defer; different trust model)
- Real-time push (poll-only MVP)
- Cross-tenant federation reconciliation

## 4. Module layout

```
runtime/discovery/
  agent_registry.py         # NEW — projection of witness_events.jsonl
  reconciliation.py         # NEW — diff(registered, discovered) -> ReconciliationDiff
  persistence.py            # NEW — tenant-partitioned JSONL writer/reader
  daemon.py                 # NEW — periodic scheduler
  scanners/
    __init__.py             # NEW
    host_process.py         # NEW — HostProcessScanner
    api_key_inventory.py    # NEW — ApiKeyInventoryScanner
  schema_extensions.py      # NEW — HostProcessObservation, ApiKeyObservation, ReconciliationDiff
  tests/
    test_agent_registry.py
    test_reconciliation.py
    test_persistence.py
    test_daemon.py
    test_host_process.py
    test_api_key_inventory.py
    test_schema_extensions.py

runtime/dashboard_api/
  shadow_agent_inventory.py # NEW — REST endpoint
  tests/test_shadow_agent_inventory.py

dashboard/src/pages/
  ShadowAgentInventory.tsx
  ShadowAgentInventory.test.tsx
```

## 5. Detection-surface modules (signatures)

### `HostProcessScanner(ScannerProvider)`
- Iterates running processes via `psutil.process_iter(['pid','name','cmdline','username','exe'])`
- Heuristics:
  - Python interpreter with imports of `openai`, `anthropic`, `langchain`, `autogen`, `crewai`, `llama_index` (resolved by inspecting argv + open `.py` file or `sys.modules` via `/proc/<pid>/maps` on Linux; argv-only on Windows)
  - Node process with argv referencing `@anthropic-ai/sdk`, `openai`, `langchain`
- Read-only; never mutates process state
- Emits `DiscoveredAgent` with `evidence=[HostProcessObservation(...)]`

### `ApiKeyInventoryScanner(ScannerProvider)`
- Env-var name heuristics: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `AZURE_OPENAI_*`, `AWS_BEDROCK_*`
- Hashed-only egress: never log / persist raw key values; SHA-256 prefix (first 8 chars) for evidence dedup
- Emits `DiscoveredAgent` with `evidence=[ApiKeyObservation(env_var_name=..., key_hash_prefix=...)]`

## 6. Inventory schema

```python
# runtime/discovery/schema_extensions.py
@dataclass(frozen=True)
class HostProcessObservation:
    host_id: str
    pid: int
    process_name: str
    argv_hash: str           # sha256 of argv joined; raw argv NEVER egressed
    detected_sdks: tuple[str, ...]
    user: str
    first_seen: str          # ISO8601 UTC
    last_seen: str

@dataclass(frozen=True)
class ApiKeyObservation:
    host_id: str
    env_var_name: str
    key_hash_prefix: str     # 8 hex chars of sha256
    provider: str            # "openai" | "anthropic" | ...
    first_seen: str
    last_seen: str

@dataclass(frozen=True)
class ReconciliationDiff:
    tenant_id: str
    scan_id: str
    timestamp: str
    unregistered: tuple[DiscoveredAgent, ...]
    drifted: tuple[DiscoveredAgent, ...]
    clean: tuple[DiscoveredAgent, ...]
```

Persistence: `runtime_state/<tenant_id>/discovery/inventory.jsonl` (append-only) and `runtime_state/<tenant_id>/discovery/diff_<scan_id>.json` (per-scan).

## 7. Reconciliation contract

```python
# runtime/discovery/reconciliation.py
class Reconciler:
    def __init__(self, registry: AgentRegistry, witness_log_path: Path) -> None: ...
    def reconcile(self, scan: ScanResult) -> ReconciliationDiff: ...
```

`AgentRegistry.list_registered(tenant_id) -> tuple[RegisteredAgent, ...]` reads `witness_events.jsonl`, filters `kind == "agent.registered"`, dedupes by `agent_id`. Diff strategy:

- **unregistered** = discovered ∧ ¬registered (by `agent_id` derived from fingerprint)
- **drifted** = discovered ∧ registered ∧ fingerprint mismatch (e.g. SDK version changed, host changed)
- **clean** = discovered ∧ registered ∧ fingerprint matches

Failure modes: missing log file → empty registered set + log warning (do NOT crash); malformed JSONL line → skip + counter increment.

## 8. Daemon

```python
# runtime/discovery/daemon.py
class DiscoveryDaemon:
    def __init__(self, scan_interval_seconds: int, tenants: tuple[str, ...]) -> None: ...
    def run_forever(self) -> None: ...                # blocking loop
    def run_once(self, tenant_id: str) -> ReconciliationDiff: ...
```

Default interval: 300s. Graceful SIGTERM drain (5s, mirrors `witness/daemon.py` pattern). PID file at `runtime_state/discovery_daemon.pid`. CLI `python -m runtime.discovery.daemon --tenant <id>` (CLI excluded from coverage via `# pragma: no cover` per established pattern).

## 9. REST + dashboard surface

`GET /api/discovery/inventory?tenant_id=<id>` → JSON `ReconciliationDiff` (latest).
`GET /api/discovery/scans?tenant_id=<id>&limit=50` → list of scan summaries.

Dashboard page renders three tables (Unregistered / Drifted / Clean), each row showing fingerprint, evidence summary, suggested action ("Register via Witness" CTA → POST to existing Witness registration path).

## 10. Test strategy

- Unit tests per module; 100% strict coverage (per `feedback_coverage_policy`)
- `psutil` mocked in `test_host_process.py` (no live process iteration in tests)
- `os.environ` patched in `test_api_key_inventory.py`; raw key values NEVER appear in test fixtures (use synthetic keys)
- Daemon tested via `run_once`; `run_forever` covered by injecting a one-shot stub clock
- Reconciliation tested with fixture `witness_events.jsonl`
- Tenant isolation: integration test with two tenants, verify no cross-read

## 11. Acceptance criteria (engineering)

1. `runtime/discovery/scanners/host_process.py` exposes `HostProcessScanner(ScannerProvider)`; conforms to existing `ScannerProvider` ABC; read-only verified.
2. `runtime/discovery/scanners/api_key_inventory.py` exposes `ApiKeyInventoryScanner(ScannerProvider)`; **never** logs or persists raw API key values (test asserts on log capture + persisted JSONL).
3. `runtime/discovery/schema_extensions.py` defines `HostProcessObservation`, `ApiKeyObservation`, `ReconciliationDiff` — all `@dataclass(frozen=True)`, ISO8601 timestamps.
4. `runtime/discovery/agent_registry.py` exposes `AgentRegistry.list_registered(tenant_id)` — reads `runtime_state/witness_events.jsonl`, filters `kind=="agent.registered"`, dedupes by `agent_id`. Tolerates missing/malformed entries.
5. `runtime/discovery/reconciliation.py` exposes `Reconciler.reconcile(scan) -> ReconciliationDiff` returning correct unregistered/drifted/clean partition. Fingerprint mismatch defined as any field difference in `(detected_sdks, host_id, user)`.
6. `runtime/discovery/persistence.py` exposes `write_inventory(tenant_id, ...)` + `write_diff(tenant_id, diff)`; tenant partition enforced at `runtime_state/<tenant_id>/discovery/`; cross-tenant read MUST raise.
7. `runtime/discovery/daemon.py` exposes `DiscoveryDaemon` with `run_once` and `run_forever`; SIGTERM drain ≤5s; PID file at `runtime_state/discovery_daemon.pid`. CLI `__main__` excluded with `# pragma: no cover`.
8. `runtime/dashboard_api/shadow_agent_inventory.py` exposes `GET /api/discovery/inventory` and `GET /api/discovery/scans`; tenant_id query param required; missing tenant → HTTP 400.
9. `dashboard/src/pages/ShadowAgentInventory.tsx` renders three sections (Unregistered / Drifted / Clean) using existing dashboard table component; loading + error states; vitest unit test covering render of each state.
10. Strict 100% coverage for every new module; pytest summary + coverage report quoted verbatim in implementation report; no waivers without explicit `# pragma: no cover` justification.

## 12. Adjacency

- BR-Rec-5 Vendor Assessment: separate concern (third-party vendor due-diligence; no overlap with runtime detection). Sequence after.
- JW-Rec-7 Chaos Toolkit: orthogonal (failure-injection, not discovery). No coupling.
- WQ-UNI-3091: complementary — 3091 = cloud/config/network/log; 3209 = host-process/api-key. Same package, additive providers.

## 13. Constraints summary

- No EVF / PRISM coupling. No imports from `runtime/evf/` or PRISM modules.
- Multi-tenant codebase, single-tenant deployment for MVP.
- Strict 100% coverage.
- All raw secrets / argv / process metadata stays on-host; only hashed fingerprints egress.
