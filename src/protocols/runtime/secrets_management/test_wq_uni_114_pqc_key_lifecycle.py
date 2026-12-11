"""
runtime/secrets/test_wq_uni_114_pqc_key_lifecycle.py -- WQ-UNI-114

Unit tests for PQC Key Material Lifecycle Schema.

Coverage:
  - PQCKeyState enum members and string values
  - PQCKeyMaterial valid construction
  - PQCKeyMaterial validation (empty fields, bad state type)
  - PQCKeyLifecycleSchema.register_key (happy path, duplicate rejection, non-ACTIVE state)
  - PQCKeyLifecycleSchema.get_key (happy path, missing key)
  - PQCKeyLifecycleSchema.mark_rotation_due (ACTIVE → PENDING_ROTATION)
  - PQCKeyLifecycleSchema.deprecate (ACTIVE → DEPRECATED, PENDING_ROTATION → DEPRECATED)
  - PQCKeyLifecycleSchema.retire (DEPRECATED → RETIRED)
  - Invalid transitions (ACTIVE → RETIRED, RETIRED → anything, PENDING_ROTATION → ACTIVE)
  - PQCKeyLifecycleSchema.list_by_state (filtering and sort order)
  - Full lifecycle: ACTIVE → PENDING_ROTATION → DEPRECATED → RETIRED
  - Frozen dataclass: original record unmodified after transition
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.secrets_management.pqc_key_lifecycle import (
    PQCKeyLifecycleError,
    PQCKeyLifecycleSchema,
    PQCKeyMaterial,
    PQCKeyState,
)


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

GENERATED_AT = "2026-01-01T00:00:00+00:00"
EXPIRES_AT = "2030-01-01T00:00:00+00:00"
ROTATION_DUE = "2029-01-01T00:00:00+00:00"


def make_material(
    key_id: str = "ml-dsa-key-001",
    algorithm: str = "ML-DSA-65",
    state: PQCKeyState = PQCKeyState.ACTIVE,
    generated_at: str = GENERATED_AT,
    expires_at: str | None = EXPIRES_AT,
    rotation_due_at: str | None = None,
    cbom_ref: str = "cbom://pqc/ML-DSA-65/001",
) -> PQCKeyMaterial:
    return PQCKeyMaterial(
        key_id=key_id,
        algorithm=algorithm,
        state=state,
        generated_at=generated_at,
        expires_at=expires_at,
        rotation_due_at=rotation_due_at,
        cbom_ref=cbom_ref,
    )


def make_schema_with_key(
    key_id: str = "ml-dsa-key-001",
) -> tuple[PQCKeyLifecycleSchema, PQCKeyMaterial]:
    schema = PQCKeyLifecycleSchema()
    material = make_material(key_id=key_id)
    schema.register_key(material)
    return schema, material


# ---------------------------------------------------------------------------
# PQCKeyState enum
# ---------------------------------------------------------------------------

class TestPQCKeyState:
    def test_all_members_present(self) -> None:
        assert PQCKeyState.ACTIVE.value == "active"
        assert PQCKeyState.PENDING_ROTATION.value == "pending_rotation"
        assert PQCKeyState.DEPRECATED.value == "deprecated"
        assert PQCKeyState.RETIRED.value == "retired"

    def test_str_enum(self) -> None:
        # str Enum members compare equal to their value strings.
        assert PQCKeyState.ACTIVE == "active"
        assert PQCKeyState.RETIRED == "retired"


# ---------------------------------------------------------------------------
# PQCKeyMaterial construction
# ---------------------------------------------------------------------------

class TestPQCKeyMaterial:
    def test_valid_construction_with_optional_fields(self) -> None:
        material = make_material(expires_at=EXPIRES_AT, rotation_due_at=ROTATION_DUE)
        assert material.key_id == "ml-dsa-key-001"
        assert material.algorithm == "ML-DSA-65"
        assert material.state == PQCKeyState.ACTIVE
        assert material.expires_at == EXPIRES_AT
        assert material.rotation_due_at == ROTATION_DUE

    def test_valid_construction_none_optional_fields(self) -> None:
        material = make_material(expires_at=None, rotation_due_at=None)
        assert material.expires_at is None
        assert material.rotation_due_at is None

    def test_slh_dsa_algorithm(self) -> None:
        material = make_material(algorithm="SLH-DSA-SHA2-128s", cbom_ref="cbom://pqc/SLH-DSA/001")
        assert material.algorithm == "SLH-DSA-SHA2-128s"

    def test_empty_key_id_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="key_id must not be empty"):
            make_material(key_id="")

    def test_whitespace_key_id_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="key_id must not be empty"):
            make_material(key_id="   ")

    def test_empty_algorithm_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="algorithm must not be empty"):
            make_material(algorithm="")

    def test_whitespace_algorithm_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="algorithm must not be empty"):
            make_material(algorithm="  ")

    def test_invalid_state_type_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="state must be a PQCKeyState instance"):
            make_material(state="active")  # type: ignore[arg-type]

    def test_empty_generated_at_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="generated_at must not be empty"):
            make_material(generated_at="")

    def test_empty_cbom_ref_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="cbom_ref must not be empty"):
            make_material(cbom_ref="")

    def test_whitespace_cbom_ref_raises(self) -> None:
        with pytest.raises(PQCKeyLifecycleError, match="cbom_ref must not be empty"):
            make_material(cbom_ref="   ")

    def test_frozen(self) -> None:
        material = make_material()
        with pytest.raises((AttributeError, TypeError)):
            material.state = PQCKeyState.DEPRECATED  # type: ignore[misc]


# ---------------------------------------------------------------------------
# PQCKeyLifecycleSchema.register_key
# ---------------------------------------------------------------------------

class TestRegisterKey:
    def test_register_returns_key_id(self) -> None:
        schema = PQCKeyLifecycleSchema()
        material = make_material(key_id="key-001")
        result = schema.register_key(material)
        assert result == "key-001"

    def test_registered_key_is_retrievable(self) -> None:
        schema, material = make_schema_with_key()
        retrieved = schema.get_key(material.key_id)
        assert retrieved is material

    def test_duplicate_registration_raises(self) -> None:
        schema, material = make_schema_with_key()
        with pytest.raises(PQCKeyLifecycleError, match="already registered"):
            schema.register_key(material)

    def test_non_active_initial_state_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        deprecated_material = make_material(state=PQCKeyState.DEPRECATED)
        with pytest.raises(PQCKeyLifecycleError, match="ACTIVE state"):
            schema.register_key(deprecated_material)

    def test_pending_rotation_initial_state_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        pending = make_material(state=PQCKeyState.PENDING_ROTATION)
        with pytest.raises(PQCKeyLifecycleError, match="ACTIVE state"):
            schema.register_key(pending)

    def test_retired_initial_state_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        retired = make_material(state=PQCKeyState.RETIRED)
        with pytest.raises(PQCKeyLifecycleError, match="ACTIVE state"):
            schema.register_key(retired)


# ---------------------------------------------------------------------------
# PQCKeyLifecycleSchema.get_key
# ---------------------------------------------------------------------------

class TestGetKey:
    def test_get_existing_key(self) -> None:
        schema, material = make_schema_with_key("key-get")
        assert schema.get_key("key-get") is material

    def test_get_missing_key_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        with pytest.raises(PQCKeyLifecycleError, match="not registered"):
            schema.get_key("ghost-key")


# ---------------------------------------------------------------------------
# State transitions
# ---------------------------------------------------------------------------

class TestMarkRotationDue:
    def test_active_to_pending_rotation(self) -> None:
        schema, material = make_schema_with_key()
        updated = schema.mark_rotation_due(material.key_id)
        assert updated.state == PQCKeyState.PENDING_ROTATION
        assert updated.key_id == material.key_id

    def test_stored_state_updated(self) -> None:
        schema, material = make_schema_with_key()
        schema.mark_rotation_due(material.key_id)
        assert schema.get_key(material.key_id).state == PQCKeyState.PENDING_ROTATION

    def test_original_material_unchanged(self) -> None:
        """Frozen dataclass — original reference must not be mutated."""
        schema, original = make_schema_with_key()
        schema.mark_rotation_due(original.key_id)
        assert original.state == PQCKeyState.ACTIVE

    def test_already_pending_rotation_raises(self) -> None:
        schema, material = make_schema_with_key()
        schema.mark_rotation_due(material.key_id)
        with pytest.raises(PQCKeyLifecycleError, match="cannot transition"):
            schema.mark_rotation_due(material.key_id)

    def test_missing_key_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        with pytest.raises(PQCKeyLifecycleError, match="not registered"):
            schema.mark_rotation_due("ghost")


class TestDeprecate:
    def test_active_to_deprecated(self) -> None:
        schema, material = make_schema_with_key()
        updated = schema.deprecate(material.key_id)
        assert updated.state == PQCKeyState.DEPRECATED

    def test_pending_rotation_to_deprecated(self) -> None:
        schema, material = make_schema_with_key()
        schema.mark_rotation_due(material.key_id)
        updated = schema.deprecate(material.key_id)
        assert updated.state == PQCKeyState.DEPRECATED

    def test_deprecated_to_deprecated_raises(self) -> None:
        schema, material = make_schema_with_key()
        schema.deprecate(material.key_id)
        with pytest.raises(PQCKeyLifecycleError, match="cannot transition"):
            schema.deprecate(material.key_id)

    def test_retired_to_deprecated_raises(self) -> None:
        schema, material = make_schema_with_key()
        schema.deprecate(material.key_id)
        schema.retire(material.key_id)
        with pytest.raises(PQCKeyLifecycleError, match="cannot transition"):
            schema.deprecate(material.key_id)


class TestRetire:
    def test_deprecated_to_retired(self) -> None:
        schema, material = make_schema_with_key()
        schema.deprecate(material.key_id)
        updated = schema.retire(material.key_id)
        assert updated.state == PQCKeyState.RETIRED

    def test_active_to_retired_raises(self) -> None:
        schema, material = make_schema_with_key()
        with pytest.raises(PQCKeyLifecycleError, match="cannot transition"):
            schema.retire(material.key_id)

    def test_pending_rotation_to_retired_raises(self) -> None:
        schema, material = make_schema_with_key()
        schema.mark_rotation_due(material.key_id)
        with pytest.raises(PQCKeyLifecycleError, match="cannot transition"):
            schema.retire(material.key_id)

    def test_retired_to_retired_raises(self) -> None:
        schema, material = make_schema_with_key()
        schema.deprecate(material.key_id)
        schema.retire(material.key_id)
        with pytest.raises(PQCKeyLifecycleError, match="terminal state"):
            schema.retire(material.key_id)

    def test_retired_key_preserved_in_registry(self) -> None:
        schema, material = make_schema_with_key()
        schema.deprecate(material.key_id)
        schema.retire(material.key_id)
        assert schema.get_key(material.key_id).state == PQCKeyState.RETIRED


# ---------------------------------------------------------------------------
# list_by_state
# ---------------------------------------------------------------------------

class TestListByState:
    def test_list_active_returns_active_keys(self) -> None:
        schema = PQCKeyLifecycleSchema()
        m1 = make_material(key_id="key-a1", algorithm="ML-DSA-65", cbom_ref="cbom://1")
        m2 = make_material(key_id="key-a2", algorithm="SLH-DSA-SHA2-128s", cbom_ref="cbom://2")
        schema.register_key(m1)
        schema.register_key(m2)
        active = schema.list_by_state(PQCKeyState.ACTIVE)
        assert len(active) == 2
        assert {k.key_id for k in active} == {"key-a1", "key-a2"}

    def test_list_returns_empty_when_none_in_state(self) -> None:
        schema = PQCKeyLifecycleSchema()
        m1 = make_material(key_id="key-active", cbom_ref="cbom://1")
        schema.register_key(m1)
        retired = schema.list_by_state(PQCKeyState.RETIRED)
        assert retired == []

    def test_list_is_sorted_by_key_id(self) -> None:
        schema = PQCKeyLifecycleSchema()
        for i in ["key-zzz", "key-aaa", "key-mmm"]:
            schema.register_key(make_material(key_id=i, cbom_ref=f"cbom://{i}"))
        active = schema.list_by_state(PQCKeyState.ACTIVE)
        assert [k.key_id for k in active] == ["key-aaa", "key-mmm", "key-zzz"]

    def test_list_filters_by_state(self) -> None:
        schema = PQCKeyLifecycleSchema()
        m1 = make_material(key_id="key-will-deprecate", cbom_ref="cbom://1")
        m2 = make_material(key_id="key-stays-active", cbom_ref="cbom://2")
        schema.register_key(m1)
        schema.register_key(m2)
        schema.deprecate("key-will-deprecate")
        active = schema.list_by_state(PQCKeyState.ACTIVE)
        deprecated = schema.list_by_state(PQCKeyState.DEPRECATED)
        assert len(active) == 1
        assert active[0].key_id == "key-stays-active"
        assert len(deprecated) == 1
        assert deprecated[0].key_id == "key-will-deprecate"

    def test_list_invalid_state_type_raises(self) -> None:
        schema = PQCKeyLifecycleSchema()
        with pytest.raises(PQCKeyLifecycleError, match="expected PQCKeyState"):
            schema.list_by_state("active")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Full lifecycle integration
# ---------------------------------------------------------------------------

class TestFullLifecycle:
    def test_active_pending_deprecated_retired(self) -> None:
        """Walk a key through its full lifecycle."""
        schema = PQCKeyLifecycleSchema()
        material = make_material(key_id="lifecycle-key", cbom_ref="cbom://lifecycle/001")
        schema.register_key(material)

        assert schema.get_key("lifecycle-key").state == PQCKeyState.ACTIVE

        schema.mark_rotation_due("lifecycle-key")
        assert schema.get_key("lifecycle-key").state == PQCKeyState.PENDING_ROTATION

        schema.deprecate("lifecycle-key")
        assert schema.get_key("lifecycle-key").state == PQCKeyState.DEPRECATED

        schema.retire("lifecycle-key")
        assert schema.get_key("lifecycle-key").state == PQCKeyState.RETIRED

        # Retired key still queryable for audit trail
        retired = schema.list_by_state(PQCKeyState.RETIRED)
        assert any(k.key_id == "lifecycle-key" for k in retired)

    def test_multiple_keys_independent_lifecycles(self) -> None:
        schema = PQCKeyLifecycleSchema()
        for i in range(1, 4):
            schema.register_key(make_material(key_id=f"key-{i:03d}", cbom_ref=f"cbom://{i}"))

        # Deprecate key-002 directly
        schema.deprecate("key-002")

        active = schema.list_by_state(PQCKeyState.ACTIVE)
        deprecated = schema.list_by_state(PQCKeyState.DEPRECATED)
        assert len(active) == 2
        assert len(deprecated) == 1
        assert deprecated[0].key_id == "key-002"
