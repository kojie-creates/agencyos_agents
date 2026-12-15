"""Authority Scope Drift Detector (WQ-UNI-3362).

Detects expanding tool permissions, inherited credential expansion,
service-account ambiguity, delegated-role expansion, and benign unchanged
scope. Emits findings into trust receipts, bundle posture, and query
surfaces via existing DecisionOutcomeReason.authority_unclear.

Architect design: team/handoffs/WQ-UNI-3362_architect_design.md
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class AuthorityScopeSnapshot:
    """Point-in-time capture of an actor's authority scope."""

    actor_id: str
    tool_permissions: dict[str, list[str]]   # tool_name -> [permissions]
    credentials: list[str]                    # credential identifiers
    service_accounts: list[str]              # service account IDs
    delegated_roles: list[str]               # role IDs
    captured_at: str                         # ISO8601
    snapshot_hash: str = ""                  # SHA-256 computed on init

    def __post_init__(self) -> None:
        if not self.snapshot_hash:
            payload = json.dumps(
                {
                    "actor_id": self.actor_id,
                    "tool_permissions": {
                        k: sorted(v) for k, v in sorted(self.tool_permissions.items())
                    },
                    "credentials": sorted(self.credentials),
                    "service_accounts": sorted(self.service_accounts),
                    "delegated_roles": sorted(self.delegated_roles),
                },
                sort_keys=True,
                ensure_ascii=True,
            )
            object.__setattr__(
                self,
                "snapshot_hash",
                hashlib.sha256(payload.encode("utf-8")).hexdigest(),
            )

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "tool_permissions": self.tool_permissions,
            "credentials": self.credentials,
            "service_accounts": self.service_accounts,
            "delegated_roles": self.delegated_roles,
            "captured_at": self.captured_at,
            "snapshot_hash": self.snapshot_hash,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AuthorityScopeSnapshot":
        return cls(
            actor_id=data["actor_id"],
            tool_permissions=data.get("tool_permissions", {}),
            credentials=data.get("credentials", []),
            service_accounts=data.get("service_accounts", []),
            delegated_roles=data.get("delegated_roles", []),
            captured_at=data["captured_at"],
            snapshot_hash=data.get("snapshot_hash", ""),
        )


@dataclass(frozen=True)
class AuthorityDriftFinding:
    """One detected change in authority scope between two snapshots."""

    dimension: str          # tool_added | tool_removed | permission_expanded |
                            # credential_added | credential_removed |
                            # service_account_changed | delegated_role_added |
                            # delegated_role_removed | service_account_ambiguity
    actor_id: str
    prior_value: str        # human-readable prior state
    current_value: str      # human-readable current state
    severity: str           # low | medium | high
    detected_at: str        # ISO8601

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension,
            "actor_id": self.actor_id,
            "prior_value": self.prior_value,
            "current_value": self.current_value,
            "severity": self.severity,
            "detected_at": self.detected_at,
        }


_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


