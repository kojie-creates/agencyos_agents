"""L2 Semantic Binding Gate orchestrator for WQ-UNI-3063.

Validates that state representation has unambiguous interpretation
before L3 policy (EVF) applies. Runs after L1 substrate integrity
confirms data fidelity, before field-ID mapping resolves field labels.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.semantic.consistency import CrossFieldConsistencyChecker
from src.protocols.runtime.semantic.semantic_register import (
    SemanticRegister,
    SemanticRegisterEntry,
    SemanticRegisterStore,
)
from src.protocols.runtime.semantic.types import SemanticTypeRegistry

# Reuse gate verdict from L1
from src.protocols.runtime.substrate.schema import GateVerdict, StageResult

# Rejection log for semantic failures
from src.protocols.runtime.semantic.rejection_log import SemanticRejectionLog


@dataclass(frozen=True)
class SemanticBindingResult:
    """Output from the L2 Semantic Binding Gate."""

    verdict: GateVerdict
    stage_results: tuple[StageResult, ...]
    blocked_at: str | None
    evaluated_at: str
    manifest_hash: str
    binding_token: str | None = None
    semantic_register: SemanticRegister | None = None


@dataclass(frozen=True)
class SemanticGateConfig:
    """Configuration for the semantic binding gate.

    Attributes
    ----------
    block_on_low_confidence:
        If True, MR checks BLOCK on 'low' confidence. Default True for production.
    max_semantic_depth:
        Maximum recursion depth for semantic type resolution.
    require_register:
        If True, semantic register must be present (multi-agent mode).
    """
    block_on_low_confidence: bool = True
    max_semantic_depth: int = 3
    require_register: bool = False


class SemanticBindingGate:
    """L2 Semantic Binding Gate.

    Runs three check stages in order:
    1. Semantic Type Verification (ST-001 through ST-004)
    2. Cross-Field Consistency (CF-001 through CF-003)
    3. Multi-Agent Semantic Register (MR-001 through MR-004)

    Requires L1 integrity_token to be valid (proof that L1 passed).
    """

    def __init__(
        self,
        config: SemanticGateConfig | None = None,
        type_registry: SemanticTypeRegistry | None = None,
        consistency_checker: CrossFieldConsistencyChecker | None = None,
        register_store: SemanticRegisterStore | None = None,
        rejection_log: SemanticRejectionLog | None = None,
    ) -> None:
        self._config = config or SemanticGateConfig()
        self._type_registry = type_registry or SemanticTypeRegistry()
        self._consistency = consistency_checker or CrossFieldConsistencyChecker()
        self._store = register_store or SemanticRegisterStore()
        self._rejection_log = rejection_log

    def evaluate(
        self,
        payload: dict[str, Any],
        manifest_hash: str,
        integrity_token: str | None,
        field_semantic_types: dict[str, str] | None = None,
        semantic_register: SemanticRegister | None = None,
        domain_fields: dict[str, tuple[str, ...]] | None = None,
        dependency_map: dict[str, list[str]] | None = None,
        temporal_fields: dict[str, tuple[str, ...]] | None = None,
    ) -> SemanticBindingResult:
        """Run all L2 checks.

        Parameters
        ----------
        payload: The raw data payload.
        manifest_hash: Hash from L1 integrity check.
        integrity_token: L1 integrity token. Must be present (proof L1 passed).
        field_semantic_types: field_id -> semantic_type_name mapping.
        semantic_register: Optional register for multi-agent checks.
        domain_fields: domain_name -> field_ids for CF-001.
        dependency_map: field -> [dependent fields] for CF-002.
        temporal_fields: sequence_name -> ordered field list for CF-003.

        Returns SemanticBindingResult with verdict and optional binding_token.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()
        stage_results: list[StageResult] = []

        if integrity_token is None:
            # L1 gate did not pass — cannot run semantic binding
            stage_results.append(StageResult(
                stage="semantic_prerequisite",
                passed=False,
                detail="No integrity_token provided — L1 gate must pass first",
                context={"check": "L1_PREREQ"},
            ))
            return SemanticBindingResult(
                verdict=GateVerdict.BLOCK,
                stage_results=tuple(stage_results),
                blocked_at="semantic_prerequisite",
                evaluated_at=evaluated_at,
                manifest_hash=manifest_hash,
            )

        # Stage 1: Semantic Type Verification (ST)
        st_result = self._check_semantic_types(payload, field_semantic_types)
        stage_results.append(st_result)
        if not st_result.passed and st_result.context.get("check", "").startswith("ST-"):
            return self._finalize(
                GateVerdict.BLOCK, tuple(stage_results), "semantic_types",
                evaluated_at, manifest_hash,
            )

        # Stage 2: Cross-Field Consistency (CF)
        cf_passed, cf_issues = self._consistency.check_all(
            payload,
            self._type_registry,
            domain_fields=domain_fields,
            dependency_map=dependency_map,
            temporal_fields=temporal_fields,
        )
        cf_detail = "All cross-field consistency checks passed"
        if not cf_passed:
            cf_detail = "; ".join(cf_issues[:5])

        cf_verdict = GateVerdict.PASS if cf_passed else GateVerdict.FLAG
        stage_results.append(StageResult(
            stage="cross_field_consistency",
            passed=cf_passed,
            detail=cf_detail,
            context={"checks": "CF-001/002/003", "issue_count": len(cf_issues)},
        ))

        if not cf_passed:
            stage_results[-1] = StageResult(
                stage="cross_field_consistency",
                passed=cf_passed,
                detail=cf_detail,
                context={"checks": "CF-001/002/003", "issues": cf_issues},
            )

        # Stage 3: Multi-Agent Semantic Register (MR)
        mr_result = self._check_semantic_register(payload, semantic_register)
        stage_results.append(mr_result)

        if not mr_result.passed:
            return self._finalize(
                GateVerdict.BLOCK if self._config.block_on_low_confidence else GateVerdict.FLAG,
                tuple(stage_results), "semantic_register",
                evaluated_at, manifest_hash,
            )

        # Determine final verdict
        all_passed = all(sr.passed for sr in stage_results)
        verdict = GateVerdict.PASS if all_passed else GateVerdict.FLAG
        return self._finalize(
            verdict, tuple(stage_results), None,
            evaluated_at, manifest_hash,
        )

    def _check_semantic_types(
        self,
        payload: dict[str, Any],
        field_semantic_types: dict[str, str] | None,
    ) -> StageResult:
        """ST-001 through ST-004: Semantic type verification."""
        if not field_semantic_types:
            return StageResult(
                stage="semantic_types",
                passed=True,
                detail="No semantic type map — type checks skipped",
                context={"check": "ST-ALL", "result": "skipped"},
            )

        issues: list[str] = []

        for field_id, type_name in field_semantic_types.items():
            st = self._type_registry.get(type_name)
            if st is None:
                issues.append(
                    f"ST-001: Field '{field_id}' references unknown semantic "
                    f"type '{type_name}'"
                )
                continue

            if field_id not in payload:
                continue

            value = payload[field_id]

            # ST-002: value type conformance
            err = st.validate(value)
            if err:
                issues.append(f"ST-002: Field '{field_id}': {err}")
                continue

            # ST-004: unit dimension match for numeric types
            if st.unit and isinstance(value, str):
                # Check if value implies different units
                if st.unit.startswith("currency_") and not value.startswith(("$", "€", "£")):
                    issues.append(
                        f"ST-004: Field '{field_id}' declared as {st.unit} "
                        f"but value '{value}' has no currency prefix"
                    )

        # ST-003: enumeration bounds (handled inside SemanticType.validate)

        if issues:
            return StageResult(
                stage="semantic_types",
                passed=False,
                detail=issues[0],
                context={"check": issues[0].split(":")[0], "issues": issues},
            )

        return StageResult(
            stage="semantic_types",
            passed=True,
            detail="All semantic type checks passed",
            context={"check": "ST-ALL", "fields_checked": len(field_semantic_types)},
        )

    def _check_semantic_register(
        self,
        payload: dict[str, Any],
        semantic_register: SemanticRegister | None,
    ) -> StageResult:
        """MR-001 through MR-004: Multi-agent semantic register checks."""
        if semantic_register is None:
            if self._config.require_register:
                return StageResult(
                    stage="semantic_register",
                    passed=False,
                    detail="MR-001: No semantic register provided but require_register=True",
                    context={"check": "MR-001", "result": "missing"},
                )
            return StageResult(
                stage="semantic_register",
                passed=True,
                detail="Single-agent mode — semantic register checks skipped",
                context={"check": "MR-ALL", "result": "skipped_single_agent"},
            )

        issues: list[str] = []

        # MR-001: entries present
        if not semantic_register.entries:
            issues.append("MR-001: Semantic register has no entries")

        # MR-002: interpretation convergence
        for conflict in semantic_register.conflicts:
            issues.append(
                f"MR-002: Interpretation divergence on field "
                f"'{conflict.field_id}' between agents "
                f"{', '.join(conflict.agent_ids)}"
            )

        # MR-003: handoff integrity — receiving agent's interpretation
        # matches sending agent's at each handoff point
        entries_by_field: dict[str, list[SemanticRegisterEntry]] = {}
        for entry in semantic_register.entries:
            entries_by_field.setdefault(entry.field_id, []).append(entry)

        for field_id, field_entries in entries_by_field.items():
            if len(field_entries) < 2:
                continue
            sorted_entries = sorted(
                field_entries,
                key=lambda e: e.interpretation_timestamp,
            )
            for i in range(1, len(sorted_entries)):
                prev = sorted_entries[i - 1]
                curr = sorted_entries[i]
                if prev.interpreted_value != curr.interpreted_value:
                    issues.append(
                        f"MR-003: Handoff integrity failure on field "
                        f"'{field_id}' — agent '{prev.agent_id}' "
                        f"interpreted as {prev.interpreted_value!r} "
                        f"but agent '{curr.agent_id}' interpreted "
                        f"as {curr.interpreted_value!r}"
                    )

        # MR-004: null interpretation safety
        for entry in semantic_register.entries:
            if entry.interpreted_value in ("unknown", "unable to interpret"):
                if self._config.block_on_low_confidence:
                    issues.append(
                        f"MR-004: Agent '{entry.agent_id}' could not interpret "
                        f"field '{entry.field_id}' — requires explicit override"
                    )

        if not self._config.block_on_low_confidence:
            # Filter low confidence from BLOCK reasons
            issues = [i for i in issues if "MR-004" not in i]

        if issues:
            return StageResult(
                stage="semantic_register",
                passed=False,
                detail=issues[0],
                context={"check": issues[0].split(":")[0], "issues": issues},
            )

        return StageResult(
            stage="semantic_register",
            passed=True,
            detail="Semantic register converged",
            context={
                "check": "MR-ALL",
                "entries": len(semantic_register.entries),
                "conflicts": len(semantic_register.conflicts),
            },
        )

    def _finalize(
        self,
        verdict: GateVerdict,
        stage_results: tuple[StageResult, ...],
        blocked_at: str | None,
        evaluated_at: str,
        manifest_hash: str,
    ) -> SemanticBindingResult:
        """Build result and issue binding_token on PASS/FLAG."""
        binding_token: str | None = None
        if verdict in (GateVerdict.PASS, GateVerdict.FLAG):
            binding_token = str(uuid.uuid4())

        return SemanticBindingResult(
            verdict=verdict,
            stage_results=stage_results,
            blocked_at=blocked_at,
            evaluated_at=evaluated_at,
            manifest_hash=manifest_hash,
            binding_token=binding_token,
        )
