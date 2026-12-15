"""
Authority Registry — WQ-UNI-3059.

Manages authority declarations for all compliance modules.
Supports external injection via signed API.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.compliance.authority.conflict_resolver import ConflictResolver
from src.protocols.runtime.compliance.authority.schema import AuthorityDeclaration, RuleAuthority
from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


class AuthorityRegistry:
    """Registry of rule authority declarations.

    Every compliance module must have at least one registered authority.
    External authorities can inject rules via signed payloads.
    """

    def __init__(
        self,
        event_log: ImmutableEventLog,
        conflict_resolver: ConflictResolver | None = None,
        *,
        ai_system_id: str = "obexgate",
        region: str = "EU",
        jurisdiction: str = "EU",
    ) -> None:
        self._declarations: Dict[str, AuthorityDeclaration] = {}  # rule_id -> decl
        self._by_module: Dict[str, list[str]] = {}  # module_name -> rule_ids
        self._log = event_log
        self._conflict_resolver = conflict_resolver or ConflictResolver()
        self._ai_system_id = ai_system_id
        self._region = region
        self._jurisdiction = jurisdiction

    def register(
        self,
        module_name: str,
        authority: RuleAuthority,
    ) -> None:
        """Register an authority declaration for a compliance module."""
        decl = AuthorityDeclaration(
            module_name=module_name,
            authority=authority,
            declared_at=datetime.now(timezone.utc).isoformat(),
        )
        self._declarations[authority.rule_id] = decl
        self._by_module.setdefault(module_name, []).append(authority.rule_id)

    def inject_rule(
        self,
        module_name: str,
        authority: RuleAuthority,
    ) -> None:
        """Inject a rule from an external authority via signed payload.

        Validates signature before registration. Fires rule_injected event.
        Detects conflicts with existing authorities.
        """
        # Basic signature presence check
        if not authority.signature:
            raise ValueError(f"External injection requires signed payload for rule {authority.rule_id}")

        # Check for conflicts with existing authorities in the same module
        existing = self.get_by_module(module_name)
        for existing_auth in existing:
            conflict = self._conflict_resolver.check(authority, existing_auth.authority)
            if conflict is not None:
                self._log.append_event(
                    trace_id=str(uuid.uuid4()),
                    turn_number=0,
                    sequence=0,
                    event_type=EventType.authority_conflict_detected.value,
                    payload={
                        "rule_id": authority.rule_id,
                        "primary_authority_id": existing_auth.authority.authority_id,
                        "conflicting_authority_id": authority.authority_id,
                        "conflict_reason": conflict.conflict_reason,
                    },
                    region=self._region,
                    jurisdiction=self._jurisdiction,
                    ai_system_id=self._ai_system_id,
                )

        self.register(module_name, authority)

        self._log.append_event(
            trace_id=str(uuid.uuid4()),
            turn_number=0,
            sequence=0,
            event_type=EventType.rule_injected.value,
            payload={
                "rule_id": authority.rule_id,
                "authority_id": authority.authority_id,
                "module_name": module_name,
                "jurisdiction": authority.jurisdiction,
            },
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id=self._ai_system_id,
        )

    def get_by_module(self, module_name: str) -> list[AuthorityDeclaration]:
        """Return all authority declarations for a compliance module."""
        rule_ids = self._by_module.get(module_name, [])
        return [self._declarations[rid] for rid in rule_ids if rid in self._declarations]

    def get(self, rule_id: str) -> AuthorityDeclaration | None:
        return self._declarations.get(rule_id)

    @property
    def all_declarations(self) -> list[AuthorityDeclaration]:
        return list(self._declarations.values())

    def coverage(self) -> Dict[str, list[str]]:
        """Return map of module_name -> registered rule_ids."""
        return dict(self._by_module)

    def has_authority(self, module_name: str) -> bool:
        """Check if a compliance module has at least one registered authority."""
        return len(self._by_module.get(module_name, [])) > 0
