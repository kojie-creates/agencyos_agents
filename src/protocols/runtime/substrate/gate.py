"""L1 Substrate Integrity Gate orchestrator.

Runs all three integrity stages (fidelity, completeness, epistemic)
and produces a consolidated IntegrityReport and SubstrateIntegrityResult.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.protocols.runtime.substrate.completeness import CompletenessChecker
from src.protocols.runtime.substrate.epistemic import EpistemicChecker, SourceVerifierProtocol
from src.protocols.runtime.substrate.fidelity import FidelityChecker
from src.protocols.runtime.substrate.schema import (
    EpistemicContext,
    GateVerdict,
    IntegrityReport,
    IntegrityToken,
    SourceVerificationResult,
    StageResult,
    SubstrateIntegrityError,
    SubstrateIntegrityRequest,
    SubstrateIntegrityResult,
    SubstrateManifest,
    WitnessObservation,
)


@dataclass(frozen=True)
class SubstrateGateConfig:
    """Configuration for the substrate integrity gate.

    Attributes
    ----------
    require_checksum: If True, checksum must be present in manifest.
        If False, checksum verification is skipped when not provided.
    require_epistemic_verify: If True, epistemic checks require
        a SourceVerifierProtocol. If False, epistemic degrades gracefully.
    max_field_depth: Maximum allowed nesting depth for data fields.
    blocked_stages: Stage names that produce BLOCK (vs FLAG) on failure.
        Default is ("fidelity",) — only fidelity failures block.
        Completeness and epistemic failures produce FLAG.
    token_ttl_seconds: Lifetime of issued integrity tokens.
    """
    require_checksum: bool = True
    require_epistemic_verify: bool = True
    max_field_depth: int = 5
    blocked_stages: tuple[str, ...] = ("fidelity",)
    token_ttl_seconds: int = 3600


class SubstrateGate:
    """Entry point for substrate integrity verification.

    Runs three stages in order:
    1. Data Fidelity (checksum, keys, binary, depth)
    2. Representation Completeness (required fields, phantoms, structure)
    3. Epistemic Access (source identity, temporal currency, custody)

    On BLOCK: raises SubstrateIntegrityError with the report.
    On FLAG: returns result with FLAG verdict — caller decides action.
    On PASS: returns result with integrity_token for downstream consumers.
    """

    def __init__(
        self,
        config: SubstrateGateConfig | None = None,
        fidelity_checker: FidelityChecker | None = None,
        completeness_checker: CompletenessChecker | None = None,
        epistemic_checker: EpistemicChecker | None = None,
        source_verifier: SourceVerifierProtocol | None = None,
    ) -> None:
        self._config = config or SubstrateGateConfig()
        self._fidelity = fidelity_checker or FidelityChecker(
            max_field_depth=self._config.max_field_depth,
        )
        self._completeness = completeness_checker or CompletenessChecker()
        self._epistemic = epistemic_checker or EpistemicChecker()
        self._source_verifier = source_verifier

    def evaluate(
        self,
        manifest: SubstrateManifest,
        data: dict[str, Any],
        system_id: str = "",
        schema_id: str = "",
        epistemic_context: EpistemicContext | None = None,
        required_fields: tuple[str, ...] | None = None,
        schema_field_types: dict[str, type] | None = None,
        witness_observation: WitnessObservation | None = None,
    ) -> SubstrateIntegrityResult:
        """Run all three integrity stages and produce a result.

        Parameters
        ----------
        manifest: Substrate metadata (source_channel, checksum, etc.).
        data: The raw payload to verify.
        system_id: System claiming this substrate.
        schema_id: EVFSchema identifier this targets.
        epistemic_context: Provenance metadata for epistemic checks.
        required_fields: Fields that MUST be present (completeness).
        schema_field_types: Field -> type map (phantom detection).

        Returns
        -------
        SubstrateIntegrityResult with verdict, stage results, and
        optional integrity_token.

        Raises
        ------
        SubstrateIntegrityError if verdict is BLOCK.
        """
        evaluated_at = datetime.now(timezone.utc).isoformat()
        stage_results: list[StageResult] = []

        # Stage 0: Witness observation check (independent of gate stages)
        if witness_observation is not None and witness_observation.verdict == GateVerdict.BLOCK:
            stage_results.append(StageResult(
                stage="witness_precheck",
                passed=False,
                detail="Witness observation blocked: " + "; ".join(witness_observation.reasons),
                context={"observation_source": witness_observation.source,
                         "observed_at": witness_observation.observed_at},
            ))
            return self._finalize(
                GateVerdict.BLOCK, tuple(stage_results), "witness_precheck",
                evaluated_at, manifest,
            )

        # Stage 1: Data Fidelity
        fidelity_result = self._fidelity.check(manifest, data)
        stage_results.append(fidelity_result)

        if not fidelity_result.passed and "fidelity" in self._config.blocked_stages:
            return self._finalize(
                GateVerdict.BLOCK, tuple(stage_results), "fidelity",
                evaluated_at, manifest,
            )

        # Stage 2: Representation Completeness
        completeness_result = self._completeness.check(
            data, required_fields, schema_field_types,
        )
        stage_results.append(completeness_result)

        if not completeness_result.passed and "completeness" in self._config.blocked_stages:
            return self._finalize(
                GateVerdict.BLOCK, tuple(stage_results), "completeness",
                evaluated_at, manifest,
            )

        # Stage 3: Epistemic Access
        if self._config.require_epistemic_verify:
            epistemic_result = self._epistemic.check(
                manifest, system_id, epistemic_context, self._source_verifier,
            )
            stage_results.append(epistemic_result)

            if not epistemic_result.passed and "epistemic" in self._config.blocked_stages:
                return self._finalize(
                    GateVerdict.BLOCK, tuple(stage_results), "epistemic",
                    evaluated_at, manifest,
                )
        else:
            stage_results.append(StageResult(
                stage="epistemic",
                passed=True,
                detail="Epistemic checks disabled by config",
                context={"require_epistemic_verify": False},
            ))

        # Determine final verdict
        all_passed = all(sr.passed for sr in stage_results)
        verdict = GateVerdict.PASS if all_passed else GateVerdict.FLAG

        return self._finalize(
            verdict, tuple(stage_results), None,
            evaluated_at, manifest,
        )

    def _finalize(
        self,
        verdict: GateVerdict,
        stage_results: tuple[StageResult, ...],
        blocked_at: str | None,
        evaluated_at: str,
        manifest: SubstrateManifest,
    ) -> SubstrateIntegrityResult:
        """Build result, issue token on PASS/FLAG, raise on BLOCK."""
        token: IntegrityToken | None = None
        if verdict in (GateVerdict.PASS, GateVerdict.FLAG):
            token = self._issue_token(manifest, verdict, evaluated_at)

        result = SubstrateIntegrityResult(
            verdict=verdict,
            stage_results=stage_results,
            blocked_at=blocked_at,
            evaluated_at=evaluated_at,
            manifest=manifest,
            integrity_token=token,
        )

        if verdict == GateVerdict.BLOCK:
            report = IntegrityReport(
                verdict=verdict,
                stage_results=stage_results,
                blocked_at=blocked_at,
                evaluated_at=evaluated_at,
                manifest=manifest,
            )
            raise SubstrateIntegrityError(
                f"Substrate integrity BLOCK at stage '{blocked_at}'",
                report,
            )

        return result

    def _issue_token(
        self,
        manifest: SubstrateManifest,
        verdict: GateVerdict,
        issued_at: str,
    ) -> IntegrityToken:
        """Issue an integrity token valid for token_ttl_seconds."""
        raw = f"{manifest.source_channel}:{manifest.source_id}:{issued_at}:{uuid.uuid4()}"
        manifest_hash = hashlib.sha256(raw.encode()).hexdigest()[:16]

        from datetime import timedelta
        issued = datetime.fromisoformat(issued_at.replace("Z", "+00:00"))
        expires = issued + timedelta(seconds=self._config.token_ttl_seconds)

        return IntegrityToken(
            token_id=str(uuid.uuid4()),
            manifest_hash=manifest_hash,
            verdict=verdict,
            issued_at=issued_at,
            expires_at=expires.isoformat(),
        )

    def evaluate_request(
        self,
        request: SubstrateIntegrityRequest,
        required_fields: tuple[str, ...] | None = None,
        schema_field_types: dict[str, type] | None = None,
    ) -> SubstrateIntegrityResult:
        """Convenience wrapper accepting a SubstrateIntegrityRequest."""
        return self.evaluate(
            manifest=request.manifest,
            data=request.payload,
            system_id=request.system_id,
            schema_id=request.schema_id,
            epistemic_context=request.epistemic_context,
            required_fields=required_fields,
            schema_field_types=schema_field_types,
        )
