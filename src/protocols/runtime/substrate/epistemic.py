"""Stage 3: Epistemic Access verification for L1 Substrate Integrity Gate.

Validates that the system can verify source claims — source identity,
observation capacity, and chain of custody.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from src.protocols.runtime.substrate.schema import (
    EpistemicContext,
    SourceVerificationResult,
    StageResult,
    SubstrateManifest,
)


class SourceVerifierProtocol(Protocol):
    """Abstract interface for channel-specific source verification.

    Implementations verify that a source_id exists and is accessible
    via a specific channel (EMR API, PDF upload, etc.).
    """

    def verify_source(
        self,
        channel: str,
        source_id: str,
    ) -> SourceVerificationResult:
        """Verify source_id exists and is accessible via channel.

        Returns SourceVerificationResult with verified=True/False
        and descriptive detail.
        """
        ...


class EpistemicChecker:
    """Stage 3: Epistemic access verification.

    Checks:
    - EA-001: source identity — system can access claimed source
    - EA-002: observation capacity — system observed data at claimed time
    - EA-003: no proxy misattribution — data not gathered by different system
    - EA-004: chain of custody — each hop attested (multi-hop only)
    """

    def __init__(self, max_staleness_seconds: int = 3600) -> None:
        self._max_staleness = max_staleness_seconds

    def check(
        self,
        manifest: SubstrateManifest,
        system_id: str,
        epistemic_context: EpistemicContext | None = None,
        source_verifier: SourceVerifierProtocol | None = None,
    ) -> StageResult:
        """Run all epistemic checks.

        Parameters
        ----------
        manifest: Substrate manifest with source_channel, source_id, submitted_at.
        system_id: The system claiming this substrate.
        epistemic_context: How the data was obtained.
        source_verifier: Optional channel-specific source verifier.

        Returns StageResult. When source_verifier is None, EA-001/EA-002
        return passed=True with a note that verification was skipped.
        """
        context: dict[str, Any] = {
            "source_channel": manifest.source_channel,
            "source_id": manifest.source_id,
            "system_id": system_id,
        }

        # EA-001: source identity
        if source_verifier is not None:
            result = self._check_source_identity(manifest, source_verifier)
            if not result.passed:
                return result
            context["source_verified"] = True
        else:
            context["source_verified"] = False
            context["source_verification_skipped"] = True

        # EA-002: temporal currency / staleness
        result = self._check_temporal_currency(manifest, epistemic_context)
        context["temporal_status"] = result.detail
        if not result.passed:
            return result

        # EA-003: no proxy misattribution
        result = self._check_proxy_misattribution(manifest, epistemic_context)
        context["proxy_checked"] = result.passed
        if not result.passed:
            return result

        # EA-004: chain of custody (multi-hop)
        if epistemic_context and epistemic_context.provenance_chain:
            result = self._check_chain_of_custody(epistemic_context)
            if not result.passed:
                return result
            context["chain_of_custody"] = "verified"
        else:
            context["chain_of_custody"] = "single_hop"

        return StageResult(
            stage="epistemic",
            passed=True,
            detail=(
                "Epistemic access verified"
                if source_verifier is not None
                else "Epistemic access checks skipped (no source_verifier)"
            ),
            context=context,
        )

    def _check_source_identity(
        self,
        manifest: SubstrateManifest,
        verifier: SourceVerifierProtocol,
    ) -> StageResult:
        """EA-001: Verify source identity through the verifier."""
        try:
            sv_result = verifier.verify_source(manifest.source_channel, manifest.source_id)
            if not sv_result.verified:
                return StageResult(
                    stage="epistemic",
                    passed=False,
                    detail=f"Source verification failed: {sv_result.detail}",
                    context={
                        "check": "EA-001",
                        "source_channel": manifest.source_channel,
                        "source_id": manifest.source_id,
                        "verifier_detail": sv_result.detail,
                    },
                )
        except Exception as exc:
            return StageResult(
                stage="epistemic",
                passed=False,
                detail=f"Source verifier error: {exc}",
                context={"check": "EA-001", "error": str(exc)},
            )
        return StageResult(
            stage="epistemic",
            passed=True,
            detail="Source identity verified",
            context={"check": "EA-001"},
        )

    def _check_temporal_currency(
        self,
        manifest: SubstrateManifest,
        epistemic_context: EpistemicContext | None,
    ) -> StageResult:
        """EA-002: Verify temporal currency of the submission."""
        try:
            submitted = datetime.fromisoformat(manifest.submitted_at.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return StageResult(
                stage="epistemic",
                passed=False,
                detail=f"Invalid submitted_at format: {manifest.submitted_at!r}",
                context={"check": "EA-002"},
            )

        now = datetime.now(timezone.utc)
        age_seconds = (now - submitted).total_seconds()

        if age_seconds < 0:
            return StageResult(
                stage="epistemic",
                passed=False,
                detail=f"Submitted_at is in the future ({manifest.submitted_at})",
                context={
                    "check": "EA-002",
                    "submitted_at": manifest.submitted_at,
                    "age_seconds": age_seconds,
                },
            )

        if age_seconds > self._max_staleness:
            return StageResult(
                stage="epistemic",
                passed=False,
                detail=(
                    f"Submission too old: {age_seconds:.0f}s exceeds "
                    f"max staleness {self._max_staleness}s"
                ),
                context={
                    "check": "EA-002",
                    "age_seconds": int(age_seconds),
                    "max_staleness": self._max_staleness,
                },
            )

        return StageResult(
            stage="epistemic",
            passed=True,
            detail=f"Temporal currency OK ({age_seconds:.0f}s old)",
            context={"check": "EA-002", "age_seconds": int(age_seconds)},
        )

    def _check_proxy_misattribution(
        self,
        manifest: SubstrateManifest,
        epistemic_context: EpistemicContext | None,
    ) -> StageResult:
        """EA-003: Detect potential proxy misattribution.

        Flags cases where the observing system differs from the
        source channel, suggesting data may have been gathered
        by a different system and misattributed.
        """
        if epistemic_context is None:
            return StageResult(
                stage="epistemic",
                passed=True,
                detail="No epistemic context — proxy check skipped",
                context={"check": "EA-003", "result": "skipped"},
            )

        observer = epistemic_context.observation_system
        channel = manifest.source_channel

        # Simple heuristic: if observer differs significantly from channel,
        # flag as potential proxy misattribution
        if observer and channel and observer not in channel and channel not in observer:
            return StageResult(
                stage="epistemic",
                passed=False,
                detail=(
                    f"Potential proxy misattribution: observer={observer}, "
                    f"source_channel={channel}"
                ),
                context={
                    "check": "EA-003",
                    "observation_system": observer,
                    "source_channel": channel,
                    "result": "flagged",
                },
            )

        return StageResult(
            stage="epistemic",
            passed=True,
            detail="No proxy misattribution detected",
            context={"check": "EA-003", "result": "clean"},
        )

    def _check_chain_of_custody(
        self,
        epistemic_context: EpistemicContext,
    ) -> StageResult:
        """EA-004: Verify chain of custody for multi-hop data."""
        chain = list(epistemic_context.provenance_chain)

        if not chain:
            return StageResult(
                stage="epistemic",
                passed=True,
                detail="Empty chain — treated as single hop",
                context={"check": "EA-004", "hops": 0},
            )

        for i, hop in enumerate(chain):
            if "from" not in hop or "to" not in hop:
                return StageResult(
                    stage="epistemic",
                    passed=False,
                    detail=f"Chain of custody break at hop {i}: missing 'from'/'to'",
                    context={
                        "check": "EA-004",
                        "hop_index": i,
                        "hop": hop,
                    },
                )

        return StageResult(
            stage="epistemic",
            passed=True,
            detail=f"Chain of custody verified ({len(chain)} hops)",
            context={"check": "EA-004", "hops": len(chain)},
        )
