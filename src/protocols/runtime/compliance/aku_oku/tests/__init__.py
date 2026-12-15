"""
Tests for runtime.compliance.aku_oku — WQ-UNI-3087.

Covers:
- A/O classification schema and dataclass immutability
- AkuOkuClassifierEngine classification, split-handling, and stop-default
- Dual-authority validation gate (individual vs individual+collective)
- PRISM trace integration for O-category
- Attribution preservation in trace records
"""
