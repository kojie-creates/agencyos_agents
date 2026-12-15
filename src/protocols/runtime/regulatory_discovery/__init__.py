"""WQ-UNI-3279 — Regulatory Discovery Gate (in-process plugin).

Public surface:
    - RegulatoryDiscoveryGate, DiscoveryResult
    - InsufficientPacksError, NoRegimeApplicableError
    - RegulatoryPack, PackVersion
    - RuleClassifier
    - PackRegistry
    - PrecedenceResolver
    - OverrideLog, RegulatoryOverrideRecord, OverrideAuthorVerifierError

Air-gapped first-class: no network I/O is performed by any module in this
package. Pack signature verification is a placeholder (signature field is
accepted and stored; real ed25519 verification is deferred).
"""

from .gate import (
    DiscoveryResult,
    InsufficientPacksError,
    NoRegimeApplicableError,
    RegulatoryDiscoveryGate,
)
from .pack import PackVersion, RegulatoryPack
from .classifier import RuleClassifier, MLClassifierStub
from .registry import PackRegistry
from .precedence import PrecedenceResolver
from .override import (
    OverrideAuthorVerifierError,
    OverrideLog,
    RegulatoryOverrideRecord,
)

CLASSIFIER_VERSION = "1.0.0"

__all__ = [
    "CLASSIFIER_VERSION",
    "DiscoveryResult",
    "InsufficientPacksError",
    "NoRegimeApplicableError",
    "RegulatoryDiscoveryGate",
    "RegulatoryPack",
    "PackVersion",
    "RuleClassifier",
    "MLClassifierStub",
    "PackRegistry",
    "PrecedenceResolver",
    "OverrideAuthorVerifierError",
    "OverrideLog",
    "RegulatoryOverrideRecord",
]
