"""Override log tests (design §9): append-only + author != verifier."""

import pytest

from src.protocols.runtime.regulatory_discovery.override import (
    OverrideAuthorVerifierError,
    OverrideLog,
    RegulatoryOverrideRecord,
)


def _kwargs(**overrides):
    base = dict(
        intake_id="i1",
        tenant_id="t1",
        actor_id="user-A",
        actor_role="compliance_officer",
        classifier_output=["EU:ai:eu-ai-act"],
        override_action="add_regime",
        override_payload={"regime": "UK:ai:uk-ai-reg"},
        justification="Legal opinion 2026-05-17 attached",
        evidence_refs=["doc://opinion-1"],
        classifier_version="1.0.0",
        pack_set_hash="abc123",
        resulting_regime_set=["EU:ai:eu-ai-act", "UK:ai:uk-ai-reg"],
        witness_actor_id="user-B",
        witness_signature="placeholder-sig",
    )
    base.update(overrides)
    return base


def test_append_creates_record_and_returns_it():
    log = OverrideLog()
    rec = log.append(**_kwargs())
    assert isinstance(rec, RegulatoryOverrideRecord)
    assert len(log) == 1
    assert log.all_records()[0].override_id == rec.override_id
    payload = rec.to_dict()
    assert payload["override_action"] == "add_regime"
    assert payload["override_payload"] == {"regime": "UK:ai:uk-ai-reg"}


def test_author_equals_verifier_raises():
    log = OverrideLog()
    with pytest.raises(OverrideAuthorVerifierError):
        log.append(**_kwargs(witness_actor_id="user-A"))


def test_invalid_action_raises():
    log = OverrideLog()
    with pytest.raises(ValueError):
        log.append(**_kwargs(override_action="freeform_edit"))


def test_short_justification_raises():
    log = OverrideLog()
    with pytest.raises(ValueError):
        log.append(**_kwargs(justification="too"))


def test_missing_witness_signature_raises():
    log = OverrideLog()
    with pytest.raises(ValueError):
        log.append(**_kwargs(witness_signature=""))


def test_log_is_append_only_external_mutation_does_not_affect_log():
    log = OverrideLog()
    log.append(**_kwargs())
    snapshot = log.all_records()
    snapshot.clear()
    assert len(log) == 1


def test_multiple_appends_preserve_order():
    log = OverrideLog()
    r1 = log.append(**_kwargs())
    r2 = log.append(**_kwargs(intake_id="i2"))
    recs = log.all_records()
    assert [r.override_id for r in recs] == [r1.override_id, r2.override_id]
    assert recs[1].intake_id == "i2"
