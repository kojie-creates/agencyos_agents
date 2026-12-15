"""WQ-UNI-3359 tests for GenerationProvenance + ProvenanceLedger."""

from __future__ import annotations

import pytest

from src.protocols.runtime.claims.provenance_ledger import (
    FinalEditStatus,
    GenerationProvenance,
    MissingProvenanceError,
    ProvenanceLedger,
    UnknownClaimError,
    ValidationError,
)
from src.protocols.runtime.decision_artifact.claim_provenance import (
    ClaimOrigin,
    ClaimSupportStatus,
    GenerationProvenanceCategory,
)


def _row(**overrides) -> GenerationProvenance:
    base = dict(
        content_id="post-1",
        prompt_hash="phash-1",
        model_id="claude-opus-4-7",
        tool_chain=("retrieval", "summarizer"),
        evidence_refs=("ev-1",),
        human_reviewer="kojie",
        final_edit_status=FinalEditStatus.human_reviewed,
        created_at="2026-05-17T00:00:00Z",
    )
    base.update(overrides)
    return GenerationProvenance(**base)


# ---------------------------------------------------------------------------
# REQ-1: schema validation
# ---------------------------------------------------------------------------


def test_row_validates_required_content_id():
    with pytest.raises(ValidationError, match="content_id"):
        _row(content_id="")


def test_row_validates_required_prompt_hash():
    with pytest.raises(ValidationError, match="prompt_hash"):
        _row(prompt_hash="")


def test_row_validates_required_model_id():
    with pytest.raises(ValidationError, match="model_id"):
        _row(model_id="")


def test_row_rejects_non_tuple_tool_chain():
    with pytest.raises(ValidationError, match="tool_chain"):
        _row(tool_chain=["x"])


def test_row_rejects_non_tuple_evidence_refs():
    with pytest.raises(ValidationError, match="evidence_refs"):
        _row(evidence_refs=["x"])


def test_row_rejects_non_enum_final_edit_status():
    with pytest.raises(ValidationError, match="final_edit_status"):
        _row(final_edit_status="ai_only")


def test_row_validates_required_created_at():
    with pytest.raises(ValidationError, match="created_at"):
        _row(created_at="")


def test_ai_only_with_reviewer_raises():
    with pytest.raises(ValidationError, match="ai_only"):
        _row(final_edit_status=FinalEditStatus.ai_only, human_reviewer="kojie")


def test_ai_only_without_reviewer_ok():
    row = _row(final_edit_status=FinalEditStatus.ai_only, human_reviewer="")
    assert row.human_reviewer == ""


def test_version_id_default_is_derived():
    row = _row()
    assert row.version_id == "post-1@2026-05-17T00:00:00Z"


def test_version_id_explicit_preserved():
    row = _row(version_id="v-custom")
    assert row.version_id == "v-custom"


def test_default_created_at_is_set_when_omitted():
    # Construct without created_at: dataclass default_factory should populate.
    row = GenerationProvenance(
        content_id="post-x",
        prompt_hash="phash",
        model_id="m",
        tool_chain=(),
        evidence_refs=(),
        human_reviewer="",
        final_edit_status=FinalEditStatus.ai_only,
    )
    assert row.created_at  # non-empty


# ---------------------------------------------------------------------------
# REQ-2: append-only ledger
# ---------------------------------------------------------------------------


def test_append_and_history():
    led = ProvenanceLedger()
    r1 = led.append(_row())
    r2 = led.append(_row(
        created_at="2026-05-18T00:00:00Z",
        prior_version_id=r1.version_id,
    ))
    assert led.history("post-1") == [r1, r2]
    assert led.latest("post-1") == r2


def test_history_for_unknown_content_is_empty():
    led = ProvenanceLedger()
    assert led.history("nope") == []
    assert led.latest("nope") is None


def test_prior_version_must_exist():
    led = ProvenanceLedger()
    led.append(_row())
    with pytest.raises(ValidationError, match="prior_version_id"):
        led.append(_row(
            created_at="2026-05-18T00:00:00Z",
            prior_version_id="ghost-version",
        ))


def test_prior_version_none_is_allowed_on_first_row():
    led = ProvenanceLedger()
    led.append(_row(prior_version_id=None))


def test_duplicate_version_id_rejected():
    led = ProvenanceLedger()
    led.append(_row(version_id="v-1"))
    with pytest.raises(ValidationError, match="append-only"):
        led.append(_row(version_id="v-1"))


# ---------------------------------------------------------------------------
# REQ-3: attach_to_claim
# ---------------------------------------------------------------------------


