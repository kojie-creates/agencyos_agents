"""
WQ-304 — Framework Mapping Validation
Tests for: framework_mapping_validation_schema, framework_mapping_validation_store.
"""

import pytest
import tempfile
import os
import json
import shutil
from datetime import datetime, timezone

from src.protocols.runtime.governance.framework_mapping_validation_schema import (
    FrameworkMappingValidationState,
    FrameworkMappingValidationRecord,
    FrameworkMappingTransitionError,
    validate_mapping_transition,
    new_validation_id,
    now_iso,
)


# ---------------------------------------------------------------------------
# FrameworkMappingValidationState — transition validation
# ---------------------------------------------------------------------------

class TestFrameworkMappingValidationStateTransitions:
    def test_legal_draft_to_reviewed(self):
        validate_mapping_transition(
            FrameworkMappingValidationState.DRAFT,
            FrameworkMappingValidationState.REVIEWED,
        )

    def test_legal_reviewed_to_approved(self):
        validate_mapping_transition(
            FrameworkMappingValidationState.REVIEWED,
            FrameworkMappingValidationState.APPROVED,
        )

    def test_illegal_draft_to_approved(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.DRAFT,
                FrameworkMappingValidationState.APPROVED,
            )

    def test_illegal_reviewed_to_draft(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.REVIEWED,
                FrameworkMappingValidationState.DRAFT,
            )

    def test_illegal_approved_any(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.APPROVED,
                FrameworkMappingValidationState.DRAFT,
            )

    def test_illegal_approved_to_reviewed(self):
        with pytest.raises(FrameworkMappingTransitionError):
            validate_mapping_transition(
                FrameworkMappingValidationState.APPROVED,
                FrameworkMappingValidationState.REVIEWED,
            )


# ---------------------------------------------------------------------------
# FrameworkMappingValidationRecord
# ---------------------------------------------------------------------------

class TestFrameworkMappingValidationRecord:
    def test_to_dict(self):
        record = FrameworkMappingValidationRecord(
            validation_id="vid-001",
            framework="EU-AI-ACT",
            policy_id="POL-001",
            rule_id="GOV-R001",
            control_id="EU-AIA-ART-9",
            state=FrameworkMappingValidationState.DRAFT,
            version="1.0.0",
            previous_validation_id=None,
            interpreted_by="compliance_officer_alice",
            interpreted_at="2026-04-12T00:00:00Z",
            notes="Initial review of mapping correctness.",
        )
        d = record.to_dict()
        assert d["validation_id"] == "vid-001"
        assert d["framework"] == "EU-AI-ACT"
        assert d["policy_id"] == "POL-001"
        assert d["rule_id"] == "GOV-R001"
        assert d["control_id"] == "EU-AIA-ART-9"
        assert d["state"] == "DRAFT"
        assert d["version"] == "1.0.0"
        assert d["previous_validation_id"] is None
        assert d["interpreted_by"] == "compliance_officer_alice"
        assert d["reviewed_by"] is None
        assert d["approved_by"] is None
        # Verify JSON-safe
        json.dumps(d)

    def test_to_dict_approved_with_reviewer(self):
        record = FrameworkMappingValidationRecord(
            validation_id="vid-002",
            framework="NIST-AI-RMF",
            policy_id="POL-002",
            rule_id="GOV-R002",
            control_id="NIST-AI-RMF-3.1",
            state=FrameworkMappingValidationState.APPROVED,
            version="1.0.0",
            previous_validation_id="vid-001",
            interpreted_by="compliance_officer_alice",
            interpreted_at="2026-04-12T00:00:00Z",
            notes="Confirmed correct.",
            reviewed_by="compliance_director_bob",
            approved_by="chief_compliance_carol",
        )
        d = record.to_dict()
        assert d["state"] == "APPROVED"
        assert d["reviewed_by"] == "compliance_director_bob"
        assert d["approved_by"] == "chief_compliance_carol"
        json.dumps(d)

    def test_frozen_immutability(self):
        record = FrameworkMappingValidationRecord(
            validation_id="vid-001",
            framework="EU-AI-ACT",
            policy_id="POL-001",
            rule_id="GOV-R001",
            control_id="EU-AIA-ART-9",
            state=FrameworkMappingValidationState.DRAFT,
            version="1.0.0",
            previous_validation_id=None,
            interpreted_by="alice",
            interpreted_at="2026-04-12T00:00:00Z",
            notes=None,
        )
        with pytest.raises(Exception):  # frozen dataclass
            record.state = FrameworkMappingValidationState.REVIEWED


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------

