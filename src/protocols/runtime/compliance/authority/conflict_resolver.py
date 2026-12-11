"""
Conflict Resolver — WQ-UNI-3059.

Detects conflicting rules from different authorities.
When authorities disagree on the same rule scope, the conflict is detected
and the action is held for resolution.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.compliance.authority.schema import AuthorityConflict, RuleAuthority


class ConflictResolver:
    """Detects conflicts between rule authorities.

    Two authorities conflict when they claim overlapping jurisdiction
    over the same rule scope but disagree on the rule definition.
    """

    def check(
        self,
        incoming: RuleAuthority,
        existing: RuleAuthority,
    ) -> Optional[AuthorityConflict]:
        """Check if two authorities conflict on the same rule scope.

        Returns AuthorityConflict if conflict detected, None otherwise.
        """
        # Same authority ID — no conflict
        if incoming.authority_id == existing.authority_id:
            return None

        # Different jurisdictions — potential conflict if rule_id overlaps
        if incoming.rule_id == existing.rule_id and incoming.jurisdiction != existing.jurisdiction:
            return AuthorityConflict(
                rule_id=incoming.rule_id,
                primary_authority=existing,
                conflicting_authority=incoming,
                conflict_reason=f"jurisdiction_overlap: {existing.jurisdiction} vs {incoming.jurisdiction}",
                detected_at=datetime.now(timezone.utc).isoformat(),
            )

        # Same jurisdiction, different rules — no conflict
        if incoming.rule_id != existing.rule_id:
            return None

        return None
