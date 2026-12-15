# WQ-223 — Storage Pattern ADR: Multi-Tenant Monitoring Persistence
**Date:** 2026-04-08
**Status:** Accepted
**Author:** Architect

---

## Context

The monitoring subsystem (`monitor/`) manages three categories of runtime data for a multi-tenant SaaS monitoring product:

1. **Baselines** — per-org, per-workflow regression baselines (WQ-221 rekeyed to composite `org_id::workflow_name`)
2. **Organizations** — org identity, API key hashes, metadata
3. **Subscriptions** — per-workflow plan tier and webhook configuration (currently ephemeral in-memory only)

WQ-214 resolved that file-backed JSON is acceptable for phase 2, provided the storage layer is abstracted behind load/save functions to allow future backing store replacement without callers changing. This ADR formalizes that decision, extends it to cover subscriptions, and defines the interface contract all storage modules must follow.

---

## Current State

| Store | File | Status |
|---|---|---|
| Baselines | `runtime_state/monitor/baselines.json` | Persisted. Composite key `org_id::workflow_name` applied in WQ-221. |
| Organizations | `runtime_state/monitor/orgs.json` | Persisted. Keyed by `org_id` (UUID). |
| Subscriptions | None | In-memory only. `_registry: Dict[str, Subscription]` in `monitor/subscription.py`. Lost on process restart. |

`subscription.py` currently lacks org scoping — the `_registry` keys on `workflow_name` alone, with no `org_id` binding. This creates a latent collision risk in a multi-tenant context and must be addressed when persistence is added.

---

## Options Evaluated

### Option A — JSON files per data type (one file per store)

Each logical store maps to one JSON file in `runtime_state/monitor/`. Top-level keys are composite strings (`org_id::workflow_name`) or plain UUIDs depending on entity type.

**Tradeoffs at current scale (single-digit orgs):**
- Zero external dependencies; no install step.
- Files are human-readable and directly inspectable for debugging.
- Full read/write on every operation (load entire file, mutate, write back). Acceptable at low record counts.
- Concurrency safety requires file-level locking or process-level serialization; absent today. Acceptable for single-process deployment.

**Tradeoffs at projected scale (hundreds of orgs, thousands of workflows):**
- Full-file read/write becomes a bottleneck once baselines.json grows beyond a few thousand entries.
- No atomic multi-store transactions; cross-store consistency requires application-layer coordination.
- Operational backup is simple (copy files); no tooling required.
- File corruption on crash during write is recoverable only with write-then-rename (not currently implemented).

### Option B — Single SQLite database with org_id column

One `monitor.db` file. Tables: `orgs`, `baselines`, `subscriptions`. `org_id` is a foreign key and index column on all tables that carry tenant data.

**Tradeoffs at current scale:**
- SQLite ships with Python stdlib (`sqlite3`); zero external dependencies.
- Adds schema migration concern from day one (ALTER TABLE or migration scripts).
- Composite key (`org_id`, `workflow_name`) maps naturally to a two-column PRIMARY KEY.
- Atomic writes via transactions; no file-corruption risk on crash.
- Harder to inspect directly than JSON (requires sqlite3 CLI or tooling).

**Tradeoffs at projected scale:**
- Handles thousands of orgs and millions of rows without read-all-on-write overhead.
- Write-ahead logging (WAL mode) supports concurrent readers with a single writer.
- Schema evolution requires explicit migration management.
- Single file is still copyable for backup.

### Option C — SQLite per org (one .db file per org_id)

Each org gets its own database file: `runtime_state/monitor/orgs/<org_id>.db`.

**Tradeoffs at current scale:**
- Complete tenant isolation at the filesystem level.
- Cross-org queries (e.g., admin dashboard, global billing views) require opening and querying N files.
- File count grows linearly with org count; not a concern at single-digit scale.

**Tradeoffs at projected scale:**
- At hundreds of orgs, cross-org operations become expensive and require fan-out logic.
- Per-org backup and restore is simpler than a shared database.
- Tenant offboarding is a single file delete.
- Schema migration must be applied to every org database individually.
- The current composite key from WQ-221 (`org_id::workflow_name`) is redundant within a per-org database — `workflow_name` alone is sufficient, which would require re-rekeying again.

---

## Recommendation

**Option A — JSON files per data type.**

Rationale:

1. WQ-214 already accepted this pattern; this ADR confirms rather than reverses that decision.
2. Zero external dependencies is a hard constraint for standalone mode. SQLite satisfies this as well, but JSON files are already in production and working.
3. The load/save abstraction required by WQ-214 means the backing store can be swapped to SQLite at scale without touching callers. The interface contract below enforces that boundary.
4. At single-digit org count with single-process deployment, the full-file read/write penalty is negligible.
5. Subscriptions store will be small (one record per subscribed workflow); JSON is appropriate for this volume indefinitely or until multi-process deployment is required.

The trigger condition for revisiting this decision is: concurrent multi-process deployment, or baselines.json exceeding 10,000 entries (approximately 500 orgs × 20 workflows each). Neither condition is projected for phase 2.

