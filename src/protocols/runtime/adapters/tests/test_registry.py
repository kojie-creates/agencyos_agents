"""Tests for adapter registry - WQ-UNI-3258."""

from src.protocols.runtime.adapters.errors import AdapterAlreadyRegistered, AdapterNotRegistered
from src.protocols.runtime.adapters.registry import AdapterRegistry, default_registry
from src.protocols.runtime.adapters.schema import (
    AdapterContract,
    AdapterIndustry,
    AuthorityLevel,
    ConsentEvidenceRequirements,
    ConsentLevel,
    IdentityAuthorityRequirements,
    IdentityLevel,
    RuntimeEnforcementMode,
    SourceSystemType,
)


def _sample_contract(adapter_id: str = "test_adapter", **overrides) -> AdapterContract:
    """Build a minimal valid AdapterContract for testing."""
    kwargs = dict(
        adapter_id=adapter_id,
        name="Test Adapter",
        version="1.0.0",
        industry=AdapterIndustry.HEALTHCARE,
        source_system_type=SourceSystemType.API,
        supported_action_types=("action_a",),
        input_event_schema={"key": "string"},
        identity_authority_requirements=IdentityAuthorityRequirements(
            identity_level=IdentityLevel.VERIFIED,
            authority_level=AuthorityLevel.THIRD_PARTY_ATTESTED,
        ),
        consent_evidence_requirements=ConsentEvidenceRequirements(
            consent_level=ConsentLevel.OPT_IN,
            evidence_required=True,
        ),
        runtime_enforcement_mode=RuntimeEnforcementMode.BLOCKING,
    )
    kwargs.update(overrides)
    return AdapterContract(**kwargs)


class TestAdapterRegistry:
    """AdapterRegistry register, get, list, and error behaviour."""

    def setup_method(self) -> None:
        self.registry = AdapterRegistry()

    def test_register_and_get(self):
        contract = _sample_contract("reg_get_test")
        self.registry.register(contract)
        retrieved = self.registry.get("reg_get_test")
        assert retrieved == contract
        assert retrieved.name == "Test Adapter"

    def test_register_duplicate_raises(self):
        self.registry.register(_sample_contract("dup"))
        with self.registry._lock:
            pass  # ensure no deadlock from previous op
        with self.registry._lock:
            pass
        try:
            self.registry.register(_sample_contract("dup"))
            assert False, "Expected AdapterAlreadyRegistered"
        except AdapterAlreadyRegistered:
            pass

    def test_get_missing_raises(self):
        try:
            self.registry.get("does_not_exist")
            assert False, "Expected AdapterNotRegistered"
        except AdapterNotRegistered:
            pass

    def test_list_all_empty(self):
        assert self.registry.list_all() == []

    def test_list_all_multiple(self):
        c1 = _sample_contract("adapter_a", name="A")
        c2 = _sample_contract("adapter_b", name="B")
        self.registry.register(c1)
        self.registry.register(c2)
        ids = [c.adapter_id for c in self.registry.list_all()]
        assert sorted(ids) == ["adapter_a", "adapter_b"]

    def test_list_summaries(self):
        c1 = _sample_contract("summary_a", name="Summary A")
        c2 = _sample_contract("summary_b", name="Summary B")
        self.registry.register(c1)
        self.registry.register(c2)
        summaries = self.registry.list_summaries()
        assert len(summaries) == 2
        for s in summaries:
            assert s.adapter_id in ("summary_a", "summary_b")
            assert s.name in ("Summary A", "Summary B")
            assert s.industry == AdapterIndustry.HEALTHCARE
            assert s.runtime_enforcement_mode == RuntimeEnforcementMode.BLOCKING

    def test_lookup_by_industry(self):
        healthcare = _sample_contract("hc_1", industry=AdapterIndustry.HEALTHCARE)
        finance = _sample_contract("fin_1", industry=AdapterIndustry.FINANCE)
        self.registry.register(healthcare)
        self.registry.register(finance)
        results = self.registry.lookup_by_industry(AdapterIndustry.HEALTHCARE)
        assert len(results) == 1
        assert results[0].adapter_id == "hc_1"

    def test_lookup_by_industry_empty(self):
        results = self.registry.lookup_by_industry(AdapterIndustry.INSURANCE)
        assert results == []

    def test_unknown_industry_round_trip(self):
        contract = _sample_contract(
            "unknown_ind", industry=AdapterIndustry.UNKNOWN)
        self.registry.register(contract)
        retrieved = self.registry.get("unknown_ind")
        assert retrieved.industry == AdapterIndustry.UNKNOWN


class TestDefaultRegistry:
    """Module-level default_registry singleton."""

    def test_default_registry_is_singleton(self):
        r1 = default_registry()
        r2 = default_registry()
        assert r1 is r2

    def test_default_registry_is_adapter_registry(self):
        assert isinstance(default_registry(), AdapterRegistry)
