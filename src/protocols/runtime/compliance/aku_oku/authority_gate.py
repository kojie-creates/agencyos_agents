"""
Authority Gate — WQ-UNI-3087.

Dual-authority validation for the Aku/Oku framework.
Wires into OBEXGATE UCL-013 Authority Legitimacy Gate.

A-category: validates individual consent only.
O-category: validates individual consent AND collective (iwi/community) authority.
AMBIGUOUS:  always fails — cannot proceed without clear classification.

This gate is a T1 (never-exceptionable) check per the Q4 operational plan
confirmed with Lisa Pizzoni (InDA) on 2026-04-20.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    AuthorityValidationResult,
    ConsentBasis,
    Jurisdiction,
    PermittedAction,
    FieldLevelContract,
    AKU_OKU_FRAMEWORK_ORIGIN,
)


# ---------------------------------------------------------------------------
# O-category authority mapping
# ---------------------------------------------------------------------------

#: Default mapping of O-category types to known collective authority bodies.
#: This is a starting point; the actual mapping for pilot scenarios must be
#: defined by Lisa (tikanga expertise).
_DEFAULT_O_AUTHORITY_MAP: dict[str, str] = {
    "moko_kauae": "InDA_certified_tikanga_authority",
    "moko_kauae_image": "InDA_certified_tikanga_authority",
    "iwi_affiliation": "relevant_iwi_authority",
    "whakapapa_reference": "relevant_iwi_authority",
    "cultural_identity_marker": "InDA_certified_cultural_authority",
}


def _now_iso() -> str:
    """Return current UTC timestamp as ISO8601 string."""
    return datetime.now(timezone.utc).isoformat()


class CollectiveAuthorityResolver:
    """Resolves which body holds collective authority for O-category content.

    Routes to InDA-certified tikanga authority for Maori cultural content.
    Pluggable — can be extended for other collective authority frameworks.

    Attributes:
        authority_map: Mapping of O-category type -> authority body identifier.
            Defaults to _DEFAULT_O_AUTHORITY_MAP.
    """

    def __init__(
        self,
        authority_map: Optional[dict[str, str]] = None,
    ) -> None:
        """Initialize the resolver.

        Args:
            authority_map: Custom authority mapping. Uses defaults if None.
        """
        self._authority_map: dict[str, str] = (
            authority_map if authority_map is not None
            else dict(_DEFAULT_O_AUTHORITY_MAP)
        )

    def resolve_authority_body(
        self,
        o_category_type: str,
        context: Optional[dict[str, Any]] = None,
    ) -> Optional[str]:
        """Resolve the collective authority body for a given O-category type.

        Args:
            o_category_type: The specific O-category type
                (e.g., "moko_kauae", "iwi_affiliation").
            context: Optional context (e.g., region, iwi affiliation).

        Returns:
            Name/identifier of the authority body, or None if unresolvable.
        """
        body = self._authority_map.get(o_category_type)

        # If context provides a more specific authority, use it
        if context and "specific_authority" in context and context["specific_authority"]:
            return str(context["specific_authority"])

        return body

    def check_collective_authority(
        self,
        authority_body: str,
        data_element_id: str,
        context: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Check whether collective authority has been granted.

        In production, this would call out to the authority body's
        consent management system. For the initial implementation,
        it checks the provided context for a consent flag.

        Args:
            authority_body: The authority body to check.
            data_element_id: The data element being authorized.
            context: Optional context containing collective consent status.

        Returns:
            True if collective authority granted, False otherwise.
        """
        # Default: authority not granted unless explicitly confirmed
        context = context or {}
        consent_status = context.get("collective_consent", False)
        return bool(consent_status)


