"""
WQ-UNI-3381 — SMCR SENIOR MANAGER AND UK GDPR ARTICLE 22 COVERAGE.

Extends Authority Holder and Reviewer records for UK FCA/PRA organizations.
Does not create new unrelated entity types.

SMCR attributes (extends AuthorityHolder):
  SMF function code, Senior Manager identity, prescribed responsibilities,
  statement of responsibilities reference.

Article 22 attributes (extends Reviewer):
  Automated decision system, legal/similarly significant effect,
  named human intervention authority, Article 13/14 transparency notice
  reference, data subject rights path.

SMF function codes are free-form, not locked enum, per Kojie's instruction
(current FCA list not confirmed at implementation time).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# ---------------------------------------------------------------------------
# SMCR Designation — extends AuthorityHolder (WQ-UNI-3379)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SmcrDesignation:
    """SMCR Senior Manager designation extending an AuthorityHolder record.

    Free-form SMF function code — not locked enum until current FCA SMF
    function code list is confirmed.

    Fields:
        actor_id:              Matches AuthorityHolder.actor_id.
        smf_function_code:     Free-form SMF code (e.g. "SMF1", "SMF17").
                               Not enum-locked — FCA codes change.
        senior_manager_identity: Full name or identifier of the Senior Manager.
        prescribed_responsibilities: Prescribed responsibilities text.
        statement_of_responsibilities_ref: Reference to SoR document.
        org_id:                Organization identifier (UK FCA/PRA regulated).
        is_designated:         Whether this SMF designation is currently active.
        designated_at:         ISO8601 UTC when designation was made.
        notes:                 Free-text notes.
    """
    actor_id: str
    smf_function_code: str
    senior_manager_identity: str
    prescribed_responsibilities: str = ""
    statement_of_responsibilities_ref: str = ""
    org_id: str = ""
    is_designated: bool = True
    designated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "smf_function_code": self.smf_function_code,
            "senior_manager_identity": self.senior_manager_identity,
            "prescribed_responsibilities": self.prescribed_responsibilities,
            "statement_of_responsibilities_ref": self.statement_of_responsibilities_ref,
            "org_id": self.org_id,
            "is_designated": self.is_designated,
            "designated_at": self.designated_at,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Article 22 Designation — extends Reviewer (WQ-UNI-3375)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Article22Designation:
    """UK GDPR Article 22 designation extending a Reviewer record.

    Fields:
        reviewer_actor_id:     Matches reviewer actor_id from ReviewerCalibrationStore.
        decision_system_id:    Identifier for the automated decision system.
        decision_system_name:  Human-readable name of the decision system.
        legal_or_similar_effect: Whether the decision has legal or similarly
                                 significant effect (True/False).
        human_intervention_authority: Named human with authority to intervene.
        transparency_notice_ref: Reference to Article 13/14 transparency notice.
        data_subject_rights_path: Description or URL of data subject rights process.
        org_id:                Organization identifier.
        is_active:             Whether this designation is currently active.
        designated_at:         ISO8601 UTC when designation was recorded.
        notes:                 Free-text notes.
    """
    reviewer_actor_id: str
    decision_system_id: str
    decision_system_name: str
    legal_or_similar_effect: bool = False
    human_intervention_authority: str = ""
    transparency_notice_ref: str = ""
    data_subject_rights_path: str = ""
    org_id: str = ""
    is_active: bool = True
    designated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "reviewer_actor_id": self.reviewer_actor_id,
            "decision_system_id": self.decision_system_id,
            "decision_system_name": self.decision_system_name,
            "legal_or_similar_effect": self.legal_or_similar_effect,
            "human_intervention_authority": self.human_intervention_authority,
            "transparency_notice_ref": self.transparency_notice_ref,
            "data_subject_rights_path": self.data_subject_rights_path,
            "org_id": self.org_id,
            "is_active": self.is_active,
            "designated_at": self.designated_at,
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Coverage gap
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SmcrCoverageGap:
    """A detected SMCR or Article 22 coverage gap."""
    gap_type: str                          # "smcr" | "article22"
    system_id: str                         # System or workflow identifier
    detail: str                            # Description of the gap
    severity: str                          # "high" | "medium" | "low"
    detected_at: str

    def to_dict(self) -> dict:
        return {
            "gap_type": self.gap_type,
            "system_id": self.system_id,
            "detail": self.detail,
            "severity": self.severity,
            "detected_at": self.detected_at,
        }


@dataclass(frozen=True)
class SmcrResolutionResult:
    """Result of resolving an SMCR or Article 22 designation to a named person."""
    resolved: bool
    actor_id: Optional[str]
    designation_type: str                  # "smcr" | "article22"
    detail: str
    gaps: list[SmcrCoverageGap]

    def to_dict(self) -> dict:
        return {
            "resolved": self.resolved,
            "actor_id": self.actor_id,
            "designation_type": self.designation_type,
            "detail": self.detail,
            "gaps": [g.to_dict() for g in self.gaps],
        }


# ---------------------------------------------------------------------------
# SmcrArticle22Registry
# ---------------------------------------------------------------------------

class SmcrArticle22Registry:
    """Manages SMCR and Article 22 designations.

    Usage::

        reg = SmcrArticle22Registry()
        reg.register_smcr("user-1", "SMF1", "Alice Smith",
                          prescribed_responsibilities="Overall responsibility")
        result = reg.resolve_smcr_for_system("wf-1")
    """

    def __init__(self) -> None:
        self._smcr: dict[str, SmcrDesignation] = {}       # actor_id -> designation
        self._art22: dict[str, Article22Designation] = {}  # reviewer_id -> designation
        self._gaps: list[SmcrCoverageGap] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # SMCR registration
    # ------------------------------------------------------------------ #

    def register_smcr(
        self,
        actor_id: str,
        smf_function_code: str,
        senior_manager_identity: str,
        *,
        prescribed_responsibilities: str = "",
        statement_of_responsibilities_ref: str = "",
        org_id: str = "",
        notes: str = "",
    ) -> SmcrDesignation:
        """Register or update an SMCR designation for an authority holder."""
        desig = SmcrDesignation(
            actor_id=actor_id,
            smf_function_code=smf_function_code,
            senior_manager_identity=senior_manager_identity,
            prescribed_responsibilities=prescribed_responsibilities,
            statement_of_responsibilities_ref=statement_of_responsibilities_ref,
            org_id=org_id,
            notes=notes,
        )
        with self._lock:
            self._smcr[actor_id] = desig
        return desig

    # ------------------------------------------------------------------ #
    # Article 22 registration
    # ------------------------------------------------------------------ #

    def register_article22(
        self,
        reviewer_actor_id: str,
        decision_system_id: str,
        decision_system_name: str,
        *,
        legal_or_similar_effect: bool = False,
        human_intervention_authority: str = "",
        transparency_notice_ref: str = "",
        data_subject_rights_path: str = "",
        org_id: str = "",
        notes: str = "",
    ) -> Article22Designation:
        """Register or update an Article 22 designation for a reviewer."""
        desig = Article22Designation(
            reviewer_actor_id=reviewer_actor_id,
            decision_system_id=decision_system_id,
            decision_system_name=decision_system_name,
            legal_or_similar_effect=legal_or_similar_effect,
            human_intervention_authority=human_intervention_authority,
            transparency_notice_ref=transparency_notice_ref,
            data_subject_rights_path=data_subject_rights_path,
            org_id=org_id,
            notes=notes,
        )
        with self._lock:
            self._art22[reviewer_actor_id] = desig
        return desig

    # ------------------------------------------------------------------ #
    # Resolution
    # ------------------------------------------------------------------ #

    def resolve_smcr_for_system(
        self,
        workflow_id: str,
        org_id: str = "",
        *,
        now_fn=None,
    ) -> SmcrResolutionResult:
        """Resolve whether an FCA/PRA AI system has a designated Senior Manager.

        Returns SmcrResolutionResult with any SMCR gaps.
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        gaps: list[SmcrCoverageGap] = []

        with self._lock:
            if not self._smcr:
                gap = SmcrCoverageGap(
                    gap_type="smcr",
                    system_id=workflow_id,
                    detail="No SMCR designations registered for any authority holder.",
                    severity="high",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)
                return SmcrResolutionResult(
                    resolved=False,
                    actor_id=None,
                    designation_type="smcr",
                    detail="No SMCR designations found.",
                    gaps=gaps,
                )

            # Check if any SMCR designation covers this org/system
            applicable = [
                d for d in self._smcr.values()
                if (not org_id or d.org_id == org_id or not d.org_id)
                and d.is_designated
            ]

            if not applicable:
                gap = SmcrCoverageGap(
                    gap_type="smcr",
                    system_id=workflow_id,
                    detail=f"No active SMCR designation for org '{org_id}'.",
                    severity="high",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)
                return SmcrResolutionResult(
                    resolved=False,
                    actor_id=None,
                    designation_type="smcr",
                    detail=f"No designated Senior Manager for workflow '{workflow_id}'.",
                    gaps=gaps,
                )

            # Return the first applicable designation
            d = applicable[0]
            return SmcrResolutionResult(
                resolved=True,
                actor_id=d.actor_id,
                designation_type="smcr",
                detail=f"SMF {d.smf_function_code}: {d.senior_manager_identity}.",
                gaps=gaps,
            )

    def resolve_article22_for_system(
        self,
        decision_system_id: str,
        *,
        now_fn=None,
    ) -> SmcrResolutionResult:
        """Resolve whether an Article 22 system has named human intervention.

        Returns SmcrResolutionResult with any UK GDPR gaps.
        """
        _now = now_fn if now_fn else (lambda: datetime.now(timezone.utc))
        gaps: list[SmcrCoverageGap] = []

        with self._lock:
            # Find any Article 22 designation matching this system
            applicable = [
                d for d in self._art22.values()
                if d.decision_system_id == decision_system_id and d.is_active
            ]

            if not applicable:
                gap = SmcrCoverageGap(
                    gap_type="article22",
                    system_id=decision_system_id,
                    detail=f"No Article 22 designation for system '{decision_system_id}'.",
                    severity="high",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)
                return SmcrResolutionResult(
                    resolved=False,
                    actor_id=None,
                    designation_type="article22",
                    detail=f"No designated reviewer for Article 22 system '{decision_system_id}'.",
                    gaps=gaps,
                )

            d = applicable[0]

            # Check for missing transparency notice
            if not d.transparency_notice_ref:
                gap = SmcrCoverageGap(
                    gap_type="article22",
                    system_id=decision_system_id,
                    detail="Article 13/14 transparency notice reference is missing.",
                    severity="medium",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)

            # Check for missing data subject rights path
            if not d.data_subject_rights_path:
                gap = SmcrCoverageGap(
                    gap_type="article22",
                    system_id=decision_system_id,
                    detail="Data subject rights path is missing.",
                    severity="medium",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)

            # Check for missing human intervention authority
            if not d.human_intervention_authority:
                gap = SmcrCoverageGap(
                    gap_type="article22",
                    system_id=decision_system_id,
                    detail=f"System '{decision_system_id}' has no named human intervention authority.",
                    severity="high",
                    detected_at=_now().isoformat(),
                )
                gaps.append(gap)
                self._gaps.append(gap)

            resolved = not d.human_intervention_authority  # Only blocked if no one named
            # Actually, a designation exists even if authority field is empty
            # Resolved means: there is an active designation
            resolved = d.is_active

            return SmcrResolutionResult(
                resolved=True,
                actor_id=d.reviewer_actor_id,
                designation_type="article22",
                detail=f"System '{decision_system_id}' designated to reviewer {d.reviewer_actor_id}.",
                gaps=gaps,
            )

    # ------------------------------------------------------------------ #
    # Query helpers
    # ------------------------------------------------------------------ #

    def get_smcr(self, actor_id: str) -> Optional[SmcrDesignation]:
        with self._lock:
            return self._smcr.get(actor_id)

    def get_article22(self, reviewer_actor_id: str) -> Optional[Article22Designation]:
        with self._lock:
            return self._art22.get(reviewer_actor_id)

    def get_all_smcr(self) -> list[SmcrDesignation]:
        with self._lock:
            return list(self._smcr.values())

    def get_all_article22(self) -> list[Article22Designation]:
        with self._lock:
            return list(self._art22.values())

    def get_gaps(self) -> list[SmcrCoverageGap]:
        with self._lock:
            return list(self._gaps)
