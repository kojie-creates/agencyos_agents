"""
runtime.signal — re-export shim for backward compatibility.

The actual module was renamed from `runtime.signal` to `runtime.signal_runtime`
to avoid shadowing the Python standard library `signal` module.
All new code should use `from src.protocols.runtime.signal_runtime import ...` directly.
"""
from src.protocols.runtime.signal_runtime.signal_engine import (
    SignalContext,
    SignalEngine,
)
from src.protocols.runtime.signal_runtime.continuation_validator import (
    ContinuationValidator,
    ExperimentRecord,
)

__all__ = [
    "SignalContext",
    "SignalEngine",
    "ContinuationValidator",
    "ExperimentRecord",
]
