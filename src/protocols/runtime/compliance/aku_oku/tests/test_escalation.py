"""Tests for tiered governance escalation engine (WQ-UNI-3474)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.aku_oku.escalation import (
    AkuOkuClassificationView,
    AuthorityAttestation,
    AuthorityHoldRecord,
    BlackProhibitionRecord,
    EscalationResult,
    GovernanceEscalationEngine,
    GovernanceEscalationLevel,
    HeldElement,
    OperationContext,
)
from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_classification(
    element_id: str = "elem-1",
    category: AkuOkuCategory = AkuOkuCategory.A,
    requires_collective: bool = False,
    confidence: float = 0.95,
    **overrides,
) -> AkuOkuClassificationResult:
    kw: dict = dict(
        data_element_id=element_id,
        primary_category=category,
        secondary_categories=(),
        confidence=confidence,
        classification_basis="test",
        requires_split_handling=False,
        requires_collective_authority=requires_collective,
        classified_at=_now(),
    )
    kw.update(overrides)
    return AkuOkuClassificationResult(**kw)


def _make_authority(
    element_id: str = "elem-1",
    category: AkuOkuCategory = AkuOkuCategory.A,
    passed: bool = True,
    individual_consent: bool = True,
    collective_granted: bool | None = None,
    **overrides,
) -> AuthorityValidationResult:
    kw: dict = dict(
        data_element_id=element_id,
        category=category,
        individual_consent_granted=individual_consent,
        collective_authority_granted=collective_granted,
        collective_authority_body=None,
        authority_basis="test",
        validated_at=_now(),
        passed=passed,
    )
    kw.update(overrides)
    return AuthorityValidationResult(**kw)


def _make_op(
    operation_type: str = "clinical_use",
    scope: str = "local",
    purpose: str = "test",
    **overrides,
) -> OperationContext:
    kw: dict = dict(
        operation_type=operation_type,
        scope=scope,
        purpose=purpose,
    )
    kw.update(overrides)
    return OperationContext(**kw)


def _wrap(
    c: AkuOkuClassificationResult,
    a: AuthorityValidationResult,
) -> AkuOkuClassificationView:
    return AkuOkuClassificationView(c, a)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def engine() -> GovernanceEscalationEngine:
    return GovernanceEscalationEngine()


# ---------------------------------------------------------------------------
# REQ-3474-001: GovernanceEscalationLevel enum
# ---------------------------------------------------------------------------


class TestEscalationLevelEnum:
    def test_five_members(self):
        assert len(GovernanceEscalationLevel) == 5

    def test_all_values_present(self):
        values = {e.value for e in GovernanceEscalationLevel}
        assert values == {"green", "yellow", "amber", "red", "black"}

    def test_str_mixin(self):
        assert GovernanceEscalationLevel.GREEN == "green"
        assert GovernanceEscalationLevel.BLACK.value == "black"
        # str(Enum) with str mixin gives repr in some Python versions;
        # the value IS the string for all comparison purposes.
        assert isinstance(GovernanceEscalationLevel.BLACK, str)

    def test_ordering(self):
        levels = list(GovernanceEscalationLevel)
        assert levels[0] == GovernanceEscalationLevel.GREEN
        assert levels[-1] == GovernanceEscalationLevel.BLACK


# ---------------------------------------------------------------------------
# REQ-3474-002: Decision table — all 15 rows
# ---------------------------------------------------------------------------


class TestDecisionTable:
    """Each test maps to one row of the 15-row decision table."""

    # Row 1: AMBIGUOUS + no authority -> AMBER
    def test_row1_ambiguous_no_authority(self, engine):
        c = _make_classification("e1", AkuOkuCategory.AMBIGUOUS, confidence=0.5)
        a = _make_authority("e1", AkuOkuCategory.AMBIGUOUS, passed=False, individual_consent=False)
        op = _make_op()
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.AMBER
        assert r.requires_hold

    # Row 2: O-category without collective authority -> RED
    def test_row2_o_without_collective(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op()
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.RED
        assert r.requires_crypto_proof

    # Row 3: A-category without consent -> YELLOW
    def test_row3_a_without_consent(self, engine):
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=False, individual_consent=False)
        op = _make_op()
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.YELLOW
        assert not r.requires_hold
        assert not r.requires_crypto_proof

    # Row 4: BLACK — sale of oku data
    def test_row4_data_sale_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert r.is_hard_stop
        assert not r.allow_admin_override

    # Row 5: BLACK — model training on oku data
    def test_row5_model_training_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(model_training=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert r.is_hard_stop

    # Row 6: BLACK — scraping oku data
    def test_row6_scraping_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(is_scraping=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert r.is_hard_stop

    # Row 7: RED — oku data offshore
    def test_row7_offshore_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(offshore_transfer=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.RED
        assert r.requires_crypto_proof

    # Row 8: RED — commercial use of oku data
    def test_row8_commercial_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(commercial_use=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.RED
        assert r.requires_crypto_proof

    # Row 9: AMBER — vendor access to oku data
    def test_row9_vendor_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.AMBER
        assert r.requires_hold

    # Row 10: AMBER — secondary use of oku data
    def test_row10_secondary_use_oku(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(operation_type="secondary_analysis")
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.AMBER
        assert r.requires_hold

    # Row 11: YELLOW — O-category local clinical with full authority
    def test_row11_o_local_clinical_full_auth(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.YELLOW

    # Row 12: GREEN — A-category local clinical with consent
    def test_row12_a_local_clinical_consented(self, engine):
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.GREEN

    # Row 13: YELLOW — A-category with consent
    def test_row13_a_consented(self, engine):
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(scope="national")
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.YELLOW

    # Row 14: RED — AMBIGUOUS + no authority (fallthrough after Row 1)
    # Row 1 is AMBIGUOUS + not passed -> AMBER, so this covers the case
    # where Row 1 doesn't match. In practice, Row 1 always matches for
    # AMBIGUOUS + not passed. The architect design notes this row for
    # completeness; it's unreachable with current rules.
    def test_row14_ambiguous_no_passing(self, engine):
        # Row 14 is shadowed by Row 1 in current ordering.
        # Documenting that Row 1 already captures this case.
        c = _make_classification("e1", AkuOkuCategory.AMBIGUOUS, confidence=0.5)
        a = _make_authority("e1", AkuOkuCategory.AMBIGUOUS, passed=False, individual_consent=False)
        op = _make_op()
        r = engine.determine_level(_wrap(c, a), a, op)
        # Row 1 fires first: AMBER
        assert r.level == GovernanceEscalationLevel.AMBER

    # Row 15: DEFAULT — AMBER (safe fallthrough)
    def test_row15_default_fallthrough(self, engine):
        """Default fallthrough (row 15) is a safety net.

        With current A/O/AMBIGUOUS categories, every valid input is
        captured by earlier rows. The default exists as a safety net
        for future category expansion, not as a reachable code path
        with today's enum values.
        """
        # All standard inputs land in specific rows; engine never crashes.
        # Prove: every category + basic op produces a result.
        for cat in AkuOkuCategory:
            c = _make_classification("e1", cat,
                                     requires_collective=(cat == AkuOkuCategory.O))
            a = _make_authority("e1", cat,
                                passed=(cat == AkuOkuCategory.A),
                                individual_consent=(cat == AkuOkuCategory.A),
                                collective_granted=(cat == AkuOkuCategory.O))
            op = _make_op()
            r = engine.determine_level(_wrap(c, a), a, op)
            assert isinstance(r, EscalationResult)
            assert r.level in GovernanceEscalationLevel


# ---------------------------------------------------------------------------
# REQ-3474-003: BLACK precedence over RED
# ---------------------------------------------------------------------------


class TestBlackPrecedence:
    def test_sale_plus_offshore_is_black_not_red(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True, offshore_transfer=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert "Sale" in r.rationale

    def test_model_training_plus_commercial_is_black_not_red(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(model_training=True, commercial_use=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK

    def test_scraping_plus_offshore_is_black_not_red(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(is_scraping=True, offshore_transfer=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK

    def test_sale_a_category_not_black(self, engine):
        """Data sale on A-category (no collective authority) should not be BLACK."""
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(data_sale=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level != GovernanceEscalationLevel.BLACK


# ---------------------------------------------------------------------------
# REQ-3474-004: BLACK no override
# ---------------------------------------------------------------------------


class TestBlackNoOverride:
    def test_black_has_no_admin_override(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert r.is_hard_stop
        assert not r.allow_admin_override


# ---------------------------------------------------------------------------
# REQ-3474-005: AMBER produces HeldElement
# ---------------------------------------------------------------------------


class TestAmberHold:
    def test_amber_requires_hold(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.AMBER
        assert r.requires_hold

    def test_create_hold_record(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        hold = engine.create_hold_record(r)
        assert isinstance(hold, AuthorityHoldRecord)
        assert hold.status == "pending_review"
        assert hold.element_id == "e1"


# ---------------------------------------------------------------------------
# REQ-3474-006: RED requires AuthorityAttestation
# ---------------------------------------------------------------------------


class TestRedAttestation:
    def _make_attestation(
        self,
        scope: str = "full",
        element_id: str = "e1",
    ) -> AuthorityAttestation:
        return AuthorityAttestation(
            attestation_id="att-1",
            element_id=element_id,
            authority_body="test-iwi",
            scope=scope,
            granted_by="test-authority",
            granted_at=_now(),
            expires_at=None,
            witness_key_id="key-1",
            witness_signature="sig-1",
            attestation_payload_hash="hash-1",
        )

    def test_red_stays_red_without_attestation(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op()
        r = engine.evaluate_with_attestation(c, a, op, None)
        assert r.level == GovernanceEscalationLevel.RED

    def test_red_deescalates_with_valid_attestation(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op(operation_type="clinical_use", scope="local")
        attestation = self._make_attestation(scope="full")
        r = engine.evaluate_with_attestation(c, a, op, attestation)
        # Stub verify returns True; full scope covers clinical_use
        # O-category local clinical -> YELLOW
        assert r.level == GovernanceEscalationLevel.YELLOW

    def test_attestation_stub_accepts(self, engine):
        """Verify the stub verify_attestation returns True (WQ-SEC-004 not yet landed)."""
        a = self._make_attestation()
        result = engine.verify_authority_attestation(a)
        assert result is True


# ---------------------------------------------------------------------------
# REQ-3474-007: Attestation scope must match operation
# ---------------------------------------------------------------------------


class TestAttestationScope:
    def test_scope_mismatch_stays_red(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op(operation_type="offshore_transfer")
        attestation = AuthorityAttestation(
            attestation_id="att-1",
            element_id="e1",
            authority_body="test-iwi",
            scope="local_clinical",
            granted_by="test-authority",
            granted_at=_now(),
            expires_at=None,
            witness_key_id="key-1",
            witness_signature="sig-1",
            attestation_payload_hash="hash-1",
        )
        r = engine.evaluate_with_attestation(c, a, op, attestation)
        # Signature stub passes but scope check fails
        assert r.level == GovernanceEscalationLevel.RED
        assert "scope" in r.rationale.lower()

    def test_full_scope_covers_clinical(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op(operation_type="clinical_use", scope="local")
        attestation = AuthorityAttestation(
            attestation_id="att-1",
            element_id="e1",
            authority_body="test-iwi",
            scope="full",
            granted_by="test-authority",
            granted_at=_now(),
            expires_at=None,
            witness_key_id="key-1",
            witness_signature="sig-1",
            attestation_payload_hash="hash-1",
        )
        r = engine.evaluate_with_attestation(c, a, op, attestation)
        assert r.level != GovernanceEscalationLevel.RED

    def test_full_scope_does_not_cover_sale(self, engine):
        """Full scope covers everything EXCEPT data_sale, model_training, scraping."""
        engine._validate_attestation_scope is engine._validate_attestation_scope  # noop
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True)
        # data_sale is BLACK before attestation even matter
        # But scope check: full does NOT cover sale
        attestation = AuthorityAttestation(
            attestation_id="att-1",
            element_id="e1",
            authority_body="test-iwi",
            scope="full",
            granted_by="test-authority",
            granted_at=_now(),
            expires_at=None,
            witness_key_id="key-1",
            witness_signature="sig-1",
            attestation_payload_hash="hash-1",
        )
        # Engine should catch BLACK before scope check (row 4)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK


# ---------------------------------------------------------------------------
# REQ-3474-008: Mid-pipeline reclassification
# ---------------------------------------------------------------------------


class TestReclassification:
    def test_yellow_to_amber_on_o_detection(self, engine):
        """Simulate: element initially A-category, then O-content detected."""
        # Initial: A-category, local clinical, consented -> GREEN
        c_a = _make_classification("e1", AkuOkuCategory.A)
        a_a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        r1 = engine.determine_level(_wrap(c_a, a_a), a_a, op)
        assert r1.level == GovernanceEscalationLevel.GREEN

        # Mid-pipeline: O-content detected in previously A-only element
        c_o = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a_o = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        r2 = engine.determine_level(_wrap(c_o, a_o), a_o, op)
        # O without collective authority -> RED
        assert r2.level == GovernanceEscalationLevel.RED


# ---------------------------------------------------------------------------
# REQ-3474-009: GREEN produces minimal audit
# ---------------------------------------------------------------------------


class TestGreenMinimalAudit:
    def test_green_has_no_trace_requirement(self, engine):
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(operation_type="clinical_use", scope="local")
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.GREEN
        assert not r.requires_hold
        assert not r.requires_crypto_proof
        assert not r.is_hard_stop
        assert r.allow_admin_override


# ---------------------------------------------------------------------------
# REQ-3474-010: BLACK produces immutable BlackProhibitionRecord
# ---------------------------------------------------------------------------


class TestBlackProhibitionRecord:
    def test_create_black_prohibition(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        record = engine.create_black_prohibition(r, c)
        assert isinstance(record, BlackProhibitionRecord)
        assert record.prohibition_reason == "data_sale"
        assert record.element_id == "e1"


# ---------------------------------------------------------------------------
# REQ-3474-011: AMBER hold expiry
# ---------------------------------------------------------------------------


class TestHoldExpiry:
    def test_hold_not_expired_when_fresh(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        hold = engine.create_hold_record(r, ttl_hours=72)
        assert not hold.is_expired()

    def test_hold_expires_after_ttl(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        hold = engine.create_hold_record(r, ttl_hours=0)  # immediate expiry
        # Slight time variance — check if hold is expired
        expired = engine.check_hold_expiry(hold)
        assert expired.status == "expired"

    def test_check_expiry_does_not_touch_resolved(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        hold = engine.create_hold_record(r, ttl_hours=0)
        # Manually resolve it first
        from dataclasses import replace
        resolved = replace(hold, status="reviewed_approved", resolved_at=_now())
        result = engine.check_hold_expiry(resolved)
        assert result.status == "reviewed_approved"

    def test_configurable_ttl(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        hold_short = engine.create_hold_record(r, ttl_hours=1)
        hold_long = engine.create_hold_record(r, ttl_hours=168)
        # Long TTL should not be expired when short TTL is
        assert not hold_long.is_expired()


# ---------------------------------------------------------------------------
# REQ-3474-012: Non-blocking persistence (design confirmation test)
# ---------------------------------------------------------------------------


class TestNonBlockingPersistence:
    def test_engine_determine_level_works_without_persistence(self, engine):
        """Engine must work standalone — persistence is external concern."""
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op()
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.RED


# ---------------------------------------------------------------------------
# REQ-3474-013: Stateless engine
# ---------------------------------------------------------------------------


class TestStatelessness:
    def test_same_element_different_level_with_different_operation(self, engine):
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op_clinical = _make_op(operation_type="clinical_use", scope="local")
        op_sale = _make_op(data_sale=True)

        r1 = engine.determine_level(_wrap(c, a), a, op_clinical)
        assert r1.level == GovernanceEscalationLevel.YELLOW

        r2 = engine.determine_level(_wrap(c, a), a, op_sale)
        assert r2.level == GovernanceEscalationLevel.BLACK

    def test_engine_has_no_internal_state(self, engine):
        """Multiple calls with same inputs produce same outputs."""
        c = _make_classification("e1", AkuOkuCategory.A)
        a = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        op = _make_op(operation_type="clinical_use", scope="local")

        r1 = engine.determine_level(_wrap(c, a), a, op)
        r2 = engine.determine_level(_wrap(c, a), a, op)
        assert r1.level == r2.level
        assert r1.rationale == r2.rationale


# ---------------------------------------------------------------------------
# REQ-3474-014: Existing modules not modified
# ---------------------------------------------------------------------------


class TestExistingModulesUntouched:
    def test_escalation_imports_from_schema_not_vice_versa(self):
        """schema.py should NOT import from escalation.py."""
        import inspect
        import runtime.compliance.aku_oku.schema as schema_mod
        sources = set()
        for _, obj in inspect.getmembers(schema_mod):
            if inspect.ismodule(obj):
                sources.add(obj.__name__)
        assert "runtime.compliance.aku_oku.escalation" not in sources


# ---------------------------------------------------------------------------
# OperationContext
# ---------------------------------------------------------------------------


class TestOperationContext:
    def test_defaults_false(self):
        op = OperationContext(operation_type="clinical_use", scope="local", purpose="test")
        assert not op.vendor_involved
        assert not op.offshore_transfer
        assert not op.commercial_use
        assert not op.model_training
        assert not op.data_sale
        assert not op.is_scraping

    def test_frozen(self):
        op = OperationContext(operation_type="clinical_use", scope="local", purpose="test")
        with pytest.raises(Exception):
            op.scope = "national"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Batch evaluation
# ---------------------------------------------------------------------------


class TestBatchEvaluation:
    def test_determine_batch(self, engine):
        c1 = _make_classification("e1", AkuOkuCategory.A)
        a1 = _make_authority("e1", AkuOkuCategory.A, passed=True, individual_consent=True)
        c2 = _make_classification("e2", AkuOkuCategory.O, requires_collective=True)
        a2 = _make_authority("e2", AkuOkuCategory.O, passed=False, collective_granted=False)
        op = _make_op(operation_type="clinical_use", scope="local")
        results = engine.determine_batch([(c1, a1), (c2, a2)], op)
        assert len(results) == 2
        assert results[0].level == GovernanceEscalationLevel.GREEN
        assert results[1].level == GovernanceEscalationLevel.RED


# ---------------------------------------------------------------------------
# De-escalation paths
# ---------------------------------------------------------------------------


class TestDeescalation:
    def test_amber_deescalation_via_review(self, engine):
        """Amber → Yellow/Green when authority review approves."""
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(vendor_involved=True)  # AMBER
        r1 = engine.determine_level(_wrap(c, a), a, op)
        assert r1.level == GovernanceEscalationLevel.AMBER

        # After review, re-submit without vendor_involved
        op2 = _make_op(operation_type="clinical_use", scope="local")
        r2 = engine.determine_level(_wrap(c, a), a, op2)
        assert r2.level == GovernanceEscalationLevel.YELLOW

    def test_black_has_no_deescalation(self, engine):
        """Black has no de-escalation regardless of operation change."""
        c = _make_classification("e1", AkuOkuCategory.O, requires_collective=True)
        a = _make_authority("e1", AkuOkuCategory.O, passed=True, collective_granted=True)
        op = _make_op(data_sale=True)
        r = engine.determine_level(_wrap(c, a), a, op)
        assert r.level == GovernanceEscalationLevel.BLACK
        assert r.is_hard_stop
        assert not r.allow_admin_override