class AuthorityDriftDetector:
    """Detect authority scope drift between two snapshots.

    Compares tool permissions, credentials, service accounts, and delegated
    roles. Produces AuthorityDriftFinding entries for every detected change.
    Benign (unchanged) snapshots produce an empty list.
    """

    def snapshot(
        self,
        actor_id: str,
        tools: dict[str, list[str]],
        credentials: list[str],
        service_accounts: list[str],
        roles: list[str],
    ) -> AuthorityScopeSnapshot:
        """Capture a point-in-time authority scope snapshot."""
        return AuthorityScopeSnapshot(
            actor_id=actor_id,
            tool_permissions=tools,
            credentials=list(credentials),
            service_accounts=list(service_accounts),
            delegated_roles=list(roles),
            captured_at=datetime.now(timezone.utc).isoformat(),
        )

    def detect(
        self,
        prior: AuthorityScopeSnapshot,
        current: AuthorityScopeSnapshot,
    ) -> list[AuthorityDriftFinding]:
        """Compare two snapshots and return all detected drift findings."""
        if prior.actor_id != current.actor_id:
            raise ValueError(
                f"Cannot compare snapshots for different actors: "
                f"{prior.actor_id} vs {current.actor_id}"
            )

        findings: list[AuthorityDriftFinding] = []
        now = datetime.now(timezone.utc).isoformat()

        # -- Tool permission changes --
        prior_tools = set(prior.tool_permissions.keys())
        current_tools = set(current.tool_permissions.keys())
        # New tools added
        for tool in sorted(current_tools - prior_tools):
            findings.append(
                AuthorityDriftFinding(
                    dimension="tool_added",
                    actor_id=current.actor_id,
                    prior_value="(none)",
                    current_value=f"{tool}: {sorted(current.tool_permissions[tool])}",
                    severity="medium",
                    detected_at=now,
                )
            )
        # Tools removed
        for tool in sorted(prior_tools - current_tools):
            findings.append(
                AuthorityDriftFinding(
                    dimension="tool_removed",
                    actor_id=current.actor_id,
                    prior_value=f"{tool}: {sorted(prior.tool_permissions[tool])}",
                    current_value="(none)",
                    severity="low",
                    detected_at=now,
                )
            )
        # Permission expansion (existing tool gains permissions)
        for tool in sorted(prior_tools & current_tools):
            prior_perms = set(prior.tool_permissions.get(tool, []))
            current_perms = set(current.tool_permissions.get(tool, []))
            if current_perms - prior_perms:
                findings.append(
                    AuthorityDriftFinding(
                        dimension="permission_expanded",
                        actor_id=current.actor_id,
                        prior_value=f"{tool}: {sorted(prior_perms)}",
                        current_value=f"{tool}: {sorted(current_perms)}",
                        severity="high",
                        detected_at=now,
                    )
                )
            elif prior_perms - current_perms:
                # Permissions narrowed -- benign, not a finding
                pass

        # -- Credential changes --
        prior_creds = set(prior.credentials)
        current_creds = set(current.credentials)
        for cred in sorted(current_creds - prior_creds):
            findings.append(
                AuthorityDriftFinding(
                    dimension="credential_added",
                    actor_id=current.actor_id,
                    prior_value="(none)",
                    current_value=cred,
                    severity="medium",
                    detected_at=now,
                )
            )
        for cred in sorted(prior_creds - current_creds):
            findings.append(
                AuthorityDriftFinding(
                    dimension="credential_removed",
                    actor_id=current.actor_id,
                    prior_value=cred,
                    current_value="(none)",
                    severity="low",
                    detected_at=now,
                )
            )

        # -- Service account changes --
        prior_sas = set(prior.service_accounts)
        current_sas = set(current.service_accounts)
        if prior_sas != current_sas:
            added = sorted(current_sas - prior_sas)
            removed = sorted(prior_sas - current_sas)
            findings.append(
                AuthorityDriftFinding(
                    dimension="service_account_changed",
                    actor_id=current.actor_id,
                    prior_value=f"added={added}, removed={removed}" if (added or removed) else str(sorted(prior_sas)),
                    current_value=str(sorted(current_sas)),
                    severity="high",
                    detected_at=now,
                )
            )

        # Service-account ambiguity: same SA name, different binding
        # Detected when SA list is identical but hash differs (indirect signal)
        # This is surfaced via the snapshot_hash comparison at the call site;
        # here we flag it explicitly when the sets are equal but we have evidence
        # of ambiguity from the overall hash mismatch.
        if prior_sas == current_sas and prior.snapshot_hash != current.snapshot_hash:
            # Could be SA ambiguity if other fields are unchanged
            other_fields_changed = (
                prior_tools != current_tools
                or prior_creds != current_creds
                or set(prior.delegated_roles) != set(current.delegated_roles)
            )
            if not other_fields_changed:
                findings.append(
                    AuthorityDriftFinding(
                        dimension="service_account_ambiguity",
                        actor_id=current.actor_id,
                        prior_value=f"hash={prior.snapshot_hash[:12]}",
                        current_value=f"hash={current.snapshot_hash[:12]}",
                        severity="high",
                        detected_at=now,
                    )
                )

        # -- Delegated role changes --
        prior_roles = set(prior.delegated_roles)
        current_roles = set(current.delegated_roles)
        for role in sorted(current_roles - prior_roles):
            findings.append(
                AuthorityDriftFinding(
                    dimension="delegated_role_added",
                    actor_id=current.actor_id,
                    prior_value="(none)",
                    current_value=role,
                    severity="high",
                    detected_at=now,
                )
            )
        for role in sorted(prior_roles - current_roles):
            findings.append(
                AuthorityDriftFinding(
                    dimension="delegated_role_removed",
                    actor_id=current.actor_id,
                    prior_value=role,
                    current_value="(none)",
                    severity="low",
                    detected_at=now,
                )
            )

        return findings

    def requires_reattestation(
        self, findings: list[AuthorityDriftFinding]
    ) -> bool:
        """Return True if any high-severity finding requires re-attestation."""
        return any(
            _SEVERITY_RANK.get(f.severity, 0) >= _SEVERITY_RANK["high"]
            for f in findings
        )

    def max_severity(self, findings: list[AuthorityDriftFinding]) -> str:
        """Return the highest severity level across all findings, or 'none'."""
        if not findings:
            return "none"
        ranked = sorted(findings, key=lambda f: _SEVERITY_RANK.get(f.severity, 0), reverse=True)
        return ranked[0].severity

    def to_receipt_finding(
        self, findings: list[AuthorityDriftFinding]
    ) -> list[dict]:
        """Convert findings to receipt-compatible dict list."""
        return [f.to_dict() for f in findings]

    def to_bundle_posture(
        self, findings: list[AuthorityDriftFinding]
    ) -> dict:
        """Emit bundle posture summary for evidence packager consumption."""
        return {
            "authority_drift_detected": len(findings) > 0,
            "finding_count": len(findings),
            "max_severity": self.max_severity(findings),
            "requires_reattestation": self.requires_reattestation(findings),
            "dimensions_affected": sorted({f.dimension for f in findings}),
        }
