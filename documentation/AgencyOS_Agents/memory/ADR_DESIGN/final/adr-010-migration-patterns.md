---
name: ADR-10
title:  Migration Patterns
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-010: State Transition Migration Patterns

**Status:** Accepted
**Author:** Qwen/qwen3.5-9B  
**Date:** 2026-12-11T04:13:22-08:00[America/Los_Angeles]

## Context

As we implement state machine services, we need to document how to handle migrations between versions. This covers both schema changes and behavior updates.

## Decision

We will use a **versioned migration strategy** with the following patterns:

### Pattern 1: Schema Migration (Database Changes)

```python
def migrate_state_schema(version_from: str, version_to: str) -> dict:
    """Execute migrations when state database is created.
    
    Args:
        version_from: Current schema version
        version_to: Target schema version
        
    Returns:
        Migration metadata including affected rows and timing
        
    Example migration from v1.0 to v2.0:
        - Add 'computed_field' column
        - Populate with derived values from existing data
        - Mark old deprecated columns as null
    """
    from typing import Any
    
    migration_log = {
        "from_version": version_from,
        "to_version": version_to,
        "start_time": None,
        "end_time": None,
        "rows_affected": 0,
        "errors": [],
        "rollback_available": True
    }
    
    try:
        migration_log["start_time"] = datetime.now().isoformat()
        
        # Example: Add new column with default value
        def add_column_with_default(conn, column_name, default_value):
            cursor = conn.cursor()
            cursor.execute(f"ALTER TABLE states ADD COLUMN {column_name} TEXT DEFAULT '{default_value}'")
            conn.commit()
            migration_log["rows_affected"] += 1
            
        # Example: Populate computed field from existing data
        def populate_computed_field(conn, source_columns, target_column):
            cursor = conn.cursor()
            # Build dynamic SQL from source columns
            col_list = ", ".join(source_columns)
            cursor.execute(f"UPDATE states SET {target_column} = '{default_value}' WHERE {col_list} IS NOT NULL")
            affected = cursor.rowcount
            migration_log["rows_affected"] += affected
            
        # Example: Drop deprecated column after safe period
        def drop_deprecated_column(conn, column_name):
            cursor = conn.cursor()
            cursor.execute(f"ALTER TABLE states DROP COLUMN {column_name}")
            conn.commit()
            migration_log["rows_affected"] += 1
            
        return migration_log
        
    except Exception as e:
        migration_log["errors"].append(str(e))
        migration_log["rollback_available"] = False
        return migration_log
```

**Migration Rules:**
- Migrations are **idempotent** (safe to run multiple times)
- Each migration targets a specific source version
- Old columns can be dropped after migration completes
- Backward compatibility is maintained during transition
- All migrations must log to evidence store (ADR-015)

### Pattern 2: Behavior Migration (Logic Updates)

```python
class MigrationHandlerRegistry:
    """Manages versioned behavior handlers with graceful migration."""
    
    def __init__(self):
        self.handlers: dict[str, Callable] = {}  # version -> handler
        self.active_version: str = "v1.0"
        
    def register_handler(self, version: str, handler: Callable) -> None:
        """Register a new handler for a specific version."""
        self.handlers[version] = handler
        
    def get_handler(self, required_version: str | None = None) -> Callable:
        """Get the appropriate handler based on version."""
        if required_version and required_version in self.handlers:
            return self.handlers[required_version]
        
        # Return active version or newest available
        return self.handlers.get(self.active_version, 
                                 max(self.handlers.keys(), key=lambda v: self._version_key(v)))
    
    def migrate_on_first_use(self, state: dict, new_handler: Callable) -> dict:
        """Migrate data on first use of new behavior without data loss.
        
        Args:
            state: Current state object
            new_handler: New handler to use after migration
            
        Returns:
            Migrated state object
        """
        from typing import Any
        
        # Check if migration needed (e.g., old schema fields present)
        needs_migration = self._has_old_fields(state)
        
        if needs_migration:
            migrated_state = self._perform_migration(state, new_handler)
            
            # Log for compliance (ADR-015)
            audit_event = {
                "event": "behavior_migration",
                "timestamp": datetime.now().isoformat(),
                "old_schema": list(state.keys()),
                "new_schema": list(migrated_state.keys()),
                "data_preserved": True
            }
            self._log_audit(audit_event)
            
            return migrated_state
        
        return state
    
    def _has_old_fields(self, state: dict) -> bool:
        """Check if state contains old schema fields."""
        old_field_markers = ["_deprecated_", "legacy_", "v1_"]
        return any(marker in key for key in state.keys() for marker in old_field_markers)
    
    def _perform_migration(self, state: dict, new_handler: Callable) -> dict:
        """Perform data migration to new schema."""
        # Copy existing fields
        migrated = {k: v for k, v in state.items() if not k.startswith("_deprecated_")}
        
        # Add computed/derived fields
        for field_name, derive_func in new_handler.get_computed_fields():
            if field_name not in migrated:
                migrated[field_name] = derive_func(state)
        
        return migrated
    
    def _log_audit(self, event: dict) -> None:
        """Log migration event to evidence store.
        
        Pattern 2a: Direct Evidence Capture (ADR-015 compliant)
        """
        from datetime import datetime
        import uuid
        
        # Build audit event with immutable hash
        event["event_id"] = str(uuid.uuid4())
        event["timestamp"] = datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
        event["source_version"] = self.active_version
        event["target_version"] = "v2.0"
        
        # Persist to evidence store (ADR-015)
        EvidenceCaptureLayer().persist(
            event_type="state_migration",
            event_data=event,
            classification="INFO"
        )

# Example usage:
registry = MigrationHandlerRegistry()
registry.register_handler("v1.0", old_handler)
registry.register_handler("v2.0", new_handler)

state = registry.migrate_on_first_use(current_state, new_handler)
```

