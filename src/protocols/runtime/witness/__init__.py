"""runtime/witness — canonical Witness event primitives per project_witness_pattern."""

from runtime.substrate.witness_client import WitnessClient, WitnessClientConfig
from runtime.witness.emitter import emit_witness_event

__all__ = ["WitnessClient", "WitnessClientConfig", "emit_witness_event"]
