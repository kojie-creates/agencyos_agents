# WQ-UNI-155 / WQ-UNI-352 Child F
"""
Tests for WQ-UNI-155 — Intake Expectation Disclosure & Acceptance Engine.

WQ-UNI-155 disposition (per WQ-UNI-352 Child F):
  The 3 fields gov_onboarding_expectations_accepted, gov_onboarding_expectations_version,
  and gov_onboarding_expectations_ref have been moved out of the 10-domain EVF v2 schema
  to the evf_session_metadata auxiliary table (implemented by Child H Supabase DDL).
  They are no longer in the default_engine field registry.

Covers:
    - Onboarding fields stored in evf_session_metadata (not in default_engine).
    - DRAFT session blocks non-acceptance field submission.
    - DRAFT session accepts gov_onboarding_expectations_accepted field.
    - DRAFT→IN_PROGRESS transition occurs when acceptance is True.
    - Governance connector get_onboarding_expectations() loads artefact.
    - EVFIntakeUIConfig has show_expectation_disclosure flag.
"""
from __future__ import annotations

import pytest
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.evf.schema import EVFDomain, EVFFieldType, EVFField
from src.protocols.runtime.evf.intake.engine import EVFIntakeEngine
from src.protocols.runtime.evf.intake.session import IntakeSession, IntakeStatus
from src.protocols.runtime.evf.intake.ui_shell import EVFIntakeUIConfig, EVFIntakeUIShell
from src.protocols.runtime.evf.intake.governance_connector import GovernanceMonitorConnector
from src.protocols.runtime.evf.schema import EVFSchemaEngine


# ---------------------------------------------------------------------------
# EVF Schema — onboarding fields moved to evf_session_metadata
# ---------------------------------------------------------------------------

class TestNewEVFFields:
    """
    Verify the 3 onboarding fields are NOT in default_engine (moved to
    evf_session_metadata auxiliary table per WQ-UNI-155 disposition).

    The intake engine still references these field IDs in DRAFT gate logic,
    but the fields themselves live in the session metadata table, not in
    the 10-domain EVF v2 field registry.
    """

    def test_expectations_accepted_not_in_schema(self) -> None:
        """gov_onboarding_expectations_accepted is NOT in the 10-domain schema."""
        from src.protocols.runtime.evf.schema import default_engine
        with pytest.raises(KeyError):
            default_engine.get_field("gov_onboarding_expectations_accepted")

    def test_expectations_version_not_in_schema(self) -> None:
        """gov_onboarding_expectations_version is NOT in the 10-domain schema."""
        from src.protocols.runtime.evf.schema import default_engine
        with pytest.raises(KeyError):
            default_engine.get_field("gov_onboarding_expectations_version")

    def test_expectations_ref_not_in_schema(self) -> None:
        """gov_onboarding_expectations_ref is NOT in the 10-domain schema."""
        from src.protocols.runtime.evf.schema import default_engine
        with pytest.raises(KeyError):
            default_engine.get_field("gov_onboarding_expectations_ref")

    def test_expectations_accepted_field_id_still_triggers_draft_gate(self) -> None:
        """
        The field ID 'gov_onboarding_expectations_accepted' still triggers DRAFT gate
        transition to IN_PROGRESS when submitted as True.

        This verifies the intake engine's DRAFT gate enforcement is field-ID-based,
        not schema-registry-based — the field lives in evf_session_metadata but the
        gate logic still activates on the known field ID string.
        """
        from src.protocols.runtime.evf.intake.session import IntakeSessionStore
        from src.protocols.runtime.evf.schema import default_engine as schema_engine
        from src.protocols.runtime.evf.field_validator import EVFValidationEngine
        from src.protocols.runtime.evf.evidence_binding import EVFEvidenceBindingEngine
        from src.protocols.runtime.evf.domain_completion import EVFDomainCompletionEngine
        from src.protocols.runtime.evf.intake.prism_connector import PRISMConnector
        from src.protocols.runtime.evf.intake.governance_connector import GovernanceMonitorConnector
        from src.protocols.runtime.evf.intake.capability_registry_impl import EVFCapabilityRegistryImpl
        from src.protocols.runtime.evf.intake.engine import EVFIntakeEngine

        store = IntakeSessionStore()
        engine = EVFIntakeEngine(
            session_store=store,
            schema_engine=schema_engine,
            validation_engine=EVFValidationEngine(),
            evidence_binding_engine=EVFEvidenceBindingEngine(),
            domain_completion_engine=EVFDomainCompletionEngine(),
            prism_connector=PRISMConnector(),
            governance_connector=GovernanceMonitorConnector(),
            capability_registry=EVFCapabilityRegistryImpl(),
        )
        session = store.create_session(system_id="test", schema_id="evf-intake")
        assert session.status.value == "draft"

        # DRAFT accepts the field ID even though it's not in the field registry
        updated, _ = engine.submit_field_value(
            session_id=session.session_id,
            field_id="gov_onboarding_expectations_accepted",
            value=True,
        )
        assert updated.status.value == "in_progress"


# ---------------------------------------------------------------------------
# EVF Intake Engine — DRAFT gate enforcement
# ---------------------------------------------------------------------------