class AkuOkuAuthorityGate:
    """Dual-authority validation gate for Aku/Oku framework.

    Wires into OBEXGATE UCL-013 Authority Legitimacy Gate.
    A-category: validates individual consent only.
    O-category: validates individual consent AND collective (iwi/community) authority.
    AMBIGUOUS:  always fails — cannot proceed without clear classification.

    This gate is a T1 (never-exceptionable) check per the Q4 operational plan.
    No override path exists for any party.

    Attributes:
        collective_resolver: Resolver for collective authority bodies.
    """

    def __init__(
        self,
        collective_resolver: Optional[CollectiveAuthorityResolver] = None,
    ) -> None:
        """Initialize the authority gate.

        Args:
            collective_resolver: Resolver for collective authority.
                Creates a default resolver if not provided.
        """
        self._collective_resolver = collective_resolver or CollectiveAuthorityResolver()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate_authority(
        self,
        classification: AkuOkuClassificationResult,
        individual_consent: bool,
        context: Optional[dict[str, Any]] = None,
    ) -> AuthorityValidationResult:
        """Validate authority for a classified data element.

        For A-category: checks individual consent only.
        For O-category: checks individual consent AND collective authority.
        For AMBIGUOUS: returns failed validation with stop-default.
        For EXCLUDED: always fails — hard-stop, no override.

        Args:
            classification: The classification result for this element.
            individual_consent: Whether individual consent has been granted.
            context: Optional context (e.g., collective_consent, specific_authority,
                requested_action, operation_jurisdiction).

        Returns:
            AuthorityValidationResult with pass/fail and full authority trace.
        """
        context = context or {}
        category = classification.primary_category

        # EXCLUDED — always hard-stop, no override path
        if category == AkuOkuCategory.EXCLUDED:
            return self._fail_excluded(classification)

        if category == AkuOkuCategory.AMBIGUOUS:
            return self._fail_ambiguous(classification)

        # Determine consent basis from field contract or context
        consent_basis = self._resolve_consent_basis(classification, context)

        # Jurisdiction check if field contract present
        jurisdiction_ok = self._check_jurisdiction(classification, context)

        # Action authorization if action requested
        action_ok = self._check_action(classification, context)

        # IMPORTANT: requires_collective_authority must be checked before
        # the A-category branch because split-handling cases can have
        # primary_category = A but require collective authority (O-content).
        if category == AkuOkuCategory.O or classification.requires_collective_authority:
            return self._validate_o_category(
                classification, individual_consent, context,
                consent_basis=consent_basis,
                jurisdiction_ok=jurisdiction_ok,
                action_ok=action_ok,
            )

        if category == AkuOkuCategory.A:
            return self._validate_a_category(
                classification, individual_consent,
                consent_basis=consent_basis,
                jurisdiction_ok=jurisdiction_ok,
                action_ok=action_ok,
            )

        # Fallback — should not be reached
        return AuthorityValidationResult(
            data_element_id=classification.data_element_id,
            category=category,
            individual_consent_granted=individual_consent,
            collective_authority_granted=None,
            collective_authority_body=None,
            consent_basis=consent_basis,
            jurisdiction_check=jurisdiction_ok,
            action_authorized=action_ok,
            authority_basis="Unknown category — cannot validate",
            validated_at=_now_iso(),
            passed=False,
        )

    def produce_plain_language_explanation(
        self,
        result: AuthorityValidationResult,
    ) -> str:
        """Produce a plain-language explanation for authority validation outcome.

        Returns clinician-readable string explaining what authority failed,
        why, and what would be needed to proceed.

        Args:
            result: The authority validation result to explain.

        Returns:
            Plain-language explanation string.
        """
        parts: list[str] = []
        parts.append(f"Data element: {result.data_element_id}")
        parts.append(f"Category: {result.category.value}")

        if result.passed:
            parts.append("Authority check PASSED.")
            if result.individual_consent_granted:
                parts.append("Individual consent granted.")
            if result.collective_authority_granted:
                body = result.collective_authority_body or "the relevant authority body"
                parts.append(f"Collective authority granted by {body}.")
            return "\n".join(parts)

        parts.append("Authority check FAILED. Action cannot proceed.")
        parts.append("")

        if result.category == AkuOkuCategory.AMBIGUOUS:
            parts.append(
                "This data could not be classified into a governance category. "
                "Until classification is resolved, no action can be taken on this data."
            )
            parts.append(
                "Contact the data governance team to resolve the classification."
            )
        else:
            if not result.individual_consent_granted:
                parts.append(
                    "Individual consent has not been granted for this data. "
                    "Consent must be obtained before proceeding."
                )
            if result.collective_authority_granted is False:
                body = result.collective_authority_body or "the relevant authority body"
                parts.append(
                    f"Collective authority has not been granted by {body}. "
                    "This authority must be obtained before proceeding."
                )
            if result.collective_authority_granted is None and result.category == AkuOkuCategory.O:
                parts.append(
                    "The collective authority body for this data could not be "
                    "determined. Authority validation cannot proceed."
                )

        parts.append("")
        parts.append("For assistance, contact the data governance team.")
        return "\n".join(parts)

    # ------------------------------------------------------------------
    # Internal validation paths
    # ------------------------------------------------------------------

    def _fail_excluded(
        self,
        classification: AkuOkuClassificationResult,
    ) -> AuthorityValidationResult:
        """Return a failed validation for EXCLUDED classification (hard-stop)."""
        basis = (
            f"Data element classified as EXCLUDED — hard-stop, no override. "
            f"Classification basis: {classification.classification_basis}. "
            f"Framework: {AKU_OKU_FRAMEWORK_ORIGIN}"
        )
        return AuthorityValidationResult(
            data_element_id=classification.data_element_id,
            category=AkuOkuCategory.EXCLUDED,
            individual_consent_granted=False,
            collective_authority_granted=None,
            collective_authority_body=None,
            consent_basis=classification.field_contract.consent_basis
                if classification.field_contract else None,
            jurisdiction_check=False,
            action_authorized=False,
            authority_basis=basis,
            validated_at=_now_iso(),
            passed=False,
        )

    def _resolve_consent_basis(
        self,
        classification: AkuOkuClassificationResult,
        context: dict[str, Any],
    ) -> Optional[ConsentBasis]:
        """Resolve consent basis from field contract or context."""
        if classification.field_contract is not None:
            return classification.field_contract.consent_basis
        if "consent_basis" in context:
            raw = context["consent_basis"]
            if isinstance(raw, ConsentBasis):
                return raw
            try:
                return ConsentBasis(str(raw))
            except ValueError:
                pass
        return None

    def _check_jurisdiction(
        self,
        classification: AkuOkuClassificationResult,
        context: dict[str, Any],
    ) -> Optional[bool]:
        """Check whether the operation's jurisdiction matches the field contract.

        Returns None if no contract present (no constraint to check).
        Returns False if contract specifies NZ-only and operation is offshore.
        Returns True if jurisdiction constraints are satisfied.
        """
        contract = classification.field_contract
        if contract is None:
            return None

        op_jurisdiction = context.get("operation_jurisdiction")
        if op_jurisdiction is None:
            return None  # No jurisdiction specified on operation — no constraint to check

        if isinstance(op_jurisdiction, str):
            try:
                op_jurisdiction = Jurisdiction(op_jurisdiction)
            except ValueError:
                return None

        # NZ_RESIDENT_ONLY: operation must be NZ_RESIDENT_ONLY
        if contract.jurisdiction == Jurisdiction.NZ_RESIDENT_ONLY:
            return op_jurisdiction == Jurisdiction.NZ_RESIDENT_ONLY

        # NZ_SOVEREIGN_CLOUD: operation can be NZ_RESIDENT_ONLY or NZ_SOVEREIGN_CLOUD
        if contract.jurisdiction == Jurisdiction.NZ_SOVEREIGN_CLOUD:
            return op_jurisdiction in (
                Jurisdiction.NZ_RESIDENT_ONLY,
                Jurisdiction.NZ_SOVEREIGN_CLOUD,
            )

        # OFFSHORE_PERMITTED: any jurisdiction is acceptable
        return True

    def _check_action(
        self,
        classification: AkuOkuClassificationResult,
        context: dict[str, Any],
    ) -> Optional[bool]:
        """Check whether the requested action is permitted under the field contract.

        Returns None if no contract or no action requested.
        Returns True if action is in the permitted_actions set.
        Returns False if action is not permitted.
        """
        contract = classification.field_contract
        if contract is None:
            return None
        if not contract.permitted_actions:
            return None  # No actions specified in contract — no constraint

        requested = context.get("requested_action")
        if requested is None:
            return None  # No action requested — no constraint to check

        if isinstance(requested, str):
            try:
                requested = PermittedAction(requested)
            except ValueError:
                return None

        return requested in contract.permitted_actions

    def _validate_a_category(
        self,
        classification: AkuOkuClassificationResult,
        individual_consent: bool,
        consent_basis: Optional[ConsentBasis] = None,
        jurisdiction_ok: Optional[bool] = None,
        action_ok: Optional[bool] = None,
    ) -> AuthorityValidationResult:
        """Validate authority for A-category data (individual consent only).

        Jurisdiction and action authorization failures reduce passed to False
        even when individual consent is granted.
        """
        passed = individual_consent
        if jurisdiction_ok is False:
            passed = False
        if action_ok is False:
            passed = False

        basis = (
            f"A-category data under individual consent. "
            f"Framework: {AKU_OKU_FRAMEWORK_ORIGIN}"
        )
        if jurisdiction_ok is False:
            basis += " JURISDICTION VIOLATION: data residency constraint breached."
        if action_ok is False:
            basis += " ACTION NOT AUTHORIZED: requested action not in field-level contract."

        return AuthorityValidationResult(
            data_element_id=classification.data_element_id,
            category=AkuOkuCategory.A,
            individual_consent_granted=individual_consent,
            collective_authority_granted=None,
            collective_authority_body=None,
            consent_basis=consent_basis,
            jurisdiction_check=jurisdiction_ok,
            action_authorized=action_ok,
            authority_basis=basis,
            validated_at=_now_iso(),
            passed=passed,
        )

    def _validate_o_category(
        self,
        classification: AkuOkuClassificationResult,
        individual_consent: bool,
        context: dict[str, Any],
        consent_basis: Optional[ConsentBasis] = None,
        jurisdiction_ok: Optional[bool] = None,
        action_ok: Optional[bool] = None,
    ) -> AuthorityValidationResult:
        """Validate authority for O-category data (dual-authority check).

        Requires BOTH individual consent AND collective authority.
        Jurisdiction and action authorization failures reduce passed to False.
        """
        # Resolve which authority body holds collective authority
        o_type = context.get("o_category_type", "cultural_identity_marker")
        authority_body = self._collective_resolver.resolve_authority_body(
            o_category_type=o_type,
            context=context,
        )

        if authority_body is None:
            # Cannot resolve authority body — fail
            basis = (
                f"O-category data but collective authority body could not be "
                f"resolved for type '{o_type}'. "
                f"Framework: {AKU_OKU_FRAMEWORK_ORIGIN}"
            )
            return AuthorityValidationResult(
                data_element_id=classification.data_element_id,
                category=AkuOkuCategory.O,
                individual_consent_granted=individual_consent,
                collective_authority_granted=None,
                collective_authority_body=None,
                consent_basis=consent_basis,
                jurisdiction_check=jurisdiction_ok,
                action_authorized=action_ok,
                authority_basis=basis,
                validated_at=_now_iso(),
                passed=False,
            )

        # Check collective authority
        collective_granted = self._collective_resolver.check_collective_authority(
            authority_body=authority_body,
            data_element_id=classification.data_element_id,
            context=context,
        )

        passed = individual_consent and collective_granted
        if jurisdiction_ok is False:
            passed = False
        if action_ok is False:
            passed = False

        basis = (
            f"O-category data with dual-authority validation. "
            f"Individual consent: {'granted' if individual_consent else 'not granted'}. "
            f"Collective authority ({authority_body}): "
            f"{'granted' if collective_granted else 'not granted'}. "
            f"Framework: {AKU_OKU_FRAMEWORK_ORIGIN}"
        )
        if jurisdiction_ok is False:
            basis += " JURISDICTION VIOLATION: O-category data outside permitted jurisdiction."
        if action_ok is False:
            basis += " ACTION NOT AUTHORIZED: requested action not permitted for O-category data."

        return AuthorityValidationResult(
            data_element_id=classification.data_element_id,
            category=AkuOkuCategory.O,
            individual_consent_granted=individual_consent,
            collective_authority_granted=collective_granted,
            collective_authority_body=authority_body,
            consent_basis=consent_basis,
            jurisdiction_check=jurisdiction_ok,
            action_authorized=action_ok,
            authority_basis=basis,
            validated_at=_now_iso(),
            passed=passed,
        )

    def _fail_ambiguous(
        self,
        classification: AkuOkuClassificationResult,
    ) -> AuthorityValidationResult:
        """Return a failed validation for AMBIGUOUS classification (stop-default)."""
        basis = (
            f"Data element classified as AMBIGUOUS — cannot proceed. "
            f"Classification basis: {classification.classification_basis}. "
            f"Framework: {AKU_OKU_FRAMEWORK_ORIGIN}"
        )

        return AuthorityValidationResult(
            data_element_id=classification.data_element_id,
            category=AkuOkuCategory.AMBIGUOUS,
            individual_consent_granted=False,
            collective_authority_granted=None,
            collective_authority_body=None,
            authority_basis=basis,
            validated_at=_now_iso(),
            passed=False,
        )
