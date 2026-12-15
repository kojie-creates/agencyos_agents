"""
AkuOkuClassifierEngine — WQ-UNI-3087.

Classifies data elements under the Aku/Oku framework at ingest time,
before any OBEXGATE gate evaluation. Supports split-handling detection
for mixed-content elements (e.g., face photo containing moko kauae).

Stop-default: when confidence is below CLASSIFICATION_CONFIDENCE_THRESHOLD,
the classifier returns AMBIGUOUS and the action is halted.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from src.protocols.runtime.compliance.aku_oku.schema import (
    AkuOkuCategory,
    AkuOkuClassificationResult,
    SplitHandlingDirective,
    ConsentBasis,
    Jurisdiction,
    PermittedAction,
    FieldLevelContract,
    CLASSIFICATION_CONFIDENCE_THRESHOLD,
    DEFAULT_CLASSIFICATION_RULES,
)


# ---------------------------------------------------------------------------
# Element type patterns for split-handling detection
# ---------------------------------------------------------------------------

#: Element types known to potentially contain O-category content inside
#: an otherwise A-category element. Maps element_type -> list of O-content
#: detection keywords or patterns.
_SPLIT_HANDLING_PATTERNS: dict[str, list[str]] = {
    "face_photo": [
        "moko_kauae",
        "moko",
        "ta_moko",
        "traditional_facial_marking",
    ],
    "clinical_note": [
        "iwi",
        "whakapapa",
        "hapu",
        "moko",
        "cultural",
        "tikanga",
    ],
    "intake_form": [
        "iwi_affiliation",
        "whakapapa",
        "ethnicity",
        "cultural_identity",
    ],
}


def _now_iso() -> str:
    """Return current UTC timestamp as ISO8601 string."""
    return datetime.now(timezone.utc).isoformat()


class AkuOkuClassifierEngine:
    """Classifies data elements under the Aku/Oku framework.

    Responsibilities:
    - Classify individual data elements into A/O/AMBIGUOUS.
    - Detect split-handling cases (e.g., face photo containing moko kauae).
    - Produce SplitHandlingDirective when split handling is required.
    - Default to AMBIGUOUS/stop when classification is uncertain.

    The classifier operates at data ingest time, before any OBEXGATE gate
    evaluation. It is designed to be called from within the UCL-013 Authority
    Legitimacy Gate pipeline.

    Attributes:
        classification_rules: Mapping of element_type -> (category, needs_split, notes).
            Defaults to DEFAULT_CLASSIFICATION_RULES if not provided.
        confidence_threshold: Minimum confidence for definitive classification.
            Defaults to CLASSIFICATION_CONFIDENCE_THRESHOLD.
    """

    def __init__(
        self,
        classification_rules: Optional[dict[str, tuple[AkuOkuCategory, bool, str]]] = None,
        confidence_threshold: float = CLASSIFICATION_CONFIDENCE_THRESHOLD,
    ) -> None:
        """Initialize the classifier engine.

        Args:
            classification_rules: Optional custom rules overriding defaults.
            confidence_threshold: Minimum confidence for definitive classification.
        """
        self._rules: dict[str, tuple[AkuOkuCategory, bool, str]] = (
            classification_rules if classification_rules is not None
            else dict(DEFAULT_CLASSIFICATION_RULES)
        )
        self._confidence_threshold = confidence_threshold

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def classify_element(
        self,
        element_type: str,
        metadata: Optional[dict[str, Any]] = None,
        element_id: Optional[str] = None,
    ) -> AkuOkuClassificationResult:
        """Classify a single data element.

        Args:
            element_type: Type descriptor (e.g., "face_photo", "clinical_note").
            metadata: Optional element metadata for classification decisions.
                May include keys like 'field_values', 'content_keywords', etc.
            element_id: Optional unique identifier. Generated if not provided.

        Returns:
            AkuOkuClassificationResult with primary and any secondary categories.

        Raises:
            ValueError: If element_type is unknown and no fallback is possible.
        """
        if not element_type or not element_type.strip():
            raise ValueError("element_type is required and must be non-empty")

        metadata = metadata or {}
        data_element_id = element_id or _generate_element_id(element_type)

        # Step 1: Look up the rule for this element type
        if element_type not in self._rules:
            return self._ambiguous_result(
                data_element_id=data_element_id,
                basis=f"Unknown element type '{element_type}' — cannot classify",
                metadata=metadata,
            )

        default_category, requires_split, notes = self._rules[element_type]

        # Step 2a: EXCLUDED category — immediate return, no confidence check.
        # Data explicitly excluded by InDA authority is always a hard-stop.
        if default_category == AkuOkuCategory.EXCLUDED:
            return AkuOkuClassificationResult(
                data_element_id=data_element_id,
                primary_category=AkuOkuCategory.EXCLUDED,
                secondary_categories=(),
                confidence=1.0,
                classification_basis=notes or "Excluded from AI processing by InDA authority",
                requires_split_handling=False,
                requires_collective_authority=False,
                field_contract=self._build_field_contract(metadata),
                classified_at=_now_iso(),
            )

        # Step 2b: Build field-level contract from metadata if provided
        field_contract = self._build_field_contract(metadata)

        # Step 3: Determine confidence based on metadata completeness
        confidence = self._compute_confidence(element_type, metadata, default_category)

        # Step 4: If confidence below threshold, return AMBIGUOUS (stop-default)
        if confidence < self._confidence_threshold:
            return self._ambiguous_result(
                data_element_id=data_element_id,
                basis=(
                    f"Classification confidence ({confidence:.2f}) below threshold "
                    f"({self._confidence_threshold}) for element type '{element_type}'"
                ),
                metadata=metadata,
            )

        # Step 4: Detect split handling
        secondary_categories: list[AkuOkuCategory] = []
        requires_split_handling = False
        effective_category = default_category

        if requires_split and default_category in (AkuOkuCategory.A, AkuOkuCategory.AMBIGUOUS):
            detected_o = self._detect_o_content(element_type, metadata)
            if detected_o:
                secondary_categories.append(AkuOkuCategory.O)
                requires_split_handling = True
                # AMBIGUOUS types with detected O-content promote to O-category
                # since O-category content is definitively present.
                if effective_category == AkuOkuCategory.AMBIGUOUS:
                    effective_category = AkuOkuCategory.O

        requires_collective = (
            effective_category == AkuOkuCategory.O
            or any(c == AkuOkuCategory.O for c in secondary_categories)
        )

        classification_basis = notes if notes else f"Classified as {effective_category.value}"
        if requires_split_handling:
            classification_basis += " — split handling required (O-category content detected)"
        if effective_category != default_category:
            classification_basis += (
                f" (promoted from {default_category.value} due to detected "
                f"O-category content)"
            )

        return AkuOkuClassificationResult(
            data_element_id=data_element_id,
            primary_category=effective_category,
            secondary_categories=tuple(secondary_categories),
            confidence=confidence,
            classification_basis=classification_basis,
            requires_split_handling=requires_split_handling,
            requires_collective_authority=requires_collective,
            field_contract=field_contract,
            classified_at=_now_iso(),
        )

    def classify_batch(
        self,
        elements: list[tuple[str, Optional[dict[str, Any]]]],
    ) -> list[AkuOkuClassificationResult]:
        """Classify multiple data elements.

        Args:
            elements: List of (element_type, metadata) tuples.

        Returns:
            List of AkuOkuClassificationResult, one per element.
        """
        results: list[AkuOkuClassificationResult] = []
        for idx, (element_type, metadata) in enumerate(elements):
            element_id = f"batch_{idx}_{element_type}"
            result = self.classify_element(element_type, metadata, element_id=element_id)
            results.append(result)
        return results

    def detect_split_handling(
        self,
        result: AkuOkuClassificationResult,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Optional[SplitHandlingDirective]:
        """Detect and produce split-handling directive for mixed-content elements.

        Args:
            result: Classification result to evaluate.
            metadata: Optional metadata describing element content split.

        Returns:
            SplitHandlingDirective if split handling needed, None otherwise.
        """
        if not result.requires_split_handling:
            return None

        a_desc = f"A-category content (primary: {result.primary_category.value})"
        o_desc = "O-category content detected"
        restrictions: list[str] = [
            "not_indexed",
            "not_enrolled",
            "not_extracted_as_biometric",
        ]

        # If metadata contains specific O-content descriptions, use them
        metadata = metadata or {}
        if "o_content_description" in metadata:
            o_desc = str(metadata["o_content_description"])
        if "a_content_description" in metadata:
            a_desc = str(metadata["a_content_description"])
        if "o_restrictions" in metadata and isinstance(metadata["o_restrictions"], list):
            restrictions = [str(r) for r in metadata["o_restrictions"]]

        return SplitHandlingDirective(
            data_element_id=result.data_element_id,
            a_content_description=a_desc,
            o_content_description=o_desc,
            o_restrictions=tuple(restrictions),
            directive_issued_at=_now_iso(),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_field_contract(
        self,
        metadata: dict[str, Any],
    ) -> Optional[FieldLevelContract]:
        """Build a FieldLevelContract from metadata if InDA field classification keys present.

        Looks for consent_basis, jurisdiction, permitted_actions, retention_rule,
        and review_trigger keys in metadata — the InDA guardrail framework v0.5
        field-level contract schema.

        Returns None if no contract-relevant metadata keys found, so existing
        callers without contracts are unaffected.
        """
        contract_keys = {"consent_basis", "jurisdiction", "permitted_actions"}
        if not any(k in metadata for k in contract_keys):
            return None

        consent_basis = ConsentBasis.INDIVIDUAL
        if "consent_basis" in metadata:
            raw = metadata["consent_basis"]
            if isinstance(raw, ConsentBasis):
                consent_basis = raw
            else:
                try:
                    consent_basis = ConsentBasis(str(raw))
                except ValueError:
                    pass

        jurisdiction = Jurisdiction.NZ_RESIDENT_ONLY
        if "jurisdiction" in metadata:
            raw_j = metadata["jurisdiction"]
            if isinstance(raw_j, Jurisdiction):
                jurisdiction = raw_j
            else:
                try:
                    jurisdiction = Jurisdiction(str(raw_j))
                except ValueError:
                    pass

        permitted: list[PermittedAction] = []
        if "permitted_actions" in metadata:
            raw_actions = metadata["permitted_actions"]
            if isinstance(raw_actions, list):
                for a in raw_actions:
                    if isinstance(a, PermittedAction):
                        permitted.append(a)
                    else:
                        try:
                            permitted.append(PermittedAction(str(a)))
                        except ValueError:
                            pass

        retention_rule = str(metadata.get("retention_rule", ""))
        review_trigger = str(metadata.get("review_trigger", ""))

        return FieldLevelContract(
            consent_basis=consent_basis,
            permitted_actions=tuple(permitted),
            jurisdiction=jurisdiction,
            retention_rule=retention_rule,
            review_trigger=review_trigger,
        )

    def _compute_confidence(
        self,
        element_type: str,
        metadata: dict[str, Any],
        default_category: AkuOkuCategory,
    ) -> float:
        """Compute classification confidence from metadata completeness.

        Returns confidence in 0.0–1.0 range.
        """
        if default_category == AkuOkuCategory.AMBIGUOUS:
            # AMBIGUOUS types need explicit metadata to classify
            if not metadata:
                return 0.0
            # Higher confidence if metadata contains category hints
            hints_present = 0
            for key in ("category_hint", "content_analysis", "field_classification"):
                if key in metadata and metadata[key]:
                    hints_present += 1
            return min(0.3 + hints_present * 0.25, 0.95)

        if default_category in (AkuOkuCategory.A, AkuOkuCategory.O):
            # Definitive types with minimal metadata get high confidence
            base = 0.85
            # Boost from relevant metadata
            boost = 0.0
            if metadata:
                if "source" in metadata:
                    boost += 0.05
                if "verified" in metadata and metadata["verified"]:
                    boost += 0.05
                if "consent_status" in metadata and metadata["consent_status"]:
                    boost += 0.05
            return min(base + boost, 1.0)

        return 0.0

    def _detect_o_content(
        self,
        element_type: str,
        metadata: dict[str, Any],
    ) -> bool:
        """Detect O-category content within a mixed-content element.

        Checks metadata for keywords or flags indicating O-category content.
        """
        # Check metadata for explicit O-category flags
        if "has_o_content" in metadata:
            return bool(metadata["has_o_content"])

        # Check content_keywords for O-category pattern matches
        keywords = metadata.get("content_keywords", [])
        if isinstance(keywords, list):
            patterns = _SPLIT_HANDLING_PATTERNS.get(element_type, [])
            for kw in keywords:
                kw_lower = str(kw).lower()
                for pattern in patterns:
                    if pattern in kw_lower:
                        return True

        # Check field_classification for O-category fields
        field_classification = metadata.get("field_classification", {})
        if isinstance(field_classification, dict):
            for field_category in field_classification.values():
                if str(field_category).lower() in ("o", "o-category"):
                    return True

        return False

    def _ambiguous_result(
        self,
        data_element_id: str,
        basis: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> AkuOkuClassificationResult:
        """Produce an AMBIGUOUS classification result (stop-default)."""
        metadata = metadata or {}
        return AkuOkuClassificationResult(
            data_element_id=data_element_id,
            primary_category=AkuOkuCategory.AMBIGUOUS,
            secondary_categories=(),
            confidence=0.0,
            classification_basis=basis,
            requires_split_handling=False,
            requires_collective_authority=False,
            field_contract=self._build_field_contract(metadata),
            classified_at=_now_iso(),
        )


def _generate_element_id(element_type: str) -> str:
    """Generate a unique element ID for a classified data element."""
    from uuid import uuid4
    return f"{element_type}_{uuid4().hex[:12]}"