def test_attach_to_claim_unknown_claim_raises():
    led = ProvenanceLedger(claim_exists=lambda cid: False)
    led.append(_row())
    with pytest.raises(UnknownClaimError):
        led.attach_to_claim("post-1", "claim-x")


def test_attach_to_claim_unknown_content_raises():
    led = ProvenanceLedger(claim_exists=lambda cid: True)
    with pytest.raises(ValidationError, match="content_id"):
        led.attach_to_claim("missing-post", "claim-x")


def test_attach_to_claim_default_predicate_rejects_all():
    led = ProvenanceLedger()
    led.append(_row())
    with pytest.raises(UnknownClaimError):
        led.attach_to_claim("post-1", "any")


def test_attach_to_claim_multiple_claims_allowed():
    known = {"c-a", "c-b"}
    led = ProvenanceLedger(claim_exists=lambda cid: cid in known)
    led.append(_row())
    led.attach_to_claim("post-1", "c-a")
    led.attach_to_claim("post-1", "c-b")
    assert led.claims_for("post-1") == {"c-a", "c-b"}


def test_claims_for_unknown_content_is_empty():
    led = ProvenanceLedger()
    assert led.claims_for("anything") == set()


# ---------------------------------------------------------------------------
# REQ-4: adapter to ClaimProvenanceRecord
# ---------------------------------------------------------------------------


def test_to_claim_provenance_record_model_assisted():
    row = _row(final_edit_status=FinalEditStatus.human_reviewed)
    rec = row.to_claim_provenance_record(
        decision_id="dec-1",
        claim_text="OBEXGATE blocks unsafe action",
    )
    assert rec.origin == ClaimOrigin.model_derived
    assert rec.generation_provenance == GenerationProvenanceCategory.model_assisted
    assert rec.support_refs == ("ev-1",)
    assert rec.decision_id == "dec-1"


def test_to_claim_provenance_record_model_generated_for_ai_only():
    row = _row(final_edit_status=FinalEditStatus.ai_only, human_reviewer="")
    rec = row.to_claim_provenance_record(
        decision_id="dec-1", claim_text="draft text"
    )
    assert rec.generation_provenance == GenerationProvenanceCategory.model_generated
    assert rec.origin == ClaimOrigin.model_derived


def test_to_claim_provenance_record_human_edited_is_model_assisted():
    row = _row(final_edit_status=FinalEditStatus.human_edited)
    rec = row.to_claim_provenance_record(
        decision_id="dec-1", claim_text="text"
    )
    assert rec.generation_provenance == GenerationProvenanceCategory.model_assisted
    assert rec.origin == ClaimOrigin.model_derived


def test_to_claim_provenance_record_human_authored():
    row = _row(final_edit_status=FinalEditStatus.human_authored)
    rec = row.to_claim_provenance_record(
        decision_id="dec-1",
        claim_text="hand-written",
        support_status=ClaimSupportStatus.supported,
        notes="note",
    )
    assert rec.origin == ClaimOrigin.human_attested
    assert rec.generation_provenance == GenerationProvenanceCategory.human_authored
    assert rec.support_status == ClaimSupportStatus.supported
    assert rec.notes == "note"


# ---------------------------------------------------------------------------
# REQ-5: render_published_content
# ---------------------------------------------------------------------------


def test_render_published_content_returns_provenance_triple():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    led = ProvenanceLedger()
    led.append(_row())
    out = render_published_content("post-1", "Body text", led)
    assert out["body"] == "Body text"
    assert out["provenance"] == {
        "model_id": "claude-opus-4-7",
        "final_edit_status": "human_reviewed",
        "human_reviewer": "kojie",
    }


def test_render_published_content_uses_latest_row():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    led = ProvenanceLedger()
    r1 = led.append(_row())
    led.append(_row(
        created_at="2026-05-18T00:00:00Z",
        model_id="claude-opus-4-8",
        prior_version_id=r1.version_id,
    ))
    out = render_published_content("post-1", "x", led)
    assert out["provenance"]["model_id"] == "claude-opus-4-8"


def test_render_published_content_missing_provenance_raises():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    led = ProvenanceLedger()
    with pytest.raises(MissingProvenanceError):
        render_published_content("nope", "body", led)


def test_render_published_content_nonpublic_allows_missing():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    led = ProvenanceLedger()
    out = render_published_content("nope", "body", led, public=False)
    assert out == {"body": "body"}


def test_render_published_content_rejects_empty_content_id():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    with pytest.raises(ValueError):
        render_published_content("", "body", ProvenanceLedger())


def test_render_published_content_rejects_none_body():
    from src.protocols.runtime.claims.render_adapter import render_published_content

    with pytest.raises(ValueError):
        render_published_content("post-1", None, ProvenanceLedger())
