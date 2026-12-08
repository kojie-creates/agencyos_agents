"""
OBEXGATE PSSI — DSI Signal Storage and Access Control Schema
WQ-UNI-406 Phase 3 — Deliverables 1, 3, 4

Binding design requirements (from WQ-UNI-404):
  1. Local-only storage — no centralised signal store. DSI signals stored
     within governance instance boundary. No network transmission of raw
     signals outside the instance.
  2. Two-tier retention policy:
       ONLINE:   90 days  (active advisory decisions)
       ARCHIVED: 1 year   (audit trail for governance decisions)
       HARD CAP: 18 months total (delete or anonymise after)
  3. TTL enforcement via DSIRetentionPolicy type (modelled on LogRetentionPolicy).
  4. Three-role access control:
       Governance Operator (system): write capture, read own instance signals only
       Compliance Auditor:            read own instance signals only, no write
       Data Subject:                  read own signals, delete own signals
  5. Audit logging — every read of a DSI signal emits a SECURITY_AUDIT event.
  6. Identifier separation — DSI signals stored separately from direct identifiers
     (pseudo-anonymous enforcement per Art 4(5) GDPR). user_id must not appear
     in the same record as DSI signals without encryption at rest. Linkage
     stored in separate, access-controlled key store.

Schema authority: context/governance/rule_framework_mappings_tsc.json
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any, Optional


# ---------------------------------------------------------------------------
# DSI-specific log type enum
# ---------------------------------------------------------------------------

class DSILogType(str, enum.Enum):
    """
    Enumeration of DSI signal log types subject to retention policy.

    Values:
        DSI_SIGNAL        — Raw DSI signal record (score, factors, latency_ms).
        DSI_ACCESS_LOG    — Audit log of every read of a DSI signal
                            (accessor role, accessor identity, signal ID,
                            timestamp, purpose).
        DSI_LINKAGE       — Encrypted linkage record between DSI signal and
                            user identity (in separate key store; not in signal
                            record itself).
    """
    DSI_SIGNAL = "dsi_signal"
    DSI_ACCESS_LOG = "dsi_access_log"
    DSI_LINKAGE = "dsi_linkage"


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class DSIRetentionTier(str, enum.Enum):
    """
    Storage tier for DSI signal retention.

    Values:
        ONLINE    — Hot storage, immediately queryable (90 days minimum).
        ARCHIVED  — Cold storage, retrievable within defined SLA (1 year after online).
        PURGED    — Logically deleted after retention expiry; audit record retained.
    """
    ONLINE = "online"
    ARCHIVED = "archived"
    PURGED = "purged"


class DSIAccessRole(str, enum.Enum):
    """
    Three-role access control for DSI signal storage.

    Values:
        GOVERNANCE_OPERATOR — System role: write capture, read own instance signals.
                              Cannot access signals from other instances.
        COMPLIANCE_AUDITOR  — Read-only: read own instance signals only, no write.
                              Used for compliance audits and reporting.
        DATA_SUBJECT       — Read own signals, delete own signals.
                              Direct user access for data subject rights (GDPR Art 17).
    """
    GOVERNANCE_OPERATOR = "governance_operator"
    COMPLIANCE_AUDITOR = "compliance_auditor"
    DATA_SUBJECT = "data_subject"


class DSIComplianceFramework(str, enum.Enum):
    """
    Regulatory framework driving DSI signal retention requirements.

    Values:
        GDPR_ARTICLE_5   — GDPR Art. 5(1)(e): storage limitation (18-month hard cap).
        GDPR_ARTICLE_4   — GDPR Art. 4(5): pseudonymisation (identifier separation).
        GDPR_ARTICLE_17  — GDPR Art. 17: right to erasure (data subject deletion).
        INTERNAL_POLICY  — Organisation-defined internal policy.
    """
    GDPR_ARTICLE_5 = "gdpr_article_5"
    GDPR_ARTICLE_4 = "gdpr_article_4"
    GDPR_ARTICLE_17 = "gdpr_article_17"
    INTERNAL_POLICY = "internal_policy"


# ---------------------------------------------------------------------------
# Frozen dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DSIRetentionPeriod:
    """
    Immutable definition of a DSI signal retention period.

    Two-tier retention as specified by WQ-UNI-404:
      ONLINE:   90 days  (active advisory decisions)
      ARCHIVED: 1 year   (audit trail for governance decisions)

    Fields:
        duration_days:    Retention duration in days.
        tier:             DSIRetentionTier (ONLINE, ARCHIVED, or PURGED).
        description:       Human-readable description of this retention period.
    """
    duration_days: int
    tier: DSIRetentionTier
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "duration_days": self.duration_days,
            "tier": self.tier.value,
            "description": self.description,
        }


@dataclass(frozen=True)
class DSIRetentionPolicy:
    """
    Immutable retention policy for DSI signal storage.

    Implements the two-tier retention policy from WQ-UNI-404:
      - Online: 90 days (active advisory decisions)
      - Archived: 1 year after online expiry (audit trail)
      - Hard cap: 18 months total (delete or anonymise after)

    Fields:
        policy_id:          Unique identifier for this policy (e.g., "dsi-signal-default").
        log_type:           DSILogType this policy governs.
        online_retention:   DSIRetentionPeriod for online (hot) storage.
        archived_retention: DSIRetentionPeriod for archived (cold) storage.
        hard_cap_days:      Maximum retention in days (18 months = 548 days).
        compliance_framework: ComplianceFramework driving this policy.
        notes:              Optional implementation notes or exceptions.
    """
    policy_id: str
    log_type: DSILogType
    online_retention: DSIRetentionPeriod
    archived_retention: DSIRetentionPeriod
    hard_cap_days: int  # 548 days = 18 months
    compliance_framework: DSIComplianceFramework
    notes: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "log_type": self.log_type.value,
            "online_retention": self.online_retention.to_dict(),
            "archived_retention": self.archived_retention.to_dict(),
            "hard_cap_days": self.hard_cap_days,
            "compliance_framework": self.compliance_framework.value,
            "notes": self.notes,
        }

    @classmethod
    def default_policy(cls) -> DSIRetentionPolicy:
        """
        Return the default DSI retention policy per WQ-UNI-404:
          ONLINE:   90 days
          ARCHIVED: 1 year (365 days) after online expiry
          HARD CAP: 18 months (548 days) total
        """
        return cls(
            policy_id="dsi-signal-default",
            log_type=DSILogType.DSI_SIGNAL,
            online_retention=DSIRetentionPeriod(
                duration_days=90,
                tier=DSIRetentionTier.ONLINE,
                description="DSI online retention: 90 days (active advisory decisions)",
            ),
            archived_retention=DSIRetentionPeriod(
                duration_days=365,
                tier=DSIRetentionTier.ARCHIVED,
                description="DSI archived retention: 1 year after online (audit trail)",
            ),
            hard_cap_days=548,  # 18 months
            compliance_framework=DSIComplianceFramework.GDPR_ARTICLE_5,
            notes="18-month hard cap per GDPR Art. 5(1)(e) storage limitation",
        )


@dataclass(frozen=True)
class DSISignalRecord:
    """
    Immutable DSI signal record stored in the immutable event log.

    Stored WITHOUT direct identifiers — user_id must NOT appear in the same
    record as DSI signals (pseudo-anonymous enforcement per Art 4(5) GDPR).
    Linkage between DSI signal and user identity is stored in the separate
    key store (DSI_KEY_STORE), not in this record.

    Fields:
        signal_id:      Unique identifier for this DSI signal.
        instance_id:    Governance instance this signal belongs to (local-only enforcement).
        score:          DSI scalar in [0.0, 1.0].
        factors:        Tuple of signal names that contributed to the score.
        latency_ms:     Raw hesitation latency in ms.
        captured_at:    ISO8601 UTC timestamp when signal was captured.
        weights_used:   Snapshot of DSI weights used for derivation.
        trace_id:       Trace this signal is associated with (for audit linkage).
        turn_number:    Turn number in the causal trace.
    """
    signal_id: str
    instance_id: str
    score: float
    factors: tuple[str, ...]
    latency_ms: int
    captured_at: str
    weights_used: dict[str, Any]
    trace_id: str
    turn_number: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_id": self.signal_id,
            "instance_id": self.instance_id,
            "score": self.score,
            "factors": list(self.factors),
            "latency_ms": self.latency_ms,
            "captured_at": self.captured_at,
            "weights_used": self.weights_used,
            "trace_id": self.trace_id,
            "turn_number": self.turn_number,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSISignalRecord:
        """Validated constructor from dict."""
        required = ["signal_id", "instance_id", "score", "factors", "latency_ms",
                    "captured_at", "weights_used", "trace_id", "turn_number"]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"DSISignalRecord.from_dict: missing required fields: {missing}")
        return cls(
            signal_id=str(data["signal_id"]),
            instance_id=str(data["instance_id"]),
            score=float(data["score"]),
            factors=tuple(str(f) for f in data["factors"]),
            latency_ms=int(data["latency_ms"]),
            captured_at=str(data["captured_at"]),
            weights_used=dict(data["weights_used"]),
            trace_id=str(data["trace_id"]),
            turn_number=int(data["turn_number"]),
        )


@dataclass(frozen=True)
class DSIAccessAuditEntry:
    """
    Immutable audit log entry for every read (or delete) of a DSI signal.

    Emitted as a SECURITY_AUDIT event to the immutable event log.
    Contains no direct identifiers — accessor_identity is a role-bound
    pseudonym, not a user_id.

    Fields:
        access_id:          Unique identifier for this audit entry.
        signal_id:          DSI signal ID that was accessed.
        accessor_role:      DSIAccessRole of the accessor.
        accessor_identity:  Role-bound pseudonym (e.g., "auditor_001"); not user_id.
        instance_id:        Governance instance (accessor can only access own instance).
        access_purpose:     Stated purpose of the access (e.g., "compliance_audit").
        accessed_at:        ISO8601 UTC timestamp of the access.
        access_type:        "read" or "delete".
    """
    access_id: str
    signal_id: str
    accessor_role: DSIAccessRole
    accessor_identity: str
    instance_id: str
    access_purpose: str
    accessed_at: str
    access_type: str  # "read" or "delete"

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_id": self.access_id,
            "signal_id": self.signal_id,
            "accessor_role": self.accessor_role.value,
            "accessor_identity": self.accessor_identity,
            "instance_id": self.instance_id,
            "access_purpose": self.access_purpose,
            "accessed_at": self.accessed_at,
            "access_type": self.access_type,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSIAccessAuditEntry:
        """Validated constructor from dict."""
        required = ["access_id", "signal_id", "accessor_role", "accessor_identity",
                    "instance_id", "access_purpose", "accessed_at", "access_type"]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"DSIAccessAuditEntry.from_dict: missing required fields: {missing}")
        return cls(
            access_id=str(data["access_id"]),
            signal_id=str(data["signal_id"]),
            accessor_role=DSIAccessRole(data["accessor_role"]),
            accessor_identity=str(data["accessor_identity"]),
            instance_id=str(data["instance_id"]),
            access_purpose=str(data["access_purpose"]),
            accessed_at=str(data["accessed_at"]),
            access_type=str(data["access_type"]),
        )


@dataclass(frozen=True)
class DSIKeyStoreLinkage:
    """
    Linkage record between a DSI signal and its user identity.

    Stored in the separate key store (NOT in the signal record) to enforce
    pseudo-anonymous storage per Art 4(5) GDPR. The signal record contains
    only the instance_id and signal_id — not the user_id. The key store
    provides the binding between signal and identity, accessible only to
    GOVERNANCE_OPERATOR role.

    Fields:
        linkage_id:     Unique identifier for this linkage record.
        signal_id:      DSI signal ID (no user_id in same record as DSI signal).
        instance_id:    Governance instance this linkage belongs to.
        encrypted_user_binding: Encrypted binding to user identity (opaque blob).
        created_at:     ISO8601 UTC timestamp when linkage was created.
        purpose:        Purpose of the linkage (e.g., "data_subject_rights").
    """
    linkage_id: str
    signal_id: str
    instance_id: str
    encrypted_user_binding: str  # opaque encrypted blob
    created_at: str
    purpose: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "linkage_id": self.linkage_id,
            "signal_id": self.signal_id,
            "instance_id": self.instance_id,
            "encrypted_user_binding": self.encrypted_user_binding,
            "created_at": self.created_at,
            "purpose": self.purpose,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DSIKeyStoreLinkage:
        """Validated constructor from dict."""
        required = ["linkage_id", "signal_id", "instance_id", "encrypted_user_binding",
                    "created_at", "purpose"]
        missing = [k for k in required if k not in data]
        if missing:
            raise ValueError(f"DSIKeyStoreLinkage.from_dict: missing required fields: {missing}")
        return cls(
            linkage_id=str(data["linkage_id"]),
            signal_id=str(data["signal_id"]),
            instance_id=str(data["instance_id"]),
            encrypted_user_binding=str(data["encrypted_user_binding"]),
            created_at=str(data["created_at"]),
            purpose=str(data["purpose"]),
        )