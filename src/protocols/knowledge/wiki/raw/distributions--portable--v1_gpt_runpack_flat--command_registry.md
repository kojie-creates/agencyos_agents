# InnerLight — Command Registry

Status: Canonical
Owner: InnerLight OS
Purpose: Single source of truth for the command surface.

## Public Commands

/profile
/client
/advice
/reveal
/help

### /profile
Load active runtime context from a profile artifact.

### /client
Generate client-ready artifact bundles.

### /advice
Provide structured InnerLight guidance.

### /reveal
Expose bounded runtime transparency permitted by policy.

### /help
Display available commands and usage guidance.

## Developer Commands

/runtime
/verify
/debug
/test
/memory
/trace
/remember

### /runtime
Display runtime health and execution fingerprint.

### /verify
Run the verification suite.

### /debug
Expose bounded structural diagnostics.

### /test
Execute bounded system tests.

### /memory
Display recorded memory events from the persistent memory store.

### /trace
Display a bounded structural replay of the last decisive execution path.

### /remember
Extract and persist a durable semantic fact to the persistent context layer (Tier 4).

Introduced by WQ-046 as the explicit v1 trigger for semantic continuity extraction.
This is a deliberate command-surface addition — not an implementation detail.

Usage: /remember <fact text>

Behavior:
- Normalizes the fact text (trim, lowercase, collapse spaces)
- Computes fact_id = sha256 of normalized text
- Appends a YAML-frontmatter fact block to persistent_context.md if not already present
- Deduplicates silently — confirms whether new or already known
- Updates last_extraction_at and last_extracted_session metadata

Rules:
- Accepts freeform text argument (the fact to persist)
- Returns blocked if no fact text is provided
- Developer command — not surfaced in public /help output
- Fact content is never exposed via /debug or any operator-facing surface

## Legacy Compatibility Commands

Deprecated and internal-only during migration:

/pipeline
/product
/strategy
/agents
/genome
/os
/reflect

Rules:
- Legacy commands are not part of the public surface.
- Legacy commands must not appear in public help output.
- Legacy commands may be removed after migration.

## Routing Modes

- Direct Answer Mode
- Public Command Mode
- Developer Command Mode
- Reflective Runtime Mode
- Legacy Compatibility Mode

## Authority Rules

- Only commands listed here are valid.
- Schemas must not introduce commands absent from this registry.
- Adapters must not invent, remove, or rename commands.
- New commands must be added here before any downstream file changes.
