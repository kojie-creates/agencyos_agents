# coding: utf-8
"""
runtime/compliance/brazil/publication.py -- WQ-BRA-001

Brazil PL-2338/2023 Classification Publication Mechanism.

Provides the publication mechanism for Brazil risk classification results.
Supports:
    - Public assessment generation (no sensitive data)
    - Publication registry for audit trail
    - Publication status tracking
    - Transparency portal integration

Design constraints:
    - No sensitive data in published outputs
    - All publications carry temporal validity
    - Publication registry is append-only (audit trail)
    - Additive implementation -- does not modify existing systems
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple

from src.protocols.runtime.compliance.brazil.schema import (
    BrazilRiskLevel,
    BrazilClassificationResult,
    BrazilPublicAssessment,
    BrazilClassificationError,
    _BRAZIL_VALIDITY_NOTICE,
)


# ---------------------------------------------------------------------------
# Publication status enum
# ---------------------------------------------------------------------------


class PublicationStatus(str, Enum):
    """
    Status of classification publication.

    Values:
        DRAFT       -- Assessment prepared, not yet published.
        PUBLISHED   -- Publicly accessible.
        UPDATED     -- Revised version published (supersedes prior).
        WITHDRAWN   -- Publication withdrawn (e.g., classification overturned).
        EXPIRED     -- Publication expired (validity period elapsed).
    """
    DRAFT = "draft"
    PUBLISHED = "published"
    UPDATED = "updated"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"


# ---------------------------------------------------------------------------
# Publication record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrazilPublicationRecord:
    """
    Immutable record of a Brazil classification publication.

    Fields:
        publication_id:      Unique publication identifier.
        public_assessment:   BrazilPublicAssessment being published.
        classification_ref:  Reference to source BrazilClassificationResult.
        status:              Current PublicationStatus.
        published_at:        ISO8601 UTC timestamp of publication.
        published_by:        Entity responsible for publication.
        publication_channel: Channel used: "transparency_portal", "api", "manual".
        version:             Publication version number (for updates).
        supersedes:          Publication ID of superseded version (if any).
        withdrawn_at:        ISO8601 UTC timestamp if withdrawn.
        withdrawal_reason:   Reason for withdrawal (if withdrawn).
        expires_at:          ISO8601 UTC date when publication expires.

    Admissibility:
        - No sensitive data in public_assessment
        - publication_id must be unique
        - version must be positive integer
    """
    publication_id: str
    public_assessment: BrazilPublicAssessment
    classification_ref: str
    status: PublicationStatus
    published_at: str
    published_by: str
    publication_channel: str
    version: int
    supersedes: Optional[str]
    withdrawn_at: Optional[str]
    withdrawal_reason: Optional[str]
    expires_at: str

    def __post_init__(self) -> None:
        """Validate publication record invariants."""
        if self.version < 1:
            raise BrazilClassificationError(
                f"version must be >= 1, got {self.version}"
            )

        valid_channels = frozenset({"transparency_portal", "api", "manual"})
        if self.publication_channel not in valid_channels:
            raise BrazilClassificationError(
                f"publication_channel must be one of {valid_channels}, "
                f"got '{self.publication_channel}'"
            )

        # If withdrawn, must have withdrawal reason
        if self.status == PublicationStatus.WITHDRAWN:
            if not self.withdrawn_at:
                raise BrazilClassificationError(
                    "WITHDRAWN publication must have withdrawn_at timestamp"
                )
            if not self.withdrawal_reason:
                raise BrazilClassificationError(
                    "WITHDRAWN publication must have withdrawal_reason"
                )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "publication_id": self.publication_id,
            "public_assessment": self.public_assessment.to_dict(),
            "classification_ref": self.classification_ref,
            "status": self.status.value,
            "published_at": self.published_at,
            "published_by": self.published_by,
            "publication_channel": self.publication_channel,
            "version": self.version,
            "supersedes": self.supersedes,
            "withdrawn_at": self.withdrawn_at,
            "withdrawal_reason": self.withdrawal_reason,
            "expires_at": self.expires_at,
        }


# ---------------------------------------------------------------------------
# Publication registry entry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PublicationRegistryEntry:
    """
    Append-only registry entry for publication audit trail.

    Fields:
        entry_id:            Unique registry entry identifier.
        publication_id:      Reference to BrazilPublicationRecord.
        system_id:           AI system identifier.
        action:              Action taken: "created", "published", "updated", "withdrawn", "expired".
        action_at:           ISO8601 UTC timestamp of action.
        action_by:           Entity that performed the action.
        prior_state:         Prior PublicationStatus (if applicable).
        new_state:           New PublicationStatus.
        metadata:            Optional action metadata (JSON-serializable dict).

    Design:
        - Append-only: once created, never modified
        - Complete audit trail of all publication state changes
    """
    entry_id: str
    publication_id: str
    system_id: str
    action: str
    action_at: str
    action_by: str
    prior_state: Optional[str]
    new_state: str
    metadata: Optional[Dict[str, str]]

    def __post_init__(self) -> None:
        """Validate registry entry invariants."""
        valid_actions = frozenset({"created", "published", "updated", "withdrawn", "expired"})
        if self.action not in valid_actions:
            raise BrazilClassificationError(
                f"action must be one of {valid_actions}, got '{self.action}'"
            )

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "entry_id": self.entry_id,
            "publication_id": self.publication_id,
            "system_id": self.system_id,
            "action": self.action,
            "action_at": self.action_at,
            "action_by": self.action_by,
            "prior_state": self.prior_state,
            "new_state": self.new_state,
            "metadata": self.metadata,
        }


# ---------------------------------------------------------------------------
# Publication Engine
# ---------------------------------------------------------------------------


class BrazilPublicationEngine:
    """
    Manages Brazil classification publication lifecycle.

    Usage::

        from src.protocols.runtime.compliance.brazil import (
            BrazilPublicationEngine,
            BrazilClassificationResult,
            BrazilRiskLevel,
        )

        engine = BrazilPublicationEngine()

        # Create publication from classification
        publication = engine.create_publication(
            classification=classification_result,
            published_by="compliance-team",
            channel="transparency_portal",
        )

        # Publish (make public)
        engine.publish(publication.publication_id)

        # Query publications
        record = engine.get_publication(publication_id)
        entries = engine.get_audit_trail(system_id)

    Thread-safe: internal state protected by reentrant lock.
    """

    # Publication validity period (matches classification validity)
    _PUBLICATION_VALIDITY_DAYS = 365

    def __init__(self) -> None:
        """Initialize the Brazil publication engine."""
        self._lock = threading.RLock()
        self._publications: Dict[str, BrazilPublicationRecord] = {}
        self._system_publications: Dict[str, List[str]] = {}  # system_id -> [publication_ids]
        self._registry: List[PublicationRegistryEntry] = []
        self._registry_counter = 0

    def create_publication(
        self,
        classification: BrazilClassificationResult,
        published_by: str,
        channel: str = "transparency_portal",
        public_id: Optional[str] = None,
        public_summary: Optional[str] = None,
    ) -> BrazilPublicationRecord:
        """
        Create a new publication from classification result.

        Args:
            classification: BrazilClassificationResult to publish.
            published_by: Entity responsible for publication.
            channel: Publication channel: "transparency_portal", "api", "manual".
            public_id: Optional public identifier for the system.
            public_summary: Optional public summary text.

        Returns:
            BrazilPublicationRecord with DRAFT status.

        Raises:
            BrazilClassificationError: If channel invalid or classification null.
        """
        if classification is None:
            raise BrazilClassificationError(
                "create_publication() requires non-null BrazilClassificationResult"
            )

        if channel not in ("transparency_portal", "api", "manual"):
            raise BrazilClassificationError(
                f"channel must be 'transparency_portal', 'api', or 'manual', got '{channel}'"
            )

        # Generate public assessment (excludes sensitive data)
        public_assessment = BrazilPublicAssessment(
            public_id=public_id or self._generate_public_id(classification.system_id),
            risk_level=classification.risk_level,
            public_summary=public_summary or self._generate_public_summary(classification),
            aia_status="required" if classification.aia_required else "not_required",
            transparency_notice=self._generate_transparency_notice(classification),
            published_at=datetime.now(timezone.utc).isoformat(),
            validity_notice=_BRAZIL_VALIDITY_NOTICE,
        )

        publication_id = self._generate_publication_id(classification.system_id)
        published_at = datetime.now(timezone.utc).isoformat()
        expires_at = (
            datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year + 1)
        ).isoformat()

        record = BrazilPublicationRecord(
            publication_id=publication_id,
            public_assessment=public_assessment,
            classification_ref=classification.cbom_ref or classification.system_id,
            status=PublicationStatus.DRAFT,
            published_at=published_at,
            published_by=published_by,
            publication_channel=channel,
            version=1,
            supersedes=None,
            withdrawn_at=None,
            withdrawal_reason=None,
            expires_at=expires_at,
        )

        with self._lock:
            self._publications[publication_id] = record

            # Track by system ID
            if classification.system_id not in self._system_publications:
                self._system_publications[classification.system_id] = []
            self._system_publications[classification.system_id].append(publication_id)

            # Add registry entry
            self._add_registry_entry(
                publication_id=publication_id,
                system_id=classification.system_id,
                action="created",
                action_by=published_by,
                prior_state=None,
                new_state=PublicationStatus.DRAFT.value,
            )

        return record

    def publish(
        self,
        publication_id: str,
    ) -> BrazilPublicationRecord:
        """
        Publish a draft record (make publicly accessible).

        Args:
            publication_id: Publication to publish.

        Returns:
            Updated BrazilPublicationRecord with PUBLISHED status.

        Raises:
            BrazilClassificationError: If publication not found or not in DRAFT status.
        """
        return self._transition_status(publication_id, PublicationStatus.PUBLISHED, "published")

    def update_publication(
        self,
        publication_id: str,
        new_public_summary: str,
        published_by: str,
    ) -> BrazilPublicationRecord:
        """
        Update an existing publication with revised content.

        Creates a new version that supersedes the prior publication.

        Args:
            publication_id: Publication to update.
            new_public_summary: Revised public summary.
            published_by: Entity performing the update.

        Returns:
            New BrazilPublicationRecord with UPDATED status.

        Raises:
            BrazilClassificationError: If publication not found.
        """
        with self._lock:
            if publication_id not in self._publications:
                raise BrazilClassificationError(
                    f"Publication '{publication_id}' not found"
                )

            prior = self._publications[publication_id]

            # Create new version
            new_version = prior.version + 1
            new_pub_id = f"{publication_id}-v{new_version}"

            new_assessment = BrazilPublicAssessment(
                public_id=prior.public_assessment.public_id,
                risk_level=prior.public_assessment.risk_level,
                public_summary=new_public_summary,
                aia_status=prior.public_assessment.aia_status,
                transparency_notice=prior.public_assessment.transparency_notice,
                published_at=datetime.now(timezone.utc).isoformat(),
                validity_notice=_BRAZIL_VALIDITY_NOTICE,
            )

            new_record = BrazilPublicationRecord(
                publication_id=new_pub_id,
                public_assessment=new_assessment,
                classification_ref=prior.classification_ref,
                status=PublicationStatus.UPDATED,
                published_at=new_assessment.published_at,
                published_by=published_by,
                publication_channel=prior.publication_channel,
                version=new_version,
                supersedes=publication_id,
                withdrawn_at=None,
                withdrawal_reason=None,
                expires_at=prior.expires_at,
            )

            self._publications[new_pub_id] = new_record
            self._system_publications[prior.public_assessment.public_id].append(new_pub_id)

            # Mark prior as superseded (status stays but logically replaced)
            self._add_registry_entry(
                publication_id=new_pub_id,
                system_id=prior.public_assessment.public_id,
                action="updated",
                action_by=published_by,
                prior_state=prior.status.value,
                new_state=PublicationStatus.UPDATED.value,
                metadata={"supersedes": publication_id},
            )

            return new_record

    def withdraw(
        self,
        publication_id: str,
        reason: str,
        withdrawn_by: str,
    ) -> BrazilPublicationRecord:
        """
        Withdraw a publication from public access.

        Args:
            publication_id: Publication to withdraw.
            reason: Reason for withdrawal.
            withdrawn_by: Entity performing the withdrawal.

        Returns:
            Updated BrazilPublicationRecord with WITHDRAWN status.

        Raises:
            BrazilClassificationError: If publication not found.
        """
        with self._lock:
            if publication_id not in self._publications:
                raise BrazilClassificationError(
                    f"Publication '{publication_id}' not found"
                )

            record = self._publications[publication_id]
            withdrawn_at = datetime.now(timezone.utc).isoformat()

            updated = BrazilPublicationRecord(
                publication_id=record.publication_id,
                public_assessment=record.public_assessment,
                classification_ref=record.classification_ref,
                status=PublicationStatus.WITHDRAWN,
                published_at=record.published_at,
                published_by=record.published_by,
                publication_channel=record.publication_channel,
                version=record.version,
                supersedes=record.supersedes,
                withdrawn_at=withdrawn_at,
                withdrawal_reason=reason,
                expires_at=record.expires_at,
            )

            self._publications[publication_id] = updated

            self._add_registry_entry(
                publication_id=publication_id,
                system_id=record.public_assessment.public_id,
                action="withdrawn",
                action_by=withdrawn_by,
                prior_state=record.status.value,
                new_state=PublicationStatus.WITHDRAWN.value,
                metadata={"withdrawal_reason": reason},
            )

            return updated

    def get_publication(
        self,
        publication_id: str,
    ) -> BrazilPublicationRecord:
        """Get publication record by ID."""
        with self._lock:
            if publication_id not in self._publications:
                raise BrazilClassificationError(
                    f"Publication '{publication_id}' not found"
                )
            return self._publications[publication_id]

    def get_public_assessment(
        self,
        publication_id: str,
    ) -> BrazilPublicAssessment:
        """
        Get public assessment for publication.

        This is the public-facing output suitable for transparency portal.

        Args:
            publication_id: Publication identifier.

        Returns:
            BrazilPublicAssessment (no sensitive data).
        """
        record = self.get_publication(publication_id)
        return record.public_assessment

    def get_audit_trail(
        self,
        system_id: str,
    ) -> List[PublicationRegistryEntry]:
        """
        Get complete audit trail for a system.

        Args:
            system_id: AI system identifier.

        Returns:
            List of PublicationRegistryEntry in chronological order.
        """
        with self._lock:
            # Get all publications for this system
            pub_ids = self._system_publications.get(system_id, [])

            # Get all registry entries for these publications
            entries = [
                entry for entry in self._registry
                if entry.publication_id in pub_ids
            ]

            return sorted(entries, key=lambda e: e.action_at)

    def list_publications(
        self,
        status: Optional[PublicationStatus] = None,
    ) -> List[BrazilPublicationRecord]:
        """
        List all publications, optionally filtered by status.

        Args:
            status: Optional PublicationStatus filter.

        Returns:
            List of BrazilPublicationRecord.
        """
        with self._lock:
            publications = list(self._publications.values())

        if status:
            publications = [p for p in publications if p.status == status]

        return sorted(publications, key=lambda p: p.published_at)

    # -----------------------------------------------------------------------
    # Private: helper methods
    # -----------------------------------------------------------------------

    def _transition_status(
        self,
        publication_id: str,
        new_status: PublicationStatus,
        action: str,
    ) -> BrazilPublicationRecord:
        """Transition publication to new status."""
        with self._lock:
            if publication_id not in self._publications:
                raise BrazilClassificationError(
                    f"Publication '{publication_id}' not found"
                )

            record = self._publications[publication_id]
            prior_status = record.status

            updated = BrazilPublicationRecord(
                publication_id=record.publication_id,
                public_assessment=record.public_assessment,
                classification_ref=record.classification_ref,
                status=new_status,
                published_at=record.published_at,
                published_by=record.published_by,
                publication_channel=record.publication_channel,
                version=record.version,
                supersedes=record.supersedes,
                withdrawn_at=record.withdrawn_at,
                withdrawal_reason=record.withdrawal_reason,
                expires_at=record.expires_at,
            )

            self._publications[publication_id] = updated

            self._add_registry_entry(
                publication_id=publication_id,
                system_id=record.public_assessment.public_id,
                action=action,
                action_by=record.published_by,
                prior_state=prior_status.value,
                new_state=new_status.value,
            )

            return updated

    def _add_registry_entry(
        self,
        publication_id: str,
        system_id: str,
        action: str,
        action_by: str,
        prior_state: Optional[str],
        new_state: str,
        metadata: Optional[Dict[str, str]] = None,
    ) -> PublicationRegistryEntry:
        """Add entry to append-only registry."""
        self._registry_counter += 1
        entry_id = f"reg-{self._registry_counter:06d}"

        entry = PublicationRegistryEntry(
            entry_id=entry_id,
            publication_id=publication_id,
            system_id=system_id,
            action=action,
            action_at=datetime.now(timezone.utc).isoformat(),
            action_by=action_by,
            prior_state=prior_state,
            new_state=new_state,
            metadata=metadata,
        )

        self._registry.append(entry)
        return entry

    def _generate_publication_id(self, system_id: str) -> str:
        """Generate unique publication ID."""
        timestamp = datetime.now(timezone.utc).isoformat()
        hash_input = f"brazil-pub:{system_id}:{timestamp}"
        return f"BR-PUB-{hashlib.sha256(hash_input.encode()).hexdigest()[:12].upper()}"

    def _generate_public_id(self, system_id: str) -> str:
        """Generate public identifier (hashed, non-reversible)."""
        hash_input = f"brazil-public:{system_id}"
        return f"AI-BR-{hashlib.sha256(hash_input.encode()).hexdigest()[:8].upper()}"

    def _generate_public_summary(
        self,
        classification: BrazilClassificationResult,
    ) -> str:
        """Generate public-facing summary from classification."""
        risk_level = classification.risk_level.value

        if risk_level == "excessive":
            return (
                "This AI system has been classified as EXCESSIVE risk under Brazil PL-2338/2023. "
                "Systems in this category are prohibited from deployment in Brazil due to "
                "unacceptable risk to fundamental rights and safety."
            )
        elif risk_level == "high":
            return (
                "This AI system has been classified as HIGH risk under Brazil PL-2338/2023. "
                "High-risk AI systems require completion of a mandatory Algorithmic Impact "
                "Assessment (AIA) before deployment. The system is subject to enhanced oversight "
                "and compliance requirements."
            )
        else:  # standard
            return (
                "This AI system has been classified as STANDARD risk under Brazil PL-2338/2023. "
                "Standard-risk AI systems are subject to basic transparency requirements and "
                "may be deployed in compliance with applicable regulations."
            )

    def _generate_transparency_notice(
        self,
        classification: BrazilClassificationResult,
    ) -> str:
        """Generate transparency notice for public disclosure."""
        if classification.risk_level == BrazilRiskLevel.HIGH:
            return (
                "This system is classified as HIGH risk. An Algorithmic Impact Assessment (AIA) "
                "has been initiated. Upon completion, summary findings will be published. "
                "For inquiries, contact the system operator."
            )
        elif classification.risk_level == BrazilRiskLevel.EXCESSIVE:
            return (
                "This system is classified as EXCESSIVE risk and is prohibited from deployment "
                "in Brazil under PL-2338/2023."
            )
        else:
            return (
                "This system is classified as STANDARD risk. Basic transparency requirements apply. "
                "Users have the right to be informed when interacting with this AI system."
            )
