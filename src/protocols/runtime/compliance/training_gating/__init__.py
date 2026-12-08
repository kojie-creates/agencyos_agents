# WQ-UNI-151
"""
WQ-UNI-151 — Training Completion Gating Engine.

Exports TrainingGatingEngine and TrainingCompletionResult.
Integrates SecurityTrainingEngine (WQ-UNI-111) with ConditionEvaluator (WQ-UNI-162).
"""

from .engine import TrainingCompletionResult, TrainingGatingEngine

__all__ = ["TrainingCompletionResult", "TrainingGatingEngine"]