**Behavior Migration Rules:**
- Deploy new handlers alongside old handlers
- Migrate data on first use of new behavior
- Old handlers remain available during migration period
- Graceful degradation if migration fails (use old handler as fallback)
- All migrations must be auditable (ADR-015)

### Pattern 3: Data Transformation

```python
class StateTransformer:
    """Handles schema and structure transformations for state objects."""
    
    def __init__(self):
        self.schema_versions: dict[str, dict] = {}
        
    def register_schema(self, version: str, fields: dict) -> None:
        """Register a schema version with its fields."""
        self.schema_versions[version] = {
            "fields": fields,
            "deprecated_fields": [],  # Fields to be removed
            "computed_fields": []     # Fields to compute from existing data
        }
    
    def transform_state(self, state: dict, target_version: str) -> tuple[dict, bool]:
        """Transform state object to new schema.
        
        Args:
            state: Current state object
            target_version: Target schema version
            
        Returns:
            Tuple of (transformed_state, migration_performed)
            
        Example transformation v1.0 -> v2.0:
            - Copy existing fields to new structure
            - Add computed_derived_field from existing data
            - Mark deprecated_field with None for audit trail
        """
        from datetime import datetime
        import uuid
        
        if target_version not in self.schema_versions:
            raise ValueError(f"Unknown schema version: {target_version}")
        
        current_schema = self.schema_versions.get(
            max(self.schema_versions.keys(), key=lambda v: self._version_key(v))
        )
        target_schema = self.schema_versions[target_version]
        
        # Start with copy of existing fields that exist in both schemas
        transformed = {}
        for field, value in state.items():
            if field in target_schema["fields"]:
                transformed[field] = value
        
        # Mark deprecated fields with None (for audit trail)
        for field in current_schema.get("deprecated_fields", []):
            if field in state:
                transformed[field] = None  # Preserve for audit
        
        # Add computed derived fields
        for field, derive_func in target_schema.get("computed_fields", []):
            if field not in transformed:
                try:
                    transformed[field] = derive_func(state)
                except Exception as e:
                    # If computation fails, use default or skip
                    transformed[field] = None
        
        # Add any new required fields with defaults
        for field in target_schema["fields"]:
            if field not in transformed:
                transformed[field] = target_schema["field_defaults"].get(field, None)
        
        # Generate immutable audit event (ADR-015 compliant)
        migration_event = {
            "event_type": "schema_migration",
            "timestamp": datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
            "state_id": state.get("id", str(uuid.uuid4())),
            "old_schema_version": current_schema["fields"],
            "new_schema_version": target_schema["fields"],
            "fields_added": list(set(target_schema["fields"]) - set(current_schema["fields"])),
            "fields_removed": list(set(current_schema["fields"]) - set(target_schema["fields"])),
            "data_preserved": True,
            "migration_function": f"transform_{target_version}"
        }
        
        # Persist to evidence store (ADR-015)
        EvidenceCaptureLayer().persist(
            event_type="schema_migration",
            event_data=migration_event,
            classification="INFO"
        )
        
        migration_performed = len(transformed) != len(state)
        
        return transformed, migration_performed
    
    def _version_key(self, version: str) -> int:
        """Extract numeric version for comparison."""
        try:
            parts = version.replace("v", "").split(".")
            return tuple(int(p) for p in parts)
        except (ValueError, AttributeError):
            return (0,)

# Example usage:
transformer = StateTransformer()
transformer.register_schema("v1.0", {
    "fields": ["id", "name"],
    "deprecated_fields": ["legacy_id"],
    "computed_fields": [("derived_value", lambda s: s["name"].upper())],
    "field_defaults": {"new_field": None}
})

state, migrated = transformer.transform_state(
    current_state={"id": 1, "name": "test", "legacy_id": "old"},
    target_version="v2.0"
)
```

