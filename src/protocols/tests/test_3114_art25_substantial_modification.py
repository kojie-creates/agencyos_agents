# WQ-UNI-3114 — alias entry point so `pytest tests/test_3114_art25_*.py`
# discovers the canonical test module under runtime/compliance/eu_ai_act/.
"""Re-exports the WQ-UNI-3114 test suite for the tests/ glob convention."""

from src.protocols.runtime.compliance.eu_ai_act.test_wq_uni_3114_art25_substantial_modification import *  # noqa: F401,F403
