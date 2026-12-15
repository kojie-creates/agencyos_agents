"""
Tests for runtime/compliance/uk/duaa/safeguards.py — WQ-UNI-454 + WQ-UNI-3471.
"""

from __future__ import annotations

from src.protocols.runtime.compliance.gdpr.art13.engine import (
    Art13TransparencyPackage,
    Art13Record,
    Art13Element,
)
from src.protocols.runtime.compliance.gdpr.art14.engine import (
    Art14TransparencyPackage,
    Art14Record,
    Art14Element,
)
from src.protocols.runtime.compliance.uk.duaa.safeguards import (
    assess_safeguards,
    check_safeguards_complete,
)
from src.protocols.runtime.compliance.uk.duaa.schema import (
    SafeguardAssessment,
    SafeguardStatus,
    SafeguardType,
)


def _build_art13_package(
    adm_provided: bool = True,
    adm_description: str = "",
    system_id: str = "test-system",
) -> Art13TransparencyPackage:
    """Build an Art13TransparencyPackage for testing."""
    records = []
    for element in Art13Element:
        if element == Art13Element.AUTOMATED_DECISION_MAKING:
            records.append(
                Art13Record(
                    element=element,
                    description=adm_description if adm_provided else "",
                    provided=adm_provided,
                    article_ref="Art 13(2)(f)",
                )
            )
        else:
            records.append(
                Art13Record(
                    element=element,
                    description=f"Standard {element.value} disclosure",
                    provided=True,
                    article_ref="Art 13(1)",
                )
            )
    return Art13TransparencyPackage(
        system_id=system_id,
        records=tuple(records),
        complete=adm_provided,
        generated_at="2026-05-20T00:00:00Z",
    )


