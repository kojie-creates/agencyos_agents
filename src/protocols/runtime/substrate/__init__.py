"""L1 Substrate Integrity Gate — pre-EVF data fidelity, completeness, and epistemic checks."""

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
)

__all__ = [
    "EpistemicContext",
    "GateVerdict",
    "IntegrityReport",
    "IntegrityToken",
    "SourceVerificationResult",
    "StageResult",
    "SubstrateIntegrityError",
    "SubstrateIntegrityRequest",
    "SubstrateIntegrityResult",
    "SubstrateManifest",
]

# Import gate components lazily to avoid circular dependencies
SubstrateGate: type | None = None
FidelityChecker: type | None = None
CompletenessChecker: type | None = None
EpistemicChecker: type | None = None
SourceVerifierProtocol: type | None = None
SubstrateGateConfig: type | None = None


def _lazy_import() -> None:
    """Populate lazy imports for the gate components."""
    global SubstrateGate, FidelityChecker, CompletenessChecker
    global EpistemicChecker, SourceVerifierProtocol, SubstrateGateConfig
    from src.protocols.runtime.substrate.gate import SubstrateGate as _sg, SubstrateGateConfig as _sgc
    from src.protocols.runtime.substrate.fidelity import FidelityChecker as _fc
    from src.protocols.runtime.substrate.completeness import CompletenessChecker as _cc
    from src.protocols.runtime.substrate.epistemic import EpistemicChecker as _ec, SourceVerifierProtocol as _svp
    SubstrateGate = _sg
    SubstrateGateConfig = _sgc
    FidelityChecker = _fc
    CompletenessChecker = _cc
    EpistemicChecker = _ec
    SourceVerifierProtocol = _svp