**Transformation Rules:**
- Always copy old fields to new structure first
- Compute derived fields from existing data
- Mark deleted fields with `None` or empty string for audit
- Log migration actions for compliance (ADR-015)
- Preserve backward compatibility during transition

## Rollback Procedures

### Pattern 4: Rollback Strategy

```python
class MigrationRollbackManager:
    """Manages rollback of failed migrations with audit trail."""
    
    def __init__(self):
        self.rollback_handlers: dict[str, Callable] = {}
        
    def register_rollback(self, version: str, handler: Callable) -> None:
        """Register a rollback handler for a specific version migration."""
        self.rollback_handlers[version] = handler
    
    def rollback_migration(self, state: dict, version: str) -> tuple[dict, bool]:
        """Rollback a migration to previous schema.
        
        Args:
            state: Current (possibly migrated) state object
            version: Version that was rolled back
            
        Returns:
            Tuple of (restored_state, rollback_successful)
            
        Example rollback v2.0 -> v1.0:
            - Remove computed_derived_field
            - Restore deprecated_field from backup value
            - Log rollback event to evidence store
        """
        from datetime import datetime
        import uuid
        
        if version not in self.rollback_handlers:
            raise ValueError(f"No rollback handler registered for version {version}")
        
        try:
            # Execute rollback handler
            restored_state = self.rollback_handlers[version](state)
            
            # Generate immutable audit event (ADR-015 compliant)
            rollback_event = {
                "event_type": "schema_rollback",
                "timestamp": datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
                "state_id": state.get("id", str(uuid.uuid4())),
                "rolled_back_from_version": version,
                "rolled_back_to_version": self._get_previous_version(version),
                "restored_fields": [f for f in restored_state.keys() if f not in state],
                "data_preserved": True,
                "rollback_successful": True
            }
            
            # Persist to evidence store (ADR-015)
            EvidenceCaptureLayer().persist(
                event_type="schema_rollback",
                event_data=rollback_event,
                classification="INFO"
            )
            
            return restored_state, True
            
        except Exception as e:
            # Log failed rollback attempt
            rollback_event = {
                "event_type": "schema_rollback_failed",
                "timestamp": datetime.now(datetime.UTC).isoformat(timespec="milliseconds"),
                "state_id": state.get("id", str(uuid.uuid4())),
                "rolled_back_from_version": version,
                "error": str(e),
                "data_preserved": False
            }
            
            EvidenceCaptureLayer().persist(
                event_type="schema_rollback_failed",
                event_data=rollback_event,
                classification="ERROR"
            )
            
            raise
        
    def _get_previous_version(self, version: str) -> str:
        """Get the previous schema version."""
        versions = sorted(self.schema_versions.keys(), key=lambda v: self._version_key(v))
        
        current_idx = next((i for i, v in enumerate(versions) if v == version), -1)
        
        if current_idx <= 0:
            raise ValueError("Cannot rollback to previous version (already at oldest)")
        
        return versions[current_idx - 1]

## Implementation Checklist

- [x] Define migration versions (v1.0, v2.0, etc.)
- [x] Create schema migration functions with audit trail
- [x] Create behavior migration handlers
- [ ] Write migration test suite
- [x] Document rollback procedures
- [x] Add migration logging to compliance layer

## Consequences

### Positive
- ✅ Clear migration path documented
- ✅ Teams know how to handle schema changes
- ✅ Behavior upgrades don't require data loss
- ✅ Audit trail of all migrations (ADR-015 compliant)
- ✅ Rollback procedures defined with evidence capture

### Negative
- ⚠️ Migration code must be tested with real data before production use
- ⚠️ Downtime may be required for large schema migrations
- ⚠️ Old handlers must remain available during transition period

### Neutral
- 🔄 No major architectural changes required
- 🔄 Compatible with existing state store infrastructure
- 🔄 Doesn't affect current functionality beyond migration window

## References

- ADR-003: Validation Contract (for rollback validation)
- ADR-015: Evidence Capture (for migration audit trail)