def _build_art14_package(
    adm_provided: bool = True,
    adm_description: str = "",
    system_id: str = "test-system-art14",
) -> Art14TransparencyPackage:
    """Build an Art14TransparencyPackage for testing."""
    records = []
    for element in Art14Element:
        if element == Art14Element.AUTOMATED_DECISION_MAKING:
            records.append(
                Art14Record(
                    element=element,
                    description=adm_description if adm_provided else "",
                    provided=adm_provided,
                    article_ref="Art 14(2)(g)",
                )
            )
        else:
            records.append(
                Art14Record(
                    element=element,
                    description=f"Standard {element.value} disclosure",
                    provided=True,
                    article_ref="Art 14(1)",
                )
            )
    return Art14TransparencyPackage(
        system_id=system_id,
        records=tuple(records),
        complete=adm_provided,
        generated_at="2026-05-20T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# Full Art 22C indicator description used in Scenarios 1, 6.
# ---------------------------------------------------------------------------

_COMPLETE_ADM_DESCRIPTION = (
    "The significance of this decision affects the data subject's right to "
    "access services. The logic involved in the automated decision-making "
    "process uses a scoring algorithm. The envisaged consequences may affect "
    "the data subject's eligibility for benefits."
)


class TestAssessSafeguards:
    """Tests for assess_safeguards()."""

    # --- Original boolean-path tests (WQ-UNI-454) ---

    def test_all_implemented(self):
        """All four safeguards implemented returns all implemented."""
        assessments = assess_safeguards(
            information_provided=True,
            representations_enabled=True,
            human_intervention_available=True,
            contest_mechanism_enabled=True,
        )
        assert len(assessments) == 4
        for a in assessments:
            assert a.status == SafeguardStatus.implemented

    def test_all_missing(self):
        """All safeguards missing returns all missing."""
        assessments = assess_safeguards()
        assert len(assessments) == 4
        for a in assessments:
            assert a.status == SafeguardStatus.missing

    def test_mixed_status(self):
        """Partial implementation returns correct status per safeguard."""
        assessments = assess_safeguards(
            information_provided=True,
            representations_enabled=False,
            human_intervention_available=True,
            contest_mechanism_enabled=False,
        )
        assert assessments[0].status == SafeguardStatus.implemented  # information
        assert assessments[1].status == SafeguardStatus.missing  # representations
        assert assessments[2].status == SafeguardStatus.implemented  # human_intervention
        assert assessments[3].status == SafeguardStatus.missing  # contest

    def test_partial_with_details(self):
        """Details-only (without implemented=True) gives partial status."""
        assessments = assess_safeguards(
            information_details="Information provided upon request",
        )
        assert assessments[0].status == SafeguardStatus.partial

    def test_correct_order(self):
        """Assessments are returned in the correct type order."""
        assessments = assess_safeguards(information_provided=True)
        assert assessments[0].safeguard_type == SafeguardType.information
        assert assessments[1].safeguard_type == SafeguardType.representations
        assert assessments[2].safeguard_type == SafeguardType.human_intervention
        assert assessments[3].safeguard_type == SafeguardType.contest

    def test_custom_details_propagated(self):
        """Custom details strings are propagated to assessment records."""
        assessments = assess_safeguards(
            information_provided=True,
            information_details="Data subject notified within 72 hours",
        )
        assert "72 hours" in assessments[0].details

    # --- New notice_reference tests (WQ-UNI-3471) ---

    def test_notice_present_art22c_complete(self):
        """
        Scenario 1: Notice present, Art 22C complete -> implemented.
        """
        package = _build_art13_package(
            adm_description=_COMPLETE_ADM_DESCRIPTION,
        )
        assessments = assess_safeguards(notice_reference=package)
        assert assessments[0].status == SafeguardStatus.implemented
        assert assessments[0].safeguard_type == SafeguardType.information
        assert "art22c_complete" in assessments[0].evidence_ref

    def test_notice_present_art22c_partial(self):
        """
        Scenario 2: Notice present, ADM description only mentions 'logic' -> partial.
        """
        partial_desc = "The decision logic uses a scoring algorithm to rank applicants."
        package = _build_art13_package(adm_description=partial_desc)
        assessments = assess_safeguards(notice_reference=package)
        assert assessments[0].status == SafeguardStatus.partial
        assert "art22c_partial" in assessments[0].evidence_ref
        assert "significance" in assessments[0].details.lower()
        assert "envisaged_consequences" in assessments[0].details.lower()

    def test_notice_present_adm_not_provided(self):
        """
        Scenario 3: Notice present, ADM provided=False -> missing.
        """
        package = _build_art13_package(adm_provided=False)
        assessments = assess_safeguards(notice_reference=package)
        assert assessments[0].status == SafeguardStatus.missing

    def test_no_notice_reference_boolean_true(self):
        """
        Scenario 4: No notice_reference, information_provided=True -> implemented.
        """
        assessments = assess_safeguards(information_provided=True)
        assert assessments[0].status == SafeguardStatus.implemented

    def test_no_notice_reference_boolean_false(self):
        """
        Scenario 5: No notice_reference, no bool (default False) -> missing.
        """
        assessments = assess_safeguards()
        assert assessments[0].status == SafeguardStatus.missing

    def test_art14_package(self):
        """
        Scenario 6: Art14 package with complete ADM -> implemented.
        """
        package = _build_art14_package(
            adm_description=_COMPLETE_ADM_DESCRIPTION,
            system_id="art14-test-sys",
        )
        assessments = assess_safeguards(notice_reference=package)
        assert assessments[0].status == SafeguardStatus.implemented
        assert "notice:art14-test-sys" in assessments[0].evidence_ref

    def test_other_safeguards_unaffected(self):
        """
        Scenario 7: Other safeguards (representations, contest) are boolean-driven
        even when notice_reference is provided.
        """
        package = _build_art13_package(
            adm_description=_COMPLETE_ADM_DESCRIPTION,
        )
        assessments = assess_safeguards(
            notice_reference=package,
            representations_enabled=True,
            contest_mechanism_enabled=False,
        )
        assert assessments[1].status == SafeguardStatus.implemented  # representations
        assert assessments[3].status == SafeguardStatus.missing  # contest

    def test_notice_reference_with_custom_details(self):
        """
        Scenario 8: notice_reference provided with custom information_details
        -> partial + custom details string in output.
        """
        partial_desc = "The decision uses a reasoning engine to process applications."
        package = _build_art13_package(adm_description=partial_desc)
        assessments = assess_safeguards(
            notice_reference=package,
            information_details="custom gap note",
        )
        assert assessments[0].status == SafeguardStatus.partial
        assert "custom gap note" in assessments[0].details

    def test_notice_without_adm_record(self):
        """
        Package exists but has no ADM element in records -> missing.
        (Covers the return-None path in _find_adm_record.)
        """
        # Build a package then strip the ADM record from the tuple.
        full = _build_art13_package(adm_provided=True, adm_description="has ADM", system_id="no-adm-sys")
        records_without_adm = tuple(
            r for r in full.records
            if r.element != Art13Element.AUTOMATED_DECISION_MAKING
        )
        pkg_without_adm = Art13TransparencyPackage(
            system_id=full.system_id,
            records=records_without_adm,
            complete=True,
            generated_at=full.generated_at,
        )
        assessments = assess_safeguards(notice_reference=pkg_without_adm)
        assert assessments[0].status == SafeguardStatus.missing


class TestCheckSafeguardsComplete:
    """Tests for check_safeguards_complete()."""

    def test_all_implemented(self):
        """All implemented returns True."""
        assessments = assess_safeguards(
            information_provided=True,
            representations_enabled=True,
            human_intervention_available=True,
            contest_mechanism_enabled=True,
        )
        assert check_safeguards_complete(assessments) is True

    def test_one_missing(self):
        """One missing returns False."""
        assessments = assess_safeguards(
            information_provided=True,
            representations_enabled=True,
            human_intervention_available=True,
            contest_mechanism_enabled=False,
        )
        assert check_safeguards_complete(assessments) is False

    def test_empty_tuple(self):
        """Empty tuple returns False."""
        assert check_safeguards_complete(()) is False