---

## Interface Contract

All storage modules must expose exactly this surface. No caller may access the backing file path or internal data structure directly.

```python
# Load: returns the full in-memory representation of the store.
# Returns an empty collection (dict or list) if the store does not yet exist.
def load_<entity>(
    # No required parameters for flat stores (orgs).
    # Scoped stores accept optional filters but default to loading all.
) -> dict | list:
    ...

# Save: persists the full in-memory representation to the backing store.
# Caller is responsible for passing a complete, valid collection.
def save_<entity>(
    data: dict | list,
) -> None:
    ...
```

Concrete signatures in force:

```python
# baseline.py
def load_baseline(org_id: str, workflow_name: str) -> Optional[BaselineRecord]: ...
def save_baseline(org_id: str, record: BaselineRecord) -> None: ...

# org.py
def load_orgs() -> dict[str, Organization]: ...
def save_orgs(orgs: dict[str, Organization]) -> None: ...

# subscription.py (to be implemented — see Subscription Persistence Decision)
def load_subscriptions() -> dict[str, Subscription]: ...
def save_subscriptions(subscriptions: dict[str, Subscription]) -> None: ...
```

Internal `_load_file()` helpers are permitted as private implementation detail. They must not be called from outside the owning module.

All modules must:
- Call `os.makedirs(..., exist_ok=True)` before first write.
- Return a safe empty default when the backing file is absent (do not raise).
- Write atomically where possible (write to temp file, rename into place). This is a constraint for Engineering to implement on all new stores; baseline.py and org.py should be updated in a follow-on work item.

---

## Migration Path

The current file-backed state is the recommended pattern. No migration is required for `baselines.json` or `orgs.json`.

The only outstanding migration action is:

1. **subscription.py** — add `load_subscriptions` / `save_subscriptions` backed by `runtime_state/monitor/subscriptions.json`. The `_registry` dict becomes the in-process cache; it is populated from disk at process start and flushed to disk on every mutation (matching the baseline.py pattern exactly).

2. **Subscription org scoping** — the current `_registry` keys on `workflow_name` alone. When persisting, the key must be changed to the composite `org_id::workflow_name` to prevent cross-tenant collisions. This is a breaking change to the in-memory registry and must be coordinated with all callers of `subscription.register()` and `subscription.get()`.

No data exists in `subscriptions.json` today (the file does not exist), so there is no migration of existing persisted subscription records. The composite key can be adopted from day one on this store.

---

## Subscription Persistence Decision

**Decision: persist subscription state to disk in `runtime_state/monitor/subscriptions.json`.**

Rationale:

- Subscriptions encode plan tier and webhook URL. Both are configuration that must survive process restart. Losing them on restart forces re-registration, which breaks webhook delivery for all orgs until they re-register — an unacceptable reliability gap even in phase 2.
- The `_registry` in its current form is an unintentional ephemeral cache, not a deliberate architectural choice.
- Persisting matches the pattern already established by `orgs.json` and `baselines.json`.
- The file will be small at current scale; no performance concern.

**Key change required:** `subscription.register()` must accept `org_id` as a parameter, and the internal registry key must change from `workflow_name` to `org_id::workflow_name`. This aligns subscriptions with the composite key established in WQ-221 and prevents multi-tenant collisions.

---

## Rejected Alternatives

### Rejected: Option C — SQLite per org

Fan-out cost for cross-org queries makes operational visibility unnecessarily complex at projected scale. Schema migrations must be applied to N files. The composite key adopted in WQ-221 becomes redundant within a per-org store, requiring another rekeying pass. Per-org isolation benefit does not outweigh these costs for a monitoring product where cross-org admin views are expected.

### Rejected: PostgreSQL or other external database

Violates the zero-external-dependencies constraint for standalone mode. Phase 2 explicitly targets single-process deployment without infrastructure requirements. An external database introduces a separate process, connection management, and operational burden that is not warranted at single-digit org count. This option is deferred to a future phase when multi-process horizontal scaling becomes a requirement.

### Rejected: Keeping subscriptions in-memory only

Subscription state encodes billing tier and webhook configuration. Both must persist across restarts. An ephemeral registry requires every org to re-register after each deployment, breaking webhook delivery and creating a support burden. The in-memory-only state was an implementation gap, not a deliberate design.

---

## Engineering Constraints

1. All storage modules must expose only `load_*` and `save_*` public functions. No direct file path access from callers.
2. File paths must remain in `runtime_state/monitor/` (volatile, unversioned, excluded from distributions).
3. `subscription.py` must add `org_id` to the `register()` signature and rekey `_registry` to `org_id::workflow_name` before persistence is added.
4. Atomic write (write-to-temp then rename) is required on all new storage modules. Existing modules (`baseline.py`, `org.py`) should be updated in a follow-on item — not blocking WQ-223.
5. No caller may import `_BASELINE_PATH`, `_ORGS_PATH`, or any equivalent private path constant from another module.
6. The load/save interface must remain stable across backing store changes. If SQLite is adopted later, callers change zero lines.