class TestFactoryHelpers:
    def test_new_validation_id_is_uuid4(self):
        import uuid
        vid = new_validation_id()
        # Verify it is a valid UUID4 string
        uuid.UUID(vid)

    def test_new_validation_id_unique(self):
        ids = [new_validation_id() for _ in range(100)]
        assert len(ids) == len(set(ids))

    def test_now_iso_is_valid_timestamp(self):
        ts = now_iso()
        datetime.fromisoformat(ts)

    def test_now_iso_is_utc(self):
        ts = now_iso()
        dt = datetime.fromisoformat(ts)
        assert dt.tzinfo is not None


# ---------------------------------------------------------------------------
# FrameworkMappingValidationStore
# ---------------------------------------------------------------------------

class TestFrameworkMappingValidationStore:
    def _store_path(self):
        return os.path.join(self._tmpdir, "validations.json")

    def setup_method(self):
        self._tmpdir = tempfile.mkdtemp()

    def teardown_method(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def _make_record(
        self,
        validation_id=None,
        framework="EU-AI-ACT",
        policy_id="POL-001",
        rule_id="GOV-R001",
        control_id="EU-AIA-ART-9",
        state=FrameworkMappingValidationState.DRAFT,
        version="1.0.0",
        previous_validation_id=None,
        interpreted_by="alice",
        interpreted_at="2026-04-12T00:00:00Z",
        notes=None,
        reviewed_by=None,
        approved_by=None,
    ):
        from src.protocols.runtime.governance.framework_mapping_validation_schema import (
            FrameworkMappingValidationRecord,
        )
        return FrameworkMappingValidationRecord(
            validation_id=validation_id or new_validation_id(),
            framework=framework,
            policy_id=policy_id,
            rule_id=rule_id,
            control_id=control_id,
            state=state,
            version=version,
            previous_validation_id=previous_validation_id,
            interpreted_by=interpreted_by,
            interpreted_at=interpreted_at,
            notes=notes,
            reviewed_by=reviewed_by,
            approved_by=approved_by,
        )

    def test_add_and_get(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        record = self._make_record(validation_id="vid-001")
        store.add(record)
        retrieved = store.get("vid-001")
        assert retrieved is not None
        assert retrieved.validation_id == "vid-001"
        assert retrieved.framework == "EU-AI-ACT"

    def test_get_nonexistent(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        assert store.get("nonexistent") is None

    def test_list_by_framework(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        store.add(self._make_record(validation_id="v1", framework="EU-AI-ACT"))
        store.add(self._make_record(validation_id="v2", framework="NIST-AI-RMF"))
        store.add(self._make_record(validation_id="v3", framework="EU-AI-ACT"))
        eu_records = store.list_by_framework("EU-AI-ACT")
        assert len(eu_records) == 2

    def test_list_by_policy(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        store.add(self._make_record(validation_id="v1", policy_id="POL-001"))
        store.add(self._make_record(validation_id="v2", policy_id="POL-002"))
        pol1 = store.list_by_policy("POL-001")
        assert len(pol1) == 1
        assert pol1[0].policy_id == "POL-001"

    def test_list_by_rule(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        store.add(self._make_record(validation_id="v1", rule_id="GOV-R001"))
        store.add(self._make_record(validation_id="v2", rule_id="GOV-R002"))
        r1 = store.list_by_rule("GOV-R001")
        assert len(r1) == 1

    def test_list_by_state(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        store.add(self._make_record(validation_id="v1",
                                    state=FrameworkMappingValidationState.DRAFT))
        store.add(self._make_record(validation_id="v2",
                                    state=FrameworkMappingValidationState.APPROVED))
        drafts = store.list_by_state(FrameworkMappingValidationState.DRAFT)
        assert len(drafts) == 1
        assert drafts[0].validation_id == "v1"

    def test_version_chain_single(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        record = self._make_record(validation_id="v-root")
        store.add(record)
        chain = store.get_version_chain("v-root")
        assert len(chain) == 1
        assert chain[0].validation_id == "v-root"

    def test_version_chain_multiple(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        r1 = self._make_record(
            validation_id="v-root",
            state=FrameworkMappingValidationState.DRAFT,
        )
        r2 = self._make_record(
            validation_id="v-reviewed",
            state=FrameworkMappingValidationState.REVIEWED,
            previous_validation_id="v-root",
            reviewed_by="bob",
        )
        r3 = self._make_record(
            validation_id="v-approved",
            state=FrameworkMappingValidationState.APPROVED,
            previous_validation_id="v-reviewed",
            approved_by="carol",
        )
        store.add(r1)
        store.add(r2)
        store.add(r3)

        # Follow chain from root
        chain = store.get_version_chain("v-root")
        assert len(chain) == 1  # only knows about v-root from its own perspective

        # Follow chain from v-approved
        chain = store.get_version_chain("v-approved")
        assert len(chain) == 3
        assert [c.validation_id for c in chain] == ["v-root", "v-reviewed", "v-approved"]

    def test_get_active_for_decision_approved(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        r1 = self._make_record(
            validation_id="v1",
            framework="EU-AI-ACT",
            rule_id="GOV-R001",
            state=FrameworkMappingValidationState.DRAFT,
        )
        r2 = self._make_record(
            validation_id="v2",
            framework="EU-AI-ACT",
            rule_id="GOV-R001",
            state=FrameworkMappingValidationState.APPROVED,
            previous_validation_id="v1",
            approved_by="carol",
        )
        store.add(r1)
        store.add(r2)

        active = store.get_active_for_decision("EU-AI-ACT", "GOV-R001")
        assert active is not None
        assert active.validation_id == "v2"
        assert active.state == FrameworkMappingValidationState.APPROVED

    def test_get_active_for_decision_no_approved(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        store = FrameworkMappingValidationStore(store_path=self._store_path())
        store.add(self._make_record(
            validation_id="v1",
            framework="EU-AI-ACT",
            rule_id="GOV-R001",
            state=FrameworkMappingValidationState.DRAFT,
        ))
        # No APPROVED record
        active = store.get_active_for_decision("EU-AI-ACT", "GOV-R001")
        assert active is None

    def test_persistence_round_trip(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        path = self._store_path()

        # Write
        store_a = FrameworkMappingValidationStore(store_path=path)
        store_a.add(self._make_record(
            validation_id="v-persist",
            framework="EU-AI-ACT",
            policy_id="POL-001",
            rule_id="GOV-R001",
            control_id="EU-AIA-ART-9",
            state=FrameworkMappingValidationState.APPROVED,
            version="1.0.0",
            interpreted_by="alice",
            interpreted_at="2026-04-12T00:00:00Z",
            notes="Persisted record.",
            approved_by="carol",
        ))

        # Read back via new instance
        store_b = FrameworkMappingValidationStore(store_path=path)
        retrieved = store_b.get("v-persist")
        assert retrieved is not None
        assert retrieved.validation_id == "v-persist"
        assert retrieved.state == FrameworkMappingValidationState.APPROVED
        assert retrieved.framework == "EU-AI-ACT"
        assert retrieved.notes == "Persisted record."
        assert retrieved.approved_by == "carol"

    def test_persistence_malformed_file_graceful(self):
        from src.protocols.runtime.governance.framework_mapping_validation_store import (
            FrameworkMappingValidationStore,
        )
        path = self._store_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write("not valid json{{{")
        # Should not raise — degraded gracefully to empty store
        store = FrameworkMappingValidationStore(store_path=path)
        assert len(store.list_all()) == 0