class TestDraftGateEnforcement:
    """Verify submit_field_value enforces DRAFT acceptance gate."""

    @pytest.fixture
    def engine_components(self):
        """Build a minimal engine with in-memory session store."""
        from src.protocols.runtime.evf.intake.session import IntakeSessionStore
        from src.protocols.runtime.evf.schema import default_engine
        from src.protocols.runtime.evf.field_validator import EVFValidationEngine
        from src.protocols.runtime.evf.evidence_binding import EVFEvidenceBindingEngine
        from src.protocols.runtime.evf.domain_completion import EVFDomainCompletionEngine
        from src.protocols.runtime.evf.intake.prism_connector import PRISMConnector
        from src.protocols.runtime.evf.intake.governance_connector import GovernanceMonitorConnector
        from src.protocols.runtime.evf.intake.capability_registry_impl import EVFCapabilityRegistryImpl

        store = IntakeSessionStore()
        schema_engine = default_engine
        validation_engine = EVFValidationEngine()
        evidence_engine = EVFEvidenceBindingEngine()
        domain_engine = EVFDomainCompletionEngine()
        prism_connector = PRISMConnector()
        gov_connector = GovernanceMonitorConnector()
        cap_registry = EVFCapabilityRegistryImpl()

        engine = EVFIntakeEngine(
            session_store=store,
            schema_engine=schema_engine,
            validation_engine=validation_engine,
            evidence_binding_engine=evidence_engine,
            domain_completion_engine=domain_engine,
            prism_connector=prism_connector,
            governance_connector=gov_connector,
            capability_registry=cap_registry,
        )
        return engine, store

    def test_draft_rejects_non_acceptance_field(self, engine_components) -> None:
        """DRAFT session raises RuntimeError when submitting non-acceptance field."""
        engine, store = engine_components
        session = store.create_session(system_id="test", schema_id="evf-intake")
        assert session.status == IntakeStatus.DRAFT

        with pytest.raises(RuntimeError, match="onboarding expectations are accepted"):
            engine.submit_field_value(
                session_id=session.session_id,
                field_id="tech_system_id",
                value="my-system",
            )

    def test_draft_accepts_expectations_accepted_field(self, engine_components) -> None:
        """DRAFT session allows submitting gov_onboarding_expectations_accepted=True."""
        engine, store = engine_components
        session = store.create_session(system_id="test", schema_id="evf-intake")

        updated, actor_ctx = engine.submit_field_value(
            session_id=session.session_id,
            field_id="gov_onboarding_expectations_accepted",
            value=True,
        )
        assert updated.status == IntakeStatus.IN_PROGRESS

    def test_draft_transitions_to_in_progress_after_acceptance(self, engine_components) -> None:
        """After acceptance field submitted, session transitions DRAFT→IN_PROGRESS."""
        engine, store = engine_components
        session = store.create_session(system_id="test", schema_id="evf-intake")

        updated, _ = engine.submit_field_value(
            session_id=session.session_id,
            field_id="gov_onboarding_expectations_accepted",
            value=True,
        )
        assert updated.status == IntakeStatus.IN_PROGRESS
        assert updated.field_values["gov_onboarding_expectations_accepted"] is True

    def test_in_progress_allows_other_fields(self, engine_components) -> None:
        """IN_PROGRESS session allows submitting any field."""
        engine, store = engine_components
        session = store.create_session(system_id="test", schema_id="evf-intake")

        # Accept first
        engine.submit_field_value(
            session_id=session.session_id,
            field_id="gov_onboarding_expectations_accepted",
            value=True,
        )

        # Now other fields work
        updated, _ = engine.submit_field_value(
            session_id=session.session_id,
            field_id="tech_system_id",
            value="my-system",
        )
        assert updated.field_values["tech_system_id"] == "my-system"


# ---------------------------------------------------------------------------
# EVFIntakeUIConfig
# ---------------------------------------------------------------------------

class TestUIConfig:
    def test_show_expectation_disclosure_default_true(self) -> None:
        """show_expectation_disclosure defaults to True."""
        config = EVFIntakeUIConfig()
        assert config.show_expectation_disclosure is True

    def test_show_expectation_disclosure_can_be_false(self) -> None:
        """show_expectation_disclosure can be set to False."""
        config = EVFIntakeUIConfig(show_expectation_disclosure=False)
        assert config.show_expectation_disclosure is False


# ---------------------------------------------------------------------------
# GovernanceMonitorConnector — get_onboarding_expectations
# ---------------------------------------------------------------------------

class TestGovernanceConnector:
    def test_get_onboarding_expectations_returns_dict(self) -> None:
        """get_onboarding_expectations returns a dict with required keys."""
        connector = GovernanceMonitorConnector()
        result = connector.get_onboarding_expectations()
        assert isinstance(result, dict)
        assert "disclosure_text" in result
        assert "version" in result
        assert "ref" in result

    def test_get_onboarding_expectations_version_from_artefact(self) -> None:
        """Version is loaded from the policy artefact frontmatter."""
        connector = GovernanceMonitorConnector()
        result = connector.get_onboarding_expectations()
        assert result["version"] == "2026.04"

    def test_get_onboarding_expectations_ref_is_policy_uri(self) -> None:
        """Ref is a policy: URI pointing to the artefact."""
        connector = GovernanceMonitorConnector()
        result = connector.get_onboarding_expectations()
        assert result["ref"].startswith("policy:")
